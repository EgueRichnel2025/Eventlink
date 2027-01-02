"""Versioned Gemini adapter for Akin's constrained search planner."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import httpx

from app.config.settings import settings

logger = logging.getLogger(__name__)

PROMPT_VERSION = "2.1.0"
_PROMPT_PATH = (
    Path(__file__).resolve().parents[1] / "prompts" / "akin_search_planner_v2.md"
)
_SYSTEM_INSTRUCTION = _PROMPT_PATH.read_text(encoding="utf-8")

_ALLOWED_CATEGORIES = {
    "SCHOLARSHIP",
    "FELLOWSHIP",
    "INTERNSHIP",
    "TRAINING",
    "RESEARCH_FUNDING",
    "BUSINESS_SUPPORT",
    "OTHER_FUNDING",
}
_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "categories": {"type": "ARRAY", "items": {"type": "STRING"}},
        "international_preference": {"type": "BOOLEAN"},
        "require_explicit_international_eligibility": {"type": "BOOLEAN"},
        "student_preference": {"type": "BOOLEAN"},
        "require_explicit_student_target": {"type": "BOOLEAN"},
        "compare": {"type": "BOOLEAN"},
        "funding_preference": {"type": "BOOLEAN"},
        "require_explicit_full_funding": {"type": "BOOLEAN"},
        "query_terms": {"type": "ARRAY", "items": {"type": "STRING"}},
        "clarifying_question": {"type": "STRING"},
        "reasoning_task_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": [
        "categories",
        "international_preference",
        "require_explicit_international_eligibility",
        "student_preference",
        "require_explicit_student_target",
        "compare",
        "funding_preference",
        "require_explicit_full_funding",
        "query_terms",
        "clarifying_question",
        "reasoning_task_ids",
    ],
}


def _validate_plan(raw: Any, user_message: str) -> dict[str, Any]:
    """Validate model output while deriving every filter from the user's own words."""
    if not isinstance(raw, dict):
        raise TypeError("Le plan IA doit être un objet JSON.")

    categories = raw.get("categories")
    query_terms = raw.get("query_terms")
    if not isinstance(categories, list) or not isinstance(query_terms, list):
        raise TypeError("Les catégories et mots-clés du plan IA sont invalides.")

    # The LLM cannot add search terms or turn an unknown eligibility state into a hard filter.
    # Deterministic extraction from the user's message is the source of truth for these fields.
    from app.services.agent_service import plan_instruction

    grounded_plan = plan_instruction(user_message)
    allowed_categories = [
        item
        for item in categories
        if isinstance(item, str)
        and item in _ALLOWED_CATEGORIES
        and item in grounded_plan["categories"]
    ]
    question = raw.get("clarifying_question", "")
    if not isinstance(question, str):
        question = ""
    question = question.strip()[:300]
    if grounded_plan["intent"] != "BROWSE_OPPORTUNITIES" or "?" not in question:
        question = ""

    grounded_plan["categories"] = (
        allowed_categories if allowed_categories else grounded_plan["categories"]
    )
    grounded_plan["clarifying_question"] = question
    from app.services.reasoning_engine import ALLOWED_REASONING_TASK_IDS

    task_ids = raw.get("reasoning_task_ids", [])
    if not isinstance(task_ids, list):
        task_ids = []
    grounded_plan["reasoning_task_ids"] = list(
        dict.fromkeys(
            task_id
            for task_id in task_ids
            if isinstance(task_id, str) and task_id in ALLOWED_REASONING_TASK_IDS
        )
    )[:10]
    grounded_plan["planning_mode"] = "gemini"
    grounded_plan["planner_prompt_version"] = f"akin-search-planner-{PROMPT_VERSION}"
    return grounded_plan


async def plan_with_gemini(message: str) -> dict[str, Any] | None:
    """Interpret a message with Gemini; return None when AI planning is disabled."""
    if settings.AKIN_LLM_PROVIDER.lower() in {"", "none", "rules"}:
        return None
    if settings.AKIN_LLM_PROVIDER.lower() != "gemini":
        raise RuntimeError(
            "Le fournisseur IA configuré pour Akin n'est pas pris en charge."
        )
    if not settings.GEMINI_API_KEY or not settings.AKIN_LLM_MODEL:
        raise RuntimeError(
            "Le moteur Gemini est sélectionné, mais GEMINI_API_KEY ou AKIN_LLM_MODEL "
            "manque dans la configuration privée EventLink."
        )

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.AKIN_LLM_MODEL}:generateContent"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": _SYSTEM_INSTRUCTION}]},
        "contents": [{"role": "user", "parts": [{"text": message}]}],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 512,
            "responseMimeType": "application/json",
            "responseSchema": _RESPONSE_SCHEMA,
        },
    }

    try:
        async with httpx.AsyncClient(
            timeout=settings.AKIN_LLM_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            for attempt in range(2):
                response = await client.post(
                    url,
                    headers={
                        "x-goog-api-key": settings.GEMINI_API_KEY,
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json=payload,
                )
                status_code = getattr(response, "status_code", 200)
                if status_code in {500, 502, 503, 504} and attempt == 0:
                    logger.warning(
                        "Akin Gemini planner received transient status=%s; retrying once",
                        status_code,
                    )
                    await asyncio.sleep(1)
                    continue
                response.raise_for_status()
                body = response.json()
                break
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            "Le moteur IA d'Akin a dépassé le délai de réponse."
        ) from exc
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.warning(
            "Akin Gemini planner failed (status=%s, type=%s)",
            status_code,
            type(exc).__name__,
        )
        raise RuntimeError(
            "Le moteur IA d'Akin est momentanément indisponible."
        ) from exc

    try:
        parts = body["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts)
        return _validate_plan(json.loads(text), message)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValueError) as exc:
        logger.warning("Akin Gemini planner returned an invalid structured plan")
        raise RuntimeError("Le moteur IA a renvoyé un plan inexploitable.") from exc


__all__ = ["PROMPT_VERSION", "plan_with_gemini"]
