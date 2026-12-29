"""Tests for safe, per-user Akin conversation deletion."""

import asyncio

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app.routes import agent_routes
from app.utils.dependencies import get_current_user_id
from app.database.mongodb import get_database


def _app(*, user_id: str, db) -> FastAPI:
    app = FastAPI()
    app.include_router(agent_routes.router)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_database] = lambda: db
    return app


def _conversation(user_id: str, title: str) -> dict:
    return {
        "_id": ObjectId(),
        "user_id": user_id,
        "title": title,
        "updated_at": "2026-12-28T12:00:00+00:00",
        "messages": [],
        "executions": [],
    }


def test_delete_all_conversations_requires_authentication() -> None:
    app = FastAPI()
    app.include_router(agent_routes.router)

    with TestClient(app) as client:
        response = client.delete("/agent/conversations")

    assert response.status_code == 401


def test_delete_all_conversations_is_scoped_to_authenticated_user() -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_delete_all_test"]
    own = [_conversation("user-a", "cc"), _conversation("user-a", "Autre")]
    other = [_conversation("user-b", "Keep this")]
    asyncio.run(db.agent_conversations.insert_many(own + other))

    with TestClient(_app(user_id="user-a", db=db)) as client:
        response = client.delete("/agent/conversations")

    assert response.status_code == 200
    assert response.json() == {"deleted_count": 2}
    assert asyncio.run(db.agent_conversations.count_documents({"user_id": "user-a"})) == 0
    assert asyncio.run(db.agent_conversations.count_documents({"user_id": "user-b"})) == 1


def test_delete_one_conversation_cannot_delete_another_users_data() -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_delete_one_test"]
    own = _conversation("user-a", "Own conversation")
    other = _conversation("user-b", "Other conversation")
    asyncio.run(db.agent_conversations.insert_many([own, other]))

    with TestClient(_app(user_id="user-a", db=db)) as client:
        deleted = client.delete(f"/agent/conversations/{own['_id']}")
        forbidden = client.delete(f"/agent/conversations/{other['_id']}")

    assert deleted.status_code == 200
    assert deleted.json() == {"deleted_count": 1}
    assert forbidden.status_code == 404
    assert asyncio.run(db.agent_conversations.count_documents({"_id": other["_id"]})) == 1


def test_delete_one_rejects_invalid_conversation_id() -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_delete_invalid_test"]

    with TestClient(_app(user_id="user-a", db=db)) as client:
        response = client.delete("/agent/conversations/not-an-object-id")

    assert response.status_code == 404
