"""Governance-bounded projection of approved official-page facts for chat history."""

from datetime import datetime
from urllib.parse import urlsplit
from uuid import UUID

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


def _aware_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        return False
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def project_official_page_evidence_for_history(
    result: object,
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
    return {
        "provider_source_id": provider_source_id,
        "page_url": str(page_url).strip(),
        "fetched_at": str(fetched_at).strip(),
        "field_statuses": statuses,
        "facts": facts,
    }


__all__ = ["project_official_page_evidence_for_history"]
