"""Deterministic, evidence-aware tool orchestration for Akin."""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx

from app.config.settings import settings
from app.services.llm_provider import plan_with_gemini
from app.services.opportunity_agent_client import opportunity_agent_headers

logger = logging.getLogger(__name__)

CATALOG_PAGE_SIZE = 50
MAX_CATALOG_PAGES = 20
MAX_RESULTS = 10
MAX_CONTEXTUAL_CANDIDATES = 3
RULES_VERSION = "akin-rules-v2"

STOP_WORDS = {
    "akin",
    "bonjour",
    "bonsoir",
    "salut",
    "stp",
    "svp",
    "merci",
    "trouve",
    "trouver",
    "cherche",
    "chercher",
    "recherche",
    "rechercher",
    "montre",
    "montrer",
    "donne",
    "donner",
    "liste",
    "lister",
    "affiche",
    "voir",
    "veux",
    "voudrais",
    "peux",
    "pourrais",
    "moi",
    "nous",
    "des",
    "les",
    "une",
    "un",
    "de",
    "du",
    "la",
    "le",
    "dans",
    "sur",
    "avec",
    "pour",
    "par",
    "qui",
    "que",
    "quoi",
    "est",
    "sont",
    "aux",
    "et",
    "ou",
    "en",
    "au",
    "a",
    "d",
    "l",
    "ce",
    "ces",
    "mon",
    "ma",
    "mes",
    "ton",
    "ta",
    "tes",
    "plus",
    "moins",
    "tous",
    "toutes",
    "opportunite",
    "opportunites",
    "programme",
    "programmes",
    "disponible",
    "disponibles",
    "interessant",
    "interessantes",
    "accessible",
    "accessibles",
    "acces",
    "candidat",
    "candidats",
    "candidate",
    "candidates",
    "eligibilite",
    "eligible",
    "eligibles",
    "personne",
    "personnes",
    "physique",
    "physiques",
    "uniquement",
    "exclusivement",
    "seulement",
    "explicitement",
    "officiellement",
    "confirmee",
    "confirme",
    "confirmation",
    "autorisee",
    "autorise",
    "dont",
    "selon",
    "preuve",
    "preuves",
}

CATEGORY_TERMS = {
    "SCHOLARSHIP": {"bourse", "bourses", "scholarship", "scholarships"},
    "FELLOWSHIP": {"fellowship", "fellowships", "postdoctoral", "postdoc"},
    "INTERNSHIP": {"stage", "stages", "internship", "internships"},
    "TRAINING": {
        "formation",
        "formations",
        "training",
        "bootcamp",
        "bootcamps",
        "workshop",
        "workshops",
    },
    "RESEARCH_FUNDING": {
        "research",
        "recherche",
        "scientifique",
        "scientific",
        "laboratoire",
        "laboratories",
    },
    "BUSINESS_SUPPORT": {
        "startup",
        "startups",
        "entrepreneuriat",
        "entrepreneur",
        "incubation",
        "accelerateur",
        "acceleration",
    },
    "OTHER_FUNDING": {
        "grant",
        "grants",
        "subvention",
        "subventions",
        "financement",
        "financements",
        "funding",
    },
}

INTERNATIONAL_TERMS = {
    "international",
    "internationaux",
    "internationale",
    "internationales",
    "etranger",
    "etrangers",
    "etrangere",
    "benin",
    "beninois",
    "beninoise",
    "afrique",
    "africain",
    "africaine",
    "africains",
    "africaines",
}

STUDENT_TERMS = {
    "etudiant",
    "etudiants",
    "etudiante",
    "etudiantes",
    "eleve",
    "eleves",
    "universitaire",
    "universitaires",
    "doctorant",
    "doctorants",
    "doctorante",
    "doctorantes",
    "etudes",
    "student",
    "students",
    "undergraduate",
    "graduate",
}

COMPARE_TERMS = {"compare", "comparer", "comparaison", "difference", "differences"}
FUNDING_TERMS = {
    "finance",
    "finances",
    "financement",
    "financements",
    "funding",
    "grant",
    "grants",
    "bourse",
    "bourses",
    "scholarship",
    "scholarships",
}

STRICT_INTERNATIONAL_PATTERN = re.compile(
    r"(?:\b(?:uniquement|exclusivement|seulement)\b.{0,100}"
    r"\b(?:eligibilite|eligible|admissible|candidature)\b.{0,80}"
    r"\b(?:explicitement|officiellement|confirmee|confirme)\b)"
    r"|(?:\b(?:explicitement|officiellement)\b.{0,80}"
    r"\b(?:eligibilite|eligible|admissible)\b.{0,80}"
    r"\b(?:confirmee|confirme|autorisee|autorise)\b)"
    r"|(?:\bonly\b.{0,100}\b(?:explicitly|officially)\b.{0,60}"
    r"\b(?:eligible|eligibility|confirmed)\b)"
)
STRICT_STUDENT_PATTERN = re.compile(
    r"(?:\b(?:uniquement|exclusivement|seulement)\b.{0,100}"
    r"\b(?:etudiants?|students?)\b.{0,60}"
    r"\b(?:explicitement|officiellement|confirmes?|declares?)\b)"
    r"|(?:\bonly\b.{0,100}\b(?:explicitly|officially)\b.{0,60}\bstudents?\b)"
)
STRICT_FULL_FUNDING_PATTERN = re.compile(
    r"(?:\b(?:uniquement|exclusivement|seulement)\b.{0,100}"
    r"\b(?:entierement finances?|totalement finances?|fully funded)\b)"
    r"|(?:\b(?:fully funded|entierement finance)\b.{0,60}"
    r"\b(?:confirmed|confirme|explicitement|officiellement)\b)"
)

RELATED_CATEGORY_TYPES = {
    "SCHOLARSHIP": {"FELLOWSHIP"},
    "FELLOWSHIP": {"SCHOLARSHIP", "INTERNSHIP", "RESEARCH_FUNDING"},
    "INTERNSHIP": {"FELLOWSHIP", "TRAINING", "SCHOLARSHIP"},
    "TRAINING": {"INTERNSHIP", "FELLOWSHIP"},
    "RESEARCH_FUNDING": {"FELLOWSHIP", "SCHOLARSHIP", "TRAINING"},
    "BUSINESS_SUPPORT": {"OTHER_FUNDING"},
    "OTHER_FUNDING": {"BUSINESS_SUPPORT", "RESEARCH_FUNDING"},
}

DOMAIN_PHRASES = {
    "intelligence artificielle": "artificial intelligence",
    "artificial intelligence": "artificial intelligence",
    "machine learning": "machine learning",
    "apprentissage automatique": "machine learning",
    "deep learning": "deep learning",
    "computer vision": "computer vision",
    "vision par ordinateur": "computer vision",
    "natural language processing": "natural language processing",
    "traitement du langage naturel": "natural language processing",
    "reinforcement learning": "reinforcement learning",
    "apprentissage par renforcement": "reinforcement learning",
}

TERM_SYNONYMS = {
    "ia": {"artificial intelligence", "machine learning", "deep learning", "ai"},
    "ai": {"artificial intelligence", "machine learning", "deep learning"},
    "artificial intelligence": {"machine learning", "deep learning", "ai"},
    "machine learning": {"artificial intelligence", "deep learning"},
    "deep learning": {"artificial intelligence", "machine learning"},
    "computer vision": {"image recognition", "visual recognition"},
    "natural language processing": {"nlp", "language models"},
    "reinforcement learning": {"apprentissage par renforcement"},
    "recherche": {"research", "scientific research"},
    "rechercheur": {"researcher", "researchers"},
    "agriculture": {"agricultural", "farming", "crop"},
    "agricole": {"agricultural", "farming"},
    "climat": {"climate", "environment", "adaptation"},
    "environnement": {"environment", "environmental", "climate"},
    "education": {"educational", "learning"},
    "afrique": {"africa", "african"},
    "benin": {"beninese", "beninois"},
}


def _normalise(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _tokens(value: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9]+", _normalise(value)) if len(token) > 1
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
    """Build a conservative search plan from words actually used by the user."""
    normalized = _normalise(message)
    tokens = _tokens(message)
    categories = [
        category
        for category, terms in CATEGORY_TERMS.items()
        if tokens.intersection(terms)
    ]
    international_preference = bool(tokens.intersection(INTERNATIONAL_TERMS))
    student_preference = bool(tokens.intersection(STUDENT_TERMS))
    compare = bool(tokens.intersection(COMPARE_TERMS))
    funding_preference = bool(tokens.intersection(FUNDING_TERMS))

    normalized_words = re.findall(r"[a-z0-9]+", normalized)
    normalized_phrase_text = f" {' '.join(normalized_words)} "
    query_terms_set: set[str] = set()
    consumed_phrase_tokens: set[str] = set()
    for phrase, canonical_term in DOMAIN_PHRASES.items():
        if f" {phrase} " in normalized_phrase_text:
            query_terms_set.add(canonical_term)
            consumed_phrase_tokens.update(_tokens(phrase))

    excluded_terms = set(STOP_WORDS)
    for category_terms in CATEGORY_TERMS.values():
        excluded_terms.update(category_terms)
    excluded_terms.update(INTERNATIONAL_TERMS)
    excluded_terms.update(STUDENT_TERMS)
    excluded_terms.update(COMPARE_TERMS)
    excluded_terms.update(FUNDING_TERMS)
    query_terms_set.update(tokens - excluded_terms - consumed_phrase_tokens)
    query_terms = sorted(query_terms_set)

    require_explicit_international_eligibility = bool(
        international_preference and STRICT_INTERNATIONAL_PATTERN.search(normalized)
    )
    require_explicit_student_target = bool(
        student_preference and STRICT_STUDENT_PATTERN.search(normalized)
    )
    require_explicit_full_funding = bool(
        funding_preference and STRICT_FULL_FUNDING_PATTERN.search(normalized)
    )

    if compare:
        intent = "COMPARE_OPPORTUNITIES"
    elif international_preference:
        intent = "FIND_INTERNATIONAL_OPPORTUNITIES"
    elif student_preference:
        intent = "FIND_STUDENT_OPPORTUNITIES"
    elif categories:
        intent = "FIND_BY_CATEGORY"
    elif funding_preference:
        intent = "FIND_FUNDING"
    elif query_terms:
        intent = "SEARCH_OPPORTUNITIES"
    else:
        intent = "BROWSE_OPPORTUNITIES"

    return {
        "intent": intent,
        "categories": categories,
        "international_only": international_preference,
        "international_preference": international_preference,
        "require_explicit_international_eligibility": (
            require_explicit_international_eligibility
        ),
        "student_only": student_preference,
        "student_preference": student_preference,
        "require_explicit_student_target": require_explicit_student_target,
        "compare": compare,
        "funding_request": funding_preference,
        "funding_preference": funding_preference,
        "require_explicit_full_funding": require_explicit_full_funding,
        "query_terms": query_terms,
        "clarifying_question": "",
        "planning_mode": "rules",
        "planner_prompt_version": RULES_VERSION,
    }


def _classification(item: dict[str, Any]) -> dict[str, Any]:
    value = item.get("classification")
    return value if isinstance(value, dict) else {}


def _metadata(item: dict[str, Any]) -> dict[str, Any]:
    value = item.get("metadata")
    return value if isinstance(value, dict) else {}


def _matches_search_term(
    term: str,
    searchable: str,
    searchable_tokens: set[str],
) -> bool:
    normalized_term = _normalise(term).strip()
    if not normalized_term:
        return False
    if " " in normalized_term:
        return normalized_term in searchable
    return normalized_term in searchable_tokens


def _score_item(item: dict[str, Any], query_terms: list[str]) -> int:
    searchable = _normalise(
        _flatten(
            {
                "title": item.get("title"),
                "agency": item.get("agency"),
                "metadata": _metadata(item),
                "classification": _classification(item),
            }
        )
    )
    searchable_tokens = _tokens(searchable)
    score = 0
    for term in query_terms:
        normalized_term = _normalise(term).strip()
        if not normalized_term:
            continue
        if _matches_search_term(normalized_term, searchable, searchable_tokens):
            score += 5 if " " in normalized_term else 3
            continue
        for synonym in TERM_SYNONYMS.get(normalized_term, set()):
            if _matches_search_term(synonym, searchable, searchable_tokens):
                score += 2
                break
    return score


def _is_individual_candidate(classification: dict[str, Any]) -> bool:
    audience = classification.get("target_audience")
    if audience == "ORGANIZATIONS":
        return False
    if audience in {"INDIVIDUALS", "INDIVIDUALS_AND_ORGANIZATIONS"}:
        return True
    segments = set(classification.get("audience_segments") or [])
    return bool(segments.intersection({"INDIVIDUALS", "STUDENTS", "RESEARCHERS"}))


def _student_target_confirmed(classification: dict[str, Any]) -> bool:
    """Require an individual applicant path and direct student evidence."""
    audience = classification.get("target_audience")
    if audience not in {"INDIVIDUALS", "INDIVIDUALS_AND_ORGANIZATIONS"}:
        return False
    segments = set(classification.get("audience_segments") or [])
    relevance = classification.get("student_relevance")
    return "STUDENTS" in segments or relevance == "DIRECT"


def _rank_catalog(
    items: list[dict[str, Any]],
    plan: dict[str, Any],
) -> list[dict[str, Any]]:
    categories = set(plan.get("categories") or [])
    international_preference = bool(
        plan.get("international_preference", plan.get("international_only", False))
    )
    student_preference = bool(
        plan.get("student_preference", plan.get("student_only", False))
    )
    funding_preference = bool(
        plan.get("funding_preference", plan.get("funding_request", False))
    )
    query_terms = list(plan.get("query_terms") or [])
    candidates: list[dict[str, Any]] = []

    for item in items:
        classification = _classification(item)
        intl_status = classification.get(
            "international_individual_eligibility", "NOT_STATED"
        )
        target_audience = classification.get("target_audience", "NOT_SPECIFIED")
        student_relevance = classification.get("student_relevance", "UNKNOWN")
        funding = classification.get("funding_coverage", "NOT_SPECIFIED")
        individual_candidate = _is_individual_candidate(classification)

        if (
            plan.get("require_explicit_international_eligibility")
            and intl_status != "EXPLICITLY_ALLOWED"
        ):
            continue
        if international_preference and intl_status == "EXPLICITLY_RESTRICTED":
            continue

        if plan.get("require_explicit_student_target") and (
            "STUDENTS" not in set(classification.get("audience_segments") or [])
        ):
            continue
        if (
            student_preference
            and not individual_candidate
            and (
                target_audience == "ORGANIZATIONS"
                or student_relevance in {"INSTITUTIONAL", "INDIRECT_INSTITUTIONAL"}
            )
        ):
            continue

        if (
            plan.get("require_explicit_full_funding")
            and funding != "FULLY_FUNDED_EXPLICIT"
        ):
            continue

        opportunity_type = classification.get("opportunity_type", "UNCLASSIFIED")
        category_match = opportunity_type in categories
        related_types = (
            set().union(
                *(
                    RELATED_CATEGORY_TYPES.get(category, set())
                    for category in categories
                )
            )
            if categories
            else set()
        )
        related_category = opportunity_type in related_types
        if (
            categories
            and not category_match
            and not related_category
            and opportunity_type not in {"UNCLASSIFIED", "NOT_SPECIFIED", None}
        ):
            continue

        query_score = _score_item(item, query_terms)
        if categories and opportunity_type in {"UNCLASSIFIED", "NOT_SPECIFIED", None}:
            category_words = set().union(
                *(CATEGORY_TERMS.get(category, set()) for category in categories)
            )
            title_tokens = _tokens(str(item.get("title") or ""))
            if not title_tokens.intersection(category_words) and query_score == 0:
                continue

        score = query_score
        reasons: list[str] = []
        if category_match:
            score += 35
            reasons.append("Catégorie correspondante détectée.")
        elif related_category:
            score += 12
            reasons.append(
                f"Catégorie voisine : {opportunity_type}; ce résultat n'est pas présenté comme "
                "appartenant exactement à la catégorie demandée."
            )
        if intl_status == "EXPLICITLY_ALLOWED":
            score += 28
            reasons.append("Ouverture internationale explicitement indiquée.")
        elif intl_status == "NOT_STATED":
            score += 8
            if international_preference:
                reasons.append("Éligibilité internationale non précisée par la source.")
        elif intl_status == "CONFLICTING_SIGNALS":
            score += 3
            reasons.append("Éléments d'éligibilité internationale contradictoires.")
        elif intl_status == "EXPLICITLY_RESTRICTED":
            score -= 20
            reasons.append(
                "Restriction internationale explicite dans la classification source."
            )
        if student_preference:
            if "STUDENTS" in set(classification.get("audience_segments") or []):
                score += 22
                reasons.append("Public étudiant explicitement identifié.")
            elif individual_candidate:
                score += 12
                reasons.append(
                    "Candidature individuelle possible selon les champs structurés."
                )
            elif student_relevance == "UNKNOWN":
                score += 3
                reasons.append("Public cible insuffisamment renseigné.")
        if funding_preference:
            if funding == "FULLY_FUNDED_EXPLICIT":
                score += 18
                reasons.append("Financement intégral explicitement annoncé.")
            elif funding in {"PARTIAL_FUNDING_EXPLICIT", "AWARD_AMOUNT_PUBLISHED"}:
                score += 10
                reasons.append(
                    "Une information de financement est publiée, sans preuve de financement intégral."
                )
            elif funding == "NOT_SPECIFIED":
                reasons.append("Modalités de financement non précisées.")
        if query_score:
            reasons.append("Correspondance textuelle avec les termes de la demande.")

        candidates.append(
            {
                "item": item,
                "score": score,
                "query_score": query_score,
                "category_match": category_match,
                "related_category": related_category,
                "reasons": reasons,
            }
        )

    if query_terms:
        strong_matches = [
            candidate for candidate in candidates if candidate["query_score"] > 0
        ]
        if categories:
            contextual_matches = [
                candidate
                for candidate in candidates
                if candidate["query_score"] == 0
                and (candidate["category_match"] or candidate["related_category"])
            ][:MAX_CONTEXTUAL_CANDIDATES]
            candidates = strong_matches + contextual_matches
        else:
            # International/student/funding preferences cannot compensate for a
            # missing domain match. Broad searches remain broad only when the
            # user did not specify a topical keyword.
            candidates = strong_matches

    candidates.sort(
        key=lambda candidate: (
            candidate["score"],
            str(
                candidate["item"].get("source_updated_at")
                or candidate["item"].get("published_at")
                or ""
            ),
            str(candidate["item"].get("title") or ""),
        ),
        reverse=True,
    )
    return candidates[: 3 if plan.get("compare") else MAX_RESULTS]


def _filter_catalog(
    items: list[dict[str, Any]],
    plan: dict[str, Any],
) -> list[dict[str, Any]]:
    """Return ranked candidates; unknown fields remain candidates unless strict proof was asked."""
    return [candidate["item"] for candidate in _rank_catalog(items, plan)]


def _eligibility_label(status: str) -> str:
    return {
        "EXPLICITLY_ALLOWED": "OUVERTURE INTERNATIONALE EXPLICITEMENT MENTIONNÉE",
        "EXPLICITLY_RESTRICTED": "RESTRICTION EXPLICITE",
        "CONFLICTING_SIGNALS": "CONTRADICTOIRE",
        "NOT_STATED": "NON PRÉCISÉE",
    }.get(status, "À VÉRIFIER")


def _result_item(
    candidate: dict[str, Any],
    plan: dict[str, Any],
) -> dict[str, Any]:
    item = candidate["item"]
    classification = _classification(item)
    metadata = _metadata(item)
    international_status = classification.get(
        "international_individual_eligibility", "NOT_STATED"
    )
    funding = classification.get("funding_coverage", "NOT_SPECIFIED")
    warnings: list[str] = []

    if international_status == "NOT_STATED":
        warnings.append(
            "La source consultée ne précise pas l'éligibilité internationale. "
            "Cela ne signifie ni autorisation ni interdiction."
        )
    elif international_status == "CONFLICTING_SIGNALS":
        warnings.append(
            "Les éléments d'éligibilité internationale sont contradictoires ; "
            "une vérification de la source officielle est nécessaire."
        )
    elif international_status == "EXPLICITLY_RESTRICTED":
        warnings.append("La classification source relève une restriction explicite.")

    student_preference = bool(
        plan.get("student_preference", plan.get("student_only", False))
    )
    student_target_confirmed = _student_target_confirmed(classification)
    if student_preference and not student_target_confirmed:
        warnings.append(
            "La source ne confirme pas que les étudiants peuvent candidater directement. "
            "Le public cible doit être vérifié avant de considérer cette piste comme adaptée."
        )

    if not item.get("publication_url"):
        warnings.append(
            "Le catalogue ne fournit pas de lien officiel pour cette annonce ; "
            "ses conditions ne peuvent pas être vérifiées depuis cette fiche."
        )

    if funding in {"NOT_SPECIFIED", None} and plan.get(
        "funding_preference", plan.get("funding_request", False)
    ):
        warnings.append(
            "Le financement n'est pas établi par les informations disponibles."
        )
    elif funding == "AWARD_AMOUNT_PUBLISHED":
        warnings.append(
            "Un montant est publié, mais cela ne prouve pas un financement intégral."
        )
    elif funding == "COST_SHARING_REQUIRED":
        warnings.append("La source indique un partage des coûts requis.")

    if candidate["related_category"]:
        warnings.append(
            "Cette piste appartient à une catégorie voisine, pas exactement à la catégorie demandée."
        )
    if plan.get("query_terms") and candidate["query_score"] == 0:
        warnings.append(
            "Les mots-clés du domaine demandé ne sont pas retrouvés explicitement dans les champs "
            "consultés ; cette piste est conservée comme possibilité contextuelle, pas comme "
            "correspondance thématique confirmée."
        )

    query_terms = list(plan.get("query_terms") or [])
    if query_terms:
        has_topic_match = candidate["query_score"] >= (
            2 if len(query_terms) <= 1 else 5
        )
    elif plan.get("categories"):
        has_topic_match = candidate["category_match"]
    else:
        has_topic_match = True
    requested_criteria_confirmed = True
    if plan.get("categories") and not candidate["category_match"]:
        requested_criteria_confirmed = False
    if plan.get("international_preference", plan.get("international_only", False)):
        requested_criteria_confirmed &= international_status == "EXPLICITLY_ALLOWED"
    if student_preference:
        requested_criteria_confirmed &= student_target_confirmed
    if plan.get("funding_preference", plan.get("funding_request", False)):
        requested_criteria_confirmed &= funding in {
            "FULLY_FUNDED_EXPLICIT",
            "PARTIAL_FUNDING_EXPLICIT",
            "AWARD_AMOUNT_PUBLISHED",
            "NO_COST_SHARING_REPORTED",
        }
    if not item.get("publication_url"):
        requested_criteria_confirmed = False
    match_level = (
        "STRONG" if has_topic_match and requested_criteria_confirmed else "POTENTIAL"
    )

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
        "international_individual_eligibility": international_status,
        "international_organization_eligibility": classification.get(
            "international_organization_eligibility", "NOT_STATED"
        ),
        "international_eligibility_label": _eligibility_label(international_status),
        "funding_coverage": funding,
        "confidence": classification.get("confidence"),
        "evidence": classification.get("evidence", []),
        "applicant_types": metadata.get("applicant_types", []),
        "eligibility_text": metadata.get("eligibility_text"),
        "funding_instruments": metadata.get("funding_instruments", []),
        "funding_categories": metadata.get("funding_categories", []),
        "award_floor": metadata.get("award_floor"),
        "award_ceiling": metadata.get("award_ceiling"),
        "cost_sharing": metadata.get("cost_sharing"),
        "match_score": candidate["score"],
        "match_reasons": candidate["reasons"],
        "match_level": match_level,
        "warnings": warnings,
        "attribution": item.get("attribution"),
    }


async def _fetch_catalog(
    client: httpx.AsyncClient,
) -> tuple[list[dict[str, Any]], bool, int, int]:
    """Read bounded catalog pages and preserve whether the scan was complete."""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    offset = 0
    pages_read = 0
    complete = False

    while pages_read < MAX_CATALOG_PAGES:
        try:
            response = await client.get(
                f"{settings.OPPORTUNITY_AGENT_BASE_URL}/api/v1/opportunities",
                params={"limit": CATALOG_PAGE_SIZE, "offset": offset},
                headers=opportunity_agent_headers(),
            )
            if response.status_code == 403:
                raise RuntimeError("Le catalogue n’est pas autorisé à être publié.")
            response.raise_for_status()
            payload = response.json()
        except RuntimeError:
            if not items:
                raise
            logger.warning("Akin catalog scan stopped after %s page(s)", pages_read)
            break
        except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
            logger.warning(
                "Akin catalog page failed at offset=%s after %s page(s): %s",
                offset,
                pages_read,
                type(exc).__name__,
            )
            if not items:
                if isinstance(exc, httpx.TimeoutException):
                    raise RuntimeError(
                        "Le catalogue a dépassé le délai de réponse."
                    ) from exc
                raise RuntimeError(
                    "Le catalogue d’opportunités est indisponible."
                ) from exc
            break

        page = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(page, list):
            if not items:
                raise RuntimeError("La réponse du catalogue est invalide.")
            break
        returned_offset = payload.get("offset", offset)
        has_more = payload.get("has_more", False)
        if returned_offset != offset or not isinstance(has_more, bool):
            if not items:
                raise RuntimeError(
                    "La pagination du catalogue a renvoyé un état incohérent."
                )
            break
        pages_read += 1

        for index, item in enumerate(page):
            if not isinstance(item, dict):
                continue
            identity = (
                item.get("source_item_id")
                or item.get("external_id")
                or item.get("publication_url")
                or f"{offset}:{index}"
            )
            key = str(identity)
            if key not in seen:
                seen.add(key)
                items.append(item)

        if not has_more:
            complete = True
            offset += len(page)
            break
        if not page:
            logger.warning(
                "Akin catalog pagination returned an empty page with has_more=true"
            )
            break
        offset += len(page)

    return items, complete, pages_read, offset


def _assistant_summary(
    *,
    plan: dict[str, Any],
    raw_count: int,
    results: list[dict[str, Any]],
    catalog_complete: bool,
    pages_read: int,
) -> str:
    international_preference = bool(
        plan.get("international_preference", plan.get("international_only", False))
    )
    strict_international = bool(plan.get("require_explicit_international_eligibility"))
    if not results:
        if strict_international:
            summary = (
                f"J’ai parcouru {raw_count} annonce(s), mais aucune ne confirme explicitement "
                "l’éligibilité internationale dans les informations disponibles."
            )
        elif international_preference:
            summary = (
                f"J’ai parcouru {raw_count} annonce(s), sans trouver de piste suffisamment "
                "pertinente dans le catalogue consulté. Les annonces dont l’éligibilité est "
                "simplement non précisée ne sont pas assimilées à des refus."
            )
        else:
            summary = (
                f"J’ai parcouru {raw_count} annonce(s), mais aucune ne correspond suffisamment "
                "aux critères détectés dans le catalogue consulté."
            )
    else:
        confirmed = sum(
            item["international_individual_eligibility"] == "EXPLICITLY_ALLOWED"
            for item in results
        )
        unknown = sum(
            item["international_individual_eligibility"] == "NOT_STATED"
            for item in results
        )
        conflicting = sum(
            item["international_individual_eligibility"] == "CONFLICTING_SIGNALS"
            for item in results
        )
        summary = (
            f"J’ai parcouru {raw_count} annonce(s) sur {pages_read} page(s) et retenu "
            f"{len(results)} piste(s) à examiner. Parmi elles : {confirmed} avec une ouverture "
            f"internationale explicitement signalée, {unknown} avec une éligibilité non précisée "
            f"et {conflicting} avec des signaux contradictoires."
        )
        if unknown:
            summary += (
                " Les pistes non précisées restent des possibilités à vérifier, pas des "
                "programmes dont l’accès depuis ton pays est confirmé."
            )

    if not catalog_complete:
        summary += (
            " Attention : le parcours du catalogue est partiel ; d’autres annonces peuvent "
            "se trouver sur les pages non consultées."
        )
    summary += (
        " Les fiches et leurs avertissements reposent sur les champs et classifications "
        "renvoyés par la source ; aucune éligibilité ou modalité de financement inconnue "
        "n’est complétée par supposition."
    )
    return summary


async def execute_instruction(message: str) -> dict[str, Any]:
    """Run Akin's constrained planner and evidence-aware catalog retrieval."""
    started = datetime.now(UTC)
    execution_id = str(uuid4())
    planner_warning = None

    try:
        model_plan = await plan_with_gemini(message)
    except RuntimeError as exc:
        logger.warning(
            "Akin planner unavailable; falling back to deterministic rules: %s",
            type(exc).__name__,
        )
        model_plan = None
        planner_warning = (
            "Le planificateur IA n’a pas pu être utilisé ; les critères ont été "
            "extraits directement de ta demande."
        )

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
        completed = datetime.now(UTC)
        return {
            "id": execution_id,
            "status": "needs_input",
            "intent": plan["intent"],
            "planning_mode": plan.get("planning_mode", "rules"),
            "planner_prompt_version": plan.get("planner_prompt_version", RULES_VERSION),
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

    steps.append(
        {
            "id": "catalog",
            "title": "Interroger le catalogue",
            "detail": "Lecture paginée du catalogue d’opportunités autorisées.",
            "tool": "opportunity_catalog.list",
            "status": "running",
        }
    )

    try:
        async with httpx.AsyncClient(
            timeout=settings.OPPORTUNITY_AGENT_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            raw_items, catalog_complete, pages_read, next_offset = await _fetch_catalog(
                client
            )
    except RuntimeError:
        raise
    except Exception as exc:
        logger.warning("Akin catalog tool failed: %s", type(exc).__name__)
        raise RuntimeError("Le catalogue d’opportunités est indisponible.") from exc

    steps[1]["status"] = "completed"
    steps[1]["detail"] = (
        f"{len(raw_items)} annonce(s) chargée(s) sur {pages_read} page(s). "
        + ("Parcours complet." if catalog_complete else "Parcours partiel.")
    )
    steps.append(
        {
            "id": "filter",
            "title": "Qualifier les pistes",
            "detail": (
                "Classement par pertinence ; les inconnues restent visibles et seules les "
                "restrictions explicites bloquent une candidature internationale."
            ),
            "tool": "opportunity_catalog.filter",
            "status": "running",
        }
    )

    ranked = _rank_catalog(raw_items, plan)
    results = [_result_item(candidate, plan) for candidate in ranked]
    steps[2]["status"] = "completed"
    steps.append(
        {
            "id": "prepare",
            "title": "Préparer les résultats",
            "detail": f"{len(results)} piste(s) préparée(s) avec sources et avertissements.",
            "tool": None,
            "status": "completed",
        }
    )

    completed = datetime.now(UTC)
    assistant_message = _assistant_summary(
        plan=plan,
        raw_count=len(raw_items),
        results=results,
        catalog_complete=catalog_complete,
        pages_read=pages_read,
    )
    if planner_warning:
        assistant_message = f"{planner_warning} {assistant_message}"

    eligibility_breakdown = {
        "explicitly_allowed": sum(
            item["international_individual_eligibility"] == "EXPLICITLY_ALLOWED"
            for item in results
        ),
        "not_stated": sum(
            item["international_individual_eligibility"] == "NOT_STATED"
            for item in results
        ),
        "conflicting": sum(
            item["international_individual_eligibility"] == "CONFLICTING_SIGNALS"
            for item in results
        ),
        "explicitly_restricted": sum(
            item["international_individual_eligibility"] == "EXPLICITLY_RESTRICTED"
            for item in results
        ),
    }

    return {
        "id": execution_id,
        "status": "completed" if catalog_complete else "partial",
        "intent": plan["intent"],
        "planning_mode": plan.get("planning_mode", "rules"),
        "planner_prompt_version": plan.get("planner_prompt_version", RULES_VERSION),
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
        "steps": steps,
        "tools_used": ["opportunity_catalog.list", "opportunity_catalog.filter"],
        "result_count": len(results),
        "assistant_message": assistant_message,
        "results": results,
        "result_summary": {
            "catalog_count": len(raw_items),
            "catalog_complete": catalog_complete,
            "pages_read": pages_read,
            "next_offset": next_offset,
            "matched_count": len(results),
            "eligibility_breakdown": eligibility_breakdown,
            "filters": {
                "categories": plan["categories"],
                "international_preference": plan["international_preference"],
                "require_explicit_international_eligibility": (
                    plan["require_explicit_international_eligibility"]
                ),
                "student_preference": plan["student_preference"],
                "require_explicit_student_target": plan[
                    "require_explicit_student_target"
                ],
                "funding_preference": plan["funding_preference"],
                "require_explicit_full_funding": plan["require_explicit_full_funding"],
                "query_terms": plan["query_terms"],
            },
            "source": "Grants.gov API",
            "planner_warning": planner_warning,
        },
        "animation_state": "success" if results else "speaking",
    }


__all__ = ["execute_instruction", "plan_instruction"]
