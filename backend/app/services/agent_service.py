"""Deterministic tool orchestration for Akin.

This first execution layer deliberately uses verifiable tools and source-backed
rules. It does not pretend to call an LLM when no model provider is configured.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import httpx

from app.config.settings import settings
from app.services.llm_provider import plan_with_gemini
from app.services.opportunity_agent_client import opportunity_agent_headers

logger = logging.getLogger(__name__)

STOP_WORDS = {
    "akin", "bonjour", "bonsoir", "salut", "stp", "svp", "merci",
    "trouve", "trouver", "cherche", "chercher", "recherche", "rechercher",
    "montre", "montrer", "donne", "donner", "liste", "lister", "affiche",
    "voir", "veux", "voudrais", "peux", "pourrais", "moi", "nous",
    "des", "les", "une", "un", "de", "du", "la", "le", "dans", "sur",
    "avec", "pour", "par", "qui", "que", "quoi", "est", "sont", "aux",
    "et", "ou", "en", "au", "a", "d", "l", "ce", "ces", "mon", "ma",
    "mes", "ton", "ta", "tes", "plus", "moins", "tous", "toutes",
    "opportunite", "opportunites", "programme", "programmes",
    "disponible", "disponibles", "interessant", "interessantes",
    "accessible", "accessibles", "acces", "candidat", "candidats",
    "candidate", "candidates", "eligibilite", "eligible", "eligibles",
    "personne", "personnes", "physique", "physiques",
}

CATEGORY_TERMS = {
    "SCHOLARSHIP": {
        "bourse", "bourses", "scholarship", "scholarships",
    },
    "FELLOWSHIP": {
        "fellowship", "fellowships", "postdoctoral", "postdoc",
    },
    "INTERNSHIP": {
        "stage", "stages", "internship", "internships",
    },
    "TRAINING": {
        "formation", "formations", "training", "bootcamp", "bootcamps",
    },
}

INTERNATIONAL_TERMS = {
    "international", "internationaux", "internationale", "etranger",
    "etrangers", "etrangere", "benin", "beninois", "beninoise",
    "afrique", "africain", "africaine", "africains", "africaines",
}

STUDENT_TERMS = {
    "etudiant", "etudiants", "etudiante", "etudiantes", "eleve",
    "eleves", "universitaire", "universitaires", "doctorant",
    "doctorants", "doctorante", "doctorantes", "etudes",
}

COMPARE_TERMS = {"compare", "comparer", "comparaison", "difference", "differences"}
FUNDING_TERMS = {"finance", "financement", "financements", "funding", "grant", "grants"}

EXPLICIT_INTERNATIONAL_VALUES = {
    "EXPLICITLY_ALLOWED",
}


def _normalise(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _tokens(value: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", _normalise(value))
        if len(token) > 1
    }


def _flatten(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(_flatten(item) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return " ".join(_flatten(item) for item in value)
    if value is None:
        return ""
    return str(value)


def plan_instruction(message: str) -> dict[str, Any]:
    """Convert a French/English instruction to a constrained tool plan."""
    tokens = _tokens(message)
    categories = [
        category for category, terms in CATEGORY_TERMS.items()
        if tokens.intersection(terms)
    ]
    international_only = bool(tokens.intersection(INTERNATIONAL_TERMS))
    student_only = bool(tokens.intersection(STUDENT_TERMS))
    compare = bool(tokens.intersection(COMPARE_TERMS))
    funding_request = bool(tokens.intersection(FUNDING_TERMS))

    query_terms = sorted(tokens - STOP_WORDS)
    for terms in CATEGORY_TERMS.values():
        query_terms = [term for term in query_terms if term not in terms]
    query_terms = [
        term for term in query_terms
        if term not in INTERNATIONAL_TERMS | STUDENT_TERMS | COMPARE_TERMS | FUNDING_TERMS
    ]

    if compare:
        intent = "COMPARE_OPPORTUNITIES"
    elif international_only:
        intent = "FIND_INTERNATIONAL_OPPORTUNITIES"
    elif student_only:
        intent = "FIND_STUDENT_OPPORTUNITIES"
    elif categories:
        intent = "FIND_BY_CATEGORY"
    elif funding_request:
        intent = "FIND_FUNDING"
    elif query_terms:
        intent = "SEARCH_OPPORTUNITIES"
    else:
        intent = "BROWSE_OPPORTUNITIES"

    return {
        "intent": intent,
        "categories": categories,
        "international_only": international_only,
        "student_only": student_only,
        "compare": compare,
        "funding_request": funding_request,
        "query_terms": query_terms,
        "clarifying_question": "",
        "planning_mode": "rules",
    }


def _result_item(item: dict[str, Any]) -> dict[str, Any]:
    classification = item.get("classification") or {}
    metadata = item.get("metadata") or {}
    return {
        "source_item_id": item.get("source_item_id"),
        "external_id": item.get("external_id"),
        "title": item.get("title") or "Titre non renseigné par la source",
        "agency": item.get("agency"),
        "publication_url": item.get("publication_url"),
        "published_at": item.get("published_at"),
        "source_updated_at": item.get("source_updated_at"),
        "close_date": metadata.get("close_date") or metadata.get("closeDate"),
        "opportunity_type": classification.get("opportunity_type"),
        "target_audience": classification.get("target_audience"),
        "audience_segments": classification.get("audience_segments", []),
        "student_relevance": classification.get("student_relevance"),
        "student_relevance_score": classification.get("student_relevance_score"),
        "international_individual_eligibility": classification.get(
            "international_individual_eligibility", "NOT_STATED"
        ),
        "funding_coverage": classification.get("funding_coverage"),
        "confidence": classification.get("confidence"),
        "evidence": classification.get("evidence", []),
        "applicant_types": metadata.get("applicant_types", []),
        "attribution": item.get("attribution"),
    }


def _score_item(item: dict[str, Any], query_terms: list[str]) -> int:
    searchable = _normalise(_flatten({
        "title": item.get("title"),
        "agency": item.get("agency"),
        "metadata": item.get("metadata"),
        "classification": item.get("classification"),
    }))
    score = 0
    for term in query_terms:
        if term in searchable:
            score += 3 if len(term) >= 5 else 1
    return score


def _filter_catalog(
    items: list[dict[str, Any]],
    plan: dict[str, Any],
) -> list[dict[str, Any]]:
    selected = items

    categories = set(plan["categories"])
    if categories:
        selected = [
            item for item in selected
            if (item.get("classification") or {}).get("opportunity_type") in categories
        ]

    if plan["international_only"]:
        selected = [
            item for item in selected
            if (item.get("classification") or {}).get(
                "international_individual_eligibility"
            ) in EXPLICIT_INTERNATIONAL_VALUES
        ]

    if plan["student_only"]:
        def relevant_to_individual(item: dict[str, Any]) -> bool:
            classification = item.get("classification") or {}
            return (
                classification.get("target_audience") == "INDIVIDUALS"
                or "STUDENTS" in classification.get("audience_segments", [])
            )
        selected = [item for item in selected if relevant_to_individual(item)]

    query_terms = plan["query_terms"]
    if query_terms:
        ranked = [
            (_score_item(item, query_terms), item)
            for item in selected
        ]
        selected = [item for score, item in ranked if score > 0]
        selected.sort(
            key=lambda item: _score_item(item, query_terms),
            reverse=True,
        )

    if plan["funding_request"]:
        selected = [
            item for item in selected
            if (item.get("classification") or {}).get("funding_coverage")
            not in {None, "NOT_STATED"}
        ]

    if plan["compare"]:
        selected = selected[:3]
    else:
        selected = selected[:8]
    return selected


def _assistant_summary(
    *,
    plan: dict[str, Any],
    raw_count: int,
    results: list[dict[str, Any]],
) -> str:
    if plan["international_only"] and not results:
        return (
            f"J’ai examiné les {raw_count} annonces du catalogue. "
            "Aucune ne confirme explicitement l’éligibilité internationale "
            "des personnes physiques. « Non précisé » ne signifie pas "
            "« autorisé » : je préfère ne pas te présenter ces programmes "
            "comme accessibles depuis le Bénin sans preuve de la source."
        )

    if plan["student_only"] and not results:
        return (
            f"J’ai examiné les {raw_count} annonces, mais aucune ne désigne "
            "clairement les étudiants ou les personnes individuelles comme "
            "candidats dans les informations structurées disponibles."
        )

    if not results:
        return (
            f"J’ai examiné les {raw_count} annonces du catalogue, mais je "
            "n’ai pas trouvé de correspondance vérifiable avec cette demande."
        )

    if plan["compare"]:
        return (
            f"J’ai retenu {len(results)} programme(s) pour comparaison. "
            "Les éléments ci-dessous proviennent des fiches sources ; "
            "les informations non publiées restent indiquées comme inconnues."
        )

    return (
        f"J’ai analysé {raw_count} annonces et retenu {len(results)} résultat(s) "
        "correspondant aux critères détectés. Chaque fiche conserve sa source "
        "et les éléments d’éligibilité connus."
    )


async def execute_instruction(message: str) -> dict[str, Any]:
    """Run the catalog tool and return a source-backed execution trace."""
    started = datetime.now(timezone.utc)
    execution_id = str(uuid4())
    model_plan = await plan_with_gemini(message)
    plan = model_plan if model_plan is not None else plan_instruction(message)

    steps = [
        {
            "id": "understand",
            "title": "Comprendre ta demande",
            "detail": f"Intention détectée : {plan['intent']}.",
            "tool": None,
            "status": "completed",
        },
    ]

    clarifying_question = plan.get("clarifying_question", "").strip()
    if clarifying_question:
        completed = datetime.now(timezone.utc)
        return {
            "id": execution_id,
            "status": "needs_input",
            "intent": plan["intent"],
            "planning_mode": plan.get("planning_mode", "rules"),
            "started_at": started.isoformat(),
            "completed_at": completed.isoformat(),
            "steps": steps,
            "tools_used": [],
            "result_count": 0,
            "assistant_message": clarifying_question,
            "results": [],
            "result_summary": {"requires_clarification": True},
            "animation_state": "listening",
        }

    steps.append({
        "id": "catalog",
        "title": "Interroger le catalogue",
        "detail": "Lecture du catalogue d’opportunités autorisées.",
        "tool": "opportunity_catalog.list",
        "status": "running",
    })

    try:
        async with httpx.AsyncClient(
            timeout=settings.OPPORTUNITY_AGENT_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.get(
                f"{settings.OPPORTUNITY_AGENT_BASE_URL}/api/v1/opportunities",
                params={"limit": 50, "offset": 0},
                headers=opportunity_agent_headers(),
            )
            if response.status_code == 403:
                raise RuntimeError("Le catalogue n’est pas autorisé à être publié.")
            response.raise_for_status()
            payload = response.json()
    except httpx.TimeoutException as exc:
        raise RuntimeError("Le catalogue a dépassé le délai de réponse.") from exc
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
        logger.warning("Akin catalog tool failed: %s", type(exc).__name__)
        raise RuntimeError("Le catalogue d’opportunités est indisponible.") from exc

    raw_items = payload.get("items", [])
    if not isinstance(raw_items, list):
        raise RuntimeError("La réponse du catalogue est invalide.")

    steps[1]["status"] = "completed"
    steps.append({
        "id": "filter",
        "title": "Appliquer les critères",
        "detail": (
            "Application des critères d’éligibilité explicites, du public visé "
            "et des catégories détectées."
        ),
        "tool": "opportunity_catalog.filter",
        "status": "running",
    })

    filtered = _filter_catalog(raw_items, plan)
    results = [_result_item(item) for item in filtered]
    steps[2]["status"] = "completed"
    steps.append({
        "id": "prepare",
        "title": "Préparer les résultats",
        "detail": f"{len(results)} résultat(s) préparé(s) avec leurs sources.",
        "tool": None,
        "status": "completed",
    })

    completed = datetime.now(timezone.utc)
    assistant_message = _assistant_summary(
        plan=plan,
        raw_count=len(raw_items),
        results=results,
    )

    return {
        "id": execution_id,
        "status": "completed",
        "intent": plan["intent"],
        "planning_mode": plan.get("planning_mode", "rules"),
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
        "steps": steps,
        "tools_used": ["opportunity_catalog.list", "opportunity_catalog.filter"],
        "result_count": len(results),
        "assistant_message": assistant_message,
        "results": results,
        "result_summary": {
            "catalog_count": len(raw_items),
            "matched_count": len(results),
            "filters": {
                "categories": plan["categories"],
                "international_only": plan["international_only"],
                "student_only": plan["student_only"],
                "query_terms": plan["query_terms"],
            },
            "source": "Grants.gov API",
        },
        "animation_state": "success" if results else "speaking",
    }


__all__ = ["execute_instruction", "plan_instruction"]
