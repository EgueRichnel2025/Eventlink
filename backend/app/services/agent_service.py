"""Deterministic, evidence-aware tool orchestration for Akin."""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx

from app.config.settings import settings
from app.services.adaptive_replanning import (
    TaskObservation,
    broaden_query_without_relaxing_hard_constraints,
    evaluate_observations,
)
from app.services.llm_provider import plan_with_gemini
from app.services.official_funding_evidence import is_compact_official_funding_value
from app.services.opportunity_agent_client import opportunity_agent_headers
from app.services.reasoning_engine import build_reasoning_plan

logger = logging.getLogger(__name__)

CATALOG_PAGE_SIZE = 50
MAX_CATALOG_PAGES = 20
MAX_RESULTS = 10
MAX_CONTEXTUAL_CANDIDATES = 3
MAX_OFFICIAL_PAGE_INSPECTIONS = 3
_REPORTABLE_OFFICIAL_PAGE_FACT_FIELDS = frozenset(
    {
        "opportunity.organizer",
        "application.opening_date",
        "application.deadline",
        "application.url",
        "eligibility.countries",
        "opportunity.study_level",
        "opportunity.location",
        "opportunity.duration",
        "opportunity.program_start_date",
        "opportunity.program_end_date",
        "opportunity.cohort_dates",
        "opportunity.dates",
        "eligibility.age",
        "funding.description",
    }
)
RULES_VERSION = "akin-rules-v3"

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
    "je",
    "j",
    "non",
    "not",
    "auxquels",
    "auxquelles",
    "souhaite",
    "souhaites",
    "souhaitons",
    "rather",
    "instead",
    "genie",
    "mathematique",
    "modelisation",
    "premiere",
    "premier",
    "annee",
    "actuellement",
    "annoncees",
    "autres",
    "categories",
    "chaque",
    "classe",
    "conditions",
    "couverts",
    "date",
    "dates",
    "duree",
    "elements",
    "faits",
    "frais",
    "hebergement",
    "lieu",
    "lieux",
    "limite",
    "limites",
    "montant",
    "montants",
    "niveau",
    "offrant",
    "page",
    "pays",
    "pertinents",
    "pris",
    "prochaines",
    "publies",
    "requis",
    "responsable",
    "restauration",
    "transport",
    "trois",
    "suivants",
    "deroule",
    "indique",
    "distingue",
    "profil",
    "nom",
    "officiel",
    "officielle",
    "officiels",
    "officielles",
    "verifier",
    "verifie",
    "verification",
    "confirme",
    "confirmes",
    "confirmee",
    "inconnue",
    "inconnues",
    "inconnu",
    "inconnus",
    "invente",
    "informer",
    "information",
    "informations",
    "simplement",
    "simple",
    "simples",
    "annonce",
    "annonces",
    "recherche",
    "research",
    "scientifique",
    "scientific",
    "laboratoire",
    "laboratories",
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
    # Search-instruction and presentation noise: these are constraints, not topics.
    "premiere",
    "premier",
    "annee",
    "annees",
    "priorite",
    "prioritaire",
    "prise",
    "charge",
    "complete",
    "complet",
    "complets",
    "completes",
    "entierement",
    "totalement",
    "partiel",
    "partielle",
    "partiels",
    "partielles",
    "frais",
    "cout",
    "couts",
    "gratuit",
    "gratuite",
    "gratuites",
    "gratuitement",
    "individuellement",
    "individuel",
    "individuelle",
    "individuels",
    "individuelles",
    "organisation",
    "organisations",
    "organisme",
    "organismes",
    "universite",
    "universites",
    "reserve",
    "reserves",
    "reservee",
    "reservees",
    "personnellement",
    "profil",
    "profils",
    "domaine",
    "domaines",
    "secteur",
    "secteurs",
    "condition",
    "conditions",
    "montant",
    "montants",
    "date",
    "dates",
    "limite",
    "limites",
    "officiel",
    "officielle",
    "officiels",
    "officielles",
    "source",
    "sources",
    "lien",
    "liens",
    "verifier",
    "verification",
    "confirmer",
    "confirme",
    "confirmee",
    "piste",
    "pistes",
    "resultat",
    "resultats",
    "annonce",
    "annonces",
    "programme",
    "programmes",
    "financier",
    "financiere",
    "financiers",
    "financieres",
    "pays",
    "lieu",
    "lieux",
    "etablissements",
    "ecoles",
    "facultes",
    "campus",
    "candidater",
    "candidature",
    "candidatures",
    "postuler",
    "postulation",
    "admissible",
    "admissibles",
    "ouvert",
    "ouverte",
    "ouverts",
    "ouvertes",
}

CATEGORY_TERMS = {
    "JOB": {
        "emploi",
        "emplois",
        "job",
        "jobs",
        "recrutement",
        "recrutements",
        "poste",
        "postes",
        "employment",
        "career",
        "careers",
    },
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
    "RESEARCH_FUNDING": set(),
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
    },
    "COMPETITION": {
        "competition",
        "competitions",
        "contest",
        "contests",
        "concours",
        "prize",
        "prizes",
        "challenge",
        "challenges",
    },
    "TENDER": {
        "tender",
        "tenders",
        "procurement",
        "procurements",
        "bid",
        "bids",
        "rfp",
        "rfps",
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
STRICT_BENIN_ACCESS_PATTERN = re.compile(
    r"\b(?:accessibles?|ouverts?|ouvertes?|admissibles?|eligibles?)\b.{0,100}"
    r"\b(?:beninois|beninoise|beninoises|benin)\b"
    r"|\b(?:beninois|beninoise|beninoises|benin)\b.{0,100}"
    r"\b(?:accessibles?|ouverts?|ouvertes?|admissibles?|eligibles?)\b"
)
STRICT_INDIVIDUAL_APPLICANT_PATTERN = re.compile(
    r"\b(?:candidater|postuler|candidatures?|candidats?)\b.{0,50}"
    r"\b(?:individuellement|individuels?|individuelles?|a titre individuel)\b"
    r"|\b(?:individuellement|a titre individuel|candidatures? individuelles?)\b"
    r"|\b(?:not|rather than|instead of)\b.{0,50}\b(?:organizations?|institutions?)\b"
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
    "TRAINING": {"INTERNSHIP", "FELLOWSHIP", "LEARNING_RESOURCE"},
    "LEARNING_RESOURCE": {"TRAINING"},
    "RESEARCH_FUNDING": {"FELLOWSHIP", "SCHOLARSHIP", "TRAINING"},
    "BUSINESS_SUPPORT": {"OTHER_FUNDING"},
    "OTHER_FUNDING": {"BUSINESS_SUPPORT", "RESEARCH_FUNDING", "COMPETITION"},
    "COMPETITION": {"OTHER_FUNDING", "BUSINESS_SUPPORT"},
}

DOMAIN_PHRASES = {
    "intelligence artificielle": "artificial intelligence",
    "artificial intelligence": "artificial intelligence",
    "ia": "artificial intelligence",
    "machine learning": "machine learning",
    "apprentissage automatique": "machine learning",
    "deep learning": "deep learning",
    "computer vision": "computer vision",
    "vision par ordinateur": "computer vision",
    "natural language processing": "natural language processing",
    "traitement du langage naturel": "natural language processing",
    "reinforcement learning": "reinforcement learning",
    "apprentissage par renforcement": "reinforcement learning",
    "robotique": "robotics",
    "robotics": "robotics",
    "robot": "robotics",
    "robots": "robotics",
    "apprentissage profond": "deep learning",
    "data science": "data science",
    "science des donnees": "data science",
    "computer science": "computer science",
    "informatique": "computer science",
    "cybersecurity": "cybersecurity",
    "cybersecurite": "cybersecurity",
    "renewable energy": "renewable energy",
    "energies renouvelables": "renewable energy",
    "public health": "public health",
    "sante publique": "public health",
    "environmental science": "environmental science",
    "sciences de l environnement": "environmental science",
    "climate change": "climate change",
    "changement climatique": "climate change",
    "mathematics": "mathematics",
    "mathematiques": "mathematics",
    "physics": "physics",
    "physique": "physics",
    "chemistry": "chemistry",
    "chimie": "chemistry",
    "biology": "biology",
    "biologie": "biology",
    "biotechnology": "biotechnology",
    "biotechnologie": "biotechnology",
    "engineering": "engineering",
    "agriculture": "agriculture",
    "agricole": "agriculture",
    "research funding": "research funding",
    "research grant": "research funding",
    "research grants": "research funding",
    "financement de recherche": "research funding",
    "financement de la recherche": "research funding",
    "subvention de recherche": "research funding",
    "bourse de recherche scientifique": "research funding",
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
    "robotics": {"robotique", "robot", "robots"},
    "recherche": {"research", "scientific research"},
    "rechercheur": {"researcher", "researchers"},
    "agriculture": {"agricultural", "farming", "crop"},
    "agricole": {"agricultural", "farming"},
    "climat": {"climate", "environment", "adaptation"},
    "environnement": {"environment", "environmental", "climate"},
    "education": {"educational", "learning"},
    "afrique": {"africa", "african"},
    "benin": {"beninese", "beninois"},
    # Remote-job providers publish remote roles, but their structured feeds do
    # not necessarily repeat "distance" or "teletravail" in each job title.
    "distance": {
        "remote",
        "teletravail",
        "work from home",
        "work remotely",
        "distributed",
    },
    "teletravail": {"remote", "work from home", "work remotely", "distributed"},
    "remote": {"teletravail", "work from home", "work remotely", "distributed"},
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
    category_tokens = set(tokens)
    # Mentioning tuition/education fees describes coverage, not a training category.
    if re.search(
        r"\b(?:frais|couts?|prise en charge)\b.{0,30}\bformations?\b", normalized
    ):
        category_tokens.discard("formation")
        category_tokens.discard("formations")
    categories = [
        category
        for category, terms in CATEGORY_TERMS.items()
        if category_tokens.intersection(terms)
    ]
    if (
        re.search(
            r"\b(?:appels? d[' ]offres?|march(?:e|es) publics?|soumissions?|"
            r"tenders?|procurements?|public bids?|requests? for proposals?|rfps?)\b",
            normalized,
        )
        and "TENDER" not in categories
    ):
        categories.append("TENDER")
    if re.search(r"\b(?:ecole d.?ete|summer school|ecole estivale)\b", normalized):
        if "TRAINING" not in categories:
            categories.append("TRAINING")
    # Research in "research internship" is a descriptor, not a research grant.
    # Require an explicit funding noun linked to research.
    if re.search(
        r"\b(?:research funding|research grant|research grants|funding for research|"
        r"financement(?:s)? de la recherche|financement(?:s)? de recherche|"
        r"subvention(?:s)? de recherche|bourse(?:s)? de recherche scientifique)\b",
        normalized,
    ):
        categories.append("RESEARCH_FUNDING")
    international_preference = bool(tokens.intersection(INTERNATIONAL_TERMS))
    student_preference = bool(tokens.intersection(STUDENT_TERMS))
    compare = bool(tokens.intersection(COMPARE_TERMS))
    funding_preference = bool(tokens.intersection(FUNDING_TERMS))
    free_training_preference = bool(
        "TRAINING" in categories
        and (
            tokens.intersection(
                {"free", "gratuit", "gratuite", "gratuits", "gratuites", "gratuitement"}
            )
            or re.search(
                r"\b(?:sans frais|free of charge|at no cost|no cost)\b", normalized
            )
        )
    )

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
    residual_terms = tokens - excluded_terms - consumed_phrase_tokens
    # Long prompts usually contain eligibility and presentation instructions.
    # For those, use explicit topic phrases rather than treating every remaining
    # content word as a search keyword. Short natural-language searches retain
    # the existing flexible token extraction.
    if len(tokens) <= 30:
        query_terms_set.update(residual_terms)
    else:
        query_terms_set.update(
            canonical
            for token, canonical in {
                "agriculture": "agriculture",
                "agricole": "agriculture",
                "environment": "environment",
                "environnement": "environment",
                "climate": "climate",
                "climat": "climate",
                "robotique": "robotics",
                "robotics": "robotics",
                "cybersecurity": "cybersecurity",
                "cybersecurite": "cybersecurity",
                "mathematics": "mathematics",
                "mathematiques": "mathematics",
                "physics": "physics",
                "physique": "physics",
                "chemistry": "chemistry",
                "chimie": "chemistry",
                "biology": "biology",
                "biologie": "biology",
                "engineering": "engineering",
            }.items()
            if token in tokens
        )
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
    # A Benin-specific request is tracked separately: generic international
    # eligibility alone does not prove that Beninese applicants are accepted.
    require_individual_applicant = bool(
        STRICT_INDIVIDUAL_APPLICANT_PATTERN.search(normalized)
    )
    user_study_level = None
    if re.search(
        r"\b(?:premiere annee|1ere annee|1st year|first year|first-year undergraduate)\b",
        normalized,
    ):
        user_study_level = "EARLY_UNDERGRADUATE"
    elif re.search(
        r"\b(?:undergraduate|bachelor(?:'s)? student|licence|licence 1|etudiant en licence)\b",
        normalized,
    ):
        user_study_level = "UNDERGRADUATE"
    benin_preference = bool(
        tokens.intersection({"benin", "beninois", "beninoise", "beninoises"})
    )
    require_benin_specific_eligibility = bool(
        benin_preference
        and (
            student_preference
            or require_individual_applicant
            or STRICT_BENIN_ACCESS_PATTERN.search(normalized)
        )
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
        "free_training_preference": free_training_preference,
        "require_explicit_full_funding": require_explicit_full_funding,
        "require_individual_applicant": require_individual_applicant,
        "require_benin_specific_eligibility": require_benin_specific_eligibility,
        "benin_preference": benin_preference,
        "user_study_level": user_study_level,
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


def _catalog_source_display_name(item: dict[str, Any]) -> str:
    """Name the actual catalogue provider without treating awarding agencies as sources."""
    metadata = _metadata(item)
    provider = metadata.get("provider")
    if provider in {"JubaJobs", "Grants.watch", "The Stack", "World Bank Group", "TED"}:
        return str(provider)
    if (
        metadata.get("collection") == "partner_offers"
        and metadata.get("publisher") == "ANPE Bénin — SIC@"
    ):
        return "ANPE SIC@"
    if metadata.get("collection") == "remote_jobs" and metadata.get("provider") in {
        "Jobicy",
        "Remote OK",
    }:
        return str(metadata["provider"])
    return "Catalogue officiel"


def _parse_source_date(value: Any) -> date | None:
    """Parse unambiguous ISO dates and the MM/DD/YYYY format used by Grants.gov."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        return None

    candidate = value.strip()
    try:
        return date.fromisoformat(candidate[:10])
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(candidate.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    # Grants.gov and several US catalogues publish MM/DD/YYYY. Preserve that
    # interpretation for ambiguous values, but accept day-first formats when
    # the first component cannot be a month (for example 31/12/2027).
    for date_format in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(candidate, date_format).date()
        except ValueError:
            continue
    for date_format in (
        "%d/%m/%Y",
        "%d/%m/%y",
        "%d-%m-%Y",
        "%d-%m-%y",
        "%d.%m.%Y",
        "%d.%m.%y",
    ):
        try:
            parsed = datetime.strptime(candidate, date_format).date()
        except ValueError:
            continue
        # Do not reinterpret an ambiguous numeric date such as 05/07/2027:
        # the US source convention above has priority for those values.
        if int(candidate.split(date_format[2])[0]) > 12:
            return parsed

    month_names = {
        "january": 1,
        "jan": 1,
        "janvier": 1,
        "february": 2,
        "feb": 2,
        "fevrier": 2,
        "fevr": 2,
        "march": 3,
        "mar": 3,
        "mars": 3,
        "april": 4,
        "apr": 4,
        "avril": 4,
        "may": 5,
        "mai": 5,
        "june": 6,
        "jun": 6,
        "juin": 6,
        "july": 7,
        "jul": 7,
        "juillet": 7,
        "august": 8,
        "aug": 8,
        "aout": 8,
        "september": 9,
        "sep": 9,
        "sept": 9,
        "septembre": 9,
        "october": 10,
        "oct": 10,
        "octobre": 10,
        "november": 11,
        "nov": 11,
        "novembre": 11,
        "december": 12,
        "dec": 12,
        "decembre": 12,
    }
    normalized = _normalise(candidate).casefold()
    normalized = re.sub(r"\b1er(?=\s)", "1", normalized)
    patterns = (
        r"\b(?P<day>\d{1,2})\s+(?P<month>[a-z]+)\.?\s+(?P<year>\d{4})\b",
        r"\b(?P<month>[a-z]+)\s+(?P<day>\d{1,2}),?\s+(?P<year>\d{4})\b",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if not match:
            continue
        month = month_names.get(match.group("month"))
        if month is None:
            continue
        try:
            return date(
                int(match.group("year")),
                month,
                int(match.group("day")),
            )
        except ValueError:
            continue
    return None


def _display_source_date(value: Any) -> Any:
    """Render parsed source dates unambiguously in French day/month/year order."""
    parsed = _parse_source_date(value)
    return parsed.strftime("%d/%m/%Y") if parsed is not None else value


def _application_open_date(metadata: dict[str, Any]) -> Any:
    """Read explicit application opening fields without inferring from publication dates."""
    for key in (
        "open_date",
        "openDate",
        "application_open_date",
        "applicationOpenDate",
        "submission_start_date",
        "submissionStartDate",
    ):
        value = metadata.get(key)
        if value is not None and str(value).strip():
            return value
    return None


def _application_deadline(metadata: dict[str, Any]) -> Any:
    """Read only explicit application closing/deadline fields; never infer from end dates."""
    for key in (
        "close_date",
        "closeDate",
        "application_deadline",
        "applicationDeadline",
        "submission_deadline",
        "submissionDeadline",
        "deadline",
        "due_date",
        "dueDate",
    ):
        value = metadata.get(key)
        if value is not None and str(value).strip():
            return value
    return None


def _program_schedule(metadata: dict[str, Any]) -> dict[str, Any]:
    """Read programme/cohort dates separately; never use them as application deadlines."""
    aliases = {
        "program_start_date": (
            "program_start_date",
            "programStartDate",
            "programme_start_date",
            "programmeStartDate",
            "cohort_start_date",
            "cohortStartDate",
        ),
        "program_end_date": (
            "program_end_date",
            "programEndDate",
            "programme_end_date",
            "programmeEndDate",
            "cohort_end_date",
            "cohortEndDate",
        ),
        "cohort_label": (
            "cohort_label",
            "cohortLabel",
            "cohort_name",
            "cohortName",
            "cohort",
            "intake",
        ),
    }
    result: dict[str, Any] = {}
    for output_key, keys in aliases.items():
        value = next(
            (
                metadata.get(key)
                for key in keys
                if metadata.get(key) is not None and str(metadata.get(key)).strip()
            ),
            None,
        )
        if value is not None:
            result[output_key] = (
                _display_source_date(value)
                if output_key != "cohort_label"
                else str(value).strip()
            )
    return result


def _has_explicit_continuous_applications(metadata: dict[str, Any]) -> bool:
    """Accept continuous/rolling applications only when the source says so explicitly."""
    explicit_boolean_fields = (
        "continuous_applications",
        "continuous_application",
        "is_continuous_open",
        "accepting_applications_on_rolling_basis",
        "rolling_applications",
        "open_until_filled",
    )
    for key in explicit_boolean_fields:
        value = metadata.get(key)
        if value is True:
            return True
        if isinstance(value, str) and value.strip().casefold() in {"true", "yes", "1"}:
            return True

    explicit_status_fields = (
        "application_status",
        "applicationStatus",
        "application_schedule",
        "submission_schedule",
        "application_type",
        "opportunity_status",
    )
    continuous_values = {
        "continuous",
        "continuous applications",
        "rolling",
        "rolling basis",
        "open until filled",
        "accepting applications until filled",
    }
    return any(
        isinstance(metadata.get(key), str)
        and metadata[key].strip().casefold() in continuous_values
        for key in explicit_status_fields
    )


def _application_status(item: dict[str, Any], *, today: date | None = None) -> str:
    """Classify application availability without treating missing dates as closed."""
    metadata = _metadata(item)
    status_values = {
        str(metadata.get(key, "")).strip().casefold()
        for key in (
            "application_status",
            "applicationStatus",
            "opportunity_status",
            "status",
        )
    }
    explicitly_closed = {
        "closed",
        "expired",
        "cancelled",
        "canceled",
        "withdrawn",
        "terminated",
    }
    if status_values.intersection(explicitly_closed):
        return "CLOSED"

    current_date = today or datetime.now(UTC).date()
    deadline = _parse_source_date(_application_deadline(metadata))
    if deadline is not None and deadline < current_date:
        return "CLOSED"

    opening_date = _parse_source_date(_application_open_date(metadata))
    if opening_date is not None and opening_date > current_date:
        return "UPCOMING"
    if _has_explicit_continuous_applications(metadata):
        return "CONTINUOUS_APPLICATIONS"
    if deadline is not None:
        return "OPEN_UNTIL_DATE"
    return "DEADLINE_NOT_SPECIFIED"


def _publication_freshness(item: dict[str, Any], *, today: date | None = None) -> str:
    """Flag old notices for review without claiming that they are closed."""
    dates = [
        parsed
        for parsed in (
            _parse_source_date(item.get("source_updated_at")),
            _parse_source_date(item.get("published_at")),
        )
        if parsed is not None
    ]
    if not dates:
        return "PUBLICATION_DATE_UNKNOWN"
    current_date = today or datetime.now(UTC).date()
    latest_known_date = max(dates)
    if latest_known_date >= current_date - timedelta(days=365):
        return "RECENT_PUBLICATION"
    if _application_status(item, today=current_date) == "DEADLINE_NOT_SPECIFIED":
        return "OLD_PUBLICATION_STATUS_UNCONFIRMED"
    return "OLD_PUBLICATION_WITH_APPLICATION_STATUS"


def _application_status_label(status: str) -> str:
    if status == "UPCOMING":
        return "Candidatures pas encore ouvertes selon les dates de la source"
    return {
        "CLOSED": "Candidatures clôturées selon les informations de la source",
        # A future deadline without a known opening date does not prove that
        # applications are already being accepted.
        "OPEN_UNTIL_DATE": (
            "Date limite non dépassée communiquée ; ouverture actuelle à confirmer"
        ),
        "CONTINUOUS_APPLICATIONS": "Candidatures continues confirmées par la source",
        "DEADLINE_NOT_SPECIFIED": "Date limite non précisée par la source",
    }.get(status, "Statut des candidatures à vérifier")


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


def _assess_web_discovery_relevance(
    item: dict[str, Any], query_terms: list[str]
) -> tuple[str, int]:
    """Separate strong topic matches from weak synonym hits and irrelevant leads."""
    if not query_terms:
        return "UNASSESSED", 0
    score = _score_item(item, query_terms)
    if score >= 3:
        return "RELEVANT", score
    if score > 0:
        return "WEAK", score
    return "IRRELEVANT", score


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


def _is_individual_candidate(
    classification: dict[str, Any],
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Return true only when at least one source/classifier field supports individuals."""
    audience = classification.get("target_audience")
    if audience == "ORGANIZATIONS":
        return False
    if audience in {"INDIVIDUALS", "INDIVIDUALS_AND_ORGANIZATIONS"}:
        return True
    segments = set(classification.get("audience_segments") or [])
    if segments.intersection({"INDIVIDUALS", "STUDENTS", "RESEARCHERS"}):
        return True
    metadata = metadata or {}
    applicant_types = (
        metadata.get("applicant_types")
        or metadata.get("eligible_applicant_types")
        or []
    )
    applicant_text = _normalise(_flatten(applicant_types))
    return bool(
        re.search(
            r"\b(?:individuals?|students?|researchers?|persons?|people)\b",
            applicant_text,
        )
    )


def _organization_only_candidate(
    classification: dict[str, Any],
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Detect explicit organization-only grants; unknown applicant type is not a refusal."""
    if classification.get("target_audience") == "ORGANIZATIONS":
        return True
    if classification.get("student_relevance") in {
        "INSTITUTIONAL",
        "INDIRECT_INSTITUTIONAL",
    }:
        return True
    metadata = metadata or {}
    applicant_types = (
        metadata.get("applicant_types")
        or metadata.get("eligible_applicant_types")
        or []
    )
    applicant_text = _normalise(_flatten(applicant_types))
    organization_signal = bool(
        re.search(
            r"\b(?:organizations?|institutions?|universities|universities|governments?)\b",
            applicant_text,
        )
    )
    individual_signal = bool(
        re.search(
            r"\b(?:individuals?|students?|researchers?|persons?|people)\b",
            applicant_text,
        )
    )
    return organization_signal and not individual_signal


def _student_target_confirmed(
    classification: dict[str, Any],
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Confirm a student audience only with a direct, individual applicant signal."""
    if classification.get("target_audience") == "ORGANIZATIONS":
        return False
    audience = classification.get("target_audience")
    metadata = metadata or {}
    applicant_text = _normalise(
        _flatten(
            metadata.get("applicant_types")
            or metadata.get("eligible_applicant_types")
            or []
        )
    )
    metadata_confirms_individual = bool(
        re.search(
            r"\b(?:individuals?|students?|researchers?|persons?|people)\b",
            applicant_text,
        )
    )
    if (
        audience not in {"INDIVIDUALS", "INDIVIDUALS_AND_ORGANIZATIONS"}
        and not metadata_confirms_individual
    ):
        return False
    segments = set(classification.get("audience_segments") or [])
    relevance = classification.get("student_relevance")
    applicant_types = _normalise(
        _flatten(
            metadata.get("applicant_types")
            or metadata.get("eligible_applicant_types")
            or []
        )
    )
    return (
        "STUDENTS" in segments
        or relevance == "DIRECT"
        or bool(re.search(r"\bstudents?\b", applicant_types))
    )


def _benin_eligibility_status(metadata: dict[str, Any]) -> str:
    """Infer Benin eligibility only from explicit positive/negative source wording."""
    text = _normalise(str(metadata.get("eligibility_text") or ""))
    if not text:
        return "NOT_STATED"

    french_country_list = bool(
        re.search(
            r"\bpays\s+(?:eligibles|admissibles)\s*[:\-–][^\n]{0,180}\bbenin\b",
            text,
        )
    )
    if french_country_list:
        return "EXPLICITLY_CONFIRMED"

    negative = bool(
        re.search(
            r"(?:\b(?:except|excluding)\s+(?:applicants?|candidates?|citizens?|nationals?)"
            r"\s+(?:from|of)\s+(?:the\s+)?benin\b"
            r"|\b(?:sauf|a l exception de)\s+(?:les\s+)?(?:citoyens?|candidats?|etudiants?)"
            r"\s+(?:du|de)\s+benin\b"
            r"|\b(?:applicants?|candidates?|citizens?|nationals?|students?|candidats?)"
            r"\b.{0,70}\b(?:from|of|du|de)\s+(?:the\s+)?benin\b.{0,70}"
            r"\b(?:not eligible|ineligible|cannot apply|can not apply|may not apply|"
            r"not accepted|not admissible|not allowed|excluded|ne peuvent pas postuler|"
            r"ne peuvent pas candidater|ne sont pas admissibles|non admissibles)\b"
            r"|\b(?:beninese|beninois|beninoise|beninoises|benin)\b.{0,70}"
            r"\b(?:not eligible|ineligible|cannot apply|may not apply|not accepted|"
            r"not admissible|not allowed|excluded|ne peuvent pas postuler|"
            r"ne peuvent pas candidater|ne sont pas admissibles|non admissibles)\b)",
            text,
        )
    )
    if negative:
        return "EXPLICITLY_RESTRICTED"

    positive = bool(
        re.search(
            r"(?:\b(?:applicants?|candidates?|citizens?|nationals?|students?|candidats?)"
            r"\b.{0,70}\b(?:from|of|du|de)\s+(?:the\s+)?benin\b.{0,70}"
            r"\b(?:eligible|may apply|can apply|accepted|admissible|allowed|welcome to apply|"
            r"peuvent postuler|peuvent candidater|sont admissibles|autorises? a postuler)\b"
            r"|\b(?:beninese|beninois|beninoise|beninoises)\b.{0,70}"
            r"\b(?:applicants?|candidates?|citizens?|nationals?|students?)\b.{0,70}"
            r"\b(?:eligible|may apply|can apply|accepted|admissible|allowed|"
            r"peuvent postuler|peuvent candidater|sont admissibles)\b)",
            text,
        )
    )
    if positive:
        return "EXPLICITLY_CONFIRMED"

    explicit_country_list = bool(
        re.search(
            r"\b(?:eligible|participating|selected|targeted)\s+countries?\s*[:\-–]"
            r"[^.\n]{0,180}\bbenin\b",
            text,
        )
        or re.search(
            r"\bcountries?\s*,?\s*(?:including|such as)\s*[:\-]?[^.\n]{0,180}\bbenin\b",
            text,
        )
        or re.search(
            r"\b(?:scholarships?|funding|training|programmes?|programs?|applicants?|"
            r"doctoral training)\b.{0,220}\bcountries?\b[^.\n]{0,180}\bbenin\b",
            text,
        )
    )
    if explicit_country_list:
        return "EXPLICITLY_CONFIRMED"

    all_nationalities = bool(
        re.search(
            r"\b(?:all countries|any nationality|all nationalities|regardless of nationality|"
            r"toutes nationalites|toutes les nationalites|tous les pays)\b",
            text,
        )
    )
    exception_clause = bool(
        re.search(
            r"\b(?:except|excluding|except for|sauf|a l exception de|a l exclusion de)\b",
            text,
        )
    )
    if all_nationalities and not exception_clause:
        return "EXPLICITLY_CONFIRMED"
    return "NOT_STATED"


def _official_page_field_assessment(
    metadata: dict[str, Any], field_path: str
) -> dict[str, Any] | None:
    """Return the bounded official-page assessment for one allowlisted field."""
    statuses = metadata.get("official_page_field_statuses")
    if not isinstance(statuses, list):
        return None
    return next(
        (
            entry
            for entry in statuses
            if isinstance(entry, dict) and entry.get("field_path") == field_path
        ),
        None,
    )


def _benin_eligibility_with_official_evidence(metadata: dict[str, Any]) -> str:
    """Resolve Benin eligibility without treating an incomplete country list as a ban."""
    existing_status = _benin_eligibility_status(metadata)
    assessment = _official_page_field_assessment(metadata, "eligibility.countries")
    if assessment is None:
        return existing_status

    evidence_status = str(assessment.get("evidence_status") or "").upper()
    source_status = str(assessment.get("status") or "").upper()
    if evidence_status == "CONTRADICTORY" or source_status == "CONFLICTING":
        return "CONFLICTING_SIGNALS"

    facts = metadata.get("official_page_facts")
    if isinstance(facts, list):
        for fact in facts:
            if (
                not isinstance(fact, dict)
                or fact.get("field_path") != "eligibility.countries"
            ):
                continue
            if fact.get("evidence_status") == "CONTRADICTORY":
                return "CONFLICTING_SIGNALS"
            if fact.get("evidence_status") != "CONFIRMED":
                continue
            value = fact.get("value")
            if not isinstance(value, str) or not value.strip():
                continue
            official_status = _benin_eligibility_status(
                {"eligibility_text": f"Eligible countries: {value}"}
            )
            if official_status == "EXPLICITLY_CONFIRMED":
                if existing_status == "EXPLICITLY_RESTRICTED":
                    return "CONFLICTING_SIGNALS"
                return "EXPLICITLY_CONFIRMED"
            # The absence of Benin from a listed set is not, by itself, proof
            # that Beninese applicants are excluded.
    return existing_status


def _classification_evidence_status(value: Any) -> str:
    """Translate controlled classification enums to an explicit evidence state."""
    status = str(value or "").upper()
    if status in {
        "EXPLICITLY_ALLOWED",
        "EXPLICITLY_RESTRICTED",
        "EXPLICITLY_CONFIRMED",
    }:
        return "CONFIRMED"
    if status in {"CONFLICTING_SIGNALS", "CONFLICTING"}:
        return "CONTRADICTORY"
    if status in {"NOT_STATED", "NOT_SPECIFIED", "UNKNOWN", ""}:
        return "MISSING"
    return "UNVERIFIED"


def _funding_evidence_status(
    funding_coverage: Any, metadata: dict[str, Any]
) -> str:
    """Describe funding evidence without upgrading an amount or no-cost-sharing flag."""
    coverage = str(funding_coverage or "NOT_SPECIFIED").upper()
    catalogue_has_explicit_evidence = coverage in {
        "FULLY_FUNDED_EXPLICIT",
        "PARTIAL_FUNDING_EXPLICIT",
        "AWARD_AMOUNT_PUBLISHED",
        "COST_SHARING_REQUIRED",
    }
    official_assessment = _official_page_field_assessment(
        metadata, "funding.description"
    )
    if official_assessment is not None:
        evidence_status = str(
            official_assessment.get("evidence_status") or ""
        ).upper()
        source_status = str(official_assessment.get("status") or "").upper()
        if evidence_status in {"CONTRADICTORY", "STALE", "CONFIRMED"}:
            return evidence_status
        if source_status == "CONFLICTING":
            return "CONTRADICTORY"
        if evidence_status == "MISSING" or source_status == "MISSING":
            # An absent statement on this page does not erase an explicit
            # classification supported by another catalogue source.
            return "CONFIRMED" if catalogue_has_explicit_evidence else "MISSING"
        return "UNVERIFIED"

    if catalogue_has_explicit_evidence:
        return "CONFIRMED"
    if coverage == "NOT_SPECIFIED":
        return "MISSING"
    if coverage == "NO_COST_SHARING_REPORTED":
        return "UNVERIFIED"
    return "UNVERIFIED"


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
        metadata = _metadata(item)
        is_web_lead = metadata.get("_akin_web_search_lead") is True
        title = str(item.get("title") or "")
        specific_program_target = plan.get("specific_program_target")
        if isinstance(specific_program_target, str) and specific_program_target.strip():
            if not _web_search_title_matches_specific_program(
                title, specific_program_target, str(item.get("publication_url") or "")
            ):
                continue
        if (
            metadata.get("_akin_directory_resource") is True
            or metadata.get("_akin_news_article") is True
            or (
                is_web_lead
                and (
                    _web_search_title_is_directory(title)
                    or _web_search_title_is_news_article(title)
                )
            )
        ):
            continue
        if metadata.get("_akin_other_nationality_exclusive") is True and (
            plan.get("benin_preference")
            or plan.get("require_benin_specific_eligibility")
        ):
            continue
        if plan.get("student_preference") and (
            metadata.get("_akin_organization_targeted") is True
            or metadata.get("_akin_professional_audience_targeted") is True
        ):
            continue
        if metadata.get(
            "_akin_web_search_lead"
        ) is True and _web_search_title_is_explicitly_off_category(title, categories):
            continue
        if is_web_lead and _web_search_title_is_stale_cycle(title):
            continue
        if (
            is_web_lead
            and categories
            and query_terms
            and _score_item(item, query_terms) == 0
        ):
            # A search-engine relevance score alone is not enough: the retained
            # title must visibly match at least one requested topic.
            continue
        if (
            is_web_lead
            and plan.get("free_training_preference")
            and "TRAINING" in categories
            and not _web_search_title_claims_free(title)
        ):
            # We have no page analysis for Web leads, so only keep titles that
            # explicitly claim a free course/training; the claim remains unverified.
            continue
        if _application_status(item) == "CLOSED":
            continue
        classification = _classification(item)
        intl_status = classification.get(
            "international_individual_eligibility", "NOT_STATED"
        )
        target_audience = classification.get("target_audience", "NOT_SPECIFIED")
        student_relevance = classification.get("student_relevance", "UNKNOWN")
        funding = classification.get("funding_coverage", "NOT_SPECIFIED")
        funding_evidence_status = _funding_evidence_status(funding, metadata)
        individual_candidate = _is_individual_candidate(classification, metadata)
        benin_eligibility_status = _benin_eligibility_with_official_evidence(metadata)

        if (
            plan.get("require_benin_specific_eligibility")
            and benin_eligibility_status == "EXPLICITLY_RESTRICTED"
        ):
            continue
        if plan.get("require_individual_applicant") and _organization_only_candidate(
            classification, metadata
        ):
            continue

        if (
            plan.get("require_explicit_international_eligibility")
            and intl_status != "EXPLICITLY_ALLOWED"
        ):
            continue
        if international_preference and intl_status == "EXPLICITLY_RESTRICTED":
            continue

        if plan.get(
            "require_explicit_student_target"
        ) and not _student_target_confirmed(classification, metadata):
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
            and (
                funding != "FULLY_FUNDED_EXPLICIT"
                or funding_evidence_status != "CONFIRMED"
            )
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
        publication_freshness = _publication_freshness(item)
        if categories and opportunity_type in {"UNCLASSIFIED", "NOT_SPECIFIED", None}:
            category_words = set().union(
                *(CATEGORY_TERMS.get(category, set()) for category in categories)
            )
            title_tokens = _tokens(str(item.get("title") or ""))
            if not title_tokens.intersection(category_words) and query_score == 0:
                continue

        score = query_score
        reasons: list[str] = []
        if (
            metadata.get("_akin_web_search_lead") is True
            and metadata.get("_akin_title_has_application_call_signal") is True
        ):
            score += 8
            reasons.append(
                "Le titre annonce un appel ou une invitation à candidater ; "
                "l'ouverture actuelle et les conditions restent à vérifier."
            )
        if is_web_lead and (
            plan.get("benin_preference")
            or plan.get("require_benin_specific_eligibility")
        ):
            if metadata.get("_akin_other_nationality_targeted") is True:
                score -= 8
                reasons.append(
                    "Le titre vise une autre nationalité ; cela ne suffit pas à établir une "
                    "exclusion des candidats béninois, qui reste à vérifier."
                )
            if metadata.get("_akin_other_country_location") is True:
                score -= 4
                reasons.append(
                    "Le titre situe le programme dans un autre pays ; le lieu ne détermine "
                    "pas à lui seul les nationalités admissibles."
                )
        if metadata.get("_akin_web_search_lead") is True:
            provider_score = metadata.get("search_provider_score")
            if isinstance(provider_score, (int, float)) and not isinstance(
                provider_score, bool
            ):
                score += round(max(0.0, min(1.0, float(provider_score))) * 4)
                reasons.append(
                    "Le moteur Web a classé cette page comme pertinente ; ce signal ne confirme "
                    "ni l'éligibilité ni les conditions de l'annonce."
                )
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
                score += 7
                reasons.append(
                    "Candidature individuelle identifiée, mais public étudiant non confirmé."
                )
            elif student_relevance == "UNKNOWN":
                score -= 12
                reasons.append(
                    "Public cible non déterminé dans les champs consultés : résultat dépriorisé."
                )
        if funding_preference:
            if funding == "FULLY_FUNDED_EXPLICIT":
                score += 18
                reasons.append("Financement intégral explicitement annoncé.")
            elif funding == "PARTIAL_FUNDING_EXPLICIT":
                score += 8
                reasons.append(
                    "Financement partiel annoncé ; couverture intégrale non confirmée."
                )
            elif funding == "AWARD_AMOUNT_PUBLISHED":
                score += 4
                reasons.append(
                    "Un montant d'aide est publié, sans preuve de financement intégral ni de prise en charge individuelle."
                )
            elif funding == "NO_COST_SHARING_REPORTED":
                score -= 2
                reasons.append(
                    "L'absence de cofinancement signalée ne décrit pas les frais effectivement couverts ; "
                    "le financement reste à confirmer."
                )
            elif funding == "NOT_SPECIFIED":
                score -= 10
                reasons.append(
                    "Modalités de financement inconnues : résultat dépriorisé."
                )
        if plan.get("free_training_preference") and metadata.get("provider") == "edX":
            if metadata.get("has_free_audit_track") is True:
                score += 10
                reasons.append(
                    "edX signale une formule d'audit au prix de 0 dans au moins une session ; "
                    "le certificat ou la formule vérifiée peut rester payant."
                )
            elif metadata.get("has_audit_track") is True:
                reasons.append(
                    "Une formule d'audit est signalée par edX, mais aucun prix nul explicite "
                    "n'est disponible dans les métadonnées consultées."
                )
            else:
                reasons.append(
                    "La gratuité de cette formation n'est pas confirmée par les données du catalogue."
                )
        if query_score:
            reasons.append("Correspondance textuelle avec les termes de la demande.")
        if (
            is_web_lead
            and plan.get("free_training_preference")
            and metadata.get("_akin_title_claims_free") is True
        ):
            reasons.append(
                "Le titre annonce une formation gratuite ; Akin n'a pas ouvert la page "
                "et ne peut confirmer le coût réel ni les éventuels frais de certification."
            )
        if publication_freshness == "OLD_PUBLICATION_STATUS_UNCONFIRMED":
            score -= 15
            reasons.append(
                "Publication ancienne sans date limite connue : piste dépriorisée tant que "
                "son statut actuel n'est pas confirmé."
            )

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
                if candidate["query_score"] == 0 and candidate["category_match"]
            ][:MAX_CONTEXTUAL_CANDIDATES]
            candidates = strong_matches + contextual_matches
        else:
            # International/student/funding preferences cannot compensate for a
            # missing domain match. Broad searches remain broad only when the
            # user did not specify a topical keyword.
            candidates = strong_matches

    def candidate_sort_key(candidate: dict[str, Any]) -> tuple[Any, ...]:
        return (
            candidate["score"],
            str(
                candidate["item"].get("source_updated_at")
                or candidate["item"].get("published_at")
                or ""
            ),
            str(candidate["item"].get("title") or ""),
        )

    candidates.sort(key=candidate_sort_key, reverse=True)
    result_limit = 3 if plan.get("compare") else MAX_RESULTS

    remote_work_search = bool(
        set(query_terms).intersection(
            {"distance", "teletravail", "remote", "home office"}
        )
    )
    if remote_work_search:
        # Keep a small representation of each integrated remote-jobs provider.
        # Without this, the newest provider can occupy all ten result slots even
        # when other approved sources have matching remote vacancies.
        reserved_remote_candidates: list[dict[str, Any]] = []
        reserved_ids: set[int] = set()
        per_provider_slots = max(1, result_limit // 4)
        for provider in ("Remote OK", "Jobicy"):
            provider_candidates = [
                candidate
                for candidate in candidates
                if _metadata(candidate["item"]).get("collection") == "remote_jobs"
                and _metadata(candidate["item"]).get("provider") == provider
            ]
            for candidate in provider_candidates[:per_provider_slots]:
                reserved_remote_candidates.append(candidate)
                reserved_ids.add(id(candidate))
        if reserved_remote_candidates:
            reserved_remote_candidates.sort(key=candidate_sort_key, reverse=True)
            candidates = reserved_remote_candidates + [
                candidate
                for candidate in candidates
                if id(candidate) not in reserved_ids
            ]

    web_candidates = [
        candidate
        for candidate in candidates
        if _metadata(candidate["item"]).get("_akin_web_search_lead") is True
    ]
    catalog_candidates = [
        candidate
        for candidate in candidates
        if _metadata(candidate["item"]).get("_akin_web_search_lead") is not True
    ]

    if web_candidates and catalog_candidates:
        # Keep the official catalog as the majority source while preventing its
        # richer structured classifications from completely crowding out Web leads.
        web_slots = min(len(web_candidates), max(1, result_limit // 3))
        selected = catalog_candidates[: result_limit - web_slots]
        selected.extend(web_candidates[:web_slots])
        selected_ids = {id(candidate) for candidate in selected}
        if len(selected) < result_limit:
            selected.extend(
                candidate
                for candidate in candidates
                if id(candidate) not in selected_ids
            )
        selected.sort(key=candidate_sort_key, reverse=True)
        return selected[:result_limit]

    return candidates[:result_limit]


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


def _edx_course_enrollment_date(metadata: dict[str, Any], run_field: str) -> str | None:
    """Return an explicit aggregate enrollment date or a single consistent run date."""
    aggregate_key = f"course_{run_field}"
    aggregate = metadata.get(aggregate_key)
    if isinstance(aggregate, str) and aggregate.strip():
        return aggregate.strip()
    runs = metadata.get("course_runs")
    if not isinstance(runs, list):
        return None
    values = {
        value.strip()
        for run in runs
        if isinstance(run, dict)
        and isinstance((value := run.get(run_field)), str)
        and value.strip()
    }
    return next(iter(values)) if len(values) == 1 else None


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
    is_web_search_lead = metadata.get("_akin_web_search_lead") is True
    official_page_inspected = (
        is_web_search_lead
        and metadata.get("official_page_inspection_status") == "INSPECTED"
    )
    source_use_mode = (
        "GOVERNED_OFFICIAL_PAGE_INSPECTION"
        if official_page_inspected
        else metadata.get("source_use_mode", "SEARCH_PROVIDER_TRANSIENT")
    )

    if is_web_search_lead and not official_page_inspected:
        inspection_status = metadata.get("official_page_inspection_status")
        inspection_notices = {
            "PAGE_REDIRECTED": (
                "La page officielle a répondu par une redirection. Akin ne suit pas "
                "automatiquement ce changement d'adresse ; consulte le lien et vérifie "
                "la destination auprès de l'organisateur."
            ),
            "STORAGE_NOT_APPROVED": (
                "La conservation des faits de cette page officielle n'est pas autorisée. "
                "Akin ne conserve que le lien et ne stocke aucune valeur extraite."
            ),
            "REPORTING_NOT_APPROVED": (
                "La page officielle a été consultée, mais l'organisateur n'a pas autorisé "
                "le partage des faits extraits dans la réponse Akin. Consulte la page "
                "officielle pour voir les informations directement auprès de l'organisateur."
            ),
            "SOURCE_PERMISSION_DENIED": (
                "La gouvernance de la source n'autorise pas cette inspection. La piste "
                "reste un lien à consulter directement auprès de l'organisateur."
            ),
            "PROVIDER_NOT_REGISTERED": (
                "Le domaine de cette page n'est pas enregistré dans les sources officielles "
                "autorisées ; Akin conserve uniquement le lien découvert."
            ),
            "RATE_LIMITED": (
                "Le service d'inspection a atteint sa limite de requêtes. La page n'a pas "
                "été vérifiée et le lien reste à consulter directement."
            ),
            "SERVICE_UNAVAILABLE": (
                "Le service d'inspection est temporairement indisponible. La page n'a pas "
                "été vérifiée ; consulte directement la source officielle."
            ),
            "SERVICE_AUTHENTICATION_FAILED": (
                "L'inspection officielle n'a pas pu être authentifiée. Akin n'a pas pu "
                "vérifier cette page et conserve uniquement le lien."
            ),
            "PAGE_REJECTED": (
                "Le service officiel a refusé cette adresse de page. Akin ne présente "
                "aucun fait extrait et conserve uniquement le lien découvert."
            ),
            "INSPECTION_REJECTED": (
                "Le service d'inspection a rejeté la demande. Akin conserve le lien "
                "sans présenter la page comme vérifiée."
            ),
            "INSPECTION_FAILED": (
                "L'inspection officielle n'a pas abouti. Akin conserve uniquement le "
                "lien et ne déduit aucun fait de cette tentative."
            ),
            "INVALID_RESPONSE": (
                "La réponse du service d'inspection n'a pas respecté le contrat attendu. "
                "Aucun fait officiel n'est retenu."
            ),
        }
        notice = inspection_notices.get(inspection_status)
        if notice:
            warnings.append(notice)
        else:
            warnings.append(
                "Piste Web non vérifiée : la page d'origine n'a pas été consultée par Akin. "
                "Les indications ci-dessus viennent uniquement du titre et du lien ; elles ne "
                "remplacent pas les conditions officielles du programme."
            )

    provider_eligibility_notice = metadata.get("eligibility_notice")
    if isinstance(provider_eligibility_notice, str):
        provider_eligibility_notice = provider_eligibility_notice.strip()[:1000] or None
    else:
        provider_eligibility_notice = None
    geographic_eligibility = metadata.get("geographic_eligibility")
    if (
        metadata.get("provider") == "Jobicy"
        and isinstance(geographic_eligibility, str)
        and geographic_eligibility.strip()
    ):
        warnings.append(
            f"Zone géographique publiée par Jobicy : {geographic_eligibility.strip()}. "
            "L'accès depuis le Bénin n'est pas confirmé par cette seule indication."
        )
    scheduled_expiry = metadata.get("scheduled_expiry")
    if metadata.get("provider") == "Jobicy" and scheduled_expiry:
        warnings.append(
            f"Expiration programmée par Jobicy : {scheduled_expiry}. "
            "Ce champ n'est pas une date limite de candidature ; le statut doit être vérifié."
        )
    if metadata.get("provider") == "Remote OK" and isinstance(
        metadata.get("location"), str
    ):
        location_label = metadata["location"].strip()
        if location_label:
            warnings.append(
                f"Localisation publiée par Remote OK : {location_label}. "
                "Cette indication ne confirme pas à elle seule l'éligibilité depuis le Bénin."
            )

    application_status = _application_status(item)
    publication_freshness = _publication_freshness(item)
    deadline_field_evidence = next(
        (
            entry
            for entry in metadata.get("official_page_field_statuses", [])
            if entry.get("field_path") == "application.deadline"
        ),
        {},
    )
    deadline_source_status = deadline_field_evidence.get("status")
    deadline_evidence_status = deadline_field_evidence.get("evidence_status")
    if official_page_inspected and deadline_evidence_status == "CONTRADICTORY":
        warnings.append(
            "Les sources ne donnent pas la même date limite. Aucune valeur n'est arbitrée automatiquement ; "
            "vérifie les deux éléments auprès de l'organisateur."
        )
    elif official_page_inspected and deadline_evidence_status == "STALE":
        warnings.append(
            "La page officielle indique une date limite déjà passée. Cette preuve est obsolète ; "
            "l'ouverture actuelle des candidatures n'est pas confirmée."
        )
    if (
        _application_deadline(metadata) is None
        and application_status != "CONTINUOUS_APPLICATIONS"
    ):
        if official_page_inspected and (
            deadline_source_status == "CONFLICTING"
            or deadline_evidence_status == "CONTRADICTORY"
        ):
            warnings.append(
                "La page officielle présente plusieurs dates limites contradictoires. "
                "Aucune date unique n'est retenue ; consulte la page AUF avant de candidater."
            )
        elif deadline_evidence_status == "STALE":
            pass
        elif is_web_search_lead and not official_page_inspected:
            warnings.append(
                "La date limite n'a pas été examinée : Akin n'a présenté que le lien de la page."
            )
        elif official_page_inspected:
            warnings.append(
                "La page officielle consultée ne précise pas de date limite."
            )
        else:
            warnings.append(
                "La source ne précise pas de date limite. Cette annonce est conservée comme piste, "
                "mais son ouverture actuelle doit être vérifiée auprès de l'organisateur."
            )
    if application_status == "UPCOMING":
        opening_date = _display_source_date(_application_open_date(metadata))
        warnings.append(
            "La source indique une ouverture future des candidatures"
            + (f" le {opening_date}." if opening_date else ".")
            + " Ne présente pas cette opportunité comme déjà ouverte."
        )
    elif (
        application_status == "OPEN_UNTIL_DATE"
        and _application_open_date(metadata) is None
    ):
        warnings.append(
            "Une date limite non dépassée est indiquée, mais aucune date d'ouverture n'est fournie ; "
            "la possibilité de candidater dès aujourd'hui reste à confirmer."
        )
    if application_status == "CONTINUOUS_APPLICATIONS":
        warnings.append(
            "La source confirme des candidatures continues ; vérifie néanmoins les conditions "
            "et les éventuelles périodes propres au programme."
        )
    if publication_freshness == "OLD_PUBLICATION_STATUS_UNCONFIRMED":
        warnings.append(
            "La publication est ancienne et aucune date limite future n'est confirmée. "
            "Le statut actuel de l'annonce doit être vérifié auprès de l'organisateur."
        )
    elif publication_freshness == "PUBLICATION_DATE_UNKNOWN":
        if is_web_search_lead and not official_page_inspected:
            warnings.append(
                "La date de publication n'a pas été examinée, car seule l'adresse de la page "
                "a été conservée."
            )
        elif official_page_inspected:
            warnings.append(
                "La page consultée ne précise pas de date de publication ou de mise à jour."
            )
        else:
            warnings.append(
                "La date de publication ou de mise à jour n'est pas disponible ; la fraîcheur "
                "de cette annonce reste à confirmer."
            )

    benin_eligibility_status = (
        "NOT_STATED"
        if is_web_search_lead and not official_page_inspected
        else _benin_eligibility_with_official_evidence(metadata)
    )
    benin_eligibility_confirmed = benin_eligibility_status == "EXPLICITLY_CONFIRMED"
    international_evidence_status = _classification_evidence_status(
        international_status
    )
    benin_evidence_status = (
        "CONTRADICTORY"
        if benin_eligibility_status == "CONFLICTING_SIGNALS"
        else "CONFIRMED"
        if benin_eligibility_status in {"EXPLICITLY_CONFIRMED", "EXPLICITLY_RESTRICTED"}
        else "MISSING"
    )
    funding_evidence_status = _funding_evidence_status(funding, metadata)

    official_page_inspected = (
        is_web_search_lead
        and metadata.get("official_page_inspection_status") == "INSPECTED"
    )
    source_verification_status = (
        "OFFICIAL_PAGE_INSPECTED"
        if official_page_inspected
        else "WEB_LINK_ONLY"
        if is_web_search_lead
        else "CATALOG_SOURCE_CLASSIFICATION"
    )

    if international_status == "NOT_STATED" and not is_web_search_lead:
        warnings.append(
            (
                "L'éligibilité internationale n'a pas été examinée : Akin n'a présenté que le lien."
                if is_web_search_lead
                else "La source consultée ne précise pas l'éligibilité internationale. "
                "Cela ne signifie ni autorisation ni interdiction."
            )
        )
    elif international_status == "CONFLICTING_SIGNALS":
        warnings.append(
            "Les éléments d'éligibilité internationale sont contradictoires ; "
            "une vérification de la source officielle est nécessaire."
        )
    elif international_status == "EXPLICITLY_RESTRICTED":
        warnings.append("La classification source relève une restriction explicite.")
    if benin_eligibility_status == "CONFLICTING_SIGNALS":
        warnings.append(
            "Les preuves concernant l'admissibilité des candidats béninois se contredisent. "
            "Akin ne confirme ni n'exclut l'accès depuis le Bénin ; une vérification "
            "officielle est nécessaire."
        )

    student_preference = bool(
        plan.get("student_preference", plan.get("student_only", False))
    )
    individual_candidate = _is_individual_candidate(classification, metadata)
    organization_only = _organization_only_candidate(classification, metadata)
    student_target_confirmed = _student_target_confirmed(classification, metadata)
    user_study_level = plan.get("user_study_level")
    opportunity_study_level = metadata.get("study_level")
    level_compatibility = "NOT_STATED"
    if user_study_level and opportunity_study_level:
        if user_study_level == "EARLY_UNDERGRADUATE" and opportunity_study_level in {
            "MASTERS",
            "DOCTORAL",
        }:
            level_compatibility = "LIKELY_NOT_YET_ELIGIBLE"
            warnings.append(
                "Le niveau annoncé semble supérieur à ton niveau actuel de première année. "
                "Cette offre paraît destinée à des candidats ayant déjà validé un diplôme "
                "universitaire ; vérifie les prérequis avant de la considérer comme accessible."
            )
        elif opportunity_study_level == "UNDERGRADUATE":
            level_compatibility = "POTENTIALLY_COMPATIBLE"
        else:
            level_compatibility = "REQUIRES_LEVEL_CHECK"
    if (
        plan.get("require_individual_applicant")
        and not individual_candidate
        and not organization_only
        and not is_web_search_lead
    ):
        warnings.append(
            (
                "La possibilité de déposer une candidature individuelle n'a pas été examinée : "
                "Akin n'a présenté que le lien de la page."
                if is_web_search_lead
                else "La source ne permet pas encore de confirmer qu'une personne physique peut "
                "déposer la candidature. Cette piste reste à vérifier et n'est pas considérée "
                "comme une candidature individuelle confirmée."
            )
        )

    if (
        plan.get("require_benin_specific_eligibility")
        and benin_eligibility_status == "EXPLICITLY_RESTRICTED"
    ):
        warnings.append(
            "La source indique explicitement une restriction concernant les candidats béninois."
        )
    elif (
        plan.get("require_benin_specific_eligibility")
        and not benin_eligibility_confirmed
        and not is_web_search_lead
    ):
        warnings.append(
            (
                "L'admissibilité des candidats béninois n'a pas été examinée, car seule l'adresse "
                "de la page a été conservée."
                if is_web_search_lead
                else "La source évoque éventuellement une ouverture internationale, mais ne confirme pas "
                "l'admissibilité des candidats béninois. L'accès depuis le Bénin reste à vérifier."
            )
        )

    if student_preference and not student_target_confirmed and not is_web_search_lead:
        warnings.append(
            (
                "Le public cible n'a pas été examiné, car Akin n'a présenté que le lien externe."
                if is_web_search_lead
                else "La source ne confirme pas que les étudiants peuvent candidater directement. "
                "Le public cible doit être vérifié avant de considérer cette piste comme adaptée."
            )
        )

    if not item.get("publication_url"):
        warnings.append(
            "Le catalogue ne fournit pas de lien officiel pour cette annonce ; "
            "ses conditions ne peuvent pas être vérifiées depuis cette fiche."
        )

    if funding in {"NOT_SPECIFIED", None} and plan.get(
        "funding_preference", plan.get("funding_request", False)
    ):
        if official_page_inspected and funding_evidence_status == "CONFIRMED":
            warnings.append(
                "La page officielle fournit des éléments financiers, mais la couverture "
                "totale des frais n'est pas établie. Ne considère pas ce signal comme une "
                "preuve de financement intégral."
            )
        elif official_page_inspected and funding_evidence_status == "CONTRADICTORY":
            warnings.append(
                "Les éléments financiers officiels sont contradictoires ; aucune couverture "
                "ne peut être confirmée automatiquement."
            )
        elif official_page_inspected:
            warnings.append(
                "La page officielle a été consultée, mais aucun fait financier compact "
                "et exploitable n'a été confirmé. Le financement reste à vérifier."
            )
        elif is_web_search_lead:
            warnings.append(
                "Le financement n'a pas été examiné : Akin n'a conservé que le lien vers la page."
            )
        else:
            warnings.append(
                "Le financement n'est pas établi par les informations disponibles."
            )
    elif funding == "AWARD_AMOUNT_PUBLISHED":
        warnings.append(
            "Un montant est publié, mais cela ne prouve pas un financement intégral."
        )
    elif funding == "COST_SHARING_REQUIRED":
        warnings.append("La source indique un partage des coûts requis.")
    elif funding == "NO_COST_SHARING_REPORTED":
        warnings.append(
            "Aucun cofinancement n'est signalé dans la classification, mais cela ne prouve pas "
            "que tous les frais sont couverts."
        )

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
    if plan.get("require_benin_specific_eligibility"):
        requested_criteria_confirmed &= benin_eligibility_confirmed
    if student_preference:
        requested_criteria_confirmed &= student_target_confirmed
    if plan.get("require_individual_applicant"):
        requested_criteria_confirmed &= individual_candidate
    if plan.get("funding_preference", plan.get("funding_request", False)):
        requested_criteria_confirmed &= (
            funding_evidence_status == "CONFIRMED"
            and funding in {
                "FULLY_FUNDED_EXPLICIT",
                "PARTIAL_FUNDING_EXPLICIT",
                "AWARD_AMOUNT_PUBLISHED",
                "COST_SHARING_REQUIRED",
            }
        )
    if level_compatibility == "LIKELY_NOT_YET_ELIGIBLE":
        requested_criteria_confirmed = False
    if not item.get("publication_url") or is_web_search_lead:
        requested_criteria_confirmed = False
    match_level = (
        "STRONG" if has_topic_match and requested_criteria_confirmed else "POTENTIAL"
    )

    program_schedule = _program_schedule(metadata)

    return {
        "source_item_id": item.get("source_item_id"),
        "external_id": item.get("external_id"),
        "title": item.get("title") or "Titre non renseigné par la source",
        "agency": (
            metadata.get("provider")
            if metadata.get("provider") in {"Jobicy", "Remote OK"}
            else metadata.get("funder")
            if metadata.get("provider") == "Grants.watch"
            else metadata.get("employer")
            if metadata.get("provider") == "The Stack"
            else metadata.get("buyer")
            if metadata.get("provider") == "TED"
            else item.get("agency") or metadata.get("official_page_organizer")
        ),
        "employer": metadata.get("employer"),
        "location": metadata.get("location"),
        "geographic_eligibility": metadata.get("geographic_eligibility"),
        "contract_type": (
            metadata.get("contract_type")
            or (
                ", ".join(metadata["employment_types"])
                if isinstance(metadata.get("employment_types"), list)
                else metadata.get("employment_types")
            )
        ),
        "experience": metadata.get("experience") or metadata.get("seniority"),
        "education_levels": metadata.get("education_levels", []),
        "professional_fields": (
            metadata.get("professional_fields")
            or metadata.get("industry_categories")
            or metadata.get("subjects")
            or metadata.get("tags", [])
        ),
        "number_of_positions": metadata.get("number_of_positions"),
        "eligibility_notice": provider_eligibility_notice,
        "salary_min": metadata.get("salary_min"),
        "salary_max": metadata.get("salary_max"),
        "salary_currency": metadata.get("salary_currency"),
        "salary_period": metadata.get("salary_period"),
        "publication_url": item.get("publication_url"),
        "application_url": (
            metadata.get("employer_application_url")
            if metadata.get("provider") == "The Stack"
            else metadata.get("application_url")
        ),
        "published_at": item.get("published_at"),
        "source_updated_at": item.get("source_updated_at"),
        "open_date": _display_source_date(_application_open_date(metadata)),
        "close_date": _display_source_date(_application_deadline(metadata)),
        "program_start_date": program_schedule.get("program_start_date"),
        "program_end_date": program_schedule.get("program_end_date"),
        "cohort_label": program_schedule.get("cohort_label"),
        "application_status": application_status,
        "application_status_label": (
            (
                "Date limite non examinée : Akin n'a conservé que le lien de la page"
                if not official_page_inspected
                else "La page officielle affiche plusieurs dates limites contradictoires ; vérification nécessaire."
                if deadline_source_status == "CONFLICTING"
                else "La page officielle consultée ne précise pas de date limite."
            )
            if is_web_search_lead and application_status == "DEADLINE_NOT_SPECIFIED"
            else _application_status_label(application_status)
        ),
        "publication_freshness": publication_freshness,
        "provider": (
            str(metadata.get("provider"))
            if metadata.get("provider")
            in {"JubaJobs", "Grants.watch", "The Stack", "World Bank Group", "TED"}
            else "edX"
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else None
        ),
        "course_languages": (
            metadata.get("course_languages", [])
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else []
        ),
        "course_level": (
            metadata.get("level")
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else None
        ),
        "course_runs": (
            metadata.get("course_runs", [])
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else []
        ),
        "course_enrollment_start": (
            _edx_course_enrollment_date(metadata, "enrollment_start")
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else None
        ),
        "course_enrollment_end": (
            _edx_course_enrollment_date(metadata, "enrollment_end")
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else None
        ),
        "has_audit_track": (
            metadata.get("has_audit_track")
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else None
        ),
        "has_free_audit_track": (
            metadata.get("has_free_audit_track")
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else None
        ),
        "has_paid_or_verified_track": (
            metadata.get("has_paid_or_verified_track")
            if metadata.get("provider") == "edX"
            and metadata.get("collection") == "learning_courses"
            else None
        ),
        "opportunity_type": classification.get("opportunity_type"),
        "target_audience": classification.get("target_audience"),
        "individual_application_eligibility": (
            "EXPLICITLY_RESTRICTED"
            if organization_only
            else "EXPLICITLY_CONFIRMED"
            if individual_candidate
            else "NOT_STATED"
        ),
        "individual_application_evidence_status": (
            "CONFIRMED" if organization_only or individual_candidate else "MISSING"
        ),
        "student_target_eligibility": (
            "EXPLICITLY_CONFIRMED" if student_target_confirmed else "NOT_STATED"
        ),
        "student_target_evidence_status": (
            "CONFIRMED" if student_target_confirmed else "MISSING"
        ),
        "audience_segments": classification.get("audience_segments", []),
        "student_relevance": classification.get("student_relevance"),
        "student_relevance_score": classification.get("student_relevance_score"),
        "international_individual_eligibility": international_status,
        "international_eligibility_evidence_status": international_evidence_status,
        "benin_specific_eligibility": benin_eligibility_status,
        "benin_eligibility_evidence_status": benin_evidence_status,
        "source_verification_status": source_verification_status,
        "source_use_mode": source_use_mode,
        "origin_host": metadata.get("origin_host"),
        "title_signals": metadata.get("title_signals", []),
        "international_organization_eligibility": classification.get(
            "international_organization_eligibility", "NOT_STATED"
        ),
        "international_eligibility_label": _eligibility_label(international_status),
        "funding_coverage": funding,
        "funding_evidence_status": funding_evidence_status,
        "funding_evidence_source": (
            "WEB_LINK_ONLY"
            if is_web_search_lead and not official_page_inspected
            else "OFFICIAL_PAGE_FIELD_ASSESSMENT"
            if (
                (assessment := _official_page_field_assessment(
                    metadata, "funding.description"
                ))
                is not None
                and str(assessment.get("evidence_status") or "").upper()
                in {"CONFIRMED", "CONTRADICTORY", "STALE"}
            )
            else "CATALOGUE_CLASSIFICATION"
        ),
        "funding_benefits": metadata.get("funding_benefits", []),
        "award_amount_text": metadata.get("award_amount_text"),
        "study_level": opportunity_study_level,
        "level_compatibility": level_compatibility,
        "confidence": classification.get("confidence"),
        "evidence": classification.get("evidence", []),
        "applicant_types": metadata.get("applicant_types", []),
        "eligibility_text": (
            None
            if is_web_search_lead and not official_page_inspected
            else metadata.get("eligibility_text")
        ),
        "funding_instruments": metadata.get("funding_instruments", []),
        "funding_categories": metadata.get("funding_categories", []),
        "award_floor": metadata.get("award_floor"),
        "award_ceiling": metadata.get("award_ceiling"),
        "cost_sharing": metadata.get("cost_sharing"),
        "match_score": candidate["score"],
        "match_reasons": candidate["reasons"],
        "match_level": match_level,
        "warnings": warnings,
        "attribution": (
            (
                f"Page fournisseur consultée le {metadata.get('official_page_fetched_at')}. "
                "Les faits sont reformulés, sans extrait de texte, et attribués à la page officielle."
            )
            if official_page_inspected
            else item.get("attribution")
        ),
        "official_page_inspection_status": metadata.get(
            "official_page_inspection_status"
        ),
        "official_page_storage_allowed": metadata.get(
            "official_page_storage_allowed", False
        ),
        "official_page_reporting_allowed": metadata.get(
            "official_page_reporting_allowed", False
        ),
        "official_page_provider_source_id": metadata.get(
            "official_page_provider_source_id"
        ),
        "official_page_title": None,
        "official_page_description": None,
        "official_page_url": metadata.get("official_page_url"),
        "official_page_fetched_at": metadata.get("official_page_fetched_at"),
        "official_page_facts": metadata.get("official_page_facts", []),
        "official_page_field_statuses": metadata.get(
            "official_page_field_statuses", []
        ),
        "official_page_source_conflicts": metadata.get(
            "official_page_source_conflicts", []
        ),
        "discovery_family": metadata.get("_akin_discovery_family"),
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


async def _fetch_edx_courses_on_demand(
    client: httpx.AsyncClient,
    plan: dict[str, Any],
) -> tuple[list[dict[str, Any]], str | None, bool, bool]:
    """Search the approved edX catalog only for a user request about training."""
    if not settings.OPPORTUNITY_AGENT_EDX_DISCOVERY_ENABLED or "TRAINING" not in set(
        plan.get("categories") or []
    ):
        return [], None, False, False

    query_terms = [
        str(term).strip()
        for term in plan.get("query_terms") or []
        if isinstance(term, str) and str(term).strip()
    ]
    if not query_terms:
        return [], None, False, False
    query = " ".join(query_terms[:4])[:120].strip()
    if len(query) < 2:
        return [], None, False, False

    try:
        response = await client.post(
            f"{settings.OPPORTUNITY_AGENT_BASE_URL}/api/v1/opportunities/edx/discover",
            json={"query": query, "limit": 15},
            headers=opportunity_agent_headers(),
        )
        if response.status_code == 403:
            return (
                [],
                "Le catalogue edX est configuré, mais sa consultation ou sa restitution "
                "n'est pas autorisée par les règles de gouvernance.",
                True,
                False,
            )
        if response.status_code == 503:
            return (
                [],
                "La consultation edX à la demande n'est pas encore activée côté fournisseur "
                "(accès API ou catalogue approuvé manquant).",
                True,
                False,
            )
        response.raise_for_status()
        payload = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
        logger.warning("Akin edX on-demand discovery failed: %s", type(exc).__name__)
        return (
            [],
            "La consultation ponctuelle du catalogue edX a échoué ; les autres sources "
            "restent disponibles.",
            True,
            False,
        )

    page = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(page, list):
        return (
            [],
            "La réponse du catalogue edX est invalide ; aucune fiche edX n'a été ajoutée.",
            True,
            False,
        )
    items = [item for item in page if isinstance(item, dict)]
    truncated = (
        response.headers.get("x-edx-discovery-truncated", "false").lower() == "true"
    )
    warning = (
        "La recherche edX a atteint sa limite de consultation ; les résultats peuvent être partiels."
        if truncated
        else None
    )
    return items, warning, True, truncated


def _web_search_title_is_closed(title: str) -> bool:
    """Detect explicit closure signals in a discovery title, without reading page content."""
    normalized_title = _normalise(title)
    patterns = (
        r"\b(?:closed|cloture|clotures|cloturee|cloturees|expire|expires|expired|"
        r"cancelled|canceled)\b",
        r"\b(?:deadline|date limite)\b.{0,45}\b(?:passed|past|overdue|depassee|depassee|passed)\b",
        r"\b(?:applications?|submissions?|candidatures?|inscriptions?)\b.{0,55}"
        r"\b(?:ended|over|closed|closes?|terminees?|termine|cloturees?)\b",
        r"\b(?:not accepting applications?|no longer accepting applications?)\b",
        r"\b(?:applications?|candidatures?)\b.{0,35}\b(?:no longer open|ne sont plus ouvertes?)\b",
        r"\b(?:appel|appels)\b.{0,50}\b(?:termine|terminee|cloture|cloturee)\b",
        r"\b(?:closed|expired|cancelled|canceled)\s*(?:\||$)",
    )
    return any(re.search(pattern, normalized_title) for pattern in patterns)


def _web_search_title_is_directory(title: str) -> bool:
    """Detect obvious index/round-up pages from the discovery title only."""
    normalized_title = _normalise(title)
    patterns = (
        r"\bpage\s+\d+\b",
        r"\b(?:list of|updated list|ongoing scholarships|available scholarships for)\b",
        r"\b(?:scholarships|grants|fellowships)\b.{0,100}"
        r"\bfor (?:beninese|benin|students|applicants)\b",
        r"\bscholarships?\b.{0,120}\bopportunities\b",
        r"\binternational research internships?\b.{0,100}\bopportunities\b",
        r"\bglobal phd scholarships?\b.{0,100}\bfellowships?\b",
        r"\bfully funded ai scholarships?\b.{0,100}\bphd fellowships?\b",
        r"\b\d+ (?:fully funded )?(?:ai|tech|technology) (?:and|&) "
        r"(?:tech|technology|research|innovation) opportunities\b",
        r"\b\d+ ai (?:and|&) machine learning internships\b",
        r"\b\d+ .* internships for students\b",
        r"\bscholarships\s+in\s+[a-z][a-z\s'-]{1,40}\s+for\s+"
        r"(?:international|african|beninese)\s+students?\b",
        r"\b(?:scholarships?|fellowships?|grants?)\b.{0,100}"
        r"\b(?:scholarships?|fellowships?|grants?|programmes?|programs?)\b.{0,100}"
        r"\b(?:open now|updated|latest|available)\b",
        r"\b(?:training|learning|course|courses)\s+(?:resource|resources|library|libraries|catalog|catalogue)\b",
        r"\b(?:courses?|credentials?|certifications?)\b.{0,100}\b(?:virtual events?|catalog|catalogue|library)\b",
        r"\b(?:skillsbuild|learning platform)\b.{0,100}\b(?:courses?|credentials?|virtual events?)\b",
        r"\b(?:library|catalog|catalogue)\b.{0,100}\b(?:training|learning|course|courses|toolkits)\b",
        r"\b(?:explore|browse|discover)\s+(?:our\s+)?(?:courses|toolkits|learning resources)\b",
        r"\bguide to\b.{0,100}\b(?:certifications?|courses?|bootcamps?)\b",
        r"\b(?:what is|how to choose)\b.{0,120}\b(?:programs?|courses?|boot ?camps?)\b",
        r"\b(?:meilleurs?|best)\b.{0,100}\b(?:cours|formations|courses|certificats|certifications)\b.{0,80}\b(?:202[4-9]|online|en ligne)\b",
        r"\bfree\b.{0,60}\b(?:data science|artificial intelligence|deep learning|machine learning)\b.{0,60}\b(?:courses?|certificates?)\b",
        r"\b(?:machine learning|artificial intelligence|ai)\s+courses?\s*(?:&|and|with)\s*(?:certificates?|certifications?)\b",
        r"\b(?:free )?(?:online )?(?:courses?|certificates?)\s*(?:&|and)\s*(?:certificates?|courses?)\b.{0,50}\b(?:202[4-9]|coursera|edx|udacity)\b",
        r"\b(?:courses?|certificates?)\b.{0,80}\b(?:query|search|catalog|catalogue|directory)\b",
        r"\b(?:external|online|available|best)\s+(?:ai|artificial intelligence)\s+courses\b",
        r"\b(?:ai|artificial intelligence)\s+(?:courses?|formations?)\b.{0,60}\b(?:catalog|catalogue|directory|library|explore|external)\b",
        r"^(?:ia|ai)\s+(?:benin|benin)\b.{0,100}\b(?:formations?|courses?|opportunities|catalogue|catalog|ressources)\b",
        r"^formations?\s+(?:auf|ific)(?:\s*\|.*)?$",
        r"^intelligence artificielle et (?:systemes educatifs|education systems)(?:\s*\|.*)?$",
        r"^(?:recherche|veille|research|monitoring)(?:\s*(?:&|and|et)\s*(?:recherche|veille|research|monitoring))?$",
        r"\bbest\b.{0,80}\b(?:courses?|certifications?)\b.{0,80}\b(?:202[4-9]|online)\b",
    )
    if any(re.search(pattern, normalized_title) for pattern in patterns):
        return True
    title_tokens = _tokens(normalized_title)
    if (
        len(title_tokens) <= 3
        and title_tokens.intersection({"auf", "ific"})
        and not title_tokens.intersection(
            {
                "training",
                "formation",
                "formations",
                "course",
                "courses",
                "bourse",
                "scholarship",
                "internship",
            }
        )
    ):
        return True
    return False


def _web_search_title_is_news_article(title: str) -> bool:
    """Detect explicit news/results articles from title evidence only."""
    normalized_title = _normalise(title)
    patterns = (
        r"\b(?:primes?|laureates?|award winners?|winners announced)\b",
        r"\b(?:wins?|won|receives?|received)\b.{0,80}\b(?:award|prize|medal|olympiad)\b",
        r"\b(?:news|actualites|press release|communique)\b",
        r"\b(?:announced|revealed)\b.{0,80}\b(?:winners?|recipients?|selected candidates)\b",
        r"\b\d+\s+(?:young|jeunes|youth|participants?|people)\b.{0,100}"
        r"\b(?:use|uses|using|utilise|utilisent|utilisant|solve|solving|resolvent)\b",
        r"\b(?:mois de la francophonie|francophonie month)\b.{0,30}\b20[0-9]{2}\b",
        r"\b(?:world radio day|journee mondiale de la radio)\b.{0,100}\b(?:training sessions?|formations?)\b",
        r"\b(?:lancement officiel|official launch)\b.{0,120}\b(?:projet|project|programme|program)\b",
        r"\b(?:projet|project)\b.{0,100}\b(?:lance|lancee|launched)\b.{0,80}\b(?:benin|africa|afrique)\b",
        r"\b(?:actor|acteur|actrice)\b.{0,60}\b(?:key|incontournable|leading|important)\b",
        r"^budget\s+20[0-9]{2}\b.{0,120}\b(?:milliards?|millions?|fcfa|usd|euros?)\b",
        r"\b(?:partners? with|partnered with|signs? (?:a )?(?:training )?(?:deal|agreement|memorandum|mou)|memorandum of understanding)\b",
        r"\b(?:signe|signent|signature)\b.{0,80}\b(?:accord|accords|memorandum|partenariat|convention)\b",
        r"\b(?:partnership|partenariat)\b.{0,100}\b(?:expand|develop|launch|renforcer|developper|etendre)\b",
    )
    return any(re.search(pattern, normalized_title) for pattern in patterns)


def _web_search_title_targets_other_nationality(title: str) -> bool:
    """Detect titles explicitly targeting another nationality, without inferring eligibility."""
    normalized_title = _normalise(title)
    non_beninese_demonyms = (
        "ghanaian",
        "nigerian",
        "kenyan",
        "ivorian",
        "senegalese",
        "togolese",
        "cameroonian",
        "rwandan",
        "ugandan",
        "tanzanian",
        "zambian",
        "zimbabwean",
        "south african",
        "ethiopian",
        "egyptian",
        "moroccan",
        "algerian",
        "tunisian",
        "gambian",
        "sierra leonean",
        "liberian",
        "malawian",
        "mozambican",
        "angolan",
    )
    target_terms = (
        r"(?:students?|graduates?|applicants?|citizens?|nationals?|young people)"
    )
    if any(
        re.search(rf"\b{re.escape(demonym)}\b\s+{target_terms}", normalized_title)
        for demonym in non_beninese_demonyms
    ):
        return True

    french_demonyms = (
        "ghaneen",
        "ghaneenne",
        "gabonais",
        "gabonaise",
        "nigerian",
        "nigeriane",
        "kenyan",
        "kenyane",
        "ivoirien",
        "ivoirienne",
        "senegalais",
        "senegalaise",
        "togolais",
        "togolaise",
        "camerounais",
        "camerounaise",
        "rwandais",
        "rwandaise",
        "ougandais",
        "ougandaise",
        "tanzanien",
        "tanzanienne",
        "zambien",
        "zambienne",
        "zimbabweenne",
        "sud africaine",
        "ethiopienne",
        "egyptienne",
        "marocaine",
        "algerienne",
        "tunisienne",
        "gambienne",
        "sierra leonaise",
        "liberienne",
        "malawite",
        "mozambicaine",
        "angolaise",
        "tchadienne",
        "nigerienne",
        "burkinabe",
        "malienne",
        "guineenne",
        "congolaise",
    )
    french_target = (
        r"(?:jeunesse|jeunes?|etudiants?|diplomes?|candidats?|beneficiaires?)"
    )
    return any(
        re.search(rf"\b{french_target}\s+{re.escape(demonym)}s?\b", normalized_title)
        or re.search(rf"\b{re.escape(demonym)}s?\s+{french_target}\b", normalized_title)
        for demonym in french_demonyms
    )


def _web_search_title_exclusively_targets_other_nationality(title: str) -> bool:
    """Return true only when the title explicitly limits candidates to another nationality."""
    normalized_title = _normalise(title)
    if not _web_search_title_targets_other_nationality(title):
        return False
    exclusivity_patterns = (
        r"\b(?:only|exclusively|solely|restricted to|reserved for|limited to|available only to)\b.{0,70}"
        r"\b(?:ghanaian|nigerian|kenyan|ivorian|senegalese|togolese|cameroonian|rwandan|"
        r"ugandan|tanzanian|zambian|zimbabwean|south african|ethiopian|egyptian|moroccan|"
        r"algerian|tunisian|gambian|sierra leonean|liberian|malawian|mozambican|angolan|"
        r"gabonaise|nigeriane|kenyane|ivoirienne|senegalaise|togolaise|camerounaise|"
        r"rwandaise|ougandaise|tanzanienne|zambienne|zimbabweenne|sud africaine|"
        r"ethiopienne|egyptienne|marocaine|algerienne|tunisienne|gambienne|sierra leonaise|"
        r"liberienne|malawite|mozambicaine|angolaise|tchadienne|nigerienne|burkinabe|"
        r"malienne|guineenne|congolaise)\b",
        r"\b(?:ghanaian|nigerian|kenyan|ivorian|senegalese|togolese|cameroonian|rwandan|"
        r"ugandan|tanzanian|zambian|zimbabwean|south african|ethiopian|egyptian|moroccan|"
        r"algerian|tunisian|gambian|sierra leonean|liberian|malawian|mozambican|angolan|"
        r"gabonaise|nigeriane|kenyane|ivoirienne|senegalaise|togolaise|camerounaise|"
        r"rwandaise|ougandaise|tanzanienne|zambienne|zimbabweenne|sud africaine|"
        r"ethiopienne|egyptienne|marocaine|algerienne|tunisienne|gambienne|sierra leonaise|"
        r"liberienne|malawite|mozambicaine|angolaise|tchadienne|nigerienne|burkinabe|"
        r"malienne|guineenne|congolaise)\b.{0,35}\b(?:only|exclusively|uniquement|exclusivement)\b",
        r"\b(?:uniquement|exclusivement|reserve(?:e|s|es)? aux?|limite(?:e|s|es)? aux?)\b.{0,70}"
        r"\b(?:etudiants?|candidats?|diplomes?|ressortissants?|citoyens?)\b.{0,50}"
        r"\b(?:ghan[eé]en(?:ne)?s?|nigerian(?:e)?s?|kenyan(?:e)?s?|ivoirien(?:ne)?s?|"
        r"senegalais(?:e)?s?|togolais(?:e)?s?|camerounais(?:e)?s?|gabonais(?:e)?s?|"
        r"rwandais(?:e)?s?|maliens?|nigeriens?)\b",
        r"\breserve(?:e|s|es)?\b.{0,45}\b(?:uniquement|exclusivement|seuls?|seules?)\b.{0,70}"
        r"\b(?:etudiants?|candidats?|diplomes?|ressortissants?|citoyens?)\b.{0,50}"
        r"\b(?:ghan[eé]en(?:ne)?s?|nigerian(?:e)?s?|kenyan(?:e)?s?|ivoirien(?:ne)?s?|"
        r"senegalais(?:e)?s?|togolais(?:e)?s?|camerounais(?:e)?s?|gabonais(?:e)?s?|"
        r"rwandais(?:e)?s?|maliens?|nigeriens?)\b",
    )
    return any(re.search(pattern, normalized_title) for pattern in exclusivity_patterns)


def _web_search_title_targets_other_country_location(title: str) -> bool:
    """Detect a programme explicitly located in another country, not a general regional scope."""
    normalized_title = _normalise(title)
    other_countries = (
        "nigeria",
        "ghana",
        "gabon",
        "kenya",
        "cote d ivoire",
        "ivory coast",
        "senegal",
        "togo",
        "cameroon",
        "rwanda",
        "uganda",
        "tanzania",
        "zambia",
        "zimbabwe",
        "south africa",
        "ethiopia",
        "egypt",
        "morocco",
        "algeria",
        "tunisia",
        "gambia",
        "sierra leone",
        "liberia",
        "malawi",
        "mozambique",
        "angola",
        "chad",
        "niger",
        "burkina faso",
        "mali",
        "guinea",
        "congo",
    )
    return any(
        re.search(
            rf"\b(?:in|within|based in|located in|hosted in|held in|taking place in|"
            rf"across)\s+{re.escape(country)}\b",
            normalized_title,
        )
        for country in other_countries
    )


def _web_search_title_is_stale_cycle(
    title: str, *, current_year: int | None = None
) -> bool:
    """Detect explicitly dated, completed application cycles from a Web title.

    This is intentionally narrow: a past standalone year is not enough to mark
    a page closed, but a completed year range attached to a call/application is.
    """
    normalized_title = _normalise(title)
    year = current_year or datetime.now(UTC).year
    cycle_markers = (
        r"\b(?:appel|call|apply|applications?|candidatures?|projet|project)\b",
    )
    match = re.search(r"\b(20\d{2})\s*[-/–—]\s*(20\d{2})\b", normalized_title)
    if match is None or not any(
        re.search(marker, normalized_title) for marker in cycle_markers
    ):
        return False
    start_year, end_year = (int(value) for value in match.groups())
    return start_year <= end_year < year


def _web_search_title_has_application_call_signal(title: str) -> bool:
    """Detect an explicit invitation to apply in the discovery title only."""
    normalized_title = _normalise(title)
    patterns = (
        r"\b(?:call for applications?|call for proposals?|open call)\b",
        r"\b(?:apply now|apply today|apply by|apply before|submit (?:your )?application)\b",
        r"\bapplications? (?:are )?open\b",
        r"\bapplication deadline\b",
        r"\b(?:appel(?:s)? a candidatures?|appel(?:s)? a projets)\b",
        r"\b(?:candidatures? ouvertes?|deposez vos candidatures?|postulez|candidatez)\b",
        r"\bdate limite de candidature\b",
    )
    return any(re.search(pattern, normalized_title) for pattern in patterns)


def _web_search_title_claims_free(title: str) -> bool:
    """Return true only when the discovery title itself claims no-cost training."""
    normalized_title = _normalise(title)
    return bool(
        re.search(
            r"\b(?:free|gratuit(?:e|es|s)?|gratuitement|sans frais|free of charge|at no cost|no cost)\b",
            normalized_title,
        )
    )


def _web_search_title_signals(
    title: str, publication_url: str | None = None
) -> list[str]:
    """Describe only explicit clues visible in a discovery title; never imply page verification."""
    normalized_title = _normalise(title)
    signals: list[str] = []
    for identifier in _named_program_keywords(title):
        signals.append(f"Sigle ou identifiant visible dans le titre : {identifier}.")
    if _web_search_title_has_application_call_signal(title):
        signals.append(
            "Le titre annonce un appel ou une invitation à candidater ; "
            "l'ouverture actuelle et les conditions restent à vérifier."
        )

    topics = (
        (
            r"\b(?:intelligence artificielle|artificial intelligence|\bai\b)\b",
            "Thème mentionné : intelligence artificielle.",
        ),
        (
            r"\b(?:machine learning|apprentissage automatique)\b",
            "Thème mentionné : machine learning (apprentissage automatique).",
        ),
        (
            r"\b(?:deep learning|apprentissage profond)\b",
            "Thème mentionné : deep learning (apprentissage profond).",
        ),
        (
            r"\b(?:data science|science des donnees)\b",
            "Thème mentionné : data science (science des données).",
        ),
        (r"\b(?:robotics|robotique)\b", "Thème mentionné : robotique."),
    )
    for pattern, label in topics:
        if re.search(pattern, normalized_title):
            signals.append(label)

    formats = (
        (r"\b(?:ecole d.?ete|summer school)\b", "Format annoncé : école d’été."),
        (r"\bboot ?camp\b", "Format annoncé : bootcamp."),
        (
            r"\b(?:certificate|certification|certificat|certificats)\b",
            "Le titre mentionne un certificat ou une certification.",
        ),
        (
            r"\b(?:online course|cours en ligne|free online course)\b",
            "Format annoncé : cours en ligne.",
        ),
        (r"\b(?:training|formation|formations)\b", "Format annoncé : formation."),
        (
            r"\b(?:course|courses|cours)\b",
            "Le titre présente le programme comme un cours.",
        ),
    )
    for pattern, label in formats:
        if re.search(pattern, normalized_title) and label not in signals:
            signals.append(label)

    if _web_search_title_targets_professional_audience(title) or (
        publication_url
        and _web_search_url_targets_professional_audience(publication_url)
    ):
        signals.append(
            "Le titre ou l'adresse semble cibler un public professionnel ; "
            "l'accès aux étudiants reste à confirmer."
        )

    if _web_search_title_targets_other_nationality(title):
        qualifier = (
            "une restriction de nationalité est explicite"
            if _web_search_title_exclusively_targets_other_nationality(title)
            else "une exclusion des candidats béninois n'est pas établie"
        )
        signals.append("Le titre vise une autre nationalité ; " + qualifier + ".")
    if _web_search_title_targets_other_country_location(title):
        signals.append(
            "Le titre situe le programme dans un autre pays ; le lieu ne détermine pas "
            "à lui seul les nationalités admissibles."
        )
    if re.search(r"\b(?:benin|beninese|beninois|beninoise)\b", normalized_title):
        signals.append(
            "Le Bénin est cité dans le titre ; cela ne confirme pas à lui seul l’admissibilité des candidats béninois."
        )
    elif re.search(
        r"\b(?:for africa|african students|african applicants|afrique|africains?)\b",
        normalized_title,
    ):
        signals.append(
            "L’Afrique ou un public africain est mentionné dans le titre ; les pays réellement admissibles restent à vérifier."
        )

    if re.search(
        r"\b(?:free|gratuit(?:e|es|s)?|gratuitement|sans frais|free of charge|at no cost|no cost)\b",
        normalized_title,
    ):
        signals.append(
            "Gratuité annoncée dans le titre ; frais annexes et frais de certification non vérifiés."
        )

    year_match = re.search(r"\b20\d{2}(?:\s*[-/]\s*20\d{2})?\b", normalized_title)
    if year_match:
        signals.append(
            f"Année ou cycle mentionné dans le titre : {year_match.group(0)} ; ouverture actuelle non confirmée."
        )

    if re.search(r"\b(?:students?|etudiants?|youth|jeunes)\b", normalized_title):
        signals.append(
            "Le titre mentionne des étudiants ou des jeunes ; les critères d’âge et de candidature ne sont pas connus."
        )

    if publication_url:
        try:
            host = (
                (urlsplit(publication_url).hostname or "").lower().removeprefix("www.")
            )
        except ValueError:
            host = ""
        social_hosts = (
            "facebook.com",
            "m.facebook.com",
            "instagram.com",
            "linkedin.com",
            "x.com",
            "twitter.com",
        )
        if any(
            host == social or host.endswith(f".{social}") for social in social_hosts
        ):
            signals.append(
                "Publication issue d’un réseau social : il faut retrouver l’organisateur et son annonce officielle."
            )

    if not signals:
        signals.append(
            "Le titre seul ne fournit pas assez de détails fiables sur le contenu ou les conditions du programme."
        )
    return signals[:7]


def _web_search_title_has_individual_audience_signal(title: str) -> bool:
    """Recognize explicit individual/youth audiences that override exclusive targeting hints."""
    normalized_title = _normalise(title)
    return bool(
        re.search(
            r"\b(?:students?|undergraduates?|graduates?|learners?|researchers?|youth|"
            r"young people|young founders?|young entrepreneurs?|young leaders?|"
            r"young innovators?|young professionals?|young researchers?|young applicants?|"
            r"young candidates?|jeunes?|etudiants?|diplomes?|individual applicants?|"
            r"individual candidates?|candidats individuels?|candidates? applying individually)\b",
            normalized_title,
        )
    )


def _web_search_title_targets_organization_audience(title: str) -> bool:
    """Detect organization-directed titles, not individual professional job roles."""
    normalized_title = _normalise(title)
    if _web_search_title_has_individual_audience_signal(title):
        return False
    patterns = (
        r"\bfor\s+(?:the\s+)?(?:ngos?|nonprofits?|non-profit organizations?|"
        r"civil society organizations?|humanitarian organizations?)\b",
        r"\b(?:ngo|nonprofit|non-profit)\s+(?:staff|leaders|workers|teams)\b",
        r"\b(?:organizations?|institutions?|universities|governments?|public authorities)\s+only\b",
        r"\b(?:for|to)\s+(?:the\s+)?(?:institutions?|ministries?|governments?|public authorities|universities)\b",
        r"\b(?:media|press)\s+(?:organizations?|outlets?|companies)\b",
        r"\b(?:osc|civil society organizations?)\b.{0,60}\b(?:medias?|media)\b",
        r"\b(?:medias?|media)\b.{0,60}\b(?:osc|nonprofits?|non-profit|civil society organizations?)\b",
        r"\b(?:outiller|renforcer les capacites|accompagner|former)\s+(?:les?\s+)?(?:institutions?|ministeres?|governments?|public authorities)\b",
        r"\b(?:seminaires?|colloques?|conferences?)\b.{0,100}\b(?:institutions?|ministeres?|governments?|public authorities|policy makers?|policymakers?)\b",
    )
    return any(re.search(pattern, normalized_title) for pattern in patterns)


def _web_search_title_targets_professional_audience(title: str) -> bool:
    """Detect professional-role audiences without conflating them with organizations."""
    normalized_title = _normalise(title)
    if _web_search_title_has_individual_audience_signal(title):
        return False
    patterns = (
        (
            r"\b(?:for|to|aimed at|designed for|destine aux?|pour les?)\s+(?:the\s+)?"
            r"(?:policy[- ]makers?|policymakers?|educators?|teachers?|judges?|magistrates?|"
            r"lawyers?|government officials|public servants|founders?|entrepreneurs?|"
            r"startup founders?|business owners?|executives?|professionals?|"
            r"health professionals?|clinicians?|journalists?)\b"
        ),
        (
            r"\b(?:preparing|training|capacity building for)\s+(?:policy[- ]makers?|"
            r"policymakers?|educators?|teachers?|judges?|magistrates?|lawyers?|"
            r"government officials|public servants)\b"
        ),
        r"\b(?:founders?|entrepreneurs?|startup founders?|business owners?|executives?)\b",
        (
            r"\b(?:professional development|working professionals|practicing professionals|"
            r"career professionals)\b"
        ),
    )
    return any(re.search(pattern, normalized_title) for pattern in patterns)


def _web_search_titles_are_near_duplicates(first: str, second: str) -> bool:
    """Collapse aggregator copies of the same programme without merging generic topic matches."""
    boilerplate = {
        "the",
        "a",
        "an",
        "of",
        "for",
        "to",
        "in",
        "on",
        "and",
        "with",
        "free",
        "online",
        "apply",
        "applications",
        "open",
        "programme",
        "program",
        "artificial",
        "intelligence",
        "ai",
        "scholarship",
        "scholarships",
        "fellowship",
        "fellowships",
        "internship",
        "internships",
        "training",
        "course",
        "courses",
        "certificate",
        "certificates",
        "opportunity",
        "opportunities",
        "web",
        "lead",
        "2024",
        "2025",
        "2026",
        "2027",
        "2028",
        "2029",
    }
    first_tokens = _tokens(_normalise(first)) - boilerplate
    second_tokens = _tokens(_normalise(second)) - boilerplate
    if min(len(first_tokens), len(second_tokens)) < 4:
        return False
    shared = len(first_tokens.intersection(second_tokens))
    return shared >= 4 and shared / min(len(first_tokens), len(second_tokens)) >= 0.8


def _web_search_url_is_announcement(url: str) -> bool:
    """Detect explicit launch/news slugs without fetching the destination page."""
    path = _normalise(urlsplit(url).path)
    return any(
        marker in path
        for marker in (
            "lancement officiel",
            "lancement-officiel",
            "press release",
            "press-release",
            "communique",
            "actualites",
            "actualites/",
            "/news/",
        )
    )


def _web_search_url_targets_professional_audience(url: str) -> bool:
    """Use a URL slug as a narrow audience hint for explicitly professional course pages."""
    path = _normalise(urlsplit(url).path)
    return any(
        re.search(rf"\b{term}\b", path)
        for term in (
            "judge",
            "judges",
            "magistrate",
            "magistrates",
            "lawyer",
            "lawyers",
            "jurist",
            "jurists",
            "institution",
            "institutions",
            "ministere",
            "government",
            "public-authority",
            "public-authorities",
            "policy-makers",
        )
    )


def _web_search_title_is_explicitly_off_category(
    title: str,
    categories: set[str],
) -> bool:
    """Reject unmistakable opportunity-type mismatches using title evidence only."""
    normalized_title = _normalise(title)
    if "TRAINING" in categories and not categories.intersection(
        {"INTERNSHIP", "HACKATHON"}
    ):
        non_training_signals = (
            r"\b(?:recruit(?:e|es|ing)?|hiring|job opening|vacanc(?:y|ies)|stagiaires?|internships?)\b",
            r"\b(?:seminaires?|seminars?|colloques?|conferences?)\b",
            r"\b(?:bachelor|bachelors|masters?|degrees?|undergraduate degree|diploma)\b",
            r"\b(?:hackathons?|olympiads?|olympiades|competitions?|concours)\b",
            r"\b(?:volunteer(?:ing)?|volontariat|benevolat)\b",
        )
        training_signals = (
            r"\b(?:training|trainings|formation|formations|course|courses|cours|bootcamp|summer school|school|certificate|certification|mooc|learning)\b",
        )
        has_non_training_signal = any(
            re.search(pattern, normalized_title) for pattern in non_training_signals
        )
        has_training_signal = any(
            re.search(pattern, normalized_title) for pattern in training_signals
        )
        return has_non_training_signal and not has_training_signal
    return False


def _web_search_result_item(
    hit: dict[str, Any],
    *,
    source_id: str,
    provider_id: str,
    retrieved_at: str,
) -> dict[str, Any] | None:
    """Convert a DISCOVER-only hit into a link card without analyzing source text."""
    title = hit.get("title")
    url = hit.get("url")
    if not all(isinstance(value, str) and value.strip() for value in (title, url)):
        return None

    normalized_url = url.strip()
    source_use_mode, origin_host = _web_source_usage_mode(normalized_url)
    if source_use_mode == "BLOCKED":
        logger.info("Akin omitted a restricted Web result host: %s", origin_host)
        return None

    digest = hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()[:24]
    provider_score = hit.get("score")
    if (
        isinstance(provider_score, bool)
        or not isinstance(provider_score, (int, float))
        or not 0 <= float(provider_score) <= 1
    ):
        provider_score = None

    is_x_provider = provider_id == "x-recent-search-v2"
    display_provider = {
        "tavily-search-v1": "Tavily Search",
        "x-recent-search-v2": "X API Recent Search",
    }.get(provider_id, provider_id)

    # X search results can contain post text in their title. Do not carry that
    # text into Akin's history, response or UI; retain only a neutral link label.
    display_title = (
        "Publication X (contenu non conservé)"
        if is_x_provider
        else title.strip()[:1000]
    )
    # Resource-type checks use only the discovery title, never page content.
    directory_resource = (
        False if is_x_provider else _web_search_title_is_directory(title.strip())
    )
    news_article = (
        False
        if is_x_provider
        else (
            _web_search_title_is_news_article(title.strip())
            or _web_search_url_is_announcement(normalized_url)
        )
    )
    other_nationality_targeted = (
        False
        if is_x_provider
        else _web_search_title_targets_other_nationality(title.strip())
    )
    other_nationality_exclusive = (
        False
        if is_x_provider
        else _web_search_title_exclusively_targets_other_nationality(title.strip())
    )
    other_country_location = (
        False
        if is_x_provider
        else _web_search_title_targets_other_country_location(title.strip())
    )
    organization_targeted = (
        False
        if is_x_provider
        else _web_search_title_targets_organization_audience(title.strip())
    )
    professional_audience_targeted = (
        False
        if is_x_provider
        else (
            _web_search_title_targets_professional_audience(title.strip())
            or _web_search_url_targets_professional_audience(normalized_url)
        )
    )
    stale_cycle = (
        False if is_x_provider else _web_search_title_is_stale_cycle(title.strip())
    )
    metadata = {
        "_akin_web_search_lead": True,
        "_akin_directory_resource": directory_resource,
        "_akin_news_article": news_article,
        "_akin_other_nationality_targeted": other_nationality_targeted,
        "_akin_other_nationality_exclusive": other_nationality_exclusive,
        "_akin_other_country_location": other_country_location,
        "_akin_organization_targeted": organization_targeted,
        "_akin_professional_audience_targeted": professional_audience_targeted,
        "_akin_stale_cycle": stale_cycle,
        "_akin_title_claims_free": (
            False if is_x_provider else _web_search_title_claims_free(title.strip())
        ),
        "_akin_title_has_application_call_signal": (
            False
            if is_x_provider
            else _web_search_title_has_application_call_signal(title.strip())
        ),
        "title_signals": (
            []
            if is_x_provider
            else _web_search_title_signals(title.strip(), normalized_url)
        ),
        "application_status": (
            "closed" if _web_search_title_is_closed(title.strip()) else None
        ),
        "search_provider": provider_id,
        "origin_host": origin_host,
        "source_use_mode": source_use_mode,
        # DISCOVER-only responses provide a link, not reusable page content.
        "search_excerpt": None,
        "x_content_not_retained": is_x_provider,
        "search_provider_score": (
            float(provider_score) if provider_score is not None else None
        ),
        "applicant_types": [],
        "eligibility_text": None,
        "funding_instruments": [],
        "funding_categories": [],
        "funding_benefits": [],
        "award_amount_text": None,
        "study_level": None,
        "open_date": None,
        "close_date": None,
        "cost_sharing": None,
    }
    classification = {
        "opportunity_type": "UNCLASSIFIED",
        "target_audience": "NOT_SPECIFIED",
        "audience_segments": [],
        "student_relevance": "UNKNOWN",
        "student_relevance_score": 0,
        "international_individual_eligibility": "NOT_STATED",
        "international_organization_eligibility": "NOT_STATED",
        "funding_coverage": "NOT_SPECIFIED",
        "confidence": "LOW",
        "evidence": [],
    }
    return {
        "source_item_id": f"web-search:{source_id}:{provider_id}:{digest}",
        "external_id": None,
        "title": display_title,
        "agency": None,
        "publication_url": normalized_url,
        "published_at": None,
        "source_updated_at": None,
        "retrieved_at": retrieved_at,
        "metadata": metadata,
        "classification": classification,
        "attribution": (
            "Lien découvert via X API Recent Search. Consulte la publication originale sur X."
            if is_x_provider
            else (
                f"Lien découvert via {display_provider} vers {origin_host}. "
                "Akin n'a pas ouvert ni analysé la page externe ; consulte la source originale."
            )
        ),
    }


async def _fetch_web_search_leads(
    client: httpx.AsyncClient,
    query: str,
    *,
    source_id: str | None = None,
    expected_provider_id: str | None = None,
) -> tuple[list[dict[str, Any]], str | None, bool]:
    """Fetch governed transient search leads for one explicitly selected source."""
    source_id = source_id or settings.OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID
    if not source_id:
        return [], None, False
    try:
        UUID(source_id)
    except ValueError:
        logger.warning("Akin Web search source ID is not a valid UUID")
        return [], "La source de recherche Web est mal configurée.", True

    submitted_query = query.strip()[:500].rstrip()
    if not submitted_query:
        return [], None, False

    try:
        response = await client.post(
            f"{settings.OPPORTUNITY_AGENT_BASE_URL}/api/v1/search/web",
            json={
                "source_id": source_id,
                "query": submitted_query,
                "max_results": 10,
                "topic": "general",
            },
            headers=opportunity_agent_headers(),
        )
        if response.status_code == 401:
            return [], "La recherche Web nécessite l'authentification du service.", True
        if response.status_code == 403:
            return [], "La source Web n'est pas autorisée pour cette recherche.", True
        if response.status_code == 404:
            return [], "La source Web n'est pas encore configurée dans l'agent.", True
        if response.status_code == 429:
            return [], "Le quota du moteur Web est momentanément atteint.", True
        response.raise_for_status()
        payload = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
        logger.warning("Akin Web search failed: %s", type(exc).__name__)
        return (
            [],
            "La recherche Web complémentaire est momentanément indisponible.",
            True,
        )

    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        return [], "La réponse de recherche Web est invalide.", True
    if (
        payload.get("persisted") is not False
        or payload.get("results_are_verified_opportunities") is not False
    ):
        return (
            [],
            "La réponse du moteur Web n'a pas confirmé son statut de piste non vérifiée.",
            True,
        )

    if payload.get("source_id") != source_id or payload.get("query") != submitted_query:
        return [], "La provenance de la réponse de recherche Web est incohérente.", True

    provider_id = payload.get("provider_id")
    retrieved_at = payload.get("retrieved_at")
    hits = payload.get("results")
    if not isinstance(provider_id, str) or not isinstance(retrieved_at, str):
        return [], "La réponse de recherche Web est incomplète.", True
    if expected_provider_id is not None and provider_id != expected_provider_id:
        return (
            [],
            "Le fournisseur de recherche ne correspond pas à la source demandée.",
            True,
        )

    normalized: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        item = _web_search_result_item(
            hit,
            source_id=source_id,
            provider_id=provider_id,
            retrieved_at=retrieved_at,
        )
        if item is None:
            continue
        url = item["publication_url"]
        if url not in seen_urls:
            seen_urls.add(url)
            normalized.append(item)
    return normalized, None, True


MAX_WEB_DISCOVERY_QUERIES = 5

_AGENT_SEARCH_CATEGORY_MAP = {
    "SCHOLARSHIP": "scholarship",
    "FELLOWSHIP": "scholarship",
    "INTERNSHIP": "internship",
    "TRAINING": "training",
    "RESEARCH_FUNDING": "funding",
    "BUSINESS_SUPPORT": "funding",
    "OTHER_FUNDING": "funding",
}

_TOPIC_TRANSLATIONS = {
    "artificial intelligence": {
        "fr": "intelligence artificielle",
        "en": "artificial intelligence",
    },
    "machine learning": {"fr": "apprentissage automatique", "en": "machine learning"},
    "deep learning": {"fr": "apprentissage profond", "en": "deep learning"},
    "computer vision": {"fr": "vision par ordinateur", "en": "computer vision"},
    "natural language processing": {
        "fr": "traitement du langage naturel",
        "en": "natural language processing",
    },
    "reinforcement learning": {
        "fr": "apprentissage par renforcement",
        "en": "reinforcement learning",
    },
    "robotics": {"fr": "robotique", "en": "robotics"},
    "data science": {"fr": "science des données", "en": "data science"},
    "computer science": {"fr": "informatique", "en": "computer science"},
    "cybersecurity": {"fr": "cybersécurité", "en": "cybersecurity"},
    "renewable energy": {"fr": "énergies renouvelables", "en": "renewable energy"},
    "public health": {"fr": "santé publique", "en": "public health"},
    "environmental science": {
        "fr": "sciences de l'environnement",
        "en": "environmental science",
    },
    "climate change": {"fr": "changement climatique", "en": "climate change"},
    "mathematics": {"fr": "mathématiques", "en": "mathematics"},
    "physics": {"fr": "physique", "en": "physics"},
    "chemistry": {"fr": "chimie", "en": "chemistry"},
    "biology": {"fr": "biologie", "en": "biology"},
    "biotechnology": {"fr": "biotechnologie", "en": "biotechnology"},
    "engineering": {"fr": "génie", "en": "engineering"},
    "agriculture": {"fr": "agriculture", "en": "agriculture"},
}

# Tavily is approved for DISCOVER only. Its snippets are not automatically
# licensed for downstream AI analysis, storage or republication. Akin therefore
# uses only the title and original URL until a separately governed direct-source
# retrieval exists. Known restricted/non-redistributable hosts are omitted.
_BLOCKED_AUTOMATED_SOURCE_HOSTS = frozenset(
    {
        # DBAU requires an agreement before automated analysis, storage or display.
        "enseignementsuperieur.gouv.bj",
        # EU Funding & Tenders API is approved internally for discover/analyze/store,
        # but the current source grant does not authorize redistribution.
        "api.tech.ec.europa.eu",
    }
)


def _web_source_usage_mode(publication_url: str) -> tuple[str, str | None]:
    """Return the permitted use mode for a URL found through DISCOVER-only search."""
    try:
        parts = urlsplit(publication_url)
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return "BLOCKED", None
    if not host:
        return "BLOCKED", None
    if any(
        host == blocked or host.endswith(f".{blocked}")
        for blocked in _BLOCKED_AUTOMATED_SOURCE_HOSTS
    ):
        return "BLOCKED", host
    if host == "ec.europa.eu" and parts.path.startswith("/info/funding-tenders/"):
        return "BLOCKED", host
    return "LINK_ONLY", host


def _search_primary_language(message: str, plan: dict[str, Any]) -> str:
    """Choose a conservative FR/EN locale while preserving explicit model hints."""
    hinted = plan.get("primary_language") or plan.get("language")
    if hinted in {"fr", "en"}:
        return hinted
    normalized = _normalise(message)
    french_markers = {
        "bonjour",
        "cherche",
        "trouve",
        "bourse",
        "bourses",
        "stage",
        "stages",
        "formation",
        "formations",
        "etudiant",
        "etudiants",
        "au",
        "aux",
        "pour",
        "des",
        "avec",
        "benin",
        "afrique",
        "opportunites",
        "entierement",
    }
    english_markers = {
        "find",
        "search",
        "scholarship",
        "scholarships",
        "internship",
        "internships",
        "training",
        "students",
        "student",
        "open",
        "fully",
        "funded",
        "with",
        "from",
    }
    tokens = _tokens(normalized)
    french_score = len(tokens.intersection(french_markers))
    english_score = len(tokens.intersection(english_markers))
    return "en" if english_score > french_score else "fr"


def _compact_search_intent(query: str, *, limit: int = 360) -> str:
    """Keep the primary user request for the planner, not long explanatory instructions."""
    normalized = re.sub(r"\s+", " ", query).strip()
    if not normalized:
        return ""
    first_line = normalized.splitlines()[0].strip()
    # The first sentence normally contains the named programme/topic. Preserve it exactly.
    sentence = re.split(r"(?<=[.!?])\s+", first_line, maxsplit=1)[0].strip()
    candidate = sentence or first_line
    if len(candidate) <= limit:
        return candidate
    shortened = candidate[:limit].rsplit(" ", 1)[0].rstrip(" ,;:")
    return shortened or candidate[:limit]


_PLANNER_TOPIC_NOISE = frozenset(
    {
        "2024",
        "2025",
        "2026",
        "2027",
        "2028",
        "2029",
        "admission",
        "admissions",
        "contenu",
        "connaitre",
        "organisateur",
        "organisateurs",
        "public",
        "conditions",
        "condition",
        "dates",
        "date",
        "duree",
        "lieu",
        "lieux",
        "frais",
        "inscription",
        "candidature",
        "candidatures",
        "postuler",
        "officiel",
        "officielle",
        "source",
        "information",
        "informations",
        "preciser",
        "clairement",
        "confirmer",
        "confirmee",
        "confirmees",
        "verifier",
        "verifie",
        "verifiee",
        "unknown",
        "details",
        "detail",
        "programme",
        "programmes",
    }
)


def _named_program_keywords(query: str) -> list[str]:
    """Retain short official acronyms and their year as exact-search keywords."""
    acronyms = re.findall(r"\b[A-Z][A-Z0-9]{2,7}\b", query)
    years = re.findall(r"\b20\d{2}\b", query)
    stop_acronyms = {"IA", "AI", "MOOC", "API", "ONU", "BAD", "BID"}
    keywords: list[str] = []
    for acronym in acronyms:
        if acronym in stop_acronyms:
            continue
        keyword = f"{acronym} {years[0]}" if years else acronym
        if keyword not in keywords:
            keywords.append(keyword)
    return keywords[:3]


def _extract_specific_program_target(query: str) -> str | None:
    """Detect an explicitly named, year-bound programme lookup, not a broad topic search."""
    target = _compact_search_intent(query, limit=240)
    if not target:
        return None
    normalized = _normalise(target)
    has_acronym = bool(_named_program_keywords(target))
    has_program_shape = bool(
        re.search(
            r"\b(?:ecole d.?ete|summer school|ecole estivale|programme|program|"
            r"appel a candidatures|candidature|formation)\b",
            normalized,
        )
    )
    has_named_year = bool(re.search(r"\b20\d{2}\b", normalized))
    has_quoted_name = bool(re.search(r"[«\"'][^»\"']{4,100}[»\"']", target))
    if has_quoted_name or (has_program_shape and has_named_year and has_acronym):
        return target
    return None


def _web_search_title_matches_specific_program(
    title: str,
    target: str,
    publication_url: str | None = None,
) -> bool:
    """Avoid substituting another AI course/news item for an explicitly named programme."""
    normalized_title = _normalise(title)
    acronyms = [
        keyword.split()[0].casefold() for keyword in _named_program_keywords(target)
    ]
    if acronyms:
        if any(
            re.search(rf"\b{re.escape(acronym)}\b", normalized_title)
            for acronym in acronyms
        ):
            return True
        if publication_url:
            try:
                host = (urlsplit(publication_url).hostname or "").casefold()
            except ValueError:
                host = ""
            if any(
                re.search(rf"\b{re.escape(acronym)}\b", host) for acronym in acronyms
            ):
                return True

        # Some official pages omit the acronym in the HTML title but retain the
        # full programme name. Require nearly all distinctive words and the year.
        target_tokens = _tokens(target)
        generic = set(STOP_WORDS).union(
            {
                "benin",
                "beninois",
                "2024",
                "2025",
                "2026",
                "2027",
                "2028",
                "2029",
                "programme",
                "program",
                "formation",
                "formations",
                "appel",
                "candidature",
                "candidatures",
                "ecole",
                "ete",
                "summer",
                "school",
                "intelligence",
                "artificielle",
                "ia",
            }
        )
        core_tokens = target_tokens - generic - set(acronyms)
        if core_tokens and len(core_tokens.intersection(_tokens(title))) >= max(
            2, len(core_tokens)
        ):
            return True
        official_name_tokens = {"ecole", "ete", "intelligence", "artificielle"}
        overlap = official_name_tokens.intersection(_tokens(title))
        return len(overlap) >= 3 and "2026" in normalized_title

    normalized_target = _normalise(target)
    return normalized_target in normalized_title


def _build_agent_search_plan_payload(
    query: str,
    plan: dict[str, Any],
) -> dict[str, Any] | None:
    """Adapt Akin's conservative intent plan to the Agent's provider-neutral contract."""
    categories = list(
        dict.fromkeys(
            _AGENT_SEARCH_CATEGORY_MAP[category]
            for category in plan.get("categories", [])
            if category in _AGENT_SEARCH_CATEGORY_MAP
        )
    )
    normalized = _normalise(query)
    if re.search(
        r"\b(?:hackathon|marathon du code|concours d[' ]innovation)\b",
        normalized,
    ):
        categories.append("hackathon")
    if re.search(
        r"\b(?:mooc|cours en ligne|online course|certification|learning resource)\b",
        normalized,
    ):
        categories.append("learning_resource")
    if re.search(r"\b(?:ecole d.?ete|summer school|ecole estivale)\b", normalized):
        categories.append("training")
    if re.search(
        r"\b(?:emploi|job opportunity|professional opportunity|career opportunity)\b",
        normalized,
    ):
        categories.append("professional_opportunity")
    if re.search(
        r"\b(?:conference|conferences|evenement|evenements|webinar|event)\b",
        normalized,
    ):
        categories.append("event")
    categories = list(dict.fromkeys(categories))
    if not categories:
        return None

    primary_language = _search_primary_language(query, plan)
    topic_terms = [
        term.strip()
        for term in plan.get("query_terms", [])
        if isinstance(term, str)
        and term.strip()
        and term.strip().casefold() not in _PLANNER_TOPIC_NOISE
        and term.strip().casefold() not in STOP_WORDS
    ]
    topics_by_language: dict[str, list[str]] = {"fr": [], "en": []}
    for term in topic_terms[:8]:
        translated = _TOPIC_TRANSLATIONS.get(term.casefold())
        for language in ("fr", "en"):
            localized = translated[language] if translated else term
            # Keep model-generated topics within Opportunity Agent's 160-character contract.
            localized = localized.strip()[:160]
            if localized and localized not in topics_by_language[language]:
                topics_by_language[language].append(localized)
    named_keywords = _named_program_keywords(query)
    keywords_by_language = {
        language: list(named_keywords) for language in ("fr", "en") if named_keywords
    }

    hard_constraints: list[str] = []
    soft_preferences: list[str] = []
    if plan.get("require_explicit_international_eligibility"):
        hard_constraints.extend(
            [
                "éligibilité internationale explicitement confirmée",
                "international eligibility explicitly confirmed",
            ]
        )
    elif plan.get("international_preference"):
        soft_preferences.extend(
            ["candidats internationaux", "international applicants"]
        )
    if plan.get("require_explicit_student_target"):
        hard_constraints.extend(
            [
                "public étudiant explicitement confirmé",
                "student audience explicitly confirmed",
            ]
        )
    elif plan.get("student_preference"):
        soft_preferences.extend(["étudiants", "students"])
    if plan.get("require_explicit_full_funding"):
        hard_constraints.extend(["entièrement financé", "fully funded"])
    elif plan.get("funding_preference"):
        soft_preferences.extend(["financement", "funding"])
    if plan.get("require_individual_applicant"):
        hard_constraints.extend(["candidature individuelle", "individual applicants"])
    if plan.get("free_training_preference"):
        soft_preferences.extend(["formation gratuite", "free training"])
    if plan.get("require_benin_specific_eligibility"):
        hard_constraints.extend(
            [
                "candidats béninois",
                "Beninese applicants",
            ]
        )
    elif plan.get("benin_preference"):
        soft_preferences.extend(["candidats béninois", "Beninese applicants"])

    benin_location = bool(
        re.search(r"\b(?:au|en|dans|a|in|within)\s+(?:le\s+)?benin\b", normalized)
    )
    geographic_scope = ["Bénin"] if benin_location else []
    geographic_terms_by_language = (
        {"fr": ["Bénin"], "en": ["Benin"]} if benin_location else {}
    )

    return {
        "intent": _compact_search_intent(query),
        "categories": categories[:8],
        "topics_by_language": topics_by_language,
        "keywords_by_language": keywords_by_language,
        "geographic_scope": geographic_scope,
        "geographic_terms_by_language": geographic_terms_by_language,
        "hard_constraints": list(dict.fromkeys(hard_constraints))[:10],
        "soft_preferences": list(dict.fromkeys(soft_preferences))[:10],
        "primary_language": primary_language,
        "languages": ["fr", "en"],
        "max_queries": MAX_WEB_DISCOVERY_QUERIES,
        "max_results_per_query": 10,
    }


async def _fetch_agent_search_plan_queries(
    client: httpx.AsyncClient,
    query: str,
    *,
    plan: dict[str, Any],
) -> tuple[list[dict[str, Any]] | None, str | None, str | None]:
    """Ask Opportunity Agent for a bounded plan; 404 keeps the legacy fallback alive."""
    request_body = _build_agent_search_plan_payload(query, plan)
    if request_body is None:
        return None, None, None
    try:
        response = await client.post(
            f"{settings.OPPORTUNITY_AGENT_BASE_URL}/api/v1/search/plan",
            json=request_body,
            headers=opportunity_agent_headers(),
        )
        if response.status_code == 404:
            return None, None, None
        if response.status_code == 422:
            # A planner contract mismatch must not suppress Web discovery.
            # Keep the bounded deterministic source-family fallback available.
            logger.warning(
                "Akin Agent search planner rejected the request (HTTP 422); "
                "using deterministic multi-source fallback"
            )
            return (
                None,
                None,
                "La planification avancée a refusé la requête ; la recherche multi-sources standard a été utilisée.",
            )
        if response.status_code == 401:
            return (
                None,
                "La planification de recherche nécessite l'authentification du service.",
                None,
            )
        if response.status_code == 403:
            return (
                None,
                "La planification de recherche n'est pas autorisée pour ce service.",
                None,
            )
        response.raise_for_status()
        payload = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
        logger.warning("Akin Agent search planning failed: %s", type(exc).__name__)
        return (
            None,
            "La planification multi-sources est momentanément indisponible.",
            None,
        )

    if not isinstance(payload, dict) or payload.get("plan_version") != "search-plan-v1":
        return None, "La réponse du planificateur de recherche est invalide.", None
    if (
        type(payload.get("provider_calls_executed")) is not int
        or payload.get("provider_calls_executed") != 0
    ):
        return (
            None,
            "Le planificateur a retourné un statut d'exécution inattendu.",
            None,
        )
    planned_queries = payload.get("queries")
    if not isinstance(planned_queries, list):
        return (
            None,
            "Le planificateur n'a pas retourné de liste de requêtes valide.",
            None,
        )

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in planned_queries[:MAX_WEB_DISCOVERY_QUERIES]:
        if not isinstance(entry, dict):
            return None, "Une requête du planificateur est invalide.", None
        value = entry.get("query")
        language = entry.get("language")
        family = entry.get("family")
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > 500
            or language not in {"fr", "en"}
            or family not in {"original", "category_expansion"}
        ):
            return (
                None,
                "Une requête du planificateur ne respecte pas le contrat attendu.",
                None,
            )
        fingerprint = value.casefold().strip()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        normalized.append(
            {
                "query_id": (
                    entry.get("query_id")
                    if isinstance(entry.get("query_id"), str)
                    and len(entry["query_id"]) <= 32
                    else None
                ),
                "query": value.strip(),
                "language": language,
                "category": (
                    entry.get("category")
                    if isinstance(entry.get("category"), str)
                    and entry["category"]
                    in {
                        "scholarship",
                        "internship",
                        "training",
                        "hackathon",
                        "funding",
                        "event",
                        "professional_opportunity",
                        "learning_resource",
                    }
                    else None
                ),
                "rationale": (
                    entry.get("rationale")[:500]
                    if isinstance(entry.get("rationale"), str)
                    else None
                ),
                "criteria_refs": (
                    [
                        reference[:120]
                        for reference in entry.get("criteria_refs", [])
                        if isinstance(reference, str)
                    ][:20]
                    if isinstance(entry.get("criteria_refs", []), list)
                    else []
                ),
            }
        )
    if not normalized:
        return [], None, "Le planificateur n'a produit aucune requête exploitable."
    omitted = payload.get("unexpanded_category_languages", [])
    planning_note = None
    if isinstance(omitted, list):
        omitted_labels = [value for value in omitted if isinstance(value, str)]
        if omitted_labels:
            planning_note = (
                "Le budget de planification n'a pas couvert toutes les variantes : "
                + ", ".join(omitted_labels[:8])
                + "."
            )
    return normalized, None, planning_note


def _web_discovery_source_families(base: str) -> list[tuple[str, str]]:
    """Build five bounded searches and select domain packs by opportunity intent."""
    tokens = _tokens(base)
    has_benin = bool(tokens.intersection({"benin", "beninese", "beninois"}))
    has_funding_or_startup = bool(
        tokens.intersection(
            {
                "grant",
                "grants",
                "funding",
                "financement",
                "financements",
                "subvention",
                "subventions",
                "startup",
                "startups",
                "accelerator",
                "accelerateur",
                "entrepreneurship",
                "incubator",
                "incubateur",
            }
        )
    )
    has_hackathon = bool(
        tokens.intersection(
            {
                "hackathon",
                "hackathons",
                "competition",
                "competitions",
                "challenge",
                "concours",
                "contest",
                "contests",
            }
        )
    )
    has_climate_or_media = bool(
        tokens.intersection(
            {
                "climate",
                "climat",
                "environment",
                "environnement",
                "agriculture",
                "journalism",
                "journalisme",
                "media",
                "reportage",
            }
        )
    )
    has_volunteering = bool(
        tokens.intersection(
            {"volunteer", "volunteering", "volontariat", "benevolat", "ambassador"}
        )
    )
    has_jobs = bool(
        tokens.intersection(
            {
                "job",
                "jobs",
                "emploi",
                "emplois",
                "employment",
                "vacancy",
                "vacancies",
                "recruitment",
                "recrutement",
                "career",
                "careers",
            }
        )
    )
    has_training = bool(
        tokens.intersection(
            {
                "training",
                "formation",
                "formations",
                "course",
                "courses",
                "cours",
                "bootcamp",
                "certificate",
                "mooc",
                "academy",
            }
        )
    )

    category_terms: list[str] = []
    category_groups = (
        (
            {"scholarship", "scholarships", "bourse", "bourses"},
            ["scholarships", "bursaries", "fellowships"],
        ),
        (
            {"internship", "internships", "stage", "stages"},
            ["internships", "traineeships"],
        ),
        (
            {
                "job",
                "jobs",
                "emploi",
                "emplois",
                "employment",
                "vacancy",
                "recruitment",
                "recrutement",
            },
            ["jobs", "vacancies", "recruitment", "consultancies"],
        ),
        (
            {"grant", "grants", "funding", "financement", "subvention"},
            ["grants", "funding", "calls for proposals"],
        ),
        (
            {
                "training",
                "formation",
                "formations",
                "course",
                "courses",
                "cours",
                "bootcamp",
                "mooc",
            },
            ["training", "courses", "bootcamps", "certificates"],
        ),
        (
            {
                "hackathon",
                "hackathons",
                "competition",
                "competitions",
                "challenge",
                "concours",
                "contest",
            },
            ["hackathons", "competitions", "prizes"],
        ),
        (
            {
                "volunteer",
                "volunteering",
                "volontariat",
                "benevolat",
                "ambassador",
                "ambassadeur",
            },
            ["volunteering", "ambassador programmes"],
        ),
        (
            {"startup", "startups", "entrepreneurship", "entrepreneuriat"},
            ["startup programmes", "accelerators"],
        ),
        (
            {"climate", "climat", "environment", "environnement", "agriculture"},
            ["climate fellowships", "environmental grants", "climate research"],
        ),
        (
            {"journalism", "journalisme", "media", "medias", "reportage"},
            ["journalism fellowships", "reporting grants", "media fellowships"],
        ),
    )
    for terms, expansions in category_groups:
        if tokens.intersection(terms):
            category_terms.extend(expansions)
    if not category_terms:
        category_terms = ["scholarships", "jobs", "internships", "grants", "training"]

    sector_terms: list[str] = []
    if tokens.intersection(
        {"climate", "climat", "environment", "environnement", "agriculture"}
    ):
        sector_terms.extend(["climate", "environment", "agriculture"])
    if tokens.intersection(
        {"ai", "ia", "artificial", "intelligence", "machine", "learning", "data"}
    ):
        sector_terms.extend(["AI", "data science", "machine learning"])
    if tokens.intersection(
        {"journalism", "journalisme", "media", "medias", "reportage"}
    ):
        sector_terms.extend(["journalism grants", "media fellowships"])
    if tokens.intersection(
        {"health", "sante", "public", "humanitarian", "humanitaire"}
    ):
        sector_terms.extend(["public health", "humanitarian opportunities"])

    suffix_terms = list(dict.fromkeys(category_terms + sector_terms))
    # Keep the suffix compact: the user's intent, including named programmes and
    # free-training preferences, must survive alongside the source-domain filters.

    if has_funding_or_startup or has_hackathon:
        aggregator_domains = [
            "leboursier.net",
            "opportunitylab.net",
            "qualifyafrica.com",
            "opportunity.africanofilter.org",
            "opportunitiesforafricans.com",
            "opportunafrique.com",
            "africopportunities.com",
            "scholarshiptab.com",
            "scholars4dev.com",
            "f6s.com",
            "vc4a.com",
            "africabusinessheroes.org",
        ]
    else:
        aggregator_domains = [
            "leboursier.net",
            "opportunitiesforafricans.com",
            "opportunitiesforyouth.org",
            "opportunitydesk.org",
            "afterschoolafrica.com",
            "opportunity.africanofilter.org",
            "opportunafrique.com",
            "hub.africa",
            "setondji.org",
            "youthmedia.net",
            "jobrapide.org",
            "humanitairejobs.org",
            "opportunitylab.net",
            "hub.intellect.africa",
        ]

    if has_climate_or_media:
        regional_domains = [
            *(
                [
                    "anpe.bj",
                    "sica.anpe.bj",
                    "bourses.enseignementsuperieur.gouv.bj",
                    "semecity.bj",
                    "setondji.org",
                ]
                if has_benin
                else []
            ),
            "wascal.org",
            "ecowas.int",
            "boad.org",
            "mongabay.org",
            "pulitzercenter.org",
            "climatetracker.org",
            "youthmedia.net",
            "unesco.org",
            "unfccc.int",
            "reliefweb.int",
            "fao.org",
            "africanclimatefoundation.org",
        ]
    elif has_volunteering:
        regional_domains = [
            "anpe.bj",
            *(
                [
                    "sica.anpe.bj",
                    "semecity.bj",
                    "setondji.org",
                ]
                if has_benin
                else []
            ),
            "ecowas.int",
            "volunteer.africa",
            "unv.org",
            "yali.state.gov",
            "youthforchallenge.africa",
            "anpej.sn",
            "usembassy.gov",
            "vsointernational.org",
            "globalshapers.org",
            "oneyoungworld.com",
        ]
    elif has_benin:
        regional_domains = [
            "anpe.bj",
            "sica.anpe.bj",
            "bourses.enseignementsuperieur.gouv.bj",
            "jobsbenin.org",
            "postulo.bj",
            "benin4you.com",
            "semecity.bj",
            "setondji.org",
            "eeia.bj",
            "beninexcellence.org",
            "banouto.bj",
            "undp.org",
            "auf.org",
            "ecowas.int",
            "boad.org",
            "agenceemploijeunes.ci",
            "educarriere.ci",
        ]
    elif has_hackathon:
        regional_domains = [
            "zindi.world",
            "codefest.africa",
            "onthetable.africa",
            "africartech.org",
            "qualifyafrica.com",
            "opportunitylab.net",
            "hub.intellect.africa",
            "vc4a.com",
            "f6s.com",
            "youthforchallenge.africa",
            "semecity.bj",
            "techpoint.africa",
        ]
    elif has_training:
        regional_domains = [
            "auf.org",
            "alxafrica.com",
            "datacamp.com",
            "coursera.org",
            "edx.org",
            "fun-mooc.fr",
            "openwho.org",
            "kayaconnect.org",
            "acumenacademy.org",
            "agora.unicef.org",
            "yes-academy.org",
            "aims.ac.za",
        ]
    elif has_jobs:
        regional_domains = [
            "anpe.bj",
            "sica.anpe.bj",
            "jobsbenin.org",
            "postulo.bj",
            "benin4you.com",
            "workafro.com",
            "tekkijob.com",
            "agenceemploijeunes.ci",
            "educarriere.ci",
            "anpetogo.org",
            "anpej.sn",
            "jobguinee-pro.com",
        ]
    else:
        regional_domains = [
            "agenceemploijeunes.ci",
            "educarriere.ci",
            "anpetogo.org",
            "anpej.sn",
            "jobguinee-pro.com",
            "tekkijob.com",
            "workafro.com",
            "jobberman.com.gh",
            "jobberman.com",
            "jobzilla.ng",
            "jobinfocamer.com",
            "congojob.cd",
        ]

    if has_climate_or_media:
        international_domains = [
            "unfccc.int",
            "climateshieldhub.com",
            "pulitzercenter.org",
            "informedstories.org",
            "jobs.fao.org",
            "reliefweb.int",
            "devex.com",
            "developmentaid.org",
            "unesco.org",
            "agora.unicef.org",
            "impactpool.org",
            "unjobs.org",
        ]
    elif has_volunteering:
        international_domains = [
            "unv.org",
            "volunteer.africa",
            "idealist.org",
            "oneyoungworld.com",
            "globalshapers.org",
            "yali.state.gov",
            "vsointernational.org",
            "volunteerworld.com",
            "usembassy.gov",
            "eventbrite.com",
            "reliefweb.int",
            "unesco.org",
        ]
    elif has_jobs:
        international_domains = [
            "impactpool.org",
            "unjobs.org",
            "ngoportal.africa",
            "jobs.ngoportal.africa",
            "devex.com",
            "developmentaid.org",
            "reliefweb.int",
            "jobs.fao.org",
            "jobs.unicef.org",
            "careers.un.org",
            "careers.au.int",
            "afdb.org",
            "unfccc.int",
            "usembassy.gov",
        ]
    elif has_benin:
        international_domains = [
            "unesco.org",
            "jobs.fao.org",
            "unfccc.int",
            "agora.unicef.org",
            "jobs.unicef.org",
            "reliefweb.int",
            "devex.com",
            "developmentaid.org",
            "careers.un.org",
            "unv.org",
            "usembassy.gov",
            "impactpool.org",
        ]
    else:
        international_domains = [
            "auf.org",
            "au.int",
            "afdb.org",
            "isdb.org",
            "mastercardfdn.org",
            "erasmus-plus.ec.europa.eu",
            "daad.de",
            "campusfrance.org",
            "iccr.gov.in",
            "studyinjapan.go.jp",
            "careers.un.org",
            "impactpool.org",
        ]

    if has_hackathon:
        academic_domains = [
            "euraxess.ec.europa.eu",
            "cern.ch",
            "aims.ac.za",
            "twas.org",
            "zindi.world",
            "codefest.africa",
            "onthetable.africa",
            "unavarra.es",
            "uquebec.ca",
            "univ-iuit.com",
            "daad.de",
            "erasmus-plus.ec.europa.eu",
        ]
    elif has_training:
        academic_domains = [
            "auf.org",
            "datacamp.com",
            "coursera.org",
            "edx.org",
            "fun-mooc.fr",
            "alxafrica.com",
            "openwho.org",
            "kayaconnect.org",
            "acumenacademy.org",
            "agora.unicef.org",
            "aims.ac.za",
            "daad.de",
        ]
    elif has_volunteering:
        academic_domains = [
            "unv.org",
            "volunteer.africa",
            "idealist.org",
            "oneyoungworld.com",
            "globalshapers.org",
            "yali.state.gov",
            "vsointernational.org",
            "volunteerworld.com",
            "usembassy.gov",
            "france-volontaires.org",
            "youthforchallenge.africa",
            "ecowas.int",
        ]
    elif has_jobs:
        academic_domains = [
            "euraxess.ec.europa.eu",
            "aims.ac.za",
            "twas.org",
            "daad.de",
            "cern.ch",
            "jobs.fao.org",
            "jobs.unicef.org",
            "careers.un.org",
            "carrieres.boad.org",
            "impactpool.org",
            "unjobs.org",
            "devex.com",
        ]
    elif has_climate_or_media:
        academic_domains = [
            "wascal.org",
            "aims.ac.za",
            "twas.org",
            "euraxess.ec.europa.eu",
            "daad.de",
            "unfccc.int",
            "cifor-icraf.org",
            "cgiar.org",
            "pulitzercenter.org",
            "mongabay.org",
            "climatetracker.org",
            "unesco.org",
        ]
    else:
        academic_domains = [
            "euraxess.ec.europa.eu",
            "daad.de",
            "campusfrance.org",
            "erasmus-plus.ec.europa.eu",
            "iccr.gov.in",
            "unavarra.es",
            "uquebec.ca",
            "cern.ch",
            "univ-iuit.com",
            "aims.ac.za",
            "twas.org",
            "studyinjapan.go.jp",
        ]

    source_expressions = [
        ("african_opportunity_aggregators", aggregator_domains),
        ("benin_west_africa_opportunity_portals", regional_domains),
        ("international_organizations_humanitarian", international_domains),
        ("universities_scholarships_research_training", academic_domains),
    ]

    candidates: list[tuple[str, str]] = [("general_web", base)]
    protected_terms = _named_program_keywords(base)
    if "free courses" in base.casefold():
        protected_terms.append("free courses")
    protected_prefix = " ".join(dict.fromkeys(protected_terms))

    for family, domains in source_expressions:
        # Combined intent packs may share a local source; never query it twice.
        selected_domains = list(dict.fromkeys(domains))
        selected_suffix_terms = suffix_terms[:6]
        while True:
            source_expression = (
                "(" + " OR ".join(f"site:{domain}" for domain in selected_domains) + ")"
            )
            selected_suffix = "(" + " ".join(selected_suffix_terms) + ")"
            available_base = 500 - len(source_expression) - len(selected_suffix) - 2
            required_base = (
                min(len(base), 96)
                + len(protected_prefix)
                + (1 if protected_prefix else 0)
            )
            if available_base >= required_base:
                break
            if len(selected_domains) > 8:
                selected_domains.pop()
                continue
            if len(selected_suffix_terms) > 3:
                selected_suffix_terms.pop()
                continue
            break

        selected_suffix = "(" + " ".join(selected_suffix_terms) + ")"
        available_base = max(0, 500 - len(source_expression) - len(selected_suffix) - 2)
        base_budget = max(
            0, available_base - len(protected_prefix) - (1 if protected_prefix else 0)
        )
        base_fragment = base[:base_budget]
        if len(base_fragment) < len(base):
            base_fragment = base_fragment.rsplit(" ", 1)[0].rstrip()
        missing_terms = [
            term
            for term in protected_terms
            if term.casefold() not in base_fragment.casefold()
        ]
        query_parts = [source_expression]
        if base_fragment:
            query_parts.append(base_fragment)
        if missing_terms:
            query_parts.append(" ".join(missing_terms))
        query_parts.append(selected_suffix)
        expanded_query = " ".join(query_parts)

        # Defensive fallback in case an unusually long single token exceeds the budget.
        while len(expanded_query) > 500 and len(selected_domains) > 8:
            selected_domains.pop()
            source_expression = (
                "(" + " OR ".join(f"site:{domain}" for domain in selected_domains) + ")"
            )
            query_parts[0] = source_expression
            expanded_query = " ".join(query_parts)
        candidates.append((family, expanded_query))
    return candidates[:MAX_WEB_DISCOVERY_QUERIES]


def _build_web_discovery_queries(
    query: str,
    plan: dict[str, Any] | None = None,
) -> list[tuple[str, str]]:
    """Expand an opportunity request across primary and discovery sources."""
    if plan is None:
        base = re.sub(r"\s+", " ", query).strip()[:260]
    else:
        topic_terms = list(plan.get("query_terms") or [])
        named_program_keywords = _named_program_keywords(query)
        exact_intent = (
            _compact_search_intent(query, limit=140) if named_program_keywords else ""
        )
        category_terms_map = {
            "SCHOLARSHIP": "scholarships fellowships",
            "FELLOWSHIP": "fellowships",
            "INTERNSHIP": "research internships",
            "TRAINING": "training programmes",
            "RESEARCH_FUNDING": "research grants",
            "BUSINESS_SUPPORT": "startup funding",
            "OTHER_FUNDING": "grants funding",
            "COMPETITION": "competitions prizes contests",
            "TENDER": "public tenders procurement",
        }
        category_terms = [
            category_terms_map[category]
            for category in plan.get("categories", [])
            if category in category_terms_map
        ]
        criteria_terms = []
        if plan.get("benin_preference") or plan.get(
            "require_benin_specific_eligibility"
        ):
            criteria_terms.extend(["Benin", "Beninese applicants"])
        elif plan.get("international_preference"):
            criteria_terms.append("international applicants")
        if plan.get("student_preference"):
            criteria_terms.extend(["students", "undergraduate"])
        if plan.get("require_individual_applicant"):
            criteria_terms.append("individual applicants")
        if plan.get("funding_preference"):
            criteria_terms.append("funded opportunities")
        if plan.get("require_explicit_full_funding"):
            criteria_terms.append("fully funded")
        free_training_terms = (
            ["free courses"] if plan.get("free_training_preference") else []
        )
        base = " ".join(
            dict.fromkeys(
                [exact_intent]
                + topic_terms
                + free_training_terms
                + category_terms
                + criteria_terms
            )
        ).strip()[:260]
    if not base:
        return []
    return _web_discovery_source_families(base)


def _preferred_planned_query_index(
    planned_queries: list[dict[str, Any]],
    family_index: int,
) -> int:
    """Choose the planned variant that best matches a source family."""
    if family_index == 0 or len(planned_queries) == 1:
        return 0

    def score(entry: dict[str, Any], index: int) -> tuple[int, int]:
        tokens = _tokens(str(entry.get("query", "")))
        value = 0
        if family_index == 1:
            if tokens.intersection(
                {"grant", "grants", "funding", "startup", "accelerator", "hackathon"}
            ):
                value += 4
            if tokens.intersection({"competition", "challenge", "incubator"}):
                value += 2
        elif family_index == 2:
            if tokens.intersection({"benin", "beninese", "beninois"}):
                value += 5
            if tokens.intersection({"west", "africa", "african"}):
                value += 1
        elif family_index == 3:
            if tokens.intersection(
                {"climate", "climat", "environment", "journalism", "media"}
            ):
                value += 5
            if tokens.intersection({"volunteer", "volunteering", "ambassador"}):
                value += 4
            if tokens.intersection({"job", "jobs", "employment", "recruitment"}):
                value += 3
        elif family_index == 4:
            if tokens.intersection(
                {"hackathon", "competition", "challenge", "contest"}
            ):
                value += 5
            if tokens.intersection(
                {"training", "course", "courses", "formation", "mooc"}
            ):
                value += 4
            if tokens.intersection({"research", "phd", "masters", "scholarship"}):
                value += 2
        return value, -index

    return max(
        range(len(planned_queries)),
        key=lambda index: score(planned_queries[index], index),
    )


def _web_discovery_family_priority(
    family: str, plan: dict[str, Any] | None
) -> int:
    """Score already-enabled source families against the observed search intent."""
    if not plan:
        return 0
    categories = set(plan.get("categories") or [])
    terms = {str(term).casefold() for term in plan.get("query_terms") or []}
    score = 0
    if family == "general_web":
        score += 1
    if family == "benin_west_africa_opportunity_portals":
        score += 4 if plan.get("benin_preference") or plan.get("require_benin_specific_eligibility") else 0
        if categories.intersection({"INTERNSHIP", "BUSINESS_SUPPORT", "COMPETITION", "TENDER"}):
            score += 2
    elif family == "international_organizations_humanitarian":
        if categories.intersection({"INTERNSHIP", "RESEARCH_FUNDING", "OTHER_FUNDING", "SCHOLARSHIP", "FELLOWSHIP"}):
            score += 4
        if terms.intersection({"climate", "climat", "environment", "humanitarian"}):
            score += 2
    elif family == "universities_scholarships_research_training":
        if categories.intersection({"SCHOLARSHIP", "FELLOWSHIP", "TRAINING", "RESEARCH_FUNDING"}):
            score += 4
        if categories.intersection({"HACKATHON", "COMPETITION"}):
            score += 2
    elif family == "african_opportunity_aggregators":
        if categories.intersection({"BUSINESS_SUPPORT", "OTHER_FUNDING", "COMPETITION", "TENDER"}):
            score += 4
    return score


def _prioritize_uncovered_web_families(
    remaining: list[dict[str, Any]],
    *,
    plan: dict[str, Any] | None,
    attempted_families: set[str],
) -> list[dict[str, Any]]:
    """Select the next untried family by intent fit, preserving stable tie order."""
    indexed = list(enumerate(remaining))
    indexed.sort(
        key=lambda pair: (
            -_web_discovery_family_priority(str(pair[1].get("family", "")), plan),
            pair[0],
        )
    )
    return [
        detail for _index, detail in indexed
        if str(detail.get("family", "")) not in attempted_families
    ]


def _build_planned_web_discovery_queries(
    planned_queries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Apply the broad source network to the best Agent-planned variant per family."""
    if not planned_queries:
        return []
    family_sets = [
        _web_discovery_source_families(
            re.sub(r"\s+", " ", entry["query"]).strip()[:260]
        )
        for entry in planned_queries
    ]
    query_details: list[dict[str, Any]] = []
    for family_index in range(MAX_WEB_DISCOVERY_QUERIES):
        plan_index = _preferred_planned_query_index(planned_queries, family_index)
        family, expanded_query = family_sets[plan_index][family_index]
        query_details.append(
            {
                "family": family,
                "query": expanded_query,
                "plan_metadata": planned_queries[plan_index],
            }
        )
    return query_details


def _select_official_page_inspection_candidates(
    ranked_candidates: list[dict[str, Any]],
    plan: dict[str, Any],
    *,
    limit: int = MAX_OFFICIAL_PAGE_INSPECTIONS,
) -> list[dict[str, Any]]:
    """Spend the bounded inspection budget where official facts can close gaps."""
    if limit <= 0:
        return []
    eligible: list[tuple[int, int, dict[str, Any], list[str]]] = []
    for position, candidate in enumerate(ranked_candidates):
        item = candidate.get("item")
        if not isinstance(item, dict):
            continue
        metadata = _metadata(item)
        if (
            metadata.get("_akin_web_search_lead") is not True
            or metadata.get("search_provider") != "tavily-search-v1"
            or metadata.get("official_page_inspection_status")
        ):
            continue
        url = str(item.get("publication_url") or "").strip()
        if not url:
            continue
        reasons: list[str] = []
        # Ranking remains a useful tie-breaker, but must not drown out the
        # evidence-gap and topic-relevance signals used for inspection allocation.
        ranked_score = int(candidate.get("score") or 0)
        score = max(-4, min(8, ranked_score // 10))
        relevance = metadata.get("discovery_relevance")
        if relevance == "RELEVANT":
            score += 12
            reasons.append("strong_topic_match")
        elif relevance == "WEAK":
            score += 5
            reasons.append("weak_topic_match_needs_confirmation")
        elif relevance == "IRRELEVANT":
            score -= 12
            reasons.append("low_topic_relevance")

        existing_fields = {
            str(entry.get("field_path"))
            for entry in metadata.get("official_page_field_statuses", [])
            if isinstance(entry, dict)
        }
        if plan.get("benin_preference") or plan.get("require_benin_specific_eligibility"):
            if "eligibility.countries" not in existing_fields and not metadata.get("geographic_eligibility"):
                score += 10
                reasons.append("benin_eligibility_missing")
        funding_requested = bool(
            plan.get("funding_preference")
            or plan.get("funding_request")
            or plan.get("require_explicit_full_funding")
        )
        if funding_requested:
            if "application.deadline" not in existing_fields and not metadata.get("close_date"):
                score += 4
                reasons.append("deadline_missing")
            funding_assessment = _official_page_field_assessment(
                metadata, "funding.description"
            )
            if funding_assessment is None or str(
                funding_assessment.get("evidence_status") or ""
            ).upper() in {"MISSING", "UNVERIFIED", "CONTRADICTORY"}:
                score += 7
                reasons.append("funding_evidence_gap")
        if not existing_fields:
            score += 3
            reasons.append("official_facts_not_yet_inspected")
        eligible.append((score, -position, item, reasons))

    eligible.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
    selected: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for priority, _position, item, reasons in eligible:
        url = str(item.get("publication_url") or "").strip()
        if url in seen_urls:
            continue
        seen_urls.add(url)
        metadata = _metadata(item)
        metadata["official_page_inspection_priority"] = priority
        metadata["official_page_inspection_reason"] = reasons or ["ranked_candidate"]
        selected.append(item)
        if len(selected) >= max(0, limit):
            break
    return selected


def _is_aware_iso_timestamp(value: Any) -> bool:
    """Accept only parseable timestamps that carry an explicit timezone."""
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _official_page_http_failure_status(status_code: int) -> str:
    """Map upstream HTTP failures to stable, non-sensitive Akin states."""
    if 300 <= status_code < 400:
        return "PAGE_REDIRECTED"
    if status_code == 401:
        return "SERVICE_AUTHENTICATION_FAILED"
    if status_code == 403:
        return "SOURCE_PERMISSION_DENIED"
    if status_code == 404:
        return "PROVIDER_NOT_REGISTERED"
    if status_code == 422:
        return "PAGE_REJECTED"
    if status_code == 429:
        return "RATE_LIMITED"
    if status_code in {408, 425, 500, 502, 503, 504}:
        return "SERVICE_UNAVAILABLE"
    if 400 <= status_code < 500:
        return "INSPECTION_REJECTED"
    return "INSPECTION_FAILED"


def _official_page_url_key(value: Any) -> tuple[str, str, int | None, str, str] | None:
    """Build a strict HTTP page identity, excluding fragments not sent to servers."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = urlsplit(value.strip())
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme.lower() != "https" or not hostname or parsed.username or parsed.password:
        return None
    return (
        parsed.scheme.lower(),
        hostname.casefold().rstrip("."),
        None if port == 443 else port,
        parsed.path or "/",
        parsed.query,
    )


async def _inspect_official_page_leads(
    client: httpx.AsyncClient,
    candidates: list[dict[str, Any]],
) -> tuple[int, int]:
    """Inspect a few allowlisted pages and retain only compact factual metadata.

    Source prose, quotations, page titles/descriptions, requirements and media are
    deliberately excluded from the user-facing result.
    """
    seen_urls: set[str] = set()
    attempted = 0
    inspected = 0
    for item in candidates:
        metadata = _metadata(item)
        if metadata.get("_akin_web_search_lead") is not True:
            continue
        if metadata.get("search_provider") != "tavily-search-v1":
            continue
        url = str(item.get("publication_url") or "").strip()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        if len(seen_urls) > MAX_OFFICIAL_PAGE_INSPECTIONS:
            break

        attempted += 1
        try:
            response = await client.post(
                f"{settings.OPPORTUNITY_AGENT_BASE_URL}/api/v1/official-pages/inspect-for-akin",
                json={"page_url": url},
                headers=opportunity_agent_headers(),
            )
            if response.status_code >= 300:
                metadata["official_page_inspection_status"] = (
                    _official_page_http_failure_status(response.status_code)
                )
                continue
            payload = response.json()
        except httpx.TimeoutException:
            metadata["official_page_inspection_status"] = "SERVICE_UNAVAILABLE"
            logger.info("Akin official page inspection timed out.")
            continue
        except httpx.RequestError:
            metadata["official_page_inspection_status"] = "SERVICE_UNAVAILABLE"
            logger.info("Akin official page inspection transport failed.")
            continue
        except ValueError:
            metadata["official_page_inspection_status"] = "INVALID_RESPONSE"
            logger.info("Akin official page inspection returned invalid JSON.")
            continue

        if not isinstance(payload, dict) or not isinstance(payload.get("fields"), list):
            metadata["official_page_inspection_status"] = "INVALID_RESPONSE"
            continue
        requested_page_key = _official_page_url_key(url)
        returned_page_url = payload.get("page_url")
        provider_source_id = payload.get("provider_source_id")
        try:
            valid_provider_source_id = isinstance(provider_source_id, str) and UUID(
                provider_source_id
            )
        except (ValueError, TypeError, AttributeError):
            valid_provider_source_id = False
        if (
            requested_page_key is None
            or _official_page_url_key(returned_page_url) != requested_page_key
            or not valid_provider_source_id
            or not _is_aware_iso_timestamp(payload.get("fetched_at"))
        ):
            metadata["official_page_inspection_status"] = "INVALID_RESPONSE"
            continue
        if payload.get("storage_allowed") is not True:
            metadata["official_page_inspection_status"] = "STORAGE_NOT_APPROVED"
            metadata["official_page_storage_allowed"] = False
            metadata["official_page_reporting_allowed"] = False
            continue
        metadata["official_page_storage_allowed"] = True
        if payload.get("reporting_allowed") is not True:
            metadata["official_page_inspection_status"] = "REPORTING_NOT_APPROVED"
            metadata["official_page_reporting_allowed"] = False
            metadata["official_page_url"] = str(payload.get("page_url") or url)[:2048]
            metadata["official_page_fetched_at"] = str(payload.get("fetched_at") or "")
            continue
        metadata["official_page_reporting_allowed"] = True

        facts: list[dict[str, Any]] = []
        field_statuses: list[dict[str, str]] = []
        status_by_path: dict[str, str] = {}
        for field in payload["fields"]:
            if not isinstance(field, dict):
                continue
            field_path = str(field.get("field_path") or "")
            if field_path not in _REPORTABLE_OFFICIAL_PAGE_FACT_FIELDS:
                continue
            if field_path in status_by_path:
                metadata["official_page_inspection_status"] = "INVALID_RESPONSE"
                field_statuses = []
                facts = []
                break
            field_status = str(field.get("status") or "").upper()
            if field_status not in {"EXPLICIT", "MISSING", "CONFLICTING"}:
                metadata["official_page_inspection_status"] = "INVALID_RESPONSE"
                field_statuses = []
                facts = []
                break
            status_by_path[field_path] = field_status
            field_statuses.append(
                {
                    "field_path": field_path,
                    "status": field_status,
                    "reason": str(field.get("reason") or ""),
                }
            )
            raw_facts = field.get("facts")
            if not isinstance(raw_facts, list):
                metadata["official_page_inspection_status"] = "INVALID_RESPONSE"
                field_statuses = []
                facts = []
                break
            # The upstream schema may retain conflicting source facts for audit,
            # but none may be promoted as a single confirmed field value.
            if field_status != "EXPLICIT":
                continue
            for fact in raw_facts:
                if not isinstance(fact, dict):
                    continue
                value, source_url = fact.get("value"), fact.get("source_url")
                if not all(
                    isinstance(part, str) and part.strip()
                    for part in (value, source_url)
                ):
                    continue
                if len(source_url) > 2048 or _official_page_url_key(source_url) != requested_page_key:
                    continue
                if not _is_aware_iso_timestamp(fact.get("observed_at")):
                    continue
                locator = fact.get("locator")
                if not isinstance(locator, str) or not locator.strip():
                    continue
                clean_value = value.strip()
                # Defence in depth: do not display source prose even if an upstream
                # regression accidentally places it in the compact funding field.
                if field_path == "funding.description" and not (
                    is_compact_official_funding_value(clean_value)
                ):
                    continue
                if len(clean_value) > 240:
                    continue
                facts.append(
                    {
                        "field_path": field_path,
                        "status": field_status,
                        "value": clean_value,
                        "source_url": source_url[:2048],
                        "observed_at": str(fact.get("observed_at") or ""),
                        "locator": locator[:160],
                    }
                )

        if metadata.get("official_page_inspection_status") == "INVALID_RESPONSE":
            continue
        metadata["official_page_inspection_status"] = "INSPECTED"
        metadata["official_page_url"] = str(payload.get("page_url") or url)[:2048]
        metadata["official_page_fetched_at"] = str(payload.get("fetched_at") or "")
        metadata["official_page_provider_source_id"] = str(
            payload.get("provider_source_id") or ""
        )
        metadata["official_page_facts"] = facts[:40]
        metadata["official_page_field_statuses"] = field_statuses[:20]

        # Reconcile official evidence with existing catalogue values before any
        # promotion. An official page is not automatically newer or more reliable
        # than a distinct catalogue fact; disagreements remain explicit conflicts.
        existing_values = {
            "application.opening_date": _application_open_date(metadata),
            "application.deadline": _application_deadline(metadata),
            "eligibility.countries": metadata.get("geographic_eligibility"),
            "opportunity.organizer": item.get("agency") or metadata.get("official_page_organizer"),
            "opportunity.location": metadata.get("location"),
        }
        explicit_values: dict[str, str] = {}
        source_conflicts: list[dict[str, str]] = []
        for fact in facts:
            field_path = fact["field_path"]
            if fact["status"] != "EXPLICIT" or status_by_path.get(field_path) != "EXPLICIT":
                continue
            value = fact["value"]
            evidence_status = "CONFIRMED"
            existing = existing_values.get(field_path)
            if existing is not None and str(existing).strip():
                old_date = _parse_source_date(existing) if field_path.startswith("application.") else None
                new_date = _parse_source_date(value) if field_path.startswith("application.") else None
                equivalent = (
                    old_date == new_date
                    if old_date is not None and new_date is not None
                    else _normalise(str(existing)) == _normalise(value)
                )
                if not equivalent:
                    evidence_status = "CONTRADICTORY"
                    source_conflicts.append(
                        {
                            "field_path": field_path,
                            "existing_record_value": str(existing)[:240],
                            "official_value": value[:240],
                            "existing_record_source_url": str(
                                item.get("publication_url") or ""
                            )[:2048],
                            "official_source_url": fact["source_url"],
                        }
                    )
            if field_path == "eligibility.countries":
                existing_benin_status = _benin_eligibility_status(metadata)
                official_benin_status = _benin_eligibility_status(
                    {"eligibility_text": f"Eligible countries: {value}"}
                )
                if (
                    existing_benin_status == "EXPLICITLY_RESTRICTED"
                    and official_benin_status == "EXPLICITLY_CONFIRMED"
                ):
                    evidence_status = "CONTRADICTORY"
                    source_conflicts.append(
                        {
                            "field_path": field_path,
                            "existing_record_value": str(
                                metadata.get("eligibility_text") or ""
                            )[:240],
                            "official_value": value[:240],
                            "existing_record_source_url": str(
                                item.get("publication_url") or ""
                            )[:2048],
                            "official_source_url": fact["source_url"],
                        }
                    )
            if field_path == "application.deadline":
                deadline = _parse_source_date(value)
                if deadline is not None and deadline < datetime.now(UTC).date():
                    evidence_status = "STALE"
            fact["evidence_status"] = evidence_status
            if evidence_status == "CONFIRMED":
                explicit_values[field_path] = value

        for field_status in field_statuses:
            matching = [fact for fact in facts if fact["field_path"] == field_status["field_path"]]
            if field_status["status"] == "MISSING":
                field_status["evidence_status"] = "MISSING"
            elif field_status["status"] == "CONFLICTING" or any(
                fact.get("evidence_status") == "CONTRADICTORY" for fact in matching
            ):
                field_status["evidence_status"] = "CONTRADICTORY"
            elif any(fact.get("evidence_status") == "STALE" for fact in matching):
                field_status["evidence_status"] = "STALE"
            elif matching:
                field_status["evidence_status"] = "CONFIRMED"
            else:
                field_status["evidence_status"] = "UNVERIFIED"

        metadata["official_page_facts"] = facts[:40]
        metadata["official_page_field_statuses"] = field_statuses[:20]
        metadata["official_page_source_conflicts"] = source_conflicts[:20]
        if "application.opening_date" in explicit_values:
            metadata["open_date"] = explicit_values["application.opening_date"]
        if "application.deadline" in explicit_values:
            metadata["close_date"] = explicit_values["application.deadline"]
        if "eligibility.countries" in explicit_values:
            metadata["geographic_eligibility"] = explicit_values["eligibility.countries"]
        if "opportunity.organizer" in explicit_values and not item.get("agency"):
            metadata["official_page_organizer"] = explicit_values["opportunity.organizer"]

        inspected += 1
    return attempted, inspected


async def _fetch_multi_source_web_discovery(
    client: httpx.AsyncClient,
    query: str,
    *,
    plan: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], str | None, bool, dict[str, int]]:
    """Run bounded planned searches and merge unverified leads by canonical URL."""
    if not settings.OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID:
        return [], None, False, {}

    planner_queries: list[dict[str, Any]] | None = None
    planning_note: str | None = None
    if plan is not None:
        (
            planner_queries,
            planner_error,
            planning_note,
        ) = await _fetch_agent_search_plan_queries(
            client,
            query,
            plan=plan,
        )
        if planner_error:
            return [], planner_error, False, {}

    if planner_queries is None:
        query_details = [
            {
                "family": family,
                "query": expanded_query,
                "plan_metadata": None,
            }
            for family, expanded_query in _build_web_discovery_queries(query, plan=plan)
        ]
    else:
        query_details = _build_planned_web_discovery_queries(planner_queries)
    if not query_details:
        return [], planning_note, False, {}

    merged: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_titles: list[str] = []
    family_counts: dict[str, int] = {}
    warnings: list[str] = []
    attempted = False
    if planning_note:
        warnings.append(planning_note)

    adaptive_query_enabled = False
    planned_query_hashes = {
        hashlib.sha256(str(detail["query"]).casefold().encode("utf-8")).hexdigest()
        for detail in query_details[:MAX_WEB_DISCOVERY_QUERIES]
    }
    executed_query_hashes: set[str] = set()
    hard_constraints: list[str] = []
    soft_preferences: list[str] = []
    if plan is not None:
        policy = _build_agent_search_plan_payload(query, plan) or {}
        hard_values = policy.get("hard_constraints", [])
        soft_values = policy.get("soft_preferences", [])
        language_offset = 0 if policy.get("primary_language") == "fr" else 1
        if isinstance(hard_values, list):
            hard_constraints = [
                value for value in hard_values[language_offset::2]
                if isinstance(value, str) and value.strip()
            ]
        if isinstance(soft_values, list):
            soft_preferences = [
                value for value in soft_values
                if isinstance(value, str) and value.strip()
            ]

    pending_details = list(query_details[:MAX_WEB_DISCOVERY_QUERIES])
    attempted_families: set[str] = set()
    discovery_iteration = 0
    while pending_details and discovery_iteration < MAX_WEB_DISCOVERY_QUERIES:
        if adaptive_query_enabled:
            pending_details = _prioritize_uncovered_web_families(
                pending_details, plan=plan, attempted_families=attempted_families
            )
        if not pending_details:
            break
        detail = pending_details.pop(0)
        family = detail["family"]
        attempted_families.add(family)
        discovery_iteration += 1
        expanded_query = detail["query"]
        query_adaptation = None
        if adaptive_query_enabled and (hard_constraints or soft_preferences):
            candidate_query = broaden_query_without_relaxing_hard_constraints(
                expanded_query,
                soft_preferences=soft_preferences,
                hard_constraints=hard_constraints,
                max_length=500,
            )
            if candidate_query:
                candidate_hash = hashlib.sha256(
                    candidate_query.casefold().encode("utf-8")
                ).hexdigest()
                if (
                    candidate_hash not in planned_query_hashes
                    and candidate_hash not in executed_query_hashes
                ):
                    expanded_query = candidate_query
                    query_adaptation = "zero_result_soft_preference_broadening"
        query_hash = hashlib.sha256(
            expanded_query.casefold().encode("utf-8")
        ).hexdigest()
        if query_hash in executed_query_hashes:
            continue
        executed_query_hashes.add(query_hash)
        items, warning, search_attempted = await _fetch_web_search_leads(
            client, expanded_query
        )
        attempted = attempted or search_attempted
        if warning:
            warnings.append(f"{family}: {warning}")
            # A provider/auth/quota failure is global; do not spend more calls retrying it.
            break
        relevance_assessments = [
            _assess_web_discovery_relevance(
                item, list(plan.get("query_terms") or []) if plan else []
            )
            for item in items
        ]
        has_strong_relevance = any(
            quality == "RELEVANT" for quality, _score in relevance_assessments
        )
        if items and not has_strong_relevance and any(
            quality in {"WEAK", "IRRELEVANT"}
            for quality, _score in relevance_assessments
        ):
            # Keep weak leads for downstream conservative ranking, but use the
            # remaining planned queries to search beyond this weak result set.
            adaptive_query_enabled = True

        for item, (relevance_quality, relevance_score) in zip(
            items, relevance_assessments, strict=True
        ):
            url = item["publication_url"].split("#", 1)[0].rstrip("/")
            title = str(item.get("title") or "")
            if url in seen_urls or any(
                _web_search_titles_are_near_duplicates(title, existing_title)
                for existing_title in seen_titles
            ):
                continue
            seen_urls.add(url)
            seen_titles.append(title)
            metadata = item["metadata"]
            metadata["_akin_discovery_family"] = family
            metadata["discovery_iteration"] = discovery_iteration
            metadata["discovery_selection_reason"] = (
                "intent_gap_replanning" if discovery_iteration > 1 and adaptive_query_enabled
                else "initial_source_coverage"
            )
            metadata["discovery_query"] = expanded_query
            metadata["discovery_relevance"] = relevance_quality
            metadata["discovery_relevance_score"] = relevance_score
            if query_adaptation:
                metadata["discovery_query_original"] = detail["query"]
                metadata["query_adaptation"] = query_adaptation
            plan_metadata = detail["plan_metadata"]
            if plan_metadata is not None:
                metadata["search_plan_version"] = "search-plan-v1"
                metadata["search_plan_query_id"] = plan_metadata.get("query_id")
                metadata["search_plan_language"] = plan_metadata.get("language")
                metadata["search_plan_category"] = plan_metadata.get("category")
                metadata["search_plan_rationale"] = plan_metadata.get("rationale")
                metadata["search_plan_criteria_refs"] = plan_metadata.get(
                    "criteria_refs", []
                )
            merged.append(item)
            family_counts[family] = family_counts.get(family, 0) + 1
        if not items and search_attempted and not warning:
            # Only a genuine zero-result response may trigger broadening. Provider
            # failures and partial evidence must not be mistaken for query weakness.
            adaptive_query_enabled = True

    warning_text = " ".join(dict.fromkeys(warnings)) or None
    return merged, warning_text, attempted, family_counts


def _build_x_recent_search_query(query: str) -> str:
    """Build one bounded X query from the user's request and opportunity vocabulary."""
    base = re.sub(r"\s+", " ", query).strip()[:300]
    if not base:
        return ""
    opportunity_terms = (
        "(scholarship OR internship OR fellowship OR grant OR hackathon OR "
        "bootcamp OR opportunity OR bourse OR stage)"
    )
    return f"{base} {opportunity_terms}"[:500]


async def _fetch_x_recent_search_leads(
    client: httpx.AsyncClient,
    query: str,
) -> tuple[list[dict[str, Any]], str | None, bool]:
    """Fetch one opt-in X Recent Search query; disabled by default to prevent charges."""
    source_id = settings.OPPORTUNITY_AGENT_X_SEARCH_SOURCE_ID
    if not settings.OPPORTUNITY_AGENT_X_SEARCH_ENABLED or not source_id:
        return [], None, False
    x_query = _build_x_recent_search_query(query)
    if not x_query:
        return [], None, False
    items, warning, attempted = await _fetch_web_search_leads(
        client,
        x_query,
        source_id=source_id,
        expected_provider_id="x-recent-search-v2",
    )
    for item in items:
        metadata = item.setdefault("metadata", {})
        metadata["_akin_discovery_family"] = "x_recent_api"
        metadata["discovery_query"] = x_query
    return items, warning, attempted


def _assistant_summary(
    *,
    plan: dict[str, Any],
    raw_count: int,
    results: list[dict[str, Any]],
    catalog_complete: bool,
    pages_read: int,
    web_search_count: int = 0,
    web_search_warning: str | None = None,
    expired_excluded_count: int = 0,
) -> str:
    """Return a short, user-facing summary without repeating unavailable fields."""
    specific_target = plan.get("specific_program_target")
    if not isinstance(specific_target, str) or not specific_target.strip():
        specific_target = None

    catalog_count = sum(
        item.get("source_verification_status") == "CATALOG_SOURCE_CLASSIFICATION"
        for item in results
    )
    web_count = sum(
        item.get("source_verification_status") == "WEB_LINK_ONLY" for item in results
    )
    inspected_count = sum(
        item.get("source_verification_status") == "OFFICIAL_PAGE_INSPECTED"
        for item in results
    )

    if results:
        if specific_target:
            summary = (
                f"J’ai trouvé {len(results)} piste(s) liée(s) à « {specific_target} »."
            )
        else:
            summary = f"J’ai retenu {len(results)} piste(s) pertinente(s)."

        source_parts: list[str] = []
        if catalog_count:
            source_parts.append(f"{catalog_count} fiche(s) du catalogue")
        if inspected_count:
            source_parts.append(f"{inspected_count} page(s) fournisseur consultée(s)")
        if web_count:
            source_parts.append(f"{web_count} lien(s) Web")
        if source_parts:
            summary += " Sources : " + " et ".join(source_parts) + "."
        if inspected_count:
            summary += " Les faits relevés sont rattachés à leur source officielle."
        if web_count:
            summary += (
                " Les autres liens Web restent à vérifier sur leur page d’origine."
            )
        elif any(
            item.get("international_individual_eligibility") == "NOT_STATED"
            or item.get("benin_specific_eligibility") == "NOT_STATED"
            for item in results
        ):
            summary += " Certaines conditions ne sont pas précisées par la source."
    elif specific_target:
        summary = (
            f"Je n’ai trouvé aucune annonce correspondant précisément à "
            f"« {specific_target} » dans les sources consultées."
        )
    elif plan.get("require_explicit_international_eligibility"):
        summary = (
            "Aucune piste ne confirme explicitement les critères d’éligibilité "
            "dans les informations consultées."
        )
    else:
        summary = "Je n’ai pas trouvé de piste suffisamment pertinente dans les sources consultées."

    if web_search_warning:
        summary += " La recherche Web a rencontré une difficulté."
    if expired_excluded_count:
        summary += f" {expired_excluded_count} annonce(s) clôturée(s) ont été écartées."
    if not catalog_complete:
        summary += " Le catalogue n’a été parcouru qu’en partie."
    return summary


def _is_akin_capabilities_question(message: str) -> bool:
    """Recognize questions about Akin itself before opportunity planning."""
    normalized = _normalise(message)
    patterns = (
        r"\bqui es[- ]tu\b",
        r"\bpresent(?:e)?[- ]toi\b",
        r"\bque peux[- ]tu faire\b",
        r"\bce que tu peux faire\b",
        r"\btes capacites\b",
        r"\bton role\b",
        r"\bcomment peux[- ]tu m aider\b",
        r"\btypes? de taches\b",
        r"\btes limites\b",
        r"\bfonctionnalites (?:actuelles|disponibles)\b",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _akin_capabilities_response() -> str:
    return (
        "Bonjour ! Je suis Akin, l’assistant d’EventLink.\n\n"
        "Aujourd’hui, je peux :\n"
        "• comprendre tes demandes formulées naturellement en français ;\n"
        "• rechercher des opportunités dans le catalogue officiel actuellement connecté, "
        "principalement Grants.gov ;\n"
        "• compléter cette recherche par des pistes Web lorsque la source est autorisée ;\n"
        "• classer les résultats et présenter les dates, publics, financements, conditions "
        "et liens que les sources renseignent ;\n"
        "• expliquer ce qui est confirmé, inconnu ou contradictoire et conserver le fil "
        "de nos conversations.\n\n"
        "Mes limites actuelles :\n"
        "• le catalogue n’est pas encore une couverture exhaustive des opportunités "
        "du Bénin, d’Afrique et du monde ;\n"
        "• une piste issue du Web n’est pas une annonce vérifiée : il faut contrôler "
        "la page officielle ;\n"
        "• je ne peux pas inventer une éligibilité, une date ou un montant absent ;\n"
        "• je ne peux pas déposer une candidature ni contacter un organisme à ta place ;\n"
        "• la veille persistante, les recommandations entièrement personnalisées et "
        "les notifications de suivi ne sont pas encore pleinement disponibles.\n\n"
        "Tu peux donc me demander de chercher, comparer et expliquer des opportunités. "
        "Je te signalerai clairement ce que j’ai réellement vérifié et ce qui reste à confirmer."
    )


def _evaluate_reasoning_execution(reasoning_plan: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Translate concrete execution steps into observations for the replanner."""
    step_by_id = {str(step.get("id")): step for step in steps}
    task_step_ids = {
        "catalog_discovery": "catalog",
        "catalog_qualification": "filter",
        "web_discovery": "web_search",
        "x_discovery": "web_search",
        "edx_discovery": "edx_course_catalog",
        "official_verification": "official_page_inspection",
        "synthesis": "prepare",
    }
    observations: list[TaskObservation] = []
    for task in reasoning_plan.get("tasks", []):
        task_id = str(task.get("id") or "")
        step = step_by_id.get(task_step_ids.get(task_id, ""))
        if step is None:
            observations.append(
                TaskObservation(
                    task_id=task_id,
                    status="skipped",
                    detail=(
                        "Aucune étape d'exécution indépendante n'est actuellement "
                        "raccordée à cette tâche du plan."
                    ),
                )
            )
            continue
        raw_status = str(step.get("status") or "").lower()
        detail = str(step.get("detail") or "Statut issu de la trace d'exécution.")
        status = "success" if raw_status == "completed" else (
            "partial" if raw_status in {"warning", "partial"} else "failure"
        )
        if task_id == "catalog_discovery" and "indisponible" in detail.lower():
            status = "failure"
        elif raw_status == "completed" and "parcours partiel" in detail.lower():
            status = "partial"
        observations.append(
            TaskObservation(
                task_id=task_id,
                status=status,
                detail=detail,
                evidence_count=(
                    int(step.get("evidence_count", 0))
                    if isinstance(step.get("evidence_count", 0), int)
                    else 0
                ),
                retry_count=(
                    int(step.get("retry_count", 0))
                    if isinstance(step.get("retry_count", 0), int)
                    else 0
                ),
            )
        )
    return evaluate_observations(observations)


async def execute_instruction(message: str) -> dict[str, Any]:
    """Run Akin's constrained planner and evidence-aware catalog retrieval."""
    started = datetime.now(UTC)
    execution_id = str(uuid4())
    planner_warning = None
    web_search_family_counts: dict[str, int] = {}

    if _is_akin_capabilities_question(message):
        completed = datetime.now(UTC)
        return {
            "id": execution_id,
            "status": "completed",
            "intent": "ASK_ABOUT_AKIN",
            "planning_mode": "deterministic_capabilities",
            "planner_prompt_version": "akin-capabilities-v1",
            "started_at": started.isoformat(),
            "completed_at": completed.isoformat(),
            "steps": [
                {
                    "id": "understand",
                    "title": "Comprendre ta question",
                    "detail": "Tu demandes une présentation des capacités et des limites d’Akin.",
                    "tool": None,
                    "status": "completed",
                },
                {
                    "id": "capabilities",
                    "title": "Présenter Akin",
                    "detail": "Réponse fondée sur les fonctionnalités actuellement intégrées.",
                    "tool": None,
                    "status": "completed",
                },
            ],
            "tools_used": [],
            "result_count": 0,
            "assistant_message": _akin_capabilities_response(),
            "results": [],
            "result_summary": {"capabilities_overview": True},
            "animation_state": "speaking",
        }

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
    specific_program_target = _extract_specific_program_target(message)
    if specific_program_target:
        plan["specific_program_target"] = specific_program_target
        normalized_message = _normalise(message)
        if re.search(
            r"\b(?:ecole d.?ete|summer school|ecole estivale)\b", normalized_message
        ):
            categories = list(plan.get("categories") or [])
            if "TRAINING" not in categories:
                categories.append("TRAINING")
            plan["categories"] = categories
    reasoning_plan = build_reasoning_plan(
        intent=plan["intent"],
        categories=plan.get("categories") or [],
        web_search_enabled=bool(settings.OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID),
        x_search_enabled=bool(
            settings.OPPORTUNITY_AGENT_X_SEARCH_ENABLED
            and settings.OPPORTUNITY_AGENT_X_SEARCH_SOURCE_ID
        ),
        edx_discovery_enabled=bool(settings.OPPORTUNITY_AGENT_EDX_DISCOVERY_ENABLED),
        official_inspection_enabled=bool(
            settings.OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED
        ),
        model_task_ids=plan.get("reasoning_task_ids"),
        compare_requested=bool(plan.get("compare")),
        explicit_eligibility_requested=bool(
            plan.get("require_explicit_international_eligibility")
            or plan.get("require_explicit_student_target")
        ),
        full_funding_requested=bool(plan.get("require_explicit_full_funding")),
    )
    selected_tools = set(reasoning_plan["tools_selected"])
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
        request_timeout = settings.OPPORTUNITY_AGENT_TIMEOUT_SECONDS
        x_search_enabled = "x_recent_search.search" in selected_tools
        edx_discovery_enabled = "edx.course_catalog.discover" in selected_tools
        if settings.OPPORTUNITY_AGENT_WEB_SEARCH_SOURCE_ID or x_search_enabled:
            # Search providers need headroom for governance preflight and normalization.
            request_timeout = max(request_timeout, 15.0)
        if edx_discovery_enabled:
            request_timeout = max(request_timeout, 20.0)
        async with httpx.AsyncClient(
            timeout=request_timeout,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            catalog_warning: str | None = None
            catalog_retry_count = 0
            try:
                raw_items, catalog_complete, pages_read, next_offset = await _fetch_catalog(
                    client
                )
            except RuntimeError as exc:
                cause = exc.__cause__
                retryable_transport_failure = isinstance(
                    cause, (httpx.TimeoutException, httpx.ConnectError)
                )
                if retryable_transport_failure:
                    # The catalog endpoint is an idempotent GET: allow one transport-only retry.
                    catalog_retry_count = 1
                    try:
                        raw_items, catalog_complete, pages_read, next_offset = await _fetch_catalog(
                            client
                        )
                    except RuntimeError as retry_exc:
                        raw_items, catalog_complete, pages_read, next_offset = [], False, 0, 0
                        catalog_warning = str(retry_exc) or "Le catalogue est indisponible."
                else:
                    raw_items, catalog_complete, pages_read, next_offset = [], False, 0, 0
                    catalog_warning = str(exc) or "Le catalogue est indisponible."
                if catalog_warning:
                    logger.warning("Akin catalog unavailable; trying enabled fallback sources")
            search_step_configured = (
                "web_search.search" in selected_tools
                or "x_recent_search.search" in selected_tools
            )
            web_search_step: dict[str, Any] | None = None
            if search_step_configured:
                web_search_step = {
                    "id": "web_search",
                    "title": "Explorer plusieurs familles de sources",
                    "detail": (
                        "Recherche Web indexée et, lorsque le budget est activé, recherche "
                        "directe sur X ; les pistes restent non vérifiées."
                    ),
                    "tool": "web_search.search",
                    "status": "running",
                }
                steps.append(web_search_step)
            (
                web_search_items,
                web_search_warning,
                web_search_attempted,
                web_search_family_counts,
            ) = (
                await _fetch_multi_source_web_discovery(client, message, plan=plan)
                if "web_search.search" in selected_tools
                else ([], None, False, {})
            )

            (
                x_search_items,
                x_search_warning,
                x_search_attempted,
            ) = (
                await _fetch_x_recent_search_leads(client, message)
                if x_search_enabled
                else ([], None, False)
            )
            (
                edx_items,
                edx_warning,
                edx_discovery_attempted,
                edx_discovery_truncated,
            ) = (
                await _fetch_edx_courses_on_demand(client, plan)
                if edx_discovery_enabled
                else ([], None, False, False)
            )
            if edx_items:
                known_catalog_ids = {
                    str(
                        item.get("source_item_id")
                        or item.get("external_id")
                        or item.get("publication_url")
                    )
                    for item in raw_items
                }
                for item in edx_items:
                    identity = str(
                        item.get("source_item_id")
                        or item.get("external_id")
                        or item.get("publication_url")
                    )
                    if identity not in known_catalog_ids:
                        known_catalog_ids.add(identity)
                        raw_items.append(item)
            if edx_discovery_attempted:
                steps.append(
                    {
                        "id": "edx_course_catalog",
                        "title": "Consulter le catalogue edX à la demande",
                        "detail": (
                            f"{len(edx_items)} cours edX reçu(s) dans le catalogue autorisé."
                            if not edx_warning
                            else edx_warning
                        ),
                        "tool": "edx.course_catalog.discover",
                        "status": "warning" if edx_warning else "completed",
                    }
                )
            if x_search_items:
                known_urls = {item["publication_url"] for item in web_search_items}
                for item in x_search_items:
                    if item["publication_url"] not in known_urls:
                        known_urls.add(item["publication_url"])
                        web_search_items.append(item)
                web_search_family_counts["x_recent_api"] = len(x_search_items)
            web_search_attempted = web_search_attempted or x_search_attempted
            warnings = [
                warning for warning in (web_search_warning, x_search_warning) if warning
            ]
            web_search_warning = " ".join(dict.fromkeys(warnings)) or None
            if web_search_step is not None:
                web_search_step["evidence_count"] = len(web_search_items)
                web_search_step["status"] = "warning" if web_search_warning else "completed"
                web_search_step["detail"] = (
                    f"{len(web_search_items)} piste(s) reçue(s), non vérifiées."
                    if not web_search_warning
                    else web_search_warning
                )
            combined_items = raw_items + web_search_items
            ranked = _rank_catalog(combined_items, plan)
            inspection_candidates = _select_official_page_inspection_candidates(
                ranked, plan, limit=MAX_OFFICIAL_PAGE_INSPECTIONS
            )
            inspection_attempted, official_pages_inspected = (0, 0)
            if "official_page.inspect" in selected_tools:
                (
                    inspection_attempted,
                    official_pages_inspected,
                ) = await _inspect_official_page_leads(client, inspection_candidates)
            if inspection_attempted:
                steps.append(
                    {
                        "id": "official_page_inspection",
                        "title": "Consulter les pages officielles autorisées",
                        "detail": (
                            f"{official_pages_inspected} page(s) consultée(s) et analysée(s) "
                            f"sur {inspection_attempted} tentative(s)."
                        ),
                        "tool": "official_page.inspect",
                        "status": (
                            "completed"
                            if official_pages_inspected == inspection_attempted
                            else "warning"
                        ),
                    }
                )
    except RuntimeError:
        raise
    except Exception as exc:
        logger.warning("Akin catalog tool failed: %s", type(exc).__name__)
        raise RuntimeError("Le catalogue d’opportunités est indisponible.") from exc

    steps[1]["status"] = (
        "warning" if catalog_warning or not catalog_complete else "completed"
    )
    steps[1]["evidence_count"] = len(raw_items)
    steps[1]["retry_count"] = catalog_retry_count
    steps[1]["detail"] = (
        catalog_warning
        if catalog_warning
        else (
            f"{len(raw_items)} annonce(s) chargée(s) sur {pages_read} page(s). "
            + ("Parcours complet." if catalog_complete else "Parcours partiel.")
            + (" Une reprise réseau a réussi." if catalog_retry_count else "")
        )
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

    combined_items = raw_items + web_search_items
    expired_excluded_count = sum(
        _application_status(item) == "CLOSED" for item in combined_items
    )
    results = [_result_item(candidate, plan) for candidate in ranked]
    filter_step = next(step for step in steps if step["id"] == "filter")
    filter_step["status"] = "completed"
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
        web_search_count=len(web_search_items),
        web_search_warning=web_search_warning,
        expired_excluded_count=expired_excluded_count,
    )
    if catalog_warning:
        assistant_message = (
            "Le catalogue principal n’a pas répondu ; j’ai poursuivi uniquement avec "
            "les sources secondaires autorisées. " + assistant_message
        )
    non_opportunity_resource_count = sum(
        _metadata(item).get("_akin_directory_resource") is True
        or _metadata(item).get("_akin_news_article") is True
        for item in web_search_items
    )
    if non_opportunity_resource_count:
        assistant_message += (
            f" {non_opportunity_resource_count} page(s) d'annuaire, de ressources générales "
            "ou d'actualité ont été écartées des fiches individuelles."
        )
    if edx_discovery_attempted:
        if edx_warning:
            assistant_message += f" {edx_warning}"
        elif edx_items:
            assistant_message += (
                f" Le catalogue edX a été consulté à ta demande : "
                f"{len(edx_items)} cours reçu(s) depuis le catalogue autorisé."
            )
        else:
            assistant_message += (
                " Le catalogue edX a été consulté à ta demande, mais aucun cours "
                "correspondant n'a été trouvé dans le catalogue autorisé."
            )
    if planner_warning:
        assistant_message = f"{planner_warning} {assistant_message}"

    catalog_result_items = [
        item
        for item in results
        if item.get("source_verification_status") == "CATALOG_SOURCE_CLASSIFICATION"
    ]
    eligibility_breakdown = {
        "explicitly_allowed": sum(
            item["international_individual_eligibility"] == "EXPLICITLY_ALLOWED"
            for item in catalog_result_items
        ),
        "not_stated": sum(
            item["international_individual_eligibility"] == "NOT_STATED"
            for item in catalog_result_items
        ),
        "conflicting": sum(
            item["international_individual_eligibility"] == "CONFLICTING_SIGNALS"
            for item in catalog_result_items
        ),
        "explicitly_restricted": sum(
            item["international_individual_eligibility"] == "EXPLICITLY_RESTRICTED"
            for item in catalog_result_items
        ),
    }

    benin_eligibility_breakdown = {
        status.lower(): sum(
            item.get("benin_specific_eligibility") == status
            for item in catalog_result_items
        )
        for status in (
            "EXPLICITLY_CONFIRMED",
            "EXPLICITLY_RESTRICTED",
            "CONFLICTING_SIGNALS",
            "NOT_STATED",
        )
    }
    individual_application_breakdown = {
        status.lower(): sum(
            item.get("individual_application_eligibility") == status
            for item in catalog_result_items
        )
        for status in ("EXPLICITLY_CONFIRMED", "EXPLICITLY_RESTRICTED", "NOT_STATED")
    }
    student_target_breakdown = {
        "explicitly_confirmed": sum(
            item.get("student_target_eligibility") == "EXPLICITLY_CONFIRMED"
            for item in catalog_result_items
        ),
        "not_stated": sum(
            item.get("student_target_eligibility") == "NOT_STATED"
            for item in catalog_result_items
        ),
    }
    funding_breakdown = {
        coverage.lower(): sum(
            item.get("funding_coverage") == coverage for item in catalog_result_items
        )
        for coverage in (
            "FULLY_FUNDED_EXPLICIT",
            "PARTIAL_FUNDING_EXPLICIT",
            "AWARD_AMOUNT_PUBLISHED",
            "COST_SHARING_REQUIRED",
            "NOT_SPECIFIED",
            "NO_COST_SHARING_REPORTED",
        )
    }

    displayed_web_search_count = sum(
        _metadata(candidate["item"]).get("_akin_web_search_lead") is True
        for candidate in ranked
    )
    displayed_catalog_count = len(ranked) - displayed_web_search_count
    catalog_source_names = {
        _catalog_source_display_name(candidate["item"])
        for candidate in ranked
        if _metadata(candidate["item"]).get("_akin_web_search_lead") is not True
    }
    displayed_sources = sorted(catalog_source_names)
    if displayed_web_search_count:
        displayed_sources.append("Web search")

    replanning = _evaluate_reasoning_execution(reasoning_plan, steps)

    return {
        "id": execution_id,
        "status": "completed" if catalog_complete else "partial",
        "intent": plan["intent"],
        "planning_mode": plan.get("planning_mode", "rules"),
        "planner_prompt_version": plan.get("planner_prompt_version", RULES_VERSION),
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
        "steps": steps,
        "reasoning_plan": reasoning_plan,
        "execution_evaluation": replanning,
        "tools_used": [
            "opportunity_catalog.list",
            *(["edx.course_catalog.discover"] if edx_discovery_attempted else []),
            *(["web_search.search"] if web_search_attempted else []),
            *(["official_page.inspect"] if inspection_attempted else []),
            "opportunity_catalog.filter",
        ],
        "result_count": len(results),
        "assistant_message": assistant_message,
        "results": results,
        "result_summary": {
            "catalog_count": len(raw_items),
            "web_search_count": len(web_search_items),
            "x_search_count": sum(
                item.get("metadata", {}).get("search_provider") == "x-recent-search-v2"
                for item in web_search_items
            ),
            "x_search_enabled": bool(
                settings.OPPORTUNITY_AGENT_X_SEARCH_ENABLED
                and settings.OPPORTUNITY_AGENT_X_SEARCH_SOURCE_ID
            ),
            "edx_discovery_attempted": edx_discovery_attempted,
            "edx_courses_received": len(edx_items),
            "edx_discovery_truncated": edx_discovery_truncated,
            "edx_discovery_warning": edx_warning,
            "web_search_displayed_count": displayed_web_search_count,
            "web_link_only_count": sum(
                _metadata(candidate["item"]).get("source_use_mode") == "LINK_ONLY"
                for candidate in ranked
            ),
            "web_directory_resource_count": sum(
                _metadata(item).get("_akin_directory_resource") is True
                for item in web_search_items
            ),
            "web_news_article_count": sum(
                _metadata(item).get("_akin_news_article") is True
                for item in web_search_items
            ),
            "web_non_opportunity_resource_count": non_opportunity_resource_count,
            "web_search_family_counts": web_search_family_counts,
            "catalog_displayed_count": displayed_catalog_count,
            "web_search_warning": web_search_warning,
            "candidate_count": len(combined_items),
            "expired_excluded_count": expired_excluded_count,
            "deadline_not_specified_count": sum(
                not item.get("close_date")
                and item.get("application_status") != "CONTINUOUS_APPLICATIONS"
                for item in catalog_result_items
            ),
            "web_deadline_not_examined_count": displayed_web_search_count,
            "continuous_applications_count": sum(
                item.get("application_status") == "CONTINUOUS_APPLICATIONS"
                for item in results
            ),
            "upcoming_applications_count": sum(
                item.get("application_status") == "UPCOMING" for item in results
            ),
            "old_publication_count": sum(
                item.get("publication_freshness")
                == "OLD_PUBLICATION_STATUS_UNCONFIRMED"
                for item in catalog_result_items
            ),
            "catalog_complete": catalog_complete,
            "catalog_warning": catalog_warning,
            "catalog_retry_count": catalog_retry_count,
            "pages_read": pages_read,
            "next_offset": next_offset,
            "matched_count": len(results),
            "eligibility_breakdown": eligibility_breakdown,
            "benin_eligibility_breakdown": benin_eligibility_breakdown,
            "individual_application_breakdown": individual_application_breakdown,
            "student_target_breakdown": student_target_breakdown,
            "funding_breakdown": funding_breakdown,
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
                "free_training_preference": plan.get("free_training_preference", False),
                "require_explicit_full_funding": plan["require_explicit_full_funding"],
                "require_individual_applicant": plan.get(
                    "require_individual_applicant", False
                ),
                "require_benin_specific_eligibility": plan.get(
                    "require_benin_specific_eligibility", False
                ),
                "benin_preference": plan.get("benin_preference", False),
                "user_study_level": plan.get("user_study_level"),
                "query_terms": plan["query_terms"],
            },
            "source": " + ".join(displayed_sources) if displayed_sources else None,
            "planner_warning": planner_warning,
        },
        "animation_state": "success" if results else "speaking",
    }


__all__ = ["execute_instruction", "plan_instruction"]
