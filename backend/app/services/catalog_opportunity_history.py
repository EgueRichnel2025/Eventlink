"""Compact, allowlisted conversation memory for classified catalogue opportunities."""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

_APPLICATION_STATUS_LABELS = {
    "CLOSED": "Candidatures clôturées selon les informations de la source",
    "UPCOMING": "Candidatures pas encore ouvertes selon les dates de la source",
    "CONTINUOUS_APPLICATIONS": "Candidatures continues confirmées par la source",
    "OPEN_UNTIL_DATE": "Date limite non dépassée communiquée ; ouverture actuelle à confirmer",
    "DEADLINE_NOT_SPECIFIED": "Date limite non précisée par la source",
}
_ALLOWED_APPLICATION_STATUSES = frozenset(_APPLICATION_STATUS_LABELS)
_ALLOWED_FRESHNESS = frozenset(
    {
        "RECENT_PUBLICATION",
        "OLD_PUBLICATION_STATUS_UNCONFIRMED",
        "OLD_PUBLICATION_WITH_APPLICATION_STATUS",
        "PUBLICATION_DATE_UNKNOWN",
    }
)
_ALLOWED_ELIGIBILITY = frozenset(
    {
        "EXPLICITLY_ALLOWED",
        "EXPLICITLY_RESTRICTED",
        "EXPLICITLY_CONFIRMED",
        "NOT_STATED",
        "CONFLICTING_SIGNALS",
    }
)
_ALLOWED_EVIDENCE = frozenset(
    {"CONFIRMED", "MISSING", "CONTRADICTORY", "UNVERIFIED", "STALE"}
)
_ALLOWED_FUNDING = frozenset(
    {
        "FULLY_FUNDED_EXPLICIT",
        "PARTIAL_FUNDING_EXPLICIT",
        "AWARD_AMOUNT_PUBLISHED",
        "COST_SHARING_REQUIRED",
        "NO_COST_SHARING_REPORTED",
        "NOT_SPECIFIED",
    }
)
_ALLOWED_MATCH = frozenset({"STRONG", "POTENTIAL"})
_ALLOWED_CONFIDENCE = frozenset({"HIGH", "MEDIUM", "LOW"})
_TEXT_FIELDS = {
    "external_id": 160,
    "title": 180,
    "agency": 120,
    "employer": 120,
    "location": 120,
    "geographic_eligibility": 160,
    "contract_type": 100,
    "experience": 100,
    "published_at": 64,
    "source_updated_at": 64,
    "open_date": 64,
    "close_date": 64,
    "program_start_date": 64,
    "program_end_date": 64,
    "cohort_label": 100,
    "provider": 60,
    "course_level": 80,
    "opportunity_type": 60,
    "target_audience": 80,
    "student_relevance": 60,
    "salary_currency": 12,
    "salary_period": 24,
    "study_level": 60,
    "level_compatibility": 60,
}
_LIST_FIELDS = {
    "education_levels": 8,
    "professional_fields": 10,
    "audience_segments": 10,
    "applicant_types": 10,
    "course_languages": 8,
}
_BENEFIT_ALIASES = {
    "Tuition support": (
        "tuition",
        "tuition support",
        "school fee",
        "frais de scolarite",
    ),
    "Accommodation": (
        "accommodation",
        "accommodation support",
        "housing",
        "housing support",
        "hebergement",
        "logement",
    ),
    "Travel support": (
        "travel",
        "travel support",
        "flight",
        "transport",
        "voyage",
        "deplacement",
    ),
    "Insurance": ("insurance", "insurance support", "assurance"),
    "Stipend": (
        "stipend",
        "stipend support",
        "allowance",
        "bourse mensuelle",
        "allocation",
    ),
    "Meals": ("meal", "meals", "food", "repas", "restauration"),
    "Research costs": (
        "research cost",
        "research costs",
        "research expenses",
        "frais de recherche",
    ),
    "Relocation": ("relocation", "relocation support", "installation"),
}
_BENEFIT_DISPLAY_LABELS = {
    "Tuition support": "Frais de scolarité",
    "Accommodation": "Hébergement",
    "Travel support": "Transport",
    "Insurance": "Assurance",
    "Stipend": "Allocation",
    "Meals": "Repas",
    "Research costs": "Frais de recherche",
    "Relocation": "Installation",
}
_ELIGIBILITY_LABELS = {
    "EXPLICITLY_ALLOWED": "Admissibilité explicitement permise",
    "EXPLICITLY_RESTRICTED": "Restriction explicite indiquée",
    "EXPLICITLY_CONFIRMED": "Admissibilité explicitement confirmée",
    "NOT_STATED": "Non précisée dans les informations examinées",
    "CONFLICTING_SIGNALS": "Indices contradictoires à vérifier",
}
_EVIDENCE_LABELS = {
    "CONFIRMED": "confirmé",
    "MISSING": "non précisé",
    "CONTRADICTORY": "contradictoire",
    "UNVERIFIED": "non vérifié",
    "STALE": "signalé comme ancien",
}
_AUDIENCE_LABELS = {
    "INDIVIDUALS": "Particuliers",
    "ORGANIZATIONS": "Organisations",
    "BUSINESSES": "Entreprises",
    "STUDENTS": "Étudiants",
    "RESEARCHERS": "Chercheurs",
    "HIGHER_EDUCATION_INSTITUTIONS": "Établissements d’enseignement supérieur",
}
_STUDY_LEVEL_LABELS = {
    "HIGH_SCHOOL": "Enseignement secondaire",
    "EARLY_UNDERGRADUATE": "Début de premier cycle",
    "UNDERGRADUATE": "Premier cycle universitaire",
    "GRADUATE": "Deuxième cycle universitaire",
    "POSTGRADUATE": "Postgraduate",
    "DOCTORATE": "Doctorat",
}
_FOLLOW_UP_CUES = re.compile(
    r"^\s*(?:et|alors)\b|\b(?:pour cette|pour celui|pour celle|dans ce cas|"
    r"qu'en est il|qu'en est-il|rappelle|rappeler|tu as dit|tu avais trouve|"
    r"cette bourse|ce programme|cette offre|cet appel|celle ci|celui ci|"
    r"la meme|l'offre|cette opportunite)\b"
)
_NEW_SEARCH_CUES = re.compile(
    r"\b(?:trouve|chercher|cherche|recherche|liste|autres|nouvelle|nouveau|"
    r"similaires|opportunites|annonces)\b"
)


def _normalise(value: str) -> str:
    text = unicodedata.normalize("NFD", value.casefold())
    return "".join(char for char in text if unicodedata.category(char) != "Mn")


def _valid_https_url(value: object) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        return False
    try:
        parsed = urlsplit(value.strip())
        _ = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme.lower() == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and not any(ord(char) < 32 for char in value)
    )


def _valid_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        return False
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _bounded_text(value: object, max_length: int) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if (
        not cleaned
        or len(cleaned) > max_length
        or any(ord(char) < 32 for char in cleaned)
    ):
        return None
    return cleaned


def _bounded_list(value: object, limit: int) -> list[str]:
    if not isinstance(value, list):
        return []
    collected: list[str] = []
    for item in value[:limit]:
        text = _bounded_text(item, 80)
        if text is not None and text not in collected:
            collected.append(text)
    return collected


def project_catalog_opportunity_for_history(
    result: object, *, observed_at: object
) -> dict[str, Any] | None:
    """Project one classified catalogue result to a bounded, non-prose snapshot."""
    if not isinstance(result, dict):
        return None
    source_item_id = result.get("source_item_id")
    if (
        result.get("source_verification_status") != "CATALOG_SOURCE_CLASSIFICATION"
        or not isinstance(source_item_id, str)
        or not source_item_id.strip()
        or source_item_id.startswith("web-search:")
        or len(source_item_id) > 256
        or any(ord(char) < 32 for char in source_item_id)
        or not _valid_https_url(result.get("publication_url"))
        or not _valid_timestamp(observed_at)
    ):
        return None
    title = _bounded_text(result.get("title"), _TEXT_FIELDS["title"])
    if title is None:
        return None

    snapshot: dict[str, Any] = {
        "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
        "source_item_id": source_item_id.strip(),
        "title": title,
        "publication_url": result["publication_url"].strip(),
        "observed_at": str(observed_at).strip(),
    }
    for field, max_length in _TEXT_FIELDS.items():
        if field in {"title", "attribution"}:
            continue
        value = _bounded_text(result.get(field), max_length)
        if value is not None:
            snapshot[field] = value
    for field, limit in _LIST_FIELDS.items():
        values = _bounded_list(result.get(field), limit)
        if values:
            snapshot[field] = values
    raw_benefits = result.get("funding_benefits")
    if isinstance(raw_benefits, list):
        benefits: list[str] = []
        for raw_benefit in raw_benefits[:20]:
            text = _bounded_text(raw_benefit, 120)
            if text is None:
                continue
            normalized = _normalise(text)
            for label, aliases in _BENEFIT_ALIASES.items():
                if normalized in aliases and label not in benefits:
                    benefits.append(label)
        if benefits:
            snapshot["funding_benefits"] = benefits[:10]

    application_status = str(result.get("application_status") or "").upper()
    if application_status in _ALLOWED_APPLICATION_STATUSES:
        snapshot["application_status"] = application_status
        snapshot["application_status_label"] = _APPLICATION_STATUS_LABELS[
            application_status
        ]
    freshness = str(result.get("publication_freshness") or "").upper()
    if freshness in _ALLOWED_FRESHNESS:
        snapshot["publication_freshness"] = freshness
    for field in (
        "international_individual_eligibility",
        "benin_specific_eligibility",
        "individual_application_eligibility",
        "student_target_eligibility",
    ):
        value = str(result.get(field) or "").upper()
        if value in _ALLOWED_ELIGIBILITY:
            snapshot[field] = value
    for field in (
        "international_eligibility_evidence_status",
        "benin_eligibility_evidence_status",
        "individual_application_evidence_status",
        "student_target_evidence_status",
        "funding_evidence_status",
    ):
        value = str(result.get(field) or "").upper()
        if value in _ALLOWED_EVIDENCE:
            snapshot[field] = value
    funding = str(result.get("funding_coverage") or "").upper()
    if funding in _ALLOWED_FUNDING:
        snapshot["funding_coverage"] = funding
    confidence = str(result.get("confidence") or "").upper()
    if confidence in _ALLOWED_CONFIDENCE:
        snapshot["confidence"] = confidence
    match_level = str(result.get("match_level") or "").upper()
    if match_level in _ALLOWED_MATCH:
        snapshot["match_level"] = match_level
    score = result.get("student_relevance_score")
    if isinstance(score, int) and not isinstance(score, bool) and 0 <= score <= 100:
        snapshot["student_relevance_score"] = score

    for field in ("award_floor", "award_ceiling", "salary_min", "salary_max"):
        value = result.get(field)
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and 0 <= value <= 10**12
        ):
            snapshot[field] = value
    if result.get("has_free_audit_track") is True:
        snapshot["has_free_audit_track"] = True
    if result.get("has_audit_track") is True:
        snapshot["has_audit_track"] = True
    if result.get("has_paid_or_verified_track") is True:
        snapshot["has_paid_or_verified_track"] = True
    for field in ("application_url",):
        if _valid_https_url(result.get(field)):
            snapshot[field] = result[field].strip()
    return snapshot


def collect_catalog_opportunities_from_history(
    executions: object, *, limit: int = 5
) -> list[dict[str, Any]]:
    """Return recent allowlisted snapshots only; ignore legacy raw catalogue results."""
    if not isinstance(executions, list) or limit < 1:
        return []
    collected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for execution in reversed(executions):
        if not isinstance(execution, dict):
            continue
        entries = execution.get("catalog_opportunity_memory")
        if not isinstance(entries, list):
            continue
        for entry in reversed(entries):
            snapshot = project_catalog_opportunity_for_history(
                entry,
                observed_at=entry.get("observed_at")
                if isinstance(entry, dict)
                else None,
            )
            if snapshot is None:
                continue
            identity = snapshot["source_item_id"]
            if identity in seen:
                continue
            seen.add(identity)
            collected.append(snapshot)
            if len(collected) >= limit:
                return collected
    return collected


def build_catalog_opportunity_follow_up(
    message: str, executions: object
) -> dict[str, Any] | None:
    """Answer narrow questions from previously saved classified catalogue snapshots."""
    normalized = _normalise(message)
    if not _FOLLOW_UP_CUES.search(normalized) or _NEW_SEARCH_CUES.search(normalized):
        return None
    records = collect_catalog_opportunities_from_history(executions)
    if not records:
        return None

    topic_cues = {
        "date limite": ("date limite", "deadline", "echeance", "cloture"),
        "ouverture": ("ouverture", "commence", "debut des candidatures"),
        "logement": ("logement", "hebergement", "accommodation", "housing"),
        "transport": ("transport", "deplacement", "voyage"),
        "restauration": ("restauration", "repas", "nourriture"),
        "rémunération": ("salaire", "remuneration", "pay", "salary", "wage"),
        "dates du programme": (
            "dates du programme",
            "debut du programme",
            "fin du programme",
            "cohorte",
        ),
        "niveau d’études": ("niveau d'etudes", "niveau scolaire", "diplome"),
        "financement": (
            "financement",
            "finance",
            "montant",
            "frais",
            "bourse",
            "allocation",
        ),
        "béninois": ("benin", "beninois", "beninoise", "nationalite"),
        "international": ("international", "etranger", "etrangere", "pays"),
        "étudiants": ("etudiant", "etudiante", "etudiants", "eleves"),
        "candidature individuelle": ("individuel", "individuelle", "personne seule"),
        "lieu": ("lieu", "ville", "localisation"),
        "domaine": ("domaine", "secteur", "discipline", "specialite"),
        "candidature": (
            "postuler",
            "candidature",
            "inscription",
            "lien pour candidater",
        ),
        "langue": ("langue", "anglais", "francais", "langues"),
        "durée": ("duree", "longtemps", "combien de temps", "mois", "semaines"),
    }
    topic = next(
        (
            label
            for label, cues in topic_cues.items()
            if any(cue in normalized for cue in cues)
        ),
        None,
    )
    if topic is None:
        return None

    def add(lines: list[str], label: str, value: object) -> None:
        if isinstance(value, str) and value.strip():
            lines.append(f"- {label} : {value.strip()}")
        elif isinstance(value, list) and value:
            lines.append(f"- {label} : {', '.join(str(item) for item in value)}")

    def add_mapped(
        lines: list[str], label: str, value: object, labels: dict[str, str]
    ) -> None:
        if isinstance(value, str) and value in labels:
            add(lines, label, labels[value])

    def format_amount(value: object) -> str:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return "non précisé"
        if isinstance(value, float) and not value.is_integer():
            return f"{value:,.2f}".rstrip("0").rstrip(".")
        return f"{value:,.0f}"

    lines = [
        "J’ai retrouvé une ou plusieurs fiches du catalogue déjà examinées dans cette conversation. Les éléments ci-dessous sont un instantané à la date indiquée, pas une nouvelle vérification."
    ]
    for index, record in enumerate(records, start=1):
        observed = datetime.fromisoformat(record["observed_at"])
        age_days = (datetime.now(UTC) - observed.astimezone(UTC)).days
        lines.append(
            f"\nFiche {index} — {record['title']} (examinée le {observed.date().isoformat()})."
        )
        if age_days > 30:
            lines.append(
                "- Attention : cette observation date de plus de 30 jours ; le statut actuel doit être revérifié."
            )
        if record.get("publication_freshness", "").startswith("OLD_"):
            lines.append(
                "- La publication était déjà signalée comme ancienne lors de cet examen."
            )

        before = len(lines)
        if topic == "date limite":
            add(lines, "Date limite enregistrée", record.get("close_date"))
            add(lines, "Statut enregistré", record.get("application_status_label"))
            if not record.get("close_date"):
                lines.append(
                    "- Aucune date limite n’était enregistrée dans cette fiche."
                )
        elif topic == "ouverture":
            add(lines, "Date d’ouverture enregistrée", record.get("open_date"))
            add(lines, "Statut enregistré", record.get("application_status_label"))
            if not record.get("open_date"):
                lines.append(
                    "- Aucune date d’ouverture n’était enregistrée dans cette fiche."
                )
        elif topic == "rémunération":
            minimum = record.get("salary_min")
            maximum = record.get("salary_max")
            amount = f"{format_amount(minimum)} – {format_amount(maximum)}"
            currency = record.get("salary_currency")
            period = record.get("salary_period")
            if currency:
                amount += f" {currency}"
            if period:
                amount += f" / {period}"
            if minimum is not None or maximum is not None:
                add(lines, "Rémunération enregistrée", amount)
            else:
                lines.append(
                    "- Aucun montant de rémunération n’était enregistré dans la fiche."
                )
        elif topic == "dates du programme":
            add(lines, "Début", record.get("program_start_date"))
            add(lines, "Fin", record.get("program_end_date"))
            add(lines, "Cohorte", record.get("cohort_label"))
        elif topic == "niveau d’études":
            education = [
                _STUDY_LEVEL_LABELS.get(item, item)
                for item in record.get("education_levels", [])
            ]
            add(lines, "Niveaux d’études", education)
            add_mapped(
                lines,
                "Niveau classifié",
                record.get("study_level"),
                _STUDY_LEVEL_LABELS,
            )
        elif topic == "financement":
            funding_labels = {
                "FULLY_FUNDED_EXPLICIT": "Prise en charge intégrale explicitement annoncée",
                "PARTIAL_FUNDING_EXPLICIT": "Prise en charge partielle explicitement annoncée",
                "AWARD_AMOUNT_PUBLISHED": "Montant d’aide publié ; prise en charge intégrale non démontrée",
                "COST_SHARING_REQUIRED": "Participation financière requise selon la classification",
                "NO_COST_SHARING_REPORTED": "Aucun cofinancement signalé ; couverture totale non démontrée",
                "NOT_SPECIFIED": "Financement non précisé",
            }
            add(
                lines,
                "Financement",
                funding_labels.get(
                    record.get("funding_coverage"), "Financement non classifié"
                ),
            )
            benefits = [
                _BENEFIT_DISPLAY_LABELS.get(item, item)
                for item in record.get("funding_benefits", [])
            ]
            add(lines, "Avantages recensés", benefits)
            if (
                record.get("award_floor") is not None
                or record.get("award_ceiling") is not None
            ):
                add(
                    lines,
                    "Fourchette de montant",
                    f"{format_amount(record.get('award_floor'))} – {format_amount(record.get('award_ceiling'))}",
                )
            add_mapped(
                lines,
                "État de preuve",
                record.get("funding_evidence_status"),
                _EVIDENCE_LABELS,
            )
        elif topic in {"logement", "transport", "restauration"}:
            benefit_label = {
                "logement": "Accommodation",
                "transport": "Travel support",
                "restauration": "Meals",
            }[topic]
            benefits = record.get("funding_benefits", [])
            if benefit_label in benefits:
                add(
                    lines,
                    "Avantages enregistrés",
                    [_BENEFIT_DISPLAY_LABELS[benefit_label]],
                )
            else:
                lines.append(
                    f"- Aucun avantage relatif au {topic} n’était recensé dans la fiche sauvegardée."
                )
        elif topic == "béninois":
            add_mapped(
                lines,
                "Admissibilité spécifique au Bénin",
                record.get("benin_specific_eligibility"),
                _ELIGIBILITY_LABELS,
            )
            add_mapped(
                lines,
                "État de preuve",
                record.get("benin_eligibility_evidence_status"),
                _EVIDENCE_LABELS,
            )
        elif topic == "international":
            add_mapped(
                lines,
                "Éligibilité internationale",
                record.get("international_individual_eligibility"),
                _ELIGIBILITY_LABELS,
            )
            add(
                lines,
                "Zone géographique publiée",
                record.get("geographic_eligibility"),
            )
            add_mapped(
                lines,
                "État de preuve",
                record.get("international_eligibility_evidence_status"),
                _EVIDENCE_LABELS,
            )
        elif topic == "étudiants":
            add_mapped(
                lines, "Public cible", record.get("target_audience"), _AUDIENCE_LABELS
            )
            segments = [
                _AUDIENCE_LABELS.get(item, item)
                for item in record.get("audience_segments", [])
            ]
            add(lines, "Segments", segments)
            add_mapped(
                lines,
                "Admissibilité des étudiants",
                record.get("student_target_eligibility"),
                _ELIGIBILITY_LABELS,
            )
            add(lines, "Pertinence étudiante", record.get("student_relevance"))
        elif topic == "candidature individuelle":
            add_mapped(
                lines,
                "Admissibilité individuelle",
                record.get("individual_application_eligibility"),
                _ELIGIBILITY_LABELS,
            )
            add(lines, "Types de candidats", record.get("applicant_types"))
        elif topic == "lieu":
            add(lines, "Lieu", record.get("location"))
            add(
                lines, "Zone géographique publiée", record.get("geographic_eligibility")
            )
        elif topic == "domaine":
            add(lines, "Domaines", record.get("professional_fields"))
            add(lines, "Niveaux d’études", record.get("education_levels"))
        elif topic == "candidature":
            add(lines, "Lien de candidature", record.get("application_url"))
            add(lines, "Statut enregistré", record.get("application_status_label"))
        elif topic == "langue":
            add(
                lines,
                "Langues de formation enregistrées",
                record.get("course_languages"),
            )
        elif topic == "durée":
            add(lines, "Début", record.get("program_start_date"))
            add(lines, "Fin", record.get("program_end_date"))
            lines.append(
                "- La durée exacte n’était pas enregistrée comme un champ distinct."
            )
        if len(lines) == before:
            lines.append(
                "- Aucun détail correspondant à cette question n’était conservé dans la fiche."
            )
        lines.append(f"Source catalogue : {record['publication_url']}")

    now = datetime.now(UTC).isoformat()
    return {
        "id": str(uuid4()),
        "status": "completed",
        "intent": "REFERENCE_PRIOR_CATALOG_OPPORTUNITY",
        "planning_mode": "conversation_catalog_memory",
        "planner_prompt_version": "akin-catalog-memory-v1",
        "started_at": now,
        "completed_at": now,
        "steps": [
            {
                "id": "conversation_catalog_memory",
                "title": "Retrouver les fiches du catalogue conservées",
                "detail": f"{len(records)} fiche(s) classifiée(s) retrouvée(s), sans nouvelle recherche.",
                "tool": "conversation.catalog_opportunity_memory",
                "status": "completed",
                "evidence_count": len(records),
            }
        ],
        "tools_used": ["conversation.catalog_opportunity_memory"],
        "result_count": 0,
        "assistant_message": "\n".join(lines),
        "results": [],
        "result_summary": {
            "conversation_memory_used": True,
            "catalog_opportunities_reused": len(records),
            "new_search_performed": False,
        },
        "animation_state": "speaking",
    }


_COMPARISON_CUES = re.compile(
    r"\b(?:compare|comparer|comparaison|comparatif|comparative|diff[eé]rences?|"
    r"laquelle|lequel|meilleure?|mieux|avantages?|versus)\b"
)
_COMPARISON_REFERENCES = re.compile(
    r"\b(?:ces|celles|ceux|les opportunites|les fiches|les bourses|les offres|"
    r"les programmes|des opportunites|des fiches|des bourses|des offres|"
    r"des programmes|entre elles|entre eux|entre ces|parmi celles|compare-les|"
    r"compare les|tableau comparatif)\b"
)


def build_catalog_opportunity_comparison(
    message: str, executions: object
) -> dict[str, Any] | None:
    """Compare up to five already saved catalogue snapshots without re-searching."""
    normalized = _normalise(message)
    comparison_new_search_cues = re.compile(
        r"\b(?:trouve|chercher|cherche|recherche|liste|autres|nouvelle|nouveau|similaires)\b"
    )
    if (
        not _COMPARISON_CUES.search(normalized)
        or not _COMPARISON_REFERENCES.search(normalized)
        or comparison_new_search_cues.search(normalized)
    ):
        return None
    records = collect_catalog_opportunities_from_history(executions, limit=5)
    if not records:
        return None

    def value(
        record: dict[str, Any],
        key: str,
        *,
        missing: str = "Non enregistré dans la fiche conservée.",
    ) -> str:
        candidate = record.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
        return missing

    def mapped(record: dict[str, Any], key: str, labels: dict[str, str]) -> str:
        candidate = record.get(key)
        if isinstance(candidate, str) and candidate in labels:
            return labels[candidate]
        return "Non enregistré dans la fiche conservée."

    def amount(record: dict[str, Any], lower: str, upper: str) -> str | None:
        low, high = record.get(lower), record.get(upper)
        if low is None and high is None:
            return None
        return f"{_format_catalog_amount(low)} – {_format_catalog_amount(high)}"

    rows: list[tuple[str, Any]] = [
        (
            "Date limite et état des candidatures",
            lambda item: (
                " · ".join(
                    part
                    for part in (
                        value(item, "close_date"),
                        value(item, "application_status_label"),
                    )
                    if part != "Non enregistré dans la fiche conservée."
                )
                or "Non enregistré dans la fiche conservée."
            ),
        ),
        (
            "Admissibilité des candidats béninois",
            lambda item: (
                mapped(item, "benin_specific_eligibility", _ELIGIBILITY_LABELS)
                + (
                    f" · preuve : {_EVIDENCE_LABELS[item['benin_eligibility_evidence_status']]}"
                    if item.get("benin_eligibility_evidence_status") in _EVIDENCE_LABELS
                    else ""
                )
            ),
        ),
        (
            "Éligibilité internationale",
            lambda item: (
                mapped(
                    item, "international_individual_eligibility", _ELIGIBILITY_LABELS
                )
                + (
                    f" · preuve : {_EVIDENCE_LABELS[item['international_eligibility_evidence_status']]}"
                    if item.get("international_eligibility_evidence_status")
                    in _EVIDENCE_LABELS
                    else ""
                )
            ),
        ),
        (
            "Financement classifié",
            lambda item: {
                "FULLY_FUNDED_EXPLICIT": "Prise en charge intégrale explicitement annoncée",
                "PARTIAL_FUNDING_EXPLICIT": "Prise en charge partielle explicitement annoncée",
                "AWARD_AMOUNT_PUBLISHED": "Montant publié ; couverture intégrale non démontrée",
                "COST_SHARING_REQUIRED": "Participation financière requise selon la classification",
                "NO_COST_SHARING_REPORTED": "Aucun cofinancement signalé ; couverture totale non démontrée",
                "NOT_SPECIFIED": "Financement non précisé",
            }.get(
                item.get("funding_coverage"), "Non enregistré dans la fiche conservée."
            ),
        ),
        (
            "Montant d'aide publié",
            lambda item: (
                amount(item, "award_floor", "award_ceiling")
                or "Aucun montant enregistré dans cette fiche."
            ),
        ),
        (
            "Niveau de preuve du financement",
            lambda item: mapped(item, "funding_evidence_status", _EVIDENCE_LABELS),
        ),
        (
            "Avantages recensés",
            lambda item: (
                ", ".join(
                    _BENEFIT_DISPLAY_LABELS.get(benefit, benefit)
                    for benefit in item.get("funding_benefits", [])
                )
                or "Aucun avantage normalisé enregistré dans cette fiche."
            ),
        ),
        (
            "Public étudiant",
            lambda item: (
                mapped(item, "student_target_eligibility", _ELIGIBILITY_LABELS)
                + (
                    f" · public : {', '.join(_AUDIENCE_LABELS.get(segment, segment) for segment in item.get('audience_segments', []))}"
                    if item.get("audience_segments")
                    else ""
                )
            ),
        ),
        (
            "Lieu et zone géographique",
            lambda item: (
                " · ".join(
                    part
                    for part in (
                        value(item, "location"),
                        value(item, "geographic_eligibility"),
                    )
                    if part != "Non enregistré dans la fiche conservée."
                )
                or "Non enregistré dans la fiche conservée."
            ),
        ),
        (
            "Domaines",
            lambda item: (
                ", ".join(item.get("professional_fields", []))
                or "Non enregistrés dans la fiche conservée."
            ),
        ),
        (
            "Niveaux d'études",
            lambda item: (
                ", ".join(
                    _STUDY_LEVEL_LABELS.get(level, level)
                    for level in item.get("education_levels", [])
                )
                or "Non enregistrés dans la fiche conservée."
            ),
        ),
        (
            "Lien de candidature",
            lambda item: value(item, "application_url"),
        ),
    ]

    if len(records) < 2:
        record = records[0]
        observed = datetime.fromisoformat(record["observed_at"])
        now = datetime.now(UTC).isoformat()
        return {
            "id": str(uuid4()),
            "status": "completed",
            "intent": "COMPARE_PRIOR_CATALOG_OPPORTUNITIES",
            "planning_mode": "conversation_catalog_comparison",
            "planner_prompt_version": "akin-catalog-comparison-v1",
            "started_at": now,
            "completed_at": now,
            "steps": [
                {
                    "id": "conversation_catalog_comparison",
                    "title": "Vérifier les fiches disponibles pour comparaison",
                    "detail": "Une seule fiche classifiée a été retrouvée ; une deuxième fiche est nécessaire pour établir une comparaison.",
                    "tool": "conversation.catalog_opportunity_memory",
                    "status": "completed",
                    "evidence_count": 1,
                }
            ],
            "tools_used": ["conversation.catalog_opportunity_memory"],
            "result_count": 0,
            "assistant_message": (
                "Je n’ai retrouvé qu’une seule fiche catalogue dans cette conversation : "
                f"{record['title']} (examinée le {observed.date().isoformat()}). "
                "Il me faut au moins une deuxième fiche conservée pour comparer leurs critères. "
                f"Source : {record['publication_url']}"
            ),
            "results": [],
            "result_summary": {
                "conversation_memory_used": True,
                "catalog_opportunities_compared": 0,
                "catalog_opportunities_available": 1,
                "comparison_criteria_count": 0,
                "new_search_performed": False,
            },
            "animation_state": "speaking",
        }

    lines = [
        f"Comparaison de {len(records)} fiches du catalogue déjà examinées dans cette conversation.",
        "Cette comparaison utilise uniquement les instantanés conservés. Elle ne vérifie pas à nouveau les annonces et ne désigne pas automatiquement une meilleure option.",
    ]
    for index, record in enumerate(records, start=1):
        observed = datetime.fromisoformat(record["observed_at"])
        age_days = (datetime.now(UTC) - observed.astimezone(UTC)).days
        note = (
            " · observation ancienne : revérification recommandée"
            if age_days > 30
            or str(record.get("publication_freshness", "")).startswith("OLD_")
            else ""
        )
        lines.append(
            f"\nFiche {index} : {record['title']} — examinée le {observed.date().isoformat()}{note}"
        )
        lines.append(f"Source : {record['publication_url']}")

    for label, render in rows:
        lines.append(f"\n{label}")
        for index, record in enumerate(records, start=1):
            lines.append(f"- Fiche {index} — {record['title']} : {render(record)}")

    lines.append(
        "\nÀ retenir : les mentions « non enregistré » signifient que le champ n'était pas présent dans l'instantané conservé ; elles ne prouvent ni admissibilité ni inéligibilité. Les différences doivent être interprétées selon tes priorités et confirmées auprès des sources avant toute candidature."
    )
    now = datetime.now(UTC).isoformat()
    return {
        "id": str(uuid4()),
        "status": "completed",
        "intent": "COMPARE_PRIOR_CATALOG_OPPORTUNITIES",
        "planning_mode": "conversation_catalog_comparison",
        "planner_prompt_version": "akin-catalog-comparison-v1",
        "started_at": now,
        "completed_at": now,
        "steps": [
            {
                "id": "conversation_catalog_comparison",
                "title": "Comparer les fiches catalogue conservées",
                "detail": f"{len(records)} fiche(s) comparée(s), sans nouvelle recherche.",
                "tool": "conversation.catalog_opportunity_memory",
                "status": "completed",
                "evidence_count": len(records),
            }
        ],
        "tools_used": ["conversation.catalog_opportunity_memory"],
        "result_count": 0,
        "assistant_message": "\n".join(lines),
        "results": [],
        "result_summary": {
            "conversation_memory_used": True,
            "catalog_opportunities_compared": len(records),
            "comparison_criteria_count": len(rows),
            "new_search_performed": False,
        },
        "animation_state": "speaking",
    }


def _format_catalog_amount(value: object) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "non précisé"
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{value:,.0f}"


__all__ = [
    "build_catalog_opportunity_comparison",
    "build_catalog_opportunity_follow_up",
    "collect_catalog_opportunities_from_history",
    "project_catalog_opportunity_for_history",
]
