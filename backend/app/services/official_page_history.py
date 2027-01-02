"""Governance-bounded projection of approved official-page facts for chat history."""

import re
import unicodedata
from datetime import UTC, datetime
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from app.services.official_funding_evidence import is_compact_official_funding_value

_REPORTABLE_HISTORY_FIELDS = frozenset(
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
_ALLOWED_FIELD_STATUSES = frozenset({"EXPLICIT", "MISSING", "CONFLICTING"})
_ALLOWED_EVIDENCE_STATUSES = frozenset(
    {"CONFIRMED", "CONTRADICTORY", "STALE", "MISSING", "UNVERIFIED"}
)


def _page_identity(value: object) -> tuple[str, str, int | None, str, str] | None:
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value.strip())
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme.lower() != "https"
        or any(ord(char) < 32 for char in value)
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        return None
    return (
        "https",
        hostname.casefold().rstrip("."),
        None if port == 443 else port,
        parsed.path or "/",
        parsed.query,
    )


def official_page_urls_match(left: object, right: object) -> bool:
    """Match only identical HTTPS page identities (host case/default port/fragment normalized)."""
    left_identity = _page_identity(left)
    return left_identity is not None and left_identity == _page_identity(right)


def _aware_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        return False
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def project_official_page_evidence_for_history(
    result: object, *, catalogue_reference: object = None
) -> dict | None:
    """Retain only facts whose source has approved both storage and reporting.

    The returned record deliberately excludes the transient search title, excerpt,
    search URL, ranking signals, applicant-facing summary and source-page prose.
    """
    if not isinstance(result, dict):
        return None
    source_item_id = result.get("source_item_id")
    if not isinstance(source_item_id, str) or not source_item_id.startswith(
        "web-search:"
    ):
        return None
    if result.get("official_page_inspection_status") != "INSPECTED":
        return None
    if (
        result.get("official_page_storage_allowed") is not True
        or result.get("official_page_reporting_allowed") is not True
    ):
        return None

    provider_source_id = result.get("official_page_provider_source_id")
    try:
        provider_source_id = str(UUID(str(provider_source_id)))
    except (ValueError, TypeError, AttributeError):
        return None
    page_url = result.get("official_page_url")
    page_key = _page_identity(page_url)
    fetched_at = result.get("official_page_fetched_at")
    if page_key is None or not _aware_timestamp(fetched_at):
        return None

    statuses: list[dict[str, str]] = []
    raw_statuses = result.get("official_page_field_statuses")
    if isinstance(raw_statuses, list):
        for raw in raw_statuses[:20]:
            if not isinstance(raw, dict):
                continue
            field_path = raw.get("field_path")
            status = str(raw.get("status") or "").upper()
            evidence_status = str(raw.get("evidence_status") or status).upper()
            if (
                not isinstance(field_path, str)
                or field_path not in _REPORTABLE_HISTORY_FIELDS
                or status not in _ALLOWED_FIELD_STATUSES
            ):
                continue
            if evidence_status not in _ALLOWED_EVIDENCE_STATUSES:
                evidence_status = "UNVERIFIED"
            statuses.append(
                {
                    "field_path": field_path,
                    "status": status,
                    "evidence_status": evidence_status,
                }
            )

    facts: list[dict[str, str]] = []
    raw_facts = result.get("official_page_facts")
    if isinstance(raw_facts, list):
        for raw in raw_facts[:40]:
            if not isinstance(raw, dict):
                continue
            field_path = raw.get("field_path")
            status = str(raw.get("status") or "").upper()
            value = raw.get("value")
            source_url = raw.get("source_url")
            observed_at = raw.get("observed_at")
            locator = raw.get("locator")
            evidence_status = str(raw.get("evidence_status") or "UNVERIFIED").upper()
            if (
                not isinstance(field_path, str)
                or field_path not in _REPORTABLE_HISTORY_FIELDS
                or status != "EXPLICIT"
                or not isinstance(value, str)
                or not value.strip()
                or len(value) > 240
                or _page_identity(source_url) != page_key
                or not _aware_timestamp(observed_at)
                or not isinstance(locator, str)
                or not locator.strip()
                or len(locator) > 160
            ):
                continue
            if (
                field_path == "funding.description"
                and not is_compact_official_funding_value(value)
            ):
                continue
            if evidence_status not in _ALLOWED_EVIDENCE_STATUSES:
                evidence_status = "UNVERIFIED"
            facts.append(
                {
                    "field_path": field_path,
                    "status": status,
                    "value": value.strip(),
                    "source_url": str(source_url).strip(),
                    "observed_at": str(observed_at).strip(),
                    "locator": locator.strip(),
                    "evidence_status": evidence_status,
                }
            )

    if not facts and not statuses:
        return None
    snapshot = {
        "provider_source_id": provider_source_id,
        "page_url": str(page_url).strip(),
        "fetched_at": str(fetched_at).strip(),
        "field_statuses": statuses,
        "facts": facts,
    }
    if isinstance(catalogue_reference, dict):
        reference_id = catalogue_reference.get("source_item_id")
        reference_title = catalogue_reference.get("title")
        reference_url = catalogue_reference.get("publication_url")
        reference_observed_at = catalogue_reference.get("observed_at")
        if (
            isinstance(reference_id, str)
            and 0 < len(reference_id) <= 256
            and not reference_id.startswith("web-search:")
            and not any(ord(char) < 32 for char in reference_id)
            and isinstance(reference_title, str)
            and 0 < len(reference_title.strip()) <= 180
            and not any(ord(char) < 32 for char in reference_title)
            and _page_identity(reference_url) == page_key
            and _aware_timestamp(reference_observed_at)
        ):
            snapshot["catalogue_reference"] = {
                "source_item_id": reference_id.strip(),
                "title": reference_title.strip(),
                "publication_url": str(reference_url).strip(),
                "observed_at": str(reference_observed_at).strip(),
            }
    return snapshot


__all__ = [
    "build_official_evidence_change_history",
    "build_official_evidence_follow_up",
    "collect_official_evidence_from_history",
    "official_page_urls_match",
    "project_official_page_evidence_for_history",
]


_FOLLOW_UP_CUES = re.compile(
    r"^\s*(?:et|alors)\b|\b(?:pour cette|pour celui|pour celle|dans ce cas|qu'en est il|qu'en est-il|rappelle|rappeler|tu as dit|tu avais trouve|cette bourse|ce programme|cette offre|cet appel|celle ci|celui ci|la meme|l'offre|cette opportunite)\b"
)
_NEW_SEARCH_CUES = re.compile(
    r"\b(?:trouve|chercher|cherche|recherche|liste|autres|nouvelle|nouveau|similaires|opportunites|annonces)\b"
)
_CHANGE_HISTORY_CUES = re.compile(
    r"\b(?:historique|evolution|evolue|changement|changements|change|modifie|modification|"
    r"depuis le dernier controle|entre les controles|entre les verifications|"
    r"qu'est ce qui a change|qu'est-ce qui a change|compare les versions)\b"
)
_FIELD_LABELS = {
    "opportunity.organizer": "Organisme",
    "application.opening_date": "Ouverture",
    "application.deadline": "Date limite",
    "application.url": "Lien de candidature",
    "eligibility.countries": "Pays éligibles",
    "opportunity.study_level": "Niveau d'études",
    "opportunity.location": "Lieu",
    "opportunity.duration": "Durée",
    "opportunity.program_start_date": "Début du programme",
    "opportunity.program_end_date": "Fin du programme",
    "opportunity.cohort_dates": "Dates de cohorte",
    "opportunity.dates": "Dates",
    "eligibility.age": "Âge",
    "funding.description": "Financement et avantages",
}


def _normalised_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.casefold())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def collect_official_evidence_from_history(
    executions: object, *, limit: int = 3
) -> list[dict[str, object]]:
    """Return only structurally valid, compact evidence saved in this conversation."""
    if not isinstance(executions, list) or limit < 1:
        return []
    collected: list[dict[str, object]] = []
    seen: set[tuple[str, str, str]] = set()
    for execution in reversed(executions):
        if not isinstance(execution, dict):
            continue
        entries = execution.get("official_page_evidence")
        if not isinstance(entries, list):
            continue
        for entry in reversed(entries):
            if not isinstance(entry, dict):
                continue
            try:
                provider_id = str(UUID(str(entry.get("provider_source_id"))))
            except (ValueError, TypeError, AttributeError):
                continue
            page_url, fetched_at = entry.get("page_url"), entry.get("fetched_at")
            page_key = _page_identity(page_url)
            if page_key is None or not _aware_timestamp(fetched_at):
                continue
            identity = (provider_id, str(page_url), str(fetched_at))
            if identity in seen:
                continue
            facts: list[dict[str, str]] = []
            for fact in (
                entry.get("facts") if isinstance(entry.get("facts"), list) else []
            )[:40]:
                if not isinstance(fact, dict):
                    continue
                path, value, source_url = (
                    fact.get("field_path"),
                    fact.get("value"),
                    fact.get("source_url"),
                )
                observed_at, locator = fact.get("observed_at"), fact.get("locator")
                ev_status = str(fact.get("evidence_status") or "UNVERIFIED").upper()
                if (
                    not isinstance(path, str)
                    or path not in _REPORTABLE_HISTORY_FIELDS
                    or fact.get("status") != "EXPLICIT"
                    or not isinstance(value, str)
                    or not value.strip()
                    or len(value) > 240
                    or _page_identity(source_url) != page_key
                    or not _aware_timestamp(observed_at)
                    or not isinstance(locator, str)
                    or not locator.strip()
                    or len(locator) > 160
                ):
                    continue
                if ev_status not in _ALLOWED_EVIDENCE_STATUSES:
                    ev_status = "UNVERIFIED"
                facts.append(
                    {
                        "field_path": str(path),
                        "value": value.strip(),
                        "evidence_status": ev_status,
                    }
                )
            statuses: list[dict[str, str]] = []
            for field in (
                entry.get("field_statuses")
                if isinstance(entry.get("field_statuses"), list)
                else []
            )[:20]:
                if not isinstance(field, dict):
                    continue
                path, status = (
                    field.get("field_path"),
                    str(field.get("status") or "").upper(),
                )
                ev_status = str(field.get("evidence_status") or "UNVERIFIED").upper()
                if (
                    not isinstance(path, str)
                    or path not in _REPORTABLE_HISTORY_FIELDS
                    or status not in _ALLOWED_FIELD_STATUSES
                ):
                    continue
                if ev_status not in _ALLOWED_EVIDENCE_STATUSES:
                    ev_status = "UNVERIFIED"
                statuses.append(
                    {
                        "field_path": str(path),
                        "status": status,
                        "evidence_status": ev_status,
                    }
                )
            if not facts and not statuses:
                continue
            snapshot = {
                "provider_source_id": provider_id,
                "page_url": str(page_url).strip(),
                "fetched_at": str(fetched_at).strip(),
                "facts": facts,
                "field_statuses": statuses,
            }
            raw_reference = entry.get("catalogue_reference")
            if isinstance(raw_reference, dict):
                reference_id = raw_reference.get("source_item_id")
                reference_title = raw_reference.get("title")
                reference_url = raw_reference.get("publication_url")
                reference_observed_at = raw_reference.get("observed_at")
                if (
                    isinstance(reference_id, str)
                    and 0 < len(reference_id) <= 256
                    and not reference_id.startswith("web-search:")
                    and not any(ord(char) < 32 for char in reference_id)
                    and isinstance(reference_title, str)
                    and 0 < len(reference_title.strip()) <= 180
                    and not any(ord(char) < 32 for char in reference_title)
                    and _page_identity(reference_url) == page_key
                    and _aware_timestamp(reference_observed_at)
                ):
                    snapshot["catalogue_reference"] = {
                        "source_item_id": reference_id.strip(),
                        "title": reference_title.strip(),
                        "publication_url": str(reference_url).strip(),
                        "observed_at": str(reference_observed_at).strip(),
                    }
            seen.add(identity)
            collected.append(snapshot)
            if len(collected) >= limit:
                return collected
    return collected


def build_official_evidence_change_history(
    message: str, executions: object
) -> dict[str, object] | None:
    """Describe differences between saved checks of the same official HTTPS page."""
    normalized = _normalised_text(message)
    if not _CHANGE_HISTORY_CUES.search(normalized) or _NEW_SEARCH_CUES.search(
        normalized
    ):
        return None

    records = collect_official_evidence_from_history(executions, limit=30)
    grouped: dict[
        tuple[str, tuple[str, str, int | None, str, str]], list[dict[str, object]]
    ] = {}
    for record in records:
        page_key = _page_identity(record.get("page_url"))
        provider_id = record.get("provider_source_id")
        if page_key is None or not isinstance(provider_id, str):
            continue
        grouped.setdefault((provider_id, page_key), []).append(record)

    comparisons: list[tuple[dict[str, object], dict[str, object], list[str]]] = []
    timeline: list[dict[str, object]] = []
    for snapshots in grouped.values():
        if len(snapshots) < 2:
            continue
        ordered = sorted(
            snapshots,
            key=lambda item: datetime.fromisoformat(str(item["fetched_at"])).astimezone(
                UTC
            ),
        )
        previous, latest = ordered[-2], ordered[-1]

        def indexed(snapshot: dict[str, object]) -> dict[str, tuple[str, str]]:
            values: dict[str, tuple[str, str]] = {}
            for fact in snapshot.get("facts", []):
                if isinstance(fact, dict) and isinstance(fact.get("field_path"), str):
                    values[fact["field_path"]] = (
                        "EXPLICIT",
                        str(fact.get("value", "")),
                    )
            for field in snapshot.get("field_statuses", []):
                if isinstance(field, dict) and isinstance(field.get("field_path"), str):
                    values.setdefault(
                        field["field_path"], (str(field.get("status", "")), "")
                    )
            return values

        old_values, new_values = indexed(previous), indexed(latest)
        changes: list[str] = []
        timeline_changes: list[dict[str, str]] = []
        for field_path in sorted(set(old_values) | set(new_values)):
            old, new = old_values.get(field_path), new_values.get(field_path)
            label = _FIELD_LABELS.get(field_path, field_path)
            if old is None and new is not None:
                changes.append(
                    f"- {label} : observation disponible au dernier contrôle ({new[0].lower()})."
                )
                timeline_changes.append(
                    {
                        "field": label,
                        "kind": "added",
                        "previous": "",
                        "latest": new[1] or new[0],
                    }
                )
            elif new is None and old is not None:
                changes.append(
                    f"- {label} : champ non retrouvé dans le dernier instantané ; cela ne prouve pas sa suppression sur la page."
                )
                timeline_changes.append(
                    {
                        "field": label,
                        "kind": "not_observed",
                        "previous": old[1] or old[0],
                        "latest": "Non retrouvé",
                    }
                )
            elif old is not None and new is not None and old != new:
                if old[0] == "EXPLICIT" and new[0] == "MISSING":
                    changes.append(
                        f"- {label} : valeur précédemment observée « {old[1]} » ; champ non retrouvé dans le dernier instantané, sans preuve de suppression sur la page."
                    )
                    timeline_changes.append(
                        {
                            "field": label,
                            "kind": "not_observed",
                            "previous": old[1],
                            "latest": "Non retrouvé",
                        }
                    )
                elif old[0] == new[0] == "EXPLICIT":
                    changes.append(
                        f"- {label} : valeur observée précédemment « {old[1]} » ; dernière valeur observée « {new[1]} »."
                    )
                    timeline_changes.append(
                        {
                            "field": label,
                            "kind": "changed",
                            "previous": old[1],
                            "latest": new[1],
                        }
                    )
                else:
                    changes.append(
                        f"- {label} : statut observé passé de {old[0]} à {new[0]}."
                    )
                    timeline_changes.append(
                        {
                            "field": label,
                            "kind": "status",
                            "previous": old[0],
                            "latest": new[0],
                        }
                    )
        if changes:
            comparisons.append((previous, latest, changes))
            timeline.append(
                {
                    "page_url": str(latest["page_url"]),
                    "previous_at": str(previous["fetched_at"]),
                    "latest_at": str(latest["fetched_at"]),
                    "changes": timeline_changes,
                }
            )

    if not comparisons:
        return None

    lines = [
        "Historique des contrôles officiels conservés dans cette conversation.",
        "Cette comparaison porte sur deux instantanés de la même page et du même fournisseur. Elle ne relit pas la page en direct : une différence entre instantanés décrit les observations conservées, pas nécessairement une modification certaine du site.",
    ]
    for index, (previous, latest, changes) in enumerate(comparisons, start=1):
        previous_date = (
            datetime.fromisoformat(str(previous["fetched_at"])).date().isoformat()
        )
        latest_date = (
            datetime.fromisoformat(str(latest["fetched_at"])).date().isoformat()
        )
        lines.extend(
            [
                f"\nPage {index} : {latest['page_url']}",
                f"Contrôle précédent : {previous_date}.",
                f"Dernier contrôle : {latest_date}.",
                *changes,
            ]
        )
    now = datetime.now(UTC).isoformat()
    return {
        "id": str(uuid4()),
        "status": "completed",
        "intent": "REVIEW_OFFICIAL_EVIDENCE_HISTORY",
        "planning_mode": "conversation_official_evidence_change_history",
        "planner_prompt_version": "akin-official-evidence-change-history-v1",
        "started_at": now,
        "completed_at": now,
        "steps": [
            {
                "id": "conversation_official_evidence_change_history",
                "title": "Comparer les contrôles officiels conservés",
                "detail": f"{len(comparisons)} page(s) disposent d'au moins deux instantanés comparables.",
                "tool": "conversation.official_page_evidence_history",
                "status": "completed",
                "evidence_count": sum(len(item[2]) for item in comparisons),
            }
        ],
        "tools_used": ["conversation.official_page_evidence_history"],
        "result_count": 0,
        "assistant_message": "\n".join(lines),
        "results": [],
        "result_summary": {
            "conversation_memory_used": True,
            "official_evidence_pages_compared": len(comparisons),
            "official_evidence_history_timeline": timeline,
            "new_search_performed": False,
        },
        "animation_state": "speaking",
    }


def build_official_evidence_follow_up(
    message: str, executions: object
) -> dict[str, object] | None:
    """Answer narrow follow-ups from saved official facts without another search."""
    normalized = _normalised_text(message)
    if not _FOLLOW_UP_CUES.search(normalized) or _NEW_SEARCH_CUES.search(normalized):
        return None
    records = collect_official_evidence_from_history(executions)
    if not records:
        return None
    topics = {
        "logement et hébergement": (
            "logement",
            "hebergement",
            "accommodation",
            "housing",
        ),
        "transport": ("transport", "deplacement", "voyage"),
        "restauration": ("restauration", "repas", "nourriture", "food"),
        "financement": (
            "financement",
            "finance",
            "montant",
            "bourse",
            "salaire",
            "indemnite",
            "frais",
            "allocation",
        ),
        "date limite": ("date limite", "deadline", "echeance", "cloture"),
        "éligibilité": ("eligible", "eligibilite", "pays", "nationalite"),
        "lieu": ("lieu", "ville", "pays", "localisation"),
        "durée": ("duree", "mois", "semaines"),
    }
    topic = next(
        (
            label
            for label, cues in topics.items()
            if any(cue in normalized for cue in cues)
        ),
        None,
    )
    paths = {
        "financement": {"funding.description"},
        "date limite": {"application.deadline", "application.opening_date"},
        "éligibilité": {"eligibility.countries", "eligibility.age"},
        "lieu": {"opportunity.location"},
        "durée": {"opportunity.duration"},
    }
    relevant_paths = paths.get(
        topic,
        {"funding.description"}
        if topic in {"logement et hébergement", "transport", "restauration"}
        else set(),
    )
    lines = [
        "J’ai retrouvé les preuves officielles conservées dans cette conversation. Elles décrivent la page au moment du contrôle et ne garantissent pas que l’information soit toujours à jour."
    ]
    topic_answered = False
    for index, record in enumerate(records, start=1):
        fetched = datetime.fromisoformat(str(record["fetched_at"]))
        age_days = (datetime.now(UTC) - fetched.astimezone(UTC)).days
        age_note = (
            " Contrôle ancien : une nouvelle vérification est recommandée."
            if age_days > 30
            else ""
        )
        lines.append(
            f"\nSource {index} — contrôle du {fetched.date().isoformat()}.{age_note}"
        )
        facts, statuses = record["facts"], record["field_statuses"]
        if topic in {"logement et hébergement", "transport", "restauration"}:
            terms = topics[topic]
            selected = [
                f
                for f in facts
                if f["field_path"] == "funding.description"
                and any(term in _normalised_text(f["value"]) for term in terms)
            ]
        elif topic is not None:
            selected = [f for f in facts if f["field_path"] in relevant_paths]
        else:
            selected = facts[:6]
        if selected:
            topic_answered = True
            for fact in selected[:6]:
                note = (
                    " (information signalée comme ancienne)"
                    if fact["evidence_status"] == "STALE"
                    else " (contradiction à vérifier)"
                    if fact["evidence_status"] == "CONTRADICTORY"
                    else ""
                )
                lines.append(
                    f"- {_FIELD_LABELS[fact['field_path']]} : {fact['value']}{note}"
                )
        elif topic is not None:
            missing = any(
                s["field_path"] in relevant_paths and s["status"] == "MISSING"
                for s in statuses
            )
            conflicting = any(
                s["field_path"] in relevant_paths and s["status"] == "CONFLICTING"
                for s in statuses
            )
            if missing or conflicting:
                topic_answered = True
                detail = (
                    "la page contrôlée ne précisait pas cet élément"
                    if missing
                    else "les informations relevées étaient contradictoires"
                )
                lines.append(f"- {topic.capitalize()} : {detail}.")
            else:
                lines.append(
                    f"- Aucune observation officielle conservée ne répond à « {topic} » pour cette page."
                )
        else:
            lines.append(
                "- Aucun fait explicite n’a été conservé pour les champs contrôlés."
                if not facts
                else ""
            )
        lines.append(f"Source officielle : {record['page_url']}")
    if topic is not None and not topic_answered:
        return None
    now = datetime.now(UTC).isoformat()
    return {
        "id": str(uuid4()),
        "status": "completed",
        "intent": "REFERENCE_PRIOR_OFFICIAL_EVIDENCE",
        "planning_mode": "conversation_evidence_memory",
        "planner_prompt_version": "akin-official-evidence-memory-v1",
        "started_at": now,
        "completed_at": now,
        "steps": [
            {
                "id": "conversation_evidence_memory",
                "title": "Retrouver les preuves officielles conservées",
                "detail": f"{len(records)} contrôle(s) officiel(s) retrouvé(s), sans nouvelle recherche.",
                "tool": "conversation.official_page_evidence",
                "status": "completed",
                "evidence_count": sum(len(item["facts"]) for item in records),
            }
        ],
        "tools_used": ["conversation.official_page_evidence"],
        "result_count": 0,
        "assistant_message": "\n".join(line for line in lines if line),
        "results": [],
        "result_summary": {
            "conversation_memory_used": True,
            "official_evidence_sources_reused": len(records),
            "new_search_performed": False,
        },
        "animation_state": "speaking",
    }
