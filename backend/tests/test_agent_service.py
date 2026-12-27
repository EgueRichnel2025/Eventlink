"""Tests for Akin's deterministic opportunity tool orchestration."""

import httpx
import pytest

from app.config.settings import settings
from app.services import agent_service


def _item(
    *,
    title: str,
    opportunity_type: str = "FELLOWSHIP",
    audience: str = "INDIVIDUALS",
    segments: list[str] | None = None,
    student_relevance: str = "EARLY_CAREER_RESEARCH",
    international: str = "NOT_STATED",
) -> dict:
    return {
        "source_item_id": "source-1",
        "external_id": "12345",
        "title": title,
        "agency": "National Science Foundation",
        "publication_url": "https://example.org/opportunity/12345",
        "published_at": "2026-12-01",
        "source_updated_at": "2026-12-02",
        "metadata": {"applicant_types": ["Individuals"]},
        "classification": {
            "opportunity_type": opportunity_type,
            "target_audience": audience,
            "audience_segments": segments or ["INDIVIDUALS", "STUDENTS"],
            "student_relevance": student_relevance,
            "student_relevance_score": 70,
            "international_individual_eligibility": international,
            "funding_coverage": "AWARD_AMOUNT_PUBLISHED",
            "confidence": "HIGH",
            "evidence": [{"field": "applicant_types", "explanation": "Source evidence."}],
        },
        "attribution": "Source attribution.",
    }


def test_plan_instruction_detects_compound_french_filters() -> None:
    plan = agent_service.plan_instruction(
        "Trouve des bourses pour étudiants internationaux au Bénin"
    )

    assert plan["categories"] == ["SCHOLARSHIP"]
    assert plan["international_only"] is True
    assert plan["student_only"] is True
    assert plan["intent"] == "FIND_INTERNATIONAL_OPPORTUNITIES"


def test_international_filter_requires_explicit_allowance() -> None:
    items = [
        _item(title="Open fellowship", international="EXPLICITLY_ALLOWED"),
        _item(title="Restricted fellowship", international="EXPLICITLY_RESTRICTED"),
        _item(title="Unclear fellowship", international="NOT_STATED"),
        _item(title="Conflicting fellowship", international="CONFLICTING_SIGNALS"),
    ]
    plan = agent_service.plan_instruction(
        "Trouve des opportunités accessibles aux candidats internationaux"
    )

    results = agent_service._filter_catalog(items, plan)

    assert [item["title"] for item in results] == ["Open fellowship"]


def test_student_filter_excludes_institutional_awards() -> None:
    items = [
        _item(title="Individual fellowship"),
        _item(
            title="University scholarship support",
            opportunity_type="SCHOLARSHIP",
            audience="ORGANIZATIONS",
            segments=["HIGHER_EDUCATION_INSTITUTIONS"],
            student_relevance="INDIRECT_INSTITUTIONAL",
        ),
    ]
    plan = agent_service.plan_instruction("Trouve des programmes pour étudiants")

    results = agent_service._filter_catalog(items, plan)

    assert [item["title"] for item in results] == ["Individual fellowship"]


def test_category_filter_handles_scholarships_and_fellowships() -> None:
    items = [
        _item(title="Student scholarship", opportunity_type="SCHOLARSHIP"),
        _item(title="Postdoctoral fellowship", opportunity_type="FELLOWSHIP"),
        _item(title="University research funding", opportunity_type="RESEARCH_FUNDING"),
    ]
    plan = agent_service.plan_instruction("Trouve des bourses")

    results = agent_service._filter_catalog(items, plan)

    assert [item["title"] for item in results] == ["Student scholarship"]


class FakeUpstreamResponse:
    status_code = 200

    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        return None


class FakeAsyncClient:
    def __init__(self, *, response: FakeUpstreamResponse, **kwargs) -> None:
        self.response = response
        self.options = kwargs
        self.calls: list[dict] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return None

    async def get(self, url: str, *, params: dict, headers: dict):
        self.calls.append({"url": url, "params": params, "headers": headers})
        return self.response


@pytest.mark.asyncio
async def test_execute_instruction_returns_trace_and_source_backed_results(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "eventlink-test-service-token"
    )
    payload = {"items": [_item(title="Postdoctoral Research Fellowship")]}
    clients: list[FakeAsyncClient] = []

    def fake_client(**kwargs):
        client = FakeAsyncClient(response=FakeUpstreamResponse(payload), **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(agent_service.httpx, "AsyncClient", fake_client)

    result = await agent_service.execute_instruction(
        "Trouve un fellowship en recherche"
    )

    assert result["status"] == "completed"
    assert result["intent"] == "FIND_BY_CATEGORY"
    assert result["tools_used"] == [
        "opportunity_catalog.list",
        "opportunity_catalog.filter",
    ]
    assert result["result_count"] == 1
    assert result["results"][0]["publication_url"] == "https://example.org/opportunity/12345"
    assert result["results"][0]["evidence"][0]["field"] == "applicant_types"
    assert [step["status"] for step in result["steps"]] == [
        "completed",
        "completed",
        "completed",
        "completed",
    ]
    assert clients[0].calls[0]["params"] == {"limit": 50, "offset": 0}
    assert clients[0].calls[0]["headers"] == {
        "Accept": "application/json",
        "Authorization": "Bearer eventlink-test-service-token",
    }
    assert clients[0].options["follow_redirects"] is False
    assert clients[0].options["trust_env"] is False


@pytest.mark.asyncio
async def test_execute_instruction_asks_for_clarification_before_using_tools(monkeypatch) -> None:
    async def fake_plan(_message: str):
        return {
            "intent": "SEARCH_OPPORTUNITIES",
            "categories": [],
            "international_only": False,
            "student_only": False,
            "compare": False,
            "funding_request": False,
            "query_terms": [],
            "clarifying_question": "Tu recherches plutôt un stage ou une bourse ?",
            "planning_mode": "gemini",
        }

    async def unexpected_catalog_call(*args, **kwargs):
        raise AssertionError("Le catalogue ne doit pas être appelé avant clarification.")

    monkeypatch.setattr(agent_service, "plan_with_gemini", fake_plan)
    monkeypatch.setattr(agent_service.httpx, "AsyncClient", unexpected_catalog_call)

    result = await agent_service.execute_instruction("Trouve-moi quelque chose")

    assert result["status"] == "needs_input"
    assert result["assistant_message"] == "Tu recherches plutôt un stage ou une bourse ?"
    assert result["tools_used"] == []
    assert result["animation_state"] == "listening"
