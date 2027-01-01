"""Compare saved catalogue classifications with independently sourced official-page facts."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.services.catalog_opportunity_history import (
    collect_catalog_opportunities_from_history,
)
from app.services.official_page_history import (
    collect_official_evidence_from_history,
    official_page_urls_match,
)

_COMPARISON_CUES = re.compile(
    r"\b(?:compare|comparaison|comparatif|comparative|confronte|confronter|"
    r"mettre en regard|fais un tableau|tableau comparatif)\b"
)
_OFFICIAL_EVIDENCE_CUES = re.compile(
    r"\b(?:preuve|preuves|officiel|officielle|officiels|officielles|"
    r"page officielle|source officielle|sources officielles|verification|"
    r"verifications|verifie|verifier|confirmer|confirmation)\b"
)
_NEW_SEARCH_CUES = re.compile(
    r"\b(?:trouve|chercher|cherche|recherche|liste|autres|nouvelle|nouveau|"
    r"similaires|decouvre|decouvrir)\b"
)
_FIELD_LABELS = {
    "opportunity.organizer": "Organisme",
    "application.opening_date": "Ouverture des candidatures",
    "application.deadline": "Date limite",
    "application.url": "Lien de candidature",
    "eligibility.countries": "Pays éligibles",
    "opportunity.study_level": "Niveau d’études",
    "opportunity.location": "Lieu",
    "opportunity.duration": "Durée",
    "opportunity.program_start_date": "Début du programme",
    "opportunity.program_end_date": "Fin du programme",
    "opportunity.cohort_dates": "Dates de cohorte",
    "opportunity.dates": "Dates communiquées",
    "eligibility.age": "Âge",
    "funding.description": "Financement et avantages",
}
_CATALOGUE_ELIGIBILITY_LABELS = {
    "EXPLICITLY_ALLOWED": "Admissibilité explicitement permise",
    "EXPLICITLY_RESTRICTED": "Restriction explicite indiquée",
    "EXPLICITLY_CONFIRMED": "Admissibilité explicitement confirmée",
    "NOT_STATED": "Admissibilité non précisée dans la classification conservée",
    "CONFLICTING_SIGNALS": "Indices contradictoires à vérifier",
}
_CATALOGUE_FUNDING_LABELS = {
    "FULLY_FUNDED_EXPLICIT": "Prise en charge intégrale explicitement annoncée",
    "PARTIAL_FUNDING_EXPLICIT": "Prise en charge partielle explicitement annoncée",
    "AWARD_AMOUNT_PUBLISHED": "Montant publié ; couverture intégrale non démontrée",
    "COST_SHARING_REQUIRED": "Participation financière requise selon la classification",
    "NO_COST_SHARING_REPORTED": "Aucun cofinancement signalé ; couverture totale non démontrée",
    "NOT_SPECIFIED": "Financement non précisé dans la classification conservée",
}
_CATALOGUE_EVIDENCE_LABELS = {
    "CONFIRMED": "confirmé selon la classification catalogue",
    "MISSING": "preuve non précisée dans le catalogue",
    "CONTRADICTORY": "contradictoire selon le catalogue",
    "UNVERIFIED": "non vérifié dans le catalogue",
    "STALE": "signalé comme ancien dans le catalogue",
}
_EVIDENCE_LABELS = {
    "CONFIRMED": "confirmée selon le contrôle conservé",
    "CONTRADICTORY": "contradictoire selon le contrôle conservé",
    "STALE": "signalée comme ancienne",
    "MISSING": "non relevée sur la page contrôlée",
    "UNVERIFIED": "non vérifiée",
}


def _date_label(value: object) -> str:
    if not isinstance(value, str):
        return "date non enregistrée"
    try:
        return datetime.fromisoformat(value).date().isoformat()
    except ValueError:
        return "date non enregistrée"


def _age_note(value: str) -> str:
    try:
        age = (datetime.now(UTC) - datetime.fromisoformat(value).astimezone(UTC)).days
    except ValueError:
        return ""
    return " · contrôle ancien : nouvelle vérification recommandée" if age > 30 else ""


def _catalogue_classification(record: dict[str, Any]) -> list[str]:
    details: list[str] = []
    for key, label in (
        ("benin_specific_eligibility", "Admissibilité béninoise classifiée"),
        (
            "international_individual_eligibility",
            "Admissibilité internationale classifiée",
        ),
        ("individual_application_eligibility", "Candidature individuelle classifiée"),
        ("student_target_eligibility", "Public étudiant classifié"),
        ("funding_coverage", "Couverture du financement classifiée"),
    ):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            status_key = {
                "benin_specific_eligibility": "benin_eligibility_evidence_status",
                "international_individual_eligibility": "international_eligibility_evidence_status",
                "individual_application_eligibility": "individual_application_evidence_status",
                "student_target_eligibility": "student_target_evidence_status",
                "funding_coverage": "funding_evidence_status",
            }[key]
            labels = (
                _CATALOGUE_FUNDING_LABELS
                if key == "funding_coverage"
                else _CATALOGUE_ELIGIBILITY_LABELS
            )
            display_value = labels.get(value, "Valeur de classification non reconnue")
            evidence = record.get(status_key)
            evidence_label = _CATALOGUE_EVIDENCE_LABELS.get(evidence)
            suffix = f" · preuve : {evidence_label}" if evidence_label else ""
            details.append(f"- {label} : {display_value}{suffix}")
    if isinstance(record.get("close_date"), str):
        details.append(
            f"- Date limite enregistrée au catalogue : {record['close_date']}"
        )
    if isinstance(record.get("application_status_label"), str):
        details.append(
            f"- État des candidatures selon le catalogue : {record['application_status_label']}"
        )
    if isinstance(record.get("funding_benefits"), list) and record["funding_benefits"]:
        details.append(
            "- Avantages normalisés dans le catalogue : "
            + ", ".join(str(item) for item in record["funding_benefits"][:10])
        )
    return details


def _render_official_record(record: dict[str, Any]) -> list[str]:
    fetched_at = str(record["fetched_at"])
    lines = [
        f"Contrôle officiel du {_date_label(fetched_at)}{_age_note(fetched_at)}.",
        f"Page contrôlée : {record['page_url']}",
    ]
    facts = record.get("facts", [])
    statuses = record.get("field_statuses", [])
    seen_paths: set[str] = set()
    for fact in facts[:20]:
        path = fact.get("field_path")
        if not isinstance(path, str) or path not in _FIELD_LABELS:
            continue
        seen_paths.add(path)
        evidence = _EVIDENCE_LABELS.get(
            str(fact.get("evidence_status") or "UNVERIFIED"), "non vérifiée"
        )
        lines.append(f"- {_FIELD_LABELS[path]} : {fact['value']} · {evidence}.")
    for field in statuses[:20]:
        path = field.get("field_path")
        if not isinstance(path, str) or path in seen_paths or path not in _FIELD_LABELS:
            continue
        status = field.get("status")
        evidence = _EVIDENCE_LABELS.get(
            str(field.get("evidence_status") or "UNVERIFIED"), "non vérifiée"
        )
        if status == "MISSING":
            lines.append(
                f"- {_FIELD_LABELS[path]} : non précisé sur la page contrôlée."
            )
        elif status == "CONFLICTING":
            lines.append(
                f"- {_FIELD_LABELS[path]} : informations contradictoires sur la page contrôlée."
            )
        elif status == "EXPLICIT":
            lines.append(
                f"- {_FIELD_LABELS[path]} : champ relevé, valeur non conservée ({evidence})."
            )
    return lines


def build_conversation_opportunity_evidence_comparison(
    message: str, executions: object
) -> dict[str, Any] | None:
    """Compare saved snapshots without merging or upgrading their evidence provenance."""
    normalized = message.casefold()
    if (
        not _COMPARISON_CUES.search(normalized)
        or not _OFFICIAL_EVIDENCE_CUES.search(normalized)
        or _NEW_SEARCH_CUES.search(normalized)
    ):
        return None

    catalogue = collect_catalog_opportunities_from_history(executions, limit=5)
    official = collect_official_evidence_from_history(executions, limit=3)
    if not catalogue and not official:
        return None

    catalogue_by_id = {item["source_item_id"]: item for item in catalogue}
    linked_by_id: dict[str, list[dict[str, Any]]] = {}
    independent_official: list[dict[str, Any]] = []
    for source in official:
        reference = source.get("catalogue_reference")
        reference_id = (
            reference.get("source_item_id") if isinstance(reference, dict) else None
        )
        candidate = (
            catalogue_by_id.get(reference_id) if isinstance(reference_id, str) else None
        )
        exact_link = (
            candidate is not None
            and isinstance(reference, dict)
            and official_page_urls_match(
                source.get("page_url"), candidate.get("publication_url")
            )
            and official_page_urls_match(
                reference.get("publication_url"), candidate.get("publication_url")
            )
        )
        if exact_link and candidate is not None:
            linked_by_id.setdefault(str(reference_id), []).append(source)
        else:
            independent_official.append(source)

    lines = [
        "Rapprochement des instantanés catalogue et des contrôles de pages officielles conservés dans cette conversation.",
        "Aucune nouvelle recherche ni vérification en direct n’a été effectuée. Les deux niveaux de preuve restent distincts : un contrôle officiel ne modifie pas automatiquement la classification du catalogue.",
    ]
    if not catalogue:
        lines.append(
            "\nAucune fiche catalogue classifiée n’a été retrouvée dans la mémoire disponible."
        )
    for index, item in enumerate(catalogue, start=1):
        observed = str(item["observed_at"])
        lines.append(
            f"\nFiche catalogue {index} — {item['title']} (examinée le {_date_label(observed)}{_age_note(observed)})."
        )
        lines.append(f"Source de publication : {item['publication_url']}")
        classification = _catalogue_classification(item)
        if classification:
            lines.extend(classification)
        else:
            lines.append(
                "- Aucun des critères de classification ciblés n’était présent dans l’instantané conservé."
            )
        linked = linked_by_id.get(item["source_item_id"], [])
        if linked:
            lines.append(
                "Preuves de page officielle rattachées par URL de publication identique :"
            )
            for source in linked:
                lines.extend(f"  {line}" for line in _render_official_record(source))
        else:
            lines.append(
                "Aucun contrôle officiel conservé n’est relié à cette fiche par une URL identique."
            )

    if independent_official:
        lines.append(
            "\nContrôles officiels indépendants — aucune fiche catalogue correspondante n’a pu être établie avec certitude :"
        )
        for index, source in enumerate(independent_official, start=1):
            lines.append(f"\nSource officielle indépendante {index} :")
            lines.extend(_render_official_record(source))
            lines.append(
                "Cette source n’est attribuée à aucune fiche catalogue dans cette comparaison."
            )

    if len(catalogue) < 2:
        lines.append(
            "\nUne comparaison entre plusieurs fiches catalogue nécessiterait au moins deux instantanés classifiés ; le rapprochement ci-dessus porte uniquement sur les éléments effectivement conservés."
        )
    lines.append(
        "\nLecture prudente : les éléments absents de la mémoire ne prouvent ni admissibilité ni inéligibilité. Les différences entre classifications et faits publiés doivent être examinées séparément ; aucune contradiction n’est déclarée sur la seule base de champs non équivalents, et aucun classement de gagnant n’est calculé."
    )
    now = datetime.now(UTC).isoformat()
    linked_count = sum(len(items) for items in linked_by_id.values())
    return {
        "id": str(uuid4()),
        "status": "completed",
        "intent": "COMPARE_CATALOG_AND_OFFICIAL_EVIDENCE",
        "planning_mode": "conversation_catalog_official_evidence_comparison",
        "planner_prompt_version": "akin-catalog-official-evidence-comparison-v1",
        "started_at": now,
        "completed_at": now,
        "steps": [
            {
                "id": "conversation_catalog_official_evidence_comparison",
                "title": "Rapprocher les fiches et preuves conservées",
                "detail": f"{len(catalogue)} fiche(s) catalogue, {len(official)} contrôle(s) officiel(s), {linked_count} lien(s) confirmé(s) par URL identique.",
                "tool": "conversation.catalog_and_official_page_memory",
                "status": "completed",
                "evidence_count": len(catalogue) + len(official),
            }
        ],
        "tools_used": ["conversation.catalog_and_official_page_memory"],
        "result_count": 0,
        "assistant_message": "\n".join(lines),
        "results": [],
        "result_summary": {
            "conversation_memory_used": True,
            "catalog_opportunities_compared": len(catalogue),
            "official_evidence_sources_reused": len(official),
            "official_evidence_catalogue_links": linked_count,
            "independent_official_evidence_sources": len(independent_official),
            "new_search_performed": False,
        },
        "animation_state": "speaking",
    }


__all__ = ["build_conversation_opportunity_evidence_comparison"]
