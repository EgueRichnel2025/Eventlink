"""Tests for Akin's authenticated conversation persistence API."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app.routes import agent_routes
from app.utils.dependencies import get_current_user_id
from app.database.mongodb import get_database


def _execution() -> dict:
    return {
        "id": "execution-1",
        "status": "completed",
        "intent": "BROWSE_OPPORTUNITIES",
        "started_at": "2026-12-21T12:00:00+00:00",
        "completed_at": "2026-12-21T12:00:01+00:00",
        "steps": [
            {
                "id": "understand",
                "title": "Comprendre ta demande",
                "detail": "Intention détectée.",
                "tool": None,
                "status": "completed",
            }
        ],
        "tools_used": ["opportunity_catalog.list"],
        "result_count": 1,
        "assistant_message": "J’ai trouvé une annonce.",
        "animation_state": "success",
        "results": [
            {
                "title": "Test fellowship",
                "publication_url": "https://example.org/test",
                "evidence": [],
            }
        ],
        "result_summary": {"catalog_count": 1, "matched_count": 1},
    }


def _app(*, user_id: str, db) -> FastAPI:
    app = FastAPI()
    app.include_router(agent_routes.router)
    app.dependency_overrides[get_current_user_id] = lambda: user_id
    app.dependency_overrides[get_database] = lambda: db
    return app


def test_agent_messages_require_authentication() -> None:
    app = FastAPI()
    app.include_router(agent_routes.router)

    with TestClient(app) as client:
        response = client.post("/agent/messages", json={"message": "Trouve des bourses"})

    assert response.status_code == 401


def test_agent_persists_conversation_and_execution_per_user(monkeypatch) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_test"]

    async def fake_execute(_message: str) -> dict:
        return _execution()

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        response = client.post(
            "/agent/messages",
            json={"message": "Trouve des bourses"},
        )
        assert response.status_code == 200
        body = response.json()
        conversation_id = body["conversation_id"]
        assert body["assistant_message"] == "J’ai trouvé une annonce."
        assert body["animation_state"] == "success"
        assert body["execution"]["result_count"] == 1
        assert body["results"][0]["title"] == "Test fellowship"

        second = client.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Compare les résultats",
            },
        )
        assert second.status_code == 200

        listed = client.get("/agent/conversations")
        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert listed.json()[0]["message_count"] == 4

        detail = client.get(f"/agent/conversations/{conversation_id}")
        assert detail.status_code == 200
        assert len(detail.json()["messages"]) == 4
        assert len(detail.json()["executions"]) == 2

    with TestClient(_app(user_id="user-b", db=db)) as other_user:
        leaked = other_user.get(f"/agent/conversations/{conversation_id}")

    assert leaked.status_code == 404


def test_agent_rejects_invalid_conversation_id(monkeypatch) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_invalid_test"]

    with TestClient(_app(user_id="user-a", db=db)) as client:
        response = client.post(
            "/agent/messages",
            json={
                "conversation_id": "z" * 24,
                "message": "Trouve des bourses",
            },
        )

    assert response.status_code == 404


def test_agent_returns_transient_web_leads_without_persisting_them(monkeypatch) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_transient_results_test"]
    execution = _execution()
    execution["result_count"] = 2
    execution["results"] = [
        {
            "source_item_id": "catalog-record-1",
            "title": "Official catalog fellowship",
            "publication_url": "https://example.org/catalog",
        },
        {
            "source_item_id": "web-search:source-1:tavily-search-v1:abc123",
            "title": "Clôturé · Transient Web discovery lead",
            "publication_url": "https://example.org/transient",
            "search_excerpt": "TRANSIENT_PROVIDER_TEXT_MUST_NOT_BE_STORED",
            "application_status": "CLOSED",
            "application_status_label": "Candidatures clôturées selon les informations de la source",
            "discovery_family": "international_organizations_humanitarian",
            "match_level": "POTENTIAL",
            "warnings": ["Piste découverte par recherche Web, pas encore vérifiée."],
            "attribution": "Lien découvert via Tavily Search.",
        },
    ]
    execution["result_summary"] = {"catalog_count": 1, "web_search_count": 1}

    async def fake_execute(_message: str) -> dict:
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        response = client.post(
            "/agent/messages",
            json={"message": "Trouve des bourses"},
        )
        assert response.status_code == 200
        body = response.json()
        assert len(body["results"]) == 2
        assert body["results"][1]["title"] == "Clôturé · Transient Web discovery lead"
        assert body["results"][1]["application_status"] == "CLOSED"
        assert (
            body["results"][1]["application_status_label"]
            == "Candidatures clôturées selon les informations de la source"
        )
        assert (
            body["results"][1]["discovery_family"]
            == "international_organizations_humanitarian"
        )
        assert body["results"][1]["match_level"] == "POTENTIAL"
        assert body["results"][1]["warnings"]
        assert body["results"][1]["attribution"] == "Lien découvert via Tavily Search."

        detail = client.get(f"/agent/conversations/{body['conversation_id']}")
        assert detail.status_code == 200
        stored_execution = detail.json()["executions"][0]
        stored_results = stored_execution["results"]

    assert [item["title"] for item in stored_results] == [
        "Official catalog fellowship"
    ]
    assert stored_execution["result_summary"]["transient_results_not_retained"] == 1
    assert "TRANSIENT_PROVIDER_TEXT_MUST_NOT_BE_STORED" not in repr(stored_execution)
    assert "Transient Web discovery lead" not in repr(stored_execution)
    assert "CLOSED" not in repr(stored_execution)
    assert "international_organizations_humanitarian" not in repr(stored_execution)
