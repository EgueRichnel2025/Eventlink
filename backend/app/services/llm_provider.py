"""Provider adapter for Akin's constrained natural-language planner.

The model may interpret a request, but it never executes tools. Its output is
validated and converted into a small, allow-listed plan consumed by the
existing deterministic opportunity tools.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import unicodedata
from typing import Any

import httpx

from app.config.settings import settings

logger = logging.getLogger(__name__)

_ALLOWED_CATEGORIES = {
    "SCHOLARSHIP", "FELLOWSHIP", "INTERNSHIP", "TRAINING",
}
_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "categories": {"type": "ARRAY", "items": {"type": "STRING"}},
        "international_only": {"type": "BOOLEAN"},
        "student_only": {"type": "BOOLEAN"},
        "compare": {"type": "BOOLEAN"},
        "funding_request": {"type": "BOOLEAN"},
        "query_terms": {"type": "ARRAY", "items": {"type": "STRING"}},
        "clarifying_question": {"type": "STRING"},
    },
    "required": [
        "categories", "international_only", "student_only", "compare",
        "funding_request", "query_terms", "clarifying_question",
    ],
}

_SYSTEM_INSTRUCTION = """Tu es le module de compréhension d'Akin, agent IA d'EventLink.
Tu transformes la demande française de l'utilisateur en filtres structurés
pour le catalogue d'opportunités. Tu ne réponds pas à l'utilisateur et tu
n'inventes aucune annonce. Tu ne disposes d'aucun outil et ne dois prétendre
en avoir exécuté. Retourne uniquement le JSON demandé.

Règles:
- categories ne contient que SCHOLARSHIP, FELLOWSHIP, INTERNSHIP, TRAINING.
- international_only signifie que l'utilisateur exige une éligibilité
  internationale explicitement confirmée par la source.
- student_only signifie que les candidats doivent être des personnes
  individuelles/étudiants, pas des universités ou autres institutions.
- compare vaut true si une comparaison est demandée.
- funding_request vaut true si le financement ou la prise en charge est un
  critère explicite.
- query_terms contient au plus 8 mots-clés substantiels, sans mots vides.
- clarifying_question reste vide sauf si une ambiguïté empêche réellement
  de comprendre le type de recherche demandé.
- Ne transforme jamais une information inconnue en éligibilité confirmée.
"""


def _normalise(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _validate_plan(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Le plan IA doit être un objet JSON.")

    categories = raw.get("categories")
    query_terms = raw.get("query_terms")
    if not isinstance(categories, list) or not isinstance(query_terms, list):
        raise ValueError("Les catégories et mots-clés du plan IA sont invalides.")

    clean_categories = [
        item for item in categories
        if isinstance(item, str) and item in _ALLOWED_CATEGORIES
    ]
    clean_terms = []
    for item in query_terms[:8]:
        if isinstance(item, str):
            for term in re.findall(r"[a-z0-9-]{2,40}", _normalise(item.strip())):
                if term not in clean_terms:
                    clean_terms.append(term)
                if len(clean_terms) == 8:
                    break
        if len(clean_terms) == 8:
            break

    question = raw.get("clarifying_question", "")
    if not isinstance(question, str):
        question = ""

    return {
        "intent": "COMPARE_OPPORTUNITIES" if raw.get("compare") else (
            "FIND_INTERNATIONAL_OPPORTUNITIES" if raw.get("international_only") else (
                "FIND_STUDENT_OPPORTUNITIES" if raw.get("student_only") else (
                    "FIND_BY_CATEGORY" if clean_categories else "SEARCH_OPPORTUNITIES"
                )
            )
        ),
        "categories": list(dict.fromkeys(clean_categories)),
        "international_only": raw.get("international_only") is True,
        "student_only": raw.get("student_only") is True,
        "compare": raw.get("compare") is True,
        "funding_request": raw.get("funding_request") is True,
        "query_terms": clean_terms,
        "clarifying_question": question[:300],
        "planning_mode": "gemini",
    }


async def plan_with_gemini(message: str) -> dict[str, Any] | None:
    """Interpret a message with Gemini; return None when AI planning is disabled."""
    if settings.AKIN_LLM_PROVIDER.lower() in {"", "none", "rules"}:
        return None
    if settings.AKIN_LLM_PROVIDER.lower() != "gemini":
        raise RuntimeError("Le fournisseur IA configuré pour Akin n'est pas pris en charge.")
    if not settings.GEMINI_API_KEY or not settings.AKIN_LLM_MODEL:
        raise RuntimeError(
            "Le moteur Gemini est sélectionné, mais GEMINI_API_KEY ou AKIN_LLM_MODEL manque dans la configuration privée EventLink."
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
        raise RuntimeError("Le moteur IA d'Akin a dépassé le délai de réponse.") from exc
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.warning("Akin Gemini planner failed (status=%s, type=%s)", status_code, type(exc).__name__)
        raise RuntimeError("Le moteur IA d'Akin est momentanément indisponible.") from exc

    try:
        parts = body["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts)
        return _validate_plan(json.loads(text))
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValueError) as exc:
        logger.warning("Akin Gemini planner returned an invalid structured plan")
        raise RuntimeError("Le moteur IA a renvoyé un plan inexploitable.") from exc


__all__ = ["plan_with_gemini"]
