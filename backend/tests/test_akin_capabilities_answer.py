"""Akin should answer self-description questions without searching grants."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app.database.mongodb import get_database
from app.routes import agent_routes
from app.services import agent_service
from app.utils.dependencies import get_current_user_id


CAPABILITIES_PROMPT = (
    "Bonjour Akin. Présente-toi, explique-moi précisément ton rôle dans EventLink, "
    "les types de tâches que tu peux accomplir aujourd'hui et les limites de tes "
    "capacités. Distingue clairement ce que tu sais réellement faire de ce qui "
    "est encore en développement."
)


@pytest.mark.asyncio
async def test_akin_introduces_itself_without_calling_gemini_or_opportunity_tools(
    monkeypatch,
) -> None:
    async def unexpected_planner(_message: str):
        raise AssertionError("A self-description must not be sent to Gemini.")

    def unexpected_client(**_kwargs):
        raise AssertionError("A self-description must not query opportunity sources.")

    monkeypatch.setattr(agent_service, "plan_with_gemini", unexpected_planner)
    monkeypatch.setattr(agent_service.httpx, "AsyncClient", unexpected_client)

    result = await agent_service.execute_instruction(CAPABILITIES_PROMPT)

    assert result["status"] == "completed"
    assert result["intent"] == "ASK_ABOUT_AKIN"
    assert result["planning_mode"] == "deterministic_capabilities"
    assert result["tools_used"] == []
    assert result["results"] == []
    assert "assistant" in result["assistant_message"].lower()
    assert "Grants.gov" in result["assistant_message"]
    assert "recommandations entièrement personnalisées" in result["assistant_message"]


def test_capabilities_question_is_persisted_and_returned_by_authenticated_route(
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_akin_capabilities_route_test"]
    app = FastAPI()
    app.include_router(agent_routes.router)
    app.dependency_overrides[get_current_user_id] = lambda: "test-user"
    app.dependency_overrides[get_database] = lambda: db

    with TestClient(app) as client:
        response = client.post("/agent/messages", json={"message": CAPABILITIES_PROMPT})
        assert response.status_code == 200
        body = response.json()

        assert body["execution"]["intent"] == "ASK_ABOUT_AKIN"
        assert body["execution"]["tools_used"] == []
        assert body["results"] == []
        assert "Grants.gov" in body["assistant_message"]

        conversation = client.get(f"/agent/conversations/{body['conversation_id']}")
        assert conversation.status_code == 200
        assert len(conversation.json()["messages"]) == 2
        assert conversation.json()["messages"][-1]["content"] == body["assistant_message"]
