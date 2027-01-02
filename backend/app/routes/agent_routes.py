"""Authenticated conversation and execution routes for Akin."""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import edge_tts
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.database.mongodb import get_database
from app.schemas.agent_schemas import (
    AgentConversationDetailPublic,
    AgentConversationSummaryPublic,
    AgentMessagePublic,
    AgentMessageRequest,
)
from app.services.agent_service import execute_instruction
from app.services.catalog_opportunity_history import (
    build_catalog_opportunity_comparison,
    build_catalog_opportunity_follow_up,
    project_catalog_opportunity_for_history,
)
from app.services.conversation_opportunity_evidence_comparison import (
    build_conversation_opportunity_evidence_comparison,
)
from app.services.official_page_history import (
    build_official_evidence_change_history,
    build_official_evidence_follow_up,
    official_page_urls_match,
    project_official_page_evidence_for_history,
)
from app.utils.dependencies import get_current_user_id

router = APIRouter(prefix="/agent", tags=["Agent IA Akin"])


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _apply_akin_mascot_effect(audio: bytes) -> tuple[bytes, str]:
    """Raise and brighten Akin's voice while preserving its formants."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return audio, "Microsoft-fr-FR-YvetteNeural-bright-fallback"

    try:
        result = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-af",
                "rubberband=pitch=1.30:formant=preserved:transients=crisp:pitchq=quality,atempo=1.04",
                "-codec:a",
                "libmp3lame",
                "-q:a",
                "3",
                "-f",
                "mp3",
                "pipe:1",
            ],
            input=audio,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
            check=False,
        )
        if result.returncode == 0 and result.stdout:
            return result.stdout, "Microsoft-fr-FR-YvetteNeural-mascot"
    except (OSError, subprocess.SubprocessError):
        pass

    return audio, "Microsoft-fr-FR-YvetteNeural-bright-fallback"


def _to_summary(document: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(document["_id"]),
        "title": document.get("title", "Nouvelle conversation"),
        "updated_at": document.get("updated_at", _utc_now()),
        "message_count": len(document.get("messages", [])),
    }


@router.get(
    "/conversations",
    response_model=list[AgentConversationSummaryPublic],
)
async def lister_conversations(
    limit: int = Query(default=20, ge=1, le=50),
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[dict[str, Any]]:
    cursor = (
        db.agent_conversations.find({"user_id": user_id})
        .sort("updated_at", -1)
        .limit(limit)
    )
    documents = await cursor.to_list(length=limit)
    return [_to_summary(document) for document in documents]


@router.get(
    "/conversations/{conversation_id}",
    response_model=AgentConversationDetailPublic,
)
async def lire_conversation(
    conversation_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, Any]:
    if not ObjectId.is_valid(conversation_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation introuvable.",
        )

    document = await db.agent_conversations.find_one(
        {"_id": ObjectId(conversation_id), "user_id": user_id}
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation introuvable.",
        )

    return {
        **_to_summary(document),
        "messages": document.get("messages", []),
        "executions": document.get("executions", []),
    }


@router.delete("/conversations", status_code=status.HTTP_200_OK)
async def supprimer_conversations(
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, int]:
    """Delete every Akin conversation owned by the authenticated user."""
    result = await db.agent_conversations.delete_many({"user_id": user_id})
    return {"deleted_count": result.deleted_count}


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_200_OK)
async def supprimer_conversation(
    conversation_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, int]:
    """Delete one Akin conversation, scoped to the authenticated user."""
    if not ObjectId.is_valid(conversation_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation introuvable.",
        )

    result = await db.agent_conversations.delete_one(
        {"_id": ObjectId(conversation_id), "user_id": user_id}
    )
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation introuvable.",
        )
    return {"deleted_count": result.deleted_count}


@router.post(
    "/messages",
    response_model=AgentMessagePublic,
    status_code=status.HTTP_200_OK,
)
async def envoyer_message(
    payload: AgentMessageRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, Any]:
    message = payload.message.strip()
    if not message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Le message ne peut pas être vide.",
        )

    now = _utc_now()
    collection = db.agent_conversations

    if payload.conversation_id is None:
        conversation_id = ObjectId()
        document = {
            "_id": conversation_id,
            "user_id": user_id,
            "title": message[:72],
            "messages": [],
            "executions": [],
            "created_at": now,
            "updated_at": now,
        }
        await collection.insert_one(document)
    else:
        if not ObjectId.is_valid(payload.conversation_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation introuvable.",
            )
        conversation_id = ObjectId(payload.conversation_id)
        document = await collection.find_one(
            {"_id": conversation_id, "user_id": user_id}
        )
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation introuvable.",
            )

    try:
        prior_executions = document.get("executions", [])
        execution = build_official_evidence_change_history(message, prior_executions)
        if execution is None:
            execution = build_conversation_opportunity_evidence_comparison(
                message, prior_executions
            )
        if execution is None:
            execution = build_catalog_opportunity_comparison(message, prior_executions)
        if execution is None:
            execution = build_official_evidence_follow_up(message, prior_executions)
        if execution is None:
            execution = build_catalog_opportunity_follow_up(message, prior_executions)
        if execution is None:
            execution = await execute_instruction(message)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    user_message_id = str(uuid4())
    assistant_message_id = str(uuid4())
    completed_at = _utc_now()
    stored_user_message = {
        "id": user_message_id,
        "role": "user",
        "content": message,
        "created_at": now,
    }
    stored_assistant_message = {
        "id": assistant_message_id,
        "role": "assistant",
        "content": execution["assistant_message"],
        "created_at": completed_at,
        "execution_id": execution["id"],
    }
    stored_execution = {
        key: value
        for key, value in execution.items()
        if key not in {"assistant_message", "animation_state"}
    }

    # Search-provider leads are approved for transient discovery only. Keep them
    # in this HTTP response, but never copy their titles, URLs, or derived fields
    # into the durable conversation history. Catalog records remain governed by
    # their own storage/display approvals.
    transient_results_not_retained = 0
    official_page_evidence_retained = 0
    official_page_evidence_linked = 0
    official_page_evidence: list[dict[str, Any]] = []
    seen_official_evidence: set[tuple[str, str, str]] = set()
    catalog_opportunities_retained = 0
    catalog_opportunity_memory: list[dict[str, Any]] = []
    seen_catalog_opportunities: set[str] = set()
    observed_at = stored_execution.get("completed_at")
    stored_results = stored_execution.get("results")
    catalogue_candidates: list[dict[str, Any]] = []
    seen_catalogue_candidate_ids: set[str] = set()
    if isinstance(stored_results, list):
        for candidate_result in stored_results:
            if len(catalogue_candidates) >= 5:
                break
            if not isinstance(candidate_result, dict):
                continue
            candidate_id = candidate_result.get("source_item_id")
            if isinstance(candidate_id, str) and candidate_id.startswith("web-search:"):
                continue
            candidate = project_catalog_opportunity_for_history(
                candidate_result, observed_at=observed_at
            )
            if (
                candidate is not None
                and candidate["source_item_id"] not in seen_catalogue_candidate_ids
            ):
                seen_catalogue_candidate_ids.add(candidate["source_item_id"])
                catalogue_candidates.append(candidate)
    if isinstance(stored_results, list):
        retained_results = []
        for result in stored_results:
            source_item_id = (
                result.get("source_item_id") if isinstance(result, dict) else None
            )
            if isinstance(source_item_id, str) and source_item_id.startswith(
                "web-search:"
            ):
                transient_results_not_retained += 1
                matching_catalogue = [
                    candidate
                    for candidate in catalogue_candidates
                    if official_page_urls_match(
                        result.get("official_page_url"),
                        candidate.get("publication_url"),
                    )
                ]
                evidence = project_official_page_evidence_for_history(
                    result,
                    catalogue_reference=(
                        matching_catalogue[0] if len(matching_catalogue) == 1 else None
                    ),
                )
                if evidence is not None:
                    identity = (
                        evidence["provider_source_id"],
                        evidence["page_url"],
                        evidence["fetched_at"],
                    )
                    if (
                        identity not in seen_official_evidence
                        and len(official_page_evidence) < 3
                    ):
                        seen_official_evidence.add(identity)
                        official_page_evidence.append(evidence)
                        if evidence.get("catalogue_reference") is not None:
                            official_page_evidence_linked += 1
                continue
            retained_results.append(result)
            catalogue_snapshot = project_catalog_opportunity_for_history(
                result, observed_at=observed_at
            )
            if catalogue_snapshot is not None:
                source_item_id = catalogue_snapshot["source_item_id"]
                if (
                    source_item_id not in seen_catalog_opportunities
                    and len(catalog_opportunity_memory) < 5
                ):
                    seen_catalog_opportunities.add(source_item_id)
                    catalog_opportunity_memory.append(catalogue_snapshot)
        stored_execution["results"] = retained_results

    if catalog_opportunity_memory:
        catalog_opportunities_retained = len(catalog_opportunity_memory)
        stored_execution["catalog_opportunity_memory"] = catalog_opportunity_memory

    if official_page_evidence:
        official_page_evidence_retained = len(official_page_evidence)
        stored_execution["official_page_evidence"] = official_page_evidence

    if (
        transient_results_not_retained
        or official_page_evidence_retained
        or catalog_opportunities_retained
    ):
        stored_summary = stored_execution.get("result_summary")
        if isinstance(stored_summary, dict):
            stored_execution["result_summary"] = {
                **stored_summary,
                **(
                    {"transient_results_not_retained": transient_results_not_retained}
                    if transient_results_not_retained
                    else {}
                ),
                **(
                    {"official_page_evidence_retained": official_page_evidence_retained}
                    if official_page_evidence_retained
                    else {}
                ),
                **(
                    {
                        "official_page_evidence_linked_to_catalogue": official_page_evidence_linked
                    }
                    if official_page_evidence_linked
                    else {}
                ),
                **(
                    {
                        "catalog_opportunities_memory_retained": catalog_opportunities_retained
                    }
                    if catalog_opportunities_retained
                    else {}
                ),
            }

    await collection.update_one(
        {"_id": conversation_id, "user_id": user_id},
        {
            "$push": {
                "messages": {
                    "$each": [stored_user_message, stored_assistant_message],
                    "$slice": -100,
                },
                "executions": {
                    "$each": [stored_execution],
                    "$slice": -50,
                },
            },
            "$set": {"updated_at": completed_at},
        },
    )

    return {
        "conversation_id": str(conversation_id),
        "user_message": message,
        "assistant_message": execution["assistant_message"],
        "animation_state": execution["animation_state"],
        "execution": {
            key: value
            for key, value in execution.items()
            if key
            not in {"assistant_message", "animation_state", "results", "result_summary"}
        },
        "results": execution["results"],
        "result_summary": execution["result_summary"],
    }


@router.post("/speech")
async def generer_voix_akin(
    payload: dict[str, Any],
    user_id: str = Depends(get_current_user_id),
) -> Response:
    """Generate Akin's bright, high-pitched French mascot voice."""
    text = str(payload.get("text", "")).strip()
    if not text or len(text) > 700:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Le texte vocal doit contenir entre 1 et 700 caractères.",
        )

    try:
        communicate = edge_tts.Communicate(
            text=text,
            voice="fr-FR-YvetteNeural",
            rate="+8%",
            pitch="+8Hz",
            volume="+0%",
        )
        audio_chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                audio_chunks.append(chunk["data"])

        audio = b"".join(audio_chunks)
        if not audio or not (
            audio.startswith(b"ID3")
            or (len(audio) > 1 and audio[0] == 0xFF and audio[1] & 0xE0 == 0xE0)
        ):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Le moteur vocal n'a pas renvoyé un fichier audio valide.",
            )

        audio, voice_profile = _apply_akin_mascot_effect(audio)
        return Response(
            content=audio,
            media_type="audio/mpeg",
            headers={
                "Cache-Control": "no-store",
                "X-Akin-Voice": voice_profile,
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La voix neuronale d'Akin est momentanément indisponible.",
        ) from exc


__all__ = ["router"]
