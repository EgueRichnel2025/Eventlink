"""Tests for evidence-only opportunity watch monitoring and change detection."""

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

from app.services import opportunity_watch_monitor as monitor_module
from app.services.opportunity_watch_monitor import (
    OpportunityWatchMonitor,
    _changes,
    _snapshot_facts,
)
from bson import ObjectId


def _fact(value: str) -> dict[str, str]:
    return {
        "value": value,
        "source_url": "https://provider.example/opportunity/123",
        "observed_at": "2027-01-01T10:00:00+00:00",
    }


def test_snapshot_facts_keeps_only_short_attributed_allowlisted_fields():
    payload = {
        "fields": [
            {"field_path": "application.deadline", "facts": [_fact("2027-02-15")]},
            {"field_path": "application.requirements", "facts": [_fact("Raw prose")]},
            {"field_path": "funding.description", "facts": [_fact("x" * 241)]},
            {
                "field_path": "eligibility.countries",
                "facts": [
                    {**_fact("Benin"), "source_url": "http://provider.example/x"}
                ],
            },
        ]
    }

    facts = _snapshot_facts(payload)

    assert facts == {"application.deadline": [_fact("2027-02-15")]}


def test_changes_never_treat_an_unobserved_field_as_deleted():
    previous = {
        "application.deadline": [_fact("2027-02-15")],
        "funding.description": [_fact("Full tuition")],
    }
    latest = {"funding.description": [_fact("Partial tuition")]}

    changes = _changes(previous, latest)

    assert len(changes) == 1
    assert changes[0]["field"] == "funding.description"
    assert changes[0]["previous"] == ["Full tuition"]
    assert changes[0]["latest"] == ["Partial tuition"]


class FakeWatchCollection:
    def __init__(self):
        self.updates = []

    async def update_one(self, query, update):
        self.updates.append((query, update))


class FakeDatabase:
    def __init__(self):
        self.opportunity_watches = FakeWatchCollection()


class FakeInspectionResponse:
    status_code = 200

    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeHttpClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    async def post(self, url, *, json, headers):
        self.calls.append((url, json, headers))
        return FakeInspectionResponse(self.payload)


def test_monitor_baselines_then_notifies_on_a_positive_verified_change(monkeypatch):
    async def run():
        db = FakeDatabase()
        notifier = AsyncMock()
        monkeypatch.setattr(monitor_module, "notifier_utilisateur", notifier)
        watch_id = ObjectId()
        user_id = ObjectId()
        provider_id = str(uuid4())
        page_url = "https://provider.example/opportunity/123"
        now = datetime(2027, 1, 1, tzinfo=UTC)
        watch = {
            "_id": watch_id,
            "user_id": str(user_id),
            "source_item_id": "catalog-item-123",
            "source_id": "provider-source",
            "publication_url": page_url,
            "last_snapshot": {
                "page_url": page_url,
                "provider_source_id": provider_id,
                "fingerprint": "previous-fingerprint",
                "facts": {"application.deadline": [_fact("2027-02-15")]},
            },
        }
        client = FakeHttpClient(
            {
                "provider_source_id": provider_id,
                "storage_allowed": True,
                "reporting_allowed": True,
                "page_url": page_url,
                "fetched_at": "2027-01-01T10:00:00+00:00",
                "fields": [
                    {
                        "field_path": "application.deadline",
                        "status": "FOUND",
                        "facts": [_fact("2027-03-01")],
                    }
                ],
            }
        )
        monitor = OpportunityWatchMonitor(db)

        outcome = await monitor._check_one(client, watch, now)

        assert outcome == "changed"
        assert len(db.opportunity_watches.updates) == 1
        update = db.opportunity_watches.updates[0][1]["$set"]
        assert update["last_check_status"] == "changes_detected"
        assert update["last_snapshot"]["facts"]["application.deadline"] == [
            _fact("2027-03-01")
        ]
        assert update["last_snapshot"]["comparison_facts"]["application.deadline"] == [
            _fact("2027-03-01")
        ]
        notifier.assert_awaited_once()
        notification = notifier.await_args.kwargs
        assert notifier.await_args.args[1] == user_id
        assert notification["notification_key"]
        assert "Date limite" in notification["corps"]

    asyncio.run(run())


def test_monitor_uses_a_baseline_without_emitting_a_first_check_notification(
    monkeypatch,
):
    async def run():
        db = FakeDatabase()
        notifier = AsyncMock()
        monkeypatch.setattr(monitor_module, "notifier_utilisateur", notifier)
        page_url = "https://provider.example/opportunity/123"
        client = FakeHttpClient(
            {
                "provider_source_id": str(uuid4()),
                "storage_allowed": True,
                "reporting_allowed": True,
                "page_url": page_url,
                "fetched_at": "2027-01-01T10:00:00+00:00",
                "fields": [
                    {
                        "field_path": "application.deadline",
                        "status": "FOUND",
                        "facts": [_fact("2027-03-01")],
                    }
                ],
            }
        )
        monitor = OpportunityWatchMonitor(db)
        outcome = await monitor._check_one(
            client,
            {
                "_id": ObjectId(),
                "user_id": str(ObjectId()),
                "source_item_id": "catalog-item-123",
                "source_id": "provider-source",
                "publication_url": page_url,
            },
            datetime(2027, 1, 1, tzinfo=UTC),
        )

        assert outcome == "baselined"
        notifier.assert_not_awaited()
        assert (
            db.opportunity_watches.updates[0][1]["$set"]["state"] == "monitoring_active"
        )

    asyncio.run(run())
