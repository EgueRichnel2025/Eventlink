"""Tests for idempotent personal notification persistence."""

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

from app.services import notification_service
from bson import ObjectId


class FakeNotificationCollection:
    def __init__(self):
        self.documents = {}

    async def update_one(self, query, update, *, upsert=False):
        assert upsert is True
        key = query["notification_key"]
        if key in self.documents:
            return SimpleNamespace(upserted_id=None)
        self.documents[key] = update["$setOnInsert"]
        return SimpleNamespace(upserted_id=ObjectId())


class FakeDatabase:
    def __init__(self):
        self.notifications = FakeNotificationCollection()


def test_personal_notification_is_persisted_once_for_a_transition_key():
    async def run():
        db = FakeDatabase()
        user_id = ObjectId()
        with patch.object(notification_service, "_firebase_available", False):
            await notification_service.notifier_utilisateur(
                db,
                user_id,
                titre="Une opportunité suivie a évolué",
                corps="La date limite a changé.",
                data={"watch_id": "watch-1"},
                notification_key="transition-1",
            )
            await notification_service.notifier_utilisateur(
                db,
                user_id,
                titre="Une opportunité suivie a évolué",
                corps="La date limite a changé.",
                data={"watch_id": "watch-1"},
                notification_key="transition-1",
            )

        assert len(db.notifications.documents) == 1
        notification = db.notifications.documents["transition-1"]
        assert notification["user_id"] == user_id
        assert notification["type"] == "opportunity_update"
        assert notification["data"] == {"watch_id": "watch-1"}

    asyncio.run(run())
