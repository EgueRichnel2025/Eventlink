"""Governed, snapshot-based checks for explicitly followed opportunity pages."""

import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.config.settings import settings
from app.services.notification_service import notifier_utilisateur
from app.services.opportunity_agent_client import opportunity_agent_headers

logger = logging.getLogger("eventlink.opportunity_watch_monitor")

_FIELD_LABELS = {
    "application.deadline": "Date limite",
    "application.opening_date": "Date d'ouverture",
    "application.url": "Lien de candidature",
    "eligibility.countries": "Pays admissibles",
    "eligibility.age": "Conditions d'âge",
    "funding.description": "Financement",
    "opportunity.duration": "Durée",
    "opportunity.location": "Lieu",
    "opportunity.organizer": "Organisateur",
    "opportunity.study_level": "Niveau d'études",
    "opportunity.program_start_date": "Début du programme",
    "opportunity.program_end_date": "Fin du programme",
    "opportunity.cohort_dates": "Dates de cohorte",
    "opportunity.dates": "Dates",
}


def _page_key(value: str) -> tuple[str, str, int | None, str, str] | None:
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
    except ValueError:
        return None
    if parsed.scheme != "https" or not hostname or parsed.username or parsed.password:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    return (
        parsed.scheme,
        hostname.casefold().rstrip("."),
        None if port == 443 else port,
        parsed.path or "/",
        parsed.query,
    )


def _snapshot_facts(payload: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    """Retain only short, attributed facts supplied by the governed inspection API."""
    facts: dict[str, list[dict[str, str]]] = {}
    fields = payload.get("fields")
    if not isinstance(fields, list):
        return facts
    for field in fields:
        if not isinstance(field, dict):
            continue
        field_path = field.get("field_path")
        raw_facts = field.get("facts")
        if not isinstance(field_path, str) or field_path not in _FIELD_LABELS:
            continue
        if not isinstance(raw_facts, list):
            continue
        values = []
        for fact in raw_facts:
            if not isinstance(fact, dict):
                continue
            value = fact.get("value")
            source_url = fact.get("source_url")
            observed_at = fact.get("observed_at")
            if not all(
                isinstance(part, str) and part.strip()
                for part in (value, source_url, observed_at)
            ):
                continue
            if len(value) > 240 or _page_key(source_url) is None:
                continue
            values.append(
                {
                    "value": value.strip(),
                    "source_url": source_url,
                    "observed_at": observed_at,
                }
            )
        if values:
            facts[field_path] = sorted(
                values, key=lambda item: (item["value"], item["source_url"])
            )
    return facts


def _changes(
    previous: dict[str, list[dict[str, str]]],
    latest: dict[str, list[dict[str, str]]],
) -> list[dict[str, Any]]:
    """Compare only latest positive observations; missing fields never imply deletion."""
    changes = []
    for field_path, current_facts in latest.items():
        old_facts = previous.get(field_path, [])
        old_values = sorted({fact["value"] for fact in old_facts})
        new_values = sorted({fact["value"] for fact in current_facts})
        if old_values != new_values:
            changes.append(
                {
                    "field": field_path,
                    "label": _FIELD_LABELS[field_path],
                    "previous": old_values,
                    "latest": new_values,
                    "evidence": current_facts,
                }
            )
    return changes


class OpportunityWatchMonitor:
    """Run one bounded monitoring cycle; a separate singleton process schedules cycles."""

    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self._db = db

    async def run_once(self, *, now: datetime | None = None) -> dict[str, int]:
        checked_at = now or datetime.now(UTC)
        due = (
            await self._db.opportunity_watches.find(
                {
                    "state": {
                        "$in": ["saved_waiting_for_monitoring", "monitoring_active"]
                    },
                    "$or": [
                        {"next_check_at": {"$lte": checked_at}},
                        {"next_check_at": {"$exists": False}},
                    ],
                }
            )
            .sort("created_at", 1)
            .to_list(length=100)
        )
        counts = {"checked": 0, "baselined": 0, "changed": 0, "skipped": 0, "failed": 0}
        timeout = settings.OPPORTUNITY_AGENT_TIMEOUT_SECONDS
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            for watch in due:
                try:
                    outcome = await self._check_one(client, watch, checked_at)
                    counts[outcome] += 1
                    counts["checked"] += 1
                except Exception as error:  # noqa: BLE001 - isolate one page failure from the cycle
                    logger.warning(
                        "Opportunity follow check failed (%s).", type(error).__name__
                    )
                    counts["failed"] += 1
                    await self._db.opportunity_watches.update_one(
                        {"_id": watch["_id"]},
                        {
                            "$set": {
                                "last_check_status": "inspection_failed",
                                "last_check_error": type(error).__name__,
                                "last_checked_at": checked_at,
                                "next_check_at": checked_at
                                + timedelta(
                                    seconds=settings.OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS
                                ),
                            }
                        },
                    )
        return counts

    async def _check_one(
        self,
        client: httpx.AsyncClient,
        watch: dict[str, Any],
        checked_at: datetime,
    ) -> str:
        page_url = watch.get("publication_url")
        source_item_id = watch.get("source_item_id")
        source_id = watch.get("source_id")
        if not isinstance(page_url, str) or _page_key(page_url) is None:
            await self._mark_skipped(watch, checked_at, "invalid_official_page_url")
            return "skipped"
        if not isinstance(source_item_id, str) or not isinstance(source_id, str):
            await self._mark_skipped(watch, checked_at, "missing_catalog_identity")
            return "skipped"

        response = await client.post(
            f"{settings.OPPORTUNITY_AGENT_BASE_URL}/api/v1/official-pages/inspect-for-akin",
            json={"page_url": page_url},
            headers=opportunity_agent_headers(),
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            await self._mark_skipped(watch, checked_at, "invalid_inspection_response")
            return "skipped"
        if (
            payload.get("storage_allowed") is not True
            or payload.get("reporting_allowed") is not True
            or _page_key(str(payload.get("page_url") or "")) != _page_key(page_url)
        ):
            await self._mark_skipped(
                watch, checked_at, "source_permission_or_page_mismatch"
            )
            return "skipped"
        provider_source_id = payload.get("provider_source_id")
        try:
            UUID(str(provider_source_id))
        except (ValueError, TypeError, AttributeError):
            await self._mark_skipped(watch, checked_at, "invalid_provider_identity")
            return "skipped"
        facts = _snapshot_facts(payload)
        if not facts:
            await self._mark_skipped(watch, checked_at, "no_reportable_facts_observed")
            return "skipped"
        fetched_at = payload.get("fetched_at")
        if not isinstance(fetched_at, str) or not fetched_at:
            await self._mark_skipped(watch, checked_at, "missing_fetch_timestamp")
            return "skipped"

        previous = watch.get("last_snapshot")
        same_page = (
            isinstance(previous, dict)
            and previous.get("page_url") == page_url
            and previous.get("provider_source_id") == provider_source_id
        )
        snapshot = {
            "page_url": page_url,
            "provider_source_id": provider_source_id,
            "fetched_at": fetched_at,
            "facts": facts,
            "fingerprint": hashlib.sha256(
                json.dumps(facts, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest(),
        }
        if not same_page:
            await self._db.opportunity_watches.update_one(
                {"_id": watch["_id"]},
                {
                    "$set": {
                        "state": "monitoring_active",
                        "last_snapshot": snapshot,
                        "last_check_status": "baseline_saved",
                        "last_checked_at": checked_at,
                        "next_check_at": checked_at
                        + timedelta(
                            seconds=settings.OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS
                        ),
                    },
                    "$unset": {"last_check_error": ""},
                },
            )
            return "baselined"

        previous_facts = previous.get("comparison_facts", previous.get("facts"))
        if not isinstance(previous_facts, dict):
            previous_facts = {}
        changes = _changes(previous_facts, facts)
        # Keep the last positively observed value for fields absent in this fetch.
        # This prevents a temporary extraction gap from looking like a deletion
        # and a later reappearance of the same value from looking like a new change.
        comparison_facts = {**previous_facts, **facts}
        snapshot["comparison_facts"] = comparison_facts
        # Save the idempotent notification before advancing the baseline. If it
        # fails, the next cycle can retry from the previous snapshot.
        if changes:
            await self._notify_change(watch, previous, snapshot, changes)
        await self._db.opportunity_watches.update_one(
            {"_id": watch["_id"]},
            {
                "$set": {
                    "state": "monitoring_active",
                    "last_snapshot": snapshot,
                    "last_check_status": "changes_detected"
                    if changes
                    else "no_change_observed",
                    "last_checked_at": checked_at,
                    "next_check_at": checked_at
                    + timedelta(
                        seconds=settings.OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS
                    ),
                },
                "$unset": {"last_check_error": ""},
            },
        )
        return "changed" if changes else "skipped"

    async def _mark_skipped(
        self, watch: dict[str, Any], checked_at: datetime, reason: str
    ) -> None:
        await self._db.opportunity_watches.update_one(
            {"_id": watch["_id"]},
            {
                "$set": {
                    "last_check_status": reason,
                    "last_checked_at": checked_at,
                    "next_check_at": checked_at
                    + timedelta(
                        seconds=settings.OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS
                    ),
                }
            },
        )

    async def _notify_change(
        self,
        watch: dict[str, Any],
        previous: dict[str, Any],
        latest: dict[str, Any],
        changes: list[dict[str, Any]],
    ) -> None:
        try:
            user_id = ObjectId(str(watch.get("user_id")))
        except (TypeError, ValueError):
            logger.warning("Skipping follow notification for malformed user identity.")
            return
        watch_id = str(watch.get("_id"))
        notification_key = hashlib.sha256(
            f"{watch_id}:{previous.get('fingerprint')}:{latest.get('fingerprint')}".encode()
        ).hexdigest()
        labels = ", ".join(change["label"] for change in changes[:3])
        title = "Une opportunité suivie a évolué"
        body = f"Des informations vérifiées ont changé : {labels}. Consulte la source officielle."
        await notifier_utilisateur(
            self._db,
            user_id,
            titre=title,
            corps=body,
            data={
                "watch_id": watch_id,
                "source_item_id": str(watch.get("source_item_id", "")),
            },
            notification_key=notification_key,
        )


__all__ = ["OpportunityWatchMonitor"]
