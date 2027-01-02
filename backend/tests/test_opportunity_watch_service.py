"""Tests for explicit, user-scoped opportunity follow requests."""

import asyncio
from datetime import datetime
from types import SimpleNamespace

from app.services.opportunity_watch_service import (
    NOT_SCHEDULED_STATE,
    delete_watch,
    list_watches,
    project_watch,
    save_watch,
)
from bson import ObjectId


class FakeCursor:
    def __init__(self, documents):
        self.documents = documents

    def sort(self, *_args):
        return self

    async def to_list(self, length=None):
        return self.documents[:length]


class FakeCollection:
    def __init__(self):
        self.documents = []
        self.last_delete_query = None

    async def update_one(self, identity, update, upsert=False):
        assert upsert is True
        existing = next(
            (
                d
                for d in self.documents
                if all(d.get(k) == v for k, v in identity.items())
            ),
            None,
        )
        if existing is None:
            self.documents.append(
                {"_id": ObjectId(), **update["$setOnInsert"], **update.get("$set", {})}
            )
        else:
            existing.update(update.get("$set", {}))

    async def find_one(self, identity):
        return next(
            (
                d
                for d in self.documents
                if all(d.get(k) == v for k, v in identity.items())
            ),
            None,
        )

    def find(self, identity):
        return FakeCursor(
            [
                d
                for d in self.documents
                if all(d.get(k) == v for k, v in identity.items())
            ]
        )

    async def delete_one(self, query):
        self.last_delete_query = query
        for index, document in enumerate(self.documents):
            if all(document.get(k) == v for k, v in query.items()):
                self.documents.pop(index)
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)


class FakeDatabase:
    def __init__(self):
        self.opportunity_watches = FakeCollection()


def test_save_watch_is_idempotent_and_does_not_claim_monitoring():
    async def run():
        db = FakeDatabase()
        first = await save_watch(
            db,
            user_id="user-a",
            source_item_id="item-123",
            source_id="provider-1",
            publication_url="https://provider.example/opportunity/123",
            title="Research grant",
        )
        second = await save_watch(
            db,
            user_id="user-a",
            source_item_id="item-123",
            source_id="provider-1",
            publication_url="https://provider.example/opportunity/123",
            title="Research grant",
        )

        assert first == second
        assert len(db.opportunity_watches.documents) == 1
        assert first["state"] == NOT_SCHEDULED_STATE
        assert first["monitoring_available"] is False
        stored = db.opportunity_watches.documents[0]
        assert stored["publication_url"] == "https://provider.example/opportunity/123"
        assert stored["title"] == "Research grant"
        await save_watch(
            db,
            user_id="user-a",
            source_item_id="item-123",
            source_id="provider-1",
            publication_url="https://provider.example/opportunity/123?updated=1",
            title="Research grant revised",
        )
        assert len(db.opportunity_watches.documents) == 1
        assert stored["publication_url"].endswith("?updated=1")
        assert stored["title"] == "Research grant revised"

    asyncio.run(run())


def test_watch_list_is_scoped_to_user_and_sorted_by_creation():
    async def run():
        db = FakeDatabase()
        await save_watch(
            db,
            user_id="user-a",
            source_item_id="a",
            source_id="provider",
            publication_url="https://provider.example/a",
            title="A",
        )
        await save_watch(
            db,
            user_id="user-b",
            source_item_id="b",
            source_id="provider",
            publication_url="https://provider.example/b",
            title="B",
        )

        watches = await list_watches(db, user_id="user-a")

        assert len(watches) == 1
        assert watches[0]["source_item_id"] == "a"

    asyncio.run(run())


def test_delete_watch_requires_matching_owner():
    async def run():
        db = FakeDatabase()
        saved = await save_watch(
            db,
            user_id="user-a",
            source_item_id="a",
            source_id="provider",
            publication_url="https://provider.example/a",
            title="A",
        )

        assert await delete_watch(db, user_id="user-b", watch_id=saved["id"]) is False
        assert len(db.opportunity_watches.documents) == 1
        assert await delete_watch(db, user_id="user-a", watch_id=saved["id"]) is True
        assert db.opportunity_watches.last_delete_query["user_id"] == "user-a"

    asyncio.run(run())


def test_project_watch_normalizes_naive_mongodb_datetime_to_utc():
    projected = project_watch(
        {
            "_id": ObjectId(),
            "source_item_id": "item",
            "source_id": "provider",
            "created_at": datetime(2027, 1, 1),
        }
    )

    assert projected["created_at"].endswith("+00:00")


def test_project_watch_reports_active_only_after_first_monitoring_baseline():
    common = {
        "_id": ObjectId(),
        "source_item_id": "item",
        "source_id": "provider",
        "created_at": datetime(2027, 1, 1),
    }
    pending = project_watch(common)
    active = project_watch(
        {
            **common,
            "state": "monitoring_active",
            "next_check_at": datetime(2027, 1, 2),
        },
        now=datetime(2027, 1, 1),
    )
    stale = project_watch(
        {
            **common,
            "state": "monitoring_active",
            "next_check_at": datetime(2026, 12, 31),
        },
        now=datetime(2027, 1, 1),
    )

    assert pending["monitoring_available"] is False
    assert active["monitoring_available"] is True
    assert stale["monitoring_available"] is False
