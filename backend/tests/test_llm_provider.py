"""Tests for Akin's optional Gemini planning adapter."""

import pytest

from app.config.settings import _load_gemini_api_key, settings
from app.services import llm_provider


@pytest.mark.asyncio
async def test_planner_returns_none_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(settings, "AKIN_LLM_PROVIDER", "none")
    assert await llm_provider.plan_with_gemini("Trouve des bourses") is None


def test_validate_plan_only_keeps_allowlisted_categories() -> None:
    plan = llm_provider._validate_plan(
        {
            "categories": ["SCHOLARSHIP", "DELETE_DATABASE", "INTERNSHIP"],
            "international_only": True,
            "student_only": True,
            "compare": False,
            "funding_request": True,
            "query_terms": ["Intelligence artificielle", "étudiants", "!!!"],
            "clarifying_question": "",
            "reasoning_task_ids": ["catalog_discovery", "comparison", "run_shell"],
        },
        "Trouve des bourses pour étudiants internationaux en intelligence artificielle",
    )

    assert plan["categories"] == ["SCHOLARSHIP"]
    assert plan["international_preference"] is True
    assert plan["student_preference"] is True
    assert plan["require_explicit_international_eligibility"] is False
    assert plan["query_terms"] == ["artificial intelligence"]
    assert plan["planning_mode"] == "gemini"
    assert plan["planner_prompt_version"] == "akin-search-planner-2.1.0"
    assert plan["reasoning_task_ids"] == ["catalog_discovery", "comparison"]
    assert "reasoning_task_ids" in llm_provider._RESPONSE_SCHEMA["required"]


def test_model_cannot_invent_terms_or_escalate_soft_preferences_to_hard_filters() -> (
    None
):
    plan = llm_provider._validate_plan(
        {
            "categories": ["RESEARCH_FUNDING"],
            "international_preference": True,
            "require_explicit_international_eligibility": True,
            "student_preference": True,
            "require_explicit_student_target": True,
            "compare": False,
            "funding_preference": True,
            "require_explicit_full_funding": True,
            "query_terms": ["quantum computing", "PhD", "United States"],
            "clarifying_question": "",
        },
        "Trouve des opportunités internationales en intelligence artificielle",
    )

    assert plan["categories"] == []
    assert plan["international_preference"] is True
    assert plan["require_explicit_international_eligibility"] is False
    assert plan["student_preference"] is False
    assert plan["require_explicit_student_target"] is False
    assert plan["require_explicit_full_funding"] is False
    assert plan["query_terms"] == ["artificial intelligence"]
    assert plan["reasoning_task_ids"] == []


def test_planner_rejects_non_list_reasoning_task_ids() -> None:
    plan = llm_provider._validate_plan(
        {
            "categories": ["SCHOLARSHIP"],
            "query_terms": [],
            "clarifying_question": "",
            "reasoning_task_ids": "comparison",
        },
        "Trouve des bourses",
    )

    assert plan["reasoning_task_ids"] == []


def test_planner_prompt_is_external_versioned_and_contains_no_hallucination_rules() -> (
    None
):
    assert llm_provider._PROMPT_PATH.is_file()
    assert llm_provider.PROMPT_VERSION == "2.1.0"
    assert (
        "Tu ne disposes d'aucune donnée d'opportunité"
        in llm_provider._SYSTEM_INSTRUCTION
    )
    assert (
        "Tu ne transformes jamais une absence de mention en autorisation"
        in llm_provider._SYSTEM_INSTRUCTION
    )


@pytest.mark.asyncio
async def test_gemini_planner_sends_bounded_structured_request(monkeypatch) -> None:
    monkeypatch.setattr(settings, "AKIN_LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "AKIN_LLM_MODEL", "test-model")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": (
                                        '{"categories":["SCHOLARSHIP"],'
                                        '"international_only":true,"student_only":true,'
                                        '"compare":false,"funding_request":true,'
                                        '"query_terms":["intelligence artificielle"],'
                                        '"clarifying_question":"",'
                                    '"reasoning_task_ids":["catalog_discovery","comparison"]}'
                                    )
                                }
                            ]
                        }
                    }
                ]
            }

    class FakeClient:
        def __init__(self, **kwargs):
            self.options = kwargs
            self.request = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, json):
            self.request = {"url": url, "headers": headers, "json": json}
            assert url.endswith("/models/test-model:generateContent")
            assert headers["x-goog-api-key"] == "test-key"
            assert json["generationConfig"]["maxOutputTokens"] == 512
            assert json["generationConfig"]["responseMimeType"] == "application/json"
            return FakeResponse()

    monkeypatch.setattr(llm_provider.httpx, "AsyncClient", FakeClient)

    plan = await llm_provider.plan_with_gemini(
        "Trouve des bourses en intelligence artificielle accessibles aux étudiants béninois"
    )

    assert plan is not None
    assert plan["categories"] == ["SCHOLARSHIP"]
    assert plan["international_only"] is True
    assert plan["planning_mode"] == "gemini"
    assert plan["reasoning_task_ids"] == ["catalog_discovery", "comparison"]


@pytest.mark.asyncio
async def test_gemini_provider_requires_key_and_model(monkeypatch) -> None:
    monkeypatch.setattr(settings, "AKIN_LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "AKIN_LLM_MODEL", "")

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        await llm_provider.plan_with_gemini("Bonjour Akin")


def test_gemini_key_loads_only_from_private_local_file(tmp_path, monkeypatch) -> None:
    key_file = tmp_path / "gemini-api.key"
    key_file.write_text("private-test-key", encoding="utf-8")
    key_file.chmod(0o600)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY_FILE", str(key_file))

    assert _load_gemini_api_key() == "private-test-key"


def test_gemini_key_rejects_world_readable_file(tmp_path, monkeypatch) -> None:
    key_file = tmp_path / "gemini-api.key"
    key_file.write_text("private-test-key", encoding="utf-8")
    key_file.chmod(0o644)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY_FILE", str(key_file))

    assert _load_gemini_api_key() == ""


@pytest.mark.asyncio
async def test_gemini_planner_retries_one_transient_server_error(monkeypatch) -> None:
    monkeypatch.setattr(settings, "AKIN_LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "AKIN_LLM_MODEL", "test-model")

    class FakeResponse:
        def __init__(self, status_code: int, body: dict | None = None):
            self.status_code = status_code
            self.body = body or {}

        def raise_for_status(self):
            if self.status_code >= 400:
                import httpx

                request = httpx.Request("POST", "https://example.test")
                response = httpx.Response(self.status_code, request=request)
                raise httpx.HTTPStatusError(
                    "temporary failure", request=request, response=response
                )

        def json(self):
            return self.body

    structured = {
        "categories": ["SCHOLARSHIP"],
        "international_only": True,
        "student_only": True,
        "compare": False,
        "funding_request": False,
        "query_terms": ["IA"],
        "clarifying_question": "",
        "reasoning_task_ids": ["catalog_discovery", "comparison"],
    }
    ok_body = {
        "candidates": [
            {"content": {"parts": [{"text": __import__("json").dumps(structured)}]}}
        ]
    }

    class FakeClient:
        calls = 0

        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            self.__class__.calls += 1
            if self.__class__.calls == 1:
                return FakeResponse(503)
            return FakeResponse(200, ok_body)

    monkeypatch.setattr(llm_provider.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(llm_provider.asyncio, "sleep", lambda _: _instant_sleep())

    plan = await llm_provider.plan_with_gemini("Trouve des bourses internationales")
    assert FakeClient.calls == 2
    assert plan["planning_mode"] == "gemini"


async def _instant_sleep() -> None:
    return None
