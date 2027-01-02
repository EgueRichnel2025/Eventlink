"""Tests for Akin's authenticated conversation persistence API."""

from app.database.mongodb import get_database
from app.routes import agent_routes
from app.utils.dependencies import get_current_user_id
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient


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
        response = client.post(
            "/agent/messages", json={"message": "Trouve des bourses"}
        )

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

    assert [item["title"] for item in stored_results] == ["Official catalog fellowship"]
    assert stored_execution["result_summary"]["transient_results_not_retained"] == 1
    assert "TRANSIENT_PROVIDER_TEXT_MUST_NOT_BE_STORED" not in repr(stored_execution)
    assert "Transient Web discovery lead" not in repr(stored_execution)
    assert "CLOSED" not in repr(stored_execution)
    assert "international_organizations_humanitarian" not in repr(stored_execution)


def test_agent_persists_only_governed_official_facts_from_transient_web_leads(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_official_evidence_history_test"]
    execution = _execution()
    execution["result_count"] = 4
    execution["results"] = [
        {
            "source_item_id": "catalog-record-1",
            "title": "Persisted catalog fellowship",
            "publication_url": "https://catalog.example.test/fellowship",
        },
        {
            "source_item_id": "web-search:source-1:tavily-search-v1:approved",
            "title": "TRANSIENT_WEB_TITLE_MUST_NOT_BE_STORED",
            "publication_url": "https://search.example.test/redirect",
            "search_excerpt": "TRANSIENT_WEB_EXCERPT_MUST_NOT_BE_STORED",
            "official_page_inspection_status": "INSPECTED",
            "official_page_storage_allowed": True,
            "official_page_reporting_allowed": True,
            "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "official_page_url": "https://provider.example.test/fellowship?cohort=2027",
            "official_page_fetched_at": "2027-01-01T08:05:00Z",
            "official_page_field_statuses": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "evidence_status": "CONFIRMED",
                    "reason": "Raw reason must not be stored.",
                },
                {
                    "field_path": "eligibility.countries",
                    "status": "MISSING",
                    "evidence_status": "MISSING",
                    "reason": "No country list was found.",
                },
            ],
            "official_page_facts": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "value": "USD 5,000 / month; stipend support stated",
                    "source_url": "https://provider.example.test/fellowship?cohort=2027",
                    "observed_at": "2027-01-01T08:05:00Z",
                    "locator": "body_text",
                    "evidence_status": "CONFIRMED",
                }
            ],
            "official_page_source_conflicts": [
                {
                    "existing_record_value": "OTHER_SOURCE_PRIVATE_CONTEXT_MUST_NOT_BE_STORED"
                }
            ],
        },
        {
            "source_item_id": "web-search:source-1:tavily-search-v1:storage-denied",
            "title": "STORAGE_DENIED_TRANSIENT_TITLE_MUST_NOT_BE_STORED",
            "publication_url": "https://search.example.test/storage-denied",
            "official_page_inspection_status": "STORAGE_NOT_APPROVED",
            "official_page_storage_allowed": False,
            "official_page_reporting_allowed": False,
            "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "official_page_url": "https://provider.example.test/storage-denied",
            "official_page_fetched_at": "2027-01-01T08:05:00Z",
            "official_page_facts": [],
            "official_page_field_statuses": [],
        },
        {
            "source_item_id": "web-search:source-1:tavily-search-v1:unapproved",
            "title": "UNAPPROVED_TRANSIENT_TITLE_MUST_NOT_BE_STORED",
            "publication_url": "https://search.example.test/unapproved",
            "official_page_inspection_status": "REPORTING_NOT_APPROVED",
            "official_page_storage_allowed": True,
            "official_page_reporting_allowed": False,
            "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "official_page_url": "https://provider.example.test/unapproved",
            "official_page_fetched_at": "2027-01-01T08:05:00Z",
            "official_page_facts": [],
            "official_page_field_statuses": [],
        },
    ]
    execution["result_summary"] = {"catalog_count": 1, "web_search_count": 3}

    async def fake_execute(_message: str) -> dict:
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        response = client.post(
            "/agent/messages",
            json={"message": "Trouve une bourse de recherche"},
        )
        assert response.status_code == 200
        body = response.json()
        assert len(body["results"]) == 4
        detail = client.get(f"/agent/conversations/{body['conversation_id']}")
        assert detail.status_code == 200
        stored_execution = detail.json()["executions"][0]

    assert [item["title"] for item in stored_execution["results"]] == [
        "Persisted catalog fellowship"
    ]
    evidence = stored_execution["official_page_evidence"]
    assert len(evidence) == 1
    assert evidence[0]["provider_source_id"] == "01a2b801-67ad-7476-8a49-deb5da6da4ac"
    assert (
        evidence[0]["page_url"]
        == "https://provider.example.test/fellowship?cohort=2027"
    )
    assert evidence[0]["facts"][0]["value"] == (
        "USD 5,000 / month; stipend support stated"
    )
    assert evidence[0]["field_statuses"][1]["evidence_status"] == "MISSING"
    assert stored_execution["result_summary"]["transient_results_not_retained"] == 3
    assert stored_execution["result_summary"]["official_page_evidence_retained"] == 1
    stored_text = repr(stored_execution)
    assert "TRANSIENT_WEB_TITLE_MUST_NOT_BE_STORED" not in stored_text
    assert "TRANSIENT_WEB_EXCERPT_MUST_NOT_BE_STORED" not in stored_text
    assert "UNAPPROVED_TRANSIENT_TITLE_MUST_NOT_BE_STORED" not in stored_text
    assert "STORAGE_DENIED_TRANSIENT_TITLE_MUST_NOT_BE_STORED" not in stored_text
    assert "OTHER_SOURCE_PRIVATE_CONTEXT_MUST_NOT_BE_STORED" not in stored_text
    assert "Raw reason must not be stored" not in stored_text


def test_agent_answers_official_evidence_follow_up_without_running_search(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_evidence_memory_route_test"]
    execution = _execution()
    execution["results"] = [
        {
            "source_item_id": "web-search:source-1:tavily-search-v1:memory",
            "title": "TRANSIENT_TITLE_MUST_NOT_ENTER_MEMORY_REPLY",
            "publication_url": "https://search.example.test/redirect",
            "official_page_inspection_status": "INSPECTED",
            "official_page_storage_allowed": True,
            "official_page_reporting_allowed": True,
            "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "official_page_url": "https://provider.example.test/program",
            "official_page_fetched_at": "2027-01-01T08:05:00Z",
            "official_page_field_statuses": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "evidence_status": "CONFIRMED",
                }
            ],
            "official_page_facts": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "value": "USD 5,000 / month; accommodation support stated",
                    "source_url": "https://provider.example.test/program",
                    "observed_at": "2027-01-01T08:05:00Z",
                    "locator": "Official funding section",
                    "evidence_status": "CONFIRMED",
                }
            ],
        }
    ]
    calls = 0

    async def fake_execute(_message: str) -> dict:
        nonlocal calls
        calls += 1
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        first = client.post("/agent/messages", json={"message": "Trouve une bourse"})
        assert first.status_code == 200
        conversation_id = first.json()["conversation_id"]

        async def unexpected_search(_message: str) -> dict:
            raise AssertionError(
                "Akin should answer from saved evidence without searching"
            )

        monkeypatch.setattr(agent_routes, "execute_instruction", unexpected_search)
        follow_up = client.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Et pour l'hébergement ?",
            },
        )
        assert follow_up.status_code == 200
        body = follow_up.json()
        assert body["execution"]["intent"] == "REFERENCE_PRIOR_OFFICIAL_EVIDENCE"
        assert body["result_summary"]["new_search_performed"] is False
        assert "accommodation support stated" in body["assistant_message"]
        assert (
            "TRANSIENT_TITLE_MUST_NOT_ENTER_MEMORY_REPLY"
            not in body["assistant_message"]
        )

        history = client.get(f"/agent/conversations/{conversation_id}")
        assert history.status_code == 200
        executions = history.json()["executions"]
        assert len(executions) == 2
        assert executions[1]["intent"] == "REFERENCE_PRIOR_OFFICIAL_EVIDENCE"

    assert calls == 1


def test_official_evidence_memory_cannot_be_read_from_another_users_conversation(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_evidence_memory_isolation_test"]
    execution = _execution()
    execution["official_page_evidence"] = [
        {
            "provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "page_url": "https://private.example.test/program",
            "fetched_at": "2027-01-01T08:05:00Z",
            "field_statuses": [],
            "facts": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "value": "Private conversation evidence must stay private",
                    "source_url": "https://private.example.test/program",
                    "observed_at": "2027-01-01T08:05:00Z",
                    "locator": "Official funding section",
                    "evidence_status": "CONFIRMED",
                }
            ],
        }
    ]
    calls = 0

    async def fake_execute(_message: str) -> dict:
        nonlocal calls
        calls += 1
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as owner:
        created = owner.post("/agent/messages", json={"message": "Trouve une bourse"})
        assert created.status_code == 200
        conversation_id = created.json()["conversation_id"]

    with TestClient(_app(user_id="user-b", db=db)) as other_user:
        response = other_user.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Et pour le financement ?",
            },
        )

    assert response.status_code == 404
    assert "Private conversation evidence must stay private" not in response.text
    assert calls == 1


def test_agent_persists_compact_catalogue_memory_and_reuses_it_without_search(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_catalogue_memory_route_test"]
    execution = _execution()
    execution["results"] = [
        {
            "source_item_id": "catalog:research-fellowship-2027",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "AI Research Fellowship",
            "publication_url": "https://funding.example.test/fellowship",
            "application_url": "https://funding.example.test/apply",
            "agency": "Research Foundation",
            "close_date": "15 March 2027",
            "application_status": "OPEN_UNTIL_DATE",
            "application_status_label": "Date limite non dépassée communiquée ; ouverture actuelle à confirmer",
            "publication_freshness": "RECENT_PUBLICATION",
            "funding_coverage": "AWARD_AMOUNT_PUBLISHED",
            "funding_evidence_status": "CONFIRMED",
            "funding_benefits": ["Accommodation", "Travel"],
            "benin_specific_eligibility": "NOT_STATED",
            "benin_eligibility_evidence_status": "MISSING",
            "international_individual_eligibility": "EXPLICITLY_ALLOWED",
            "international_eligibility_evidence_status": "CONFIRMED",
            "evidence": [
                {"explanation": "CATALOGUE_RAW_EXPLANATION_MUST_NOT_ENTER_MEMORY"}
            ],
            "eligibility_text": "CATALOGUE_RAW_ELIGIBILITY_TEXT_MUST_NOT_ENTER_MEMORY",
            "warnings": ["CATALOGUE_RAW_WARNING_MUST_NOT_ENTER_MEMORY"],
        },
        {
            "source_item_id": "web-search:source-1:lead",
            "source_verification_status": "WEB_LINK_ONLY",
            "title": "TRANSIENT_WEB_MEMORY_TITLE_MUST_NOT_BE_STORED",
            "publication_url": "https://search.example.test/lead",
        },
    ]
    execution["result_summary"] = {"catalog_count": 1, "web_search_count": 1}
    calls = 0

    async def fake_execute(_message: str) -> dict:
        nonlocal calls
        calls += 1
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        first = client.post(
            "/agent/messages", json={"message": "Trouve une bourse de recherche"}
        )
        assert first.status_code == 200
        conversation_id = first.json()["conversation_id"]
        detail = client.get(f"/agent/conversations/{conversation_id}")
        assert detail.status_code == 200
        stored_execution = detail.json()["executions"][0]
        assert len(stored_execution["results"]) == 1
        memory = stored_execution["catalog_opportunity_memory"]
        assert len(memory) == 1
        assert memory[0]["source_item_id"] == "catalog:research-fellowship-2027"
        assert memory[0]["funding_benefits"] == ["Accommodation", "Travel support"]
        assert (
            stored_execution["result_summary"]["catalog_opportunities_memory_retained"]
            == 1
        )
        memory_text = repr(memory)
        assert "CATALOGUE_RAW_EXPLANATION_MUST_NOT_ENTER_MEMORY" not in memory_text
        assert "CATALOGUE_RAW_ELIGIBILITY_TEXT_MUST_NOT_ENTER_MEMORY" not in memory_text
        assert "CATALOGUE_RAW_WARNING_MUST_NOT_ENTER_MEMORY" not in memory_text
        assert "TRANSIENT_WEB_MEMORY_TITLE_MUST_NOT_BE_STORED" not in repr(
            stored_execution
        )

        async def unexpected_search(_message: str) -> dict:
            raise AssertionError(
                "A saved catalogue follow-up must not run a new search"
            )

        monkeypatch.setattr(agent_routes, "execute_instruction", unexpected_search)
        follow_up = client.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Et pour la date limite ?",
            },
        )
        assert follow_up.status_code == 200
        body = follow_up.json()
        assert body["execution"]["intent"] == "REFERENCE_PRIOR_CATALOG_OPPORTUNITY"
        assert body["result_summary"]["new_search_performed"] is False
        assert "15 March 2027" in body["assistant_message"]
        assert "funding.example.test/fellowship" in body["assistant_message"]
        assert calls == 1

        restored = client.get(f"/agent/conversations/{conversation_id}")
        assert restored.status_code == 200
        executions = restored.json()["executions"]
        assert len(executions) == 2
        assert executions[1]["intent"] == "REFERENCE_PRIOR_CATALOG_OPPORTUNITY"


def test_catalogue_memory_does_not_reuse_legacy_raw_results_without_snapshot(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_catalogue_memory_legacy_test"]
    from bson import ObjectId

    conversation_id = ObjectId()
    awaitable_insert = db.agent_conversations.insert_one(
        {
            "_id": conversation_id,
            "user_id": "user-a",
            "title": "Earlier search",
            "messages": [],
            "executions": [
                {
                    "id": "legacy-run",
                    "completed_at": "2027-01-01T08:00:00Z",
                    "results": [
                        {
                            "source_item_id": "catalog:legacy",
                            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
                            "title": "Legacy opportunity",
                            "publication_url": "https://legacy.example.test/item",
                        }
                    ],
                }
            ],
        }
    )
    import asyncio

    asyncio.run(awaitable_insert)
    calls = 0

    async def fake_execute(_message: str) -> dict:
        nonlocal calls
        calls += 1
        return _execution()

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        response = client.post(
            "/agent/messages",
            json={
                "conversation_id": str(conversation_id),
                "message": "Et pour le financement ?",
            },
        )

    assert response.status_code == 200
    assert calls == 1
    assert (
        response.json()["execution"]["intent"] != "REFERENCE_PRIOR_CATALOG_OPPORTUNITY"
    )


def test_catalogue_evidence_memory_cannot_be_read_from_another_users_thread(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_catalogue_memory_isolation_test"]
    execution = _execution()
    execution["results"] = [
        {
            "source_item_id": "catalog:owner-only",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "Owner-only catalogue opportunity",
            "publication_url": "https://private.example.test/opportunity",
            "funding_coverage": "AWARD_AMOUNT_PUBLISHED",
        }
    ]
    calls = 0

    async def fake_execute(_message: str) -> dict:
        nonlocal calls
        calls += 1
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as owner:
        created = owner.post("/agent/messages", json={"message": "Trouve une bourse"})
        assert created.status_code == 200
        conversation_id = created.json()["conversation_id"]

    with TestClient(_app(user_id="user-b", db=db)) as other_user:
        response = other_user.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Et pour le financement ?",
            },
        )

    assert response.status_code == 404
    assert "Owner-only catalogue opportunity" not in response.text
    assert calls == 1


def test_catalogue_memory_complements_official_page_when_topic_is_not_observed(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_catalogue_memory_complement_test"]
    execution = _execution()
    execution["results"] = [
        {
            "source_item_id": "catalog:accommodation-program",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "Research Fellowship with Accommodation",
            "publication_url": "https://catalog.example.test/fellowship",
            "funding_benefits": ["Accommodation"],
            "funding_coverage": "PARTIAL_FUNDING_EXPLICIT",
            "funding_evidence_status": "CONFIRMED",
        },
        {
            "source_item_id": "web-search:source-1:inspected-page",
            "source_verification_status": "OFFICIAL_PAGE_INSPECTED",
            "official_page_inspection_status": "INSPECTED",
            "official_page_storage_allowed": True,
            "official_page_reporting_allowed": True,
            "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "official_page_url": "https://provider.example.test/program",
            "official_page_fetched_at": "2027-01-01T08:05:00Z",
            "official_page_field_statuses": [
                {
                    "field_path": "eligibility.countries",
                    "status": "MISSING",
                    "evidence_status": "MISSING",
                    "reason": "Not relevant to the requested accommodation information.",
                }
            ],
            "official_page_facts": [],
        },
    ]

    async def fake_execute(_message: str) -> dict:
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        first = client.post("/agent/messages", json={"message": "Trouve une bourse"})
        assert first.status_code == 200
        conversation_id = first.json()["conversation_id"]

        async def unexpected_search(_message: str) -> dict:
            raise AssertionError("A saved conversation memory must not rediscover")

        monkeypatch.setattr(agent_routes, "execute_instruction", unexpected_search)
        follow_up = client.post(
            "/agent/messages",
            json={"conversation_id": conversation_id, "message": "Et le logement ?"},
        )

    assert follow_up.status_code == 200
    body = follow_up.json()
    assert body["execution"]["intent"] == "REFERENCE_PRIOR_CATALOG_OPPORTUNITY"
    assert "Hébergement" in body["assistant_message"]
    assert "catalog.example.test/fellowship" in body["assistant_message"]
    assert "provider.example.test/program" not in body["assistant_message"]


def test_official_page_memory_keeps_priority_when_it_answers_the_requested_topic(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_memory_source_priority_test"]
    execution = _execution()
    execution["results"] = [
        {
            "source_item_id": "catalog:accommodation-program",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "Catalogue programme",
            "publication_url": "https://catalog.example.test/program",
            "funding_benefits": ["Accommodation"],
        },
        {
            "source_item_id": "web-search:source-1:official-page",
            "title": "TRANSIENT_WEB_TITLE_MUST_NOT_BE_USED",
            "publication_url": "https://search.example.test/redirect",
            "official_page_inspection_status": "INSPECTED",
            "official_page_storage_allowed": True,
            "official_page_reporting_allowed": True,
            "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "official_page_url": "https://provider.example.test/program",
            "official_page_fetched_at": "2027-01-01T08:05:00Z",
            "official_page_field_statuses": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "evidence_status": "CONFIRMED",
                }
            ],
            "official_page_facts": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "value": "accommodation support stated",
                    "source_url": "https://provider.example.test/program",
                    "observed_at": "2027-01-01T08:05:00Z",
                    "locator": "Official funding section",
                    "evidence_status": "CONFIRMED",
                }
            ],
        },
    ]

    async def fake_execute(_message: str) -> dict:
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        first = client.post("/agent/messages", json={"message": "Trouve une bourse"})
        assert first.status_code == 200
        conversation_id = first.json()["conversation_id"]

        async def unexpected_search(_message: str) -> dict:
            raise AssertionError("A saved evidence answer must not rediscover")

        monkeypatch.setattr(agent_routes, "execute_instruction", unexpected_search)
        follow_up = client.post(
            "/agent/messages",
            json={"conversation_id": conversation_id, "message": "Et le logement ?"},
        )

    assert follow_up.status_code == 200
    body = follow_up.json()
    assert body["execution"]["intent"] == "REFERENCE_PRIOR_OFFICIAL_EVIDENCE"
    assert "accommodation support stated" in body["assistant_message"]
    assert "provider.example.test/program" in body["assistant_message"]
    assert "catalog.example.test/program" not in body["assistant_message"]
    assert "TRANSIENT_WEB_TITLE_MUST_NOT_BE_USED" not in body["assistant_message"]


def test_agent_compares_saved_catalogue_opportunities_without_running_search(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_catalogue_comparison_route_test"]
    execution = _execution()
    execution["results"] = [
        {
            "source_item_id": "catalog:ai-fellowship",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "AI Research Fellowship",
            "publication_url": "https://funding.example.test/ai-fellowship",
            "application_url": "https://funding.example.test/ai-apply",
            "close_date": "15 March 2027",
            "application_status": "OPEN_UNTIL_DATE",
            "funding_coverage": "AWARD_AMOUNT_PUBLISHED",
            "funding_benefits": ["Accommodation"],
            "benin_specific_eligibility": "NOT_STATED",
            "benin_eligibility_evidence_status": "MISSING",
            "student_target_eligibility": "EXPLICITLY_CONFIRMED",
            "audience_segments": ["STUDENTS"],
            "professional_fields": ["Artificial Intelligence"],
        },
        {
            "source_item_id": "catalog:climate-grant",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "Climate Research Grant",
            "publication_url": "https://funding.example.test/climate-grant",
            "application_url": "https://funding.example.test/climate-apply",
            "close_date": "30 April 2027",
            "application_status": "OPEN_UNTIL_DATE",
            "funding_coverage": "PARTIAL_FUNDING_EXPLICIT",
            "funding_benefits": ["Travel support"],
            "benin_specific_eligibility": "EXPLICITLY_ALLOWED",
            "benin_eligibility_evidence_status": "CONFIRMED",
            "student_target_eligibility": "NOT_STATED",
            "audience_segments": ["RESEARCHERS"],
            "professional_fields": ["Climate Science"],
        },
    ]
    execution["result_count"] = 2
    execution["result_summary"] = {"catalog_count": 2}
    calls = 0

    async def fake_execute(_message: str) -> dict:
        nonlocal calls
        calls += 1
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        first = client.post(
            "/agent/messages", json={"message": "Trouve deux opportunités"}
        )
        assert first.status_code == 200
        conversation_id = first.json()["conversation_id"]
        detail = client.get(f"/agent/conversations/{conversation_id}")
        assert detail.status_code == 200
        assert len(detail.json()["executions"][0]["catalog_opportunity_memory"]) == 2

        async def unexpected_search(_message: str) -> dict:
            raise AssertionError(
                "A saved catalogue comparison must not run a new search"
            )

        monkeypatch.setattr(agent_routes, "execute_instruction", unexpected_search)
        comparison = client.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Compare ces deux opportunités",
            },
        )
        assert comparison.status_code == 200
        body = comparison.json()
        assert body["execution"]["intent"] == "COMPARE_PRIOR_CATALOG_OPPORTUNITIES"
        assert body["execution"]["planning_mode"] == "conversation_catalog_comparison"
        assert body["result_summary"]["new_search_performed"] is False
        assert body["result_summary"]["catalog_opportunities_compared"] == 2
        assert "AI Research Fellowship" in body["assistant_message"]
        assert "Climate Research Grant" in body["assistant_message"]
        assert "funding.example.test/ai-fellowship" in body["assistant_message"]
        assert "funding.example.test/climate-grant" in body["assistant_message"]
        assert calls == 1

        monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)
        new_discovery = client.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Trouve d'autres bourses similaires",
            },
        )
        assert new_discovery.status_code == 200
        assert new_discovery.json()["execution"]["intent"] == "BROWSE_OPPORTUNITIES"
        assert calls == 2

        restored = client.get(f"/agent/conversations/{conversation_id}")
        assert restored.status_code == 200
        executions = restored.json()["executions"]
        assert len(executions) == 3
        assert executions[1]["intent"] == "COMPARE_PRIOR_CATALOG_OPPORTUNITIES"
        assert executions[-1]["intent"] == "BROWSE_OPPORTUNITIES"


def test_catalogue_comparison_cannot_read_another_users_conversation(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_catalogue_comparison_owner_test"]
    execution = _execution()
    execution["results"] = [
        {
            "source_item_id": f"catalog:private-{index}",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": f"Private opportunity {index}",
            "publication_url": f"https://private.example.test/{index}",
        }
        for index in range(2)
    ]
    calls = 0

    async def fake_execute(_message: str) -> dict:
        nonlocal calls
        calls += 1
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as owner:
        created = owner.post("/agent/messages", json={"message": "Trouve deux bourses"})
        assert created.status_code == 200
        conversation_id = created.json()["conversation_id"]

    with TestClient(_app(user_id="user-b", db=db)) as other_user:
        response = other_user.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Compare ces opportunités",
            },
        )

    assert response.status_code == 404
    assert "Private opportunity" not in response.text
    assert calls == 1


def test_agent_compares_catalogue_with_exactly_linked_official_page_memory(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_catalogue_official_comparison_test"]
    publication_url = "https://provider.example.test/program?cohort=2027"
    execution = _execution()
    execution["completed_at"] = "2027-01-01T08:00:00Z"
    execution["results"] = [
        {
            "source_item_id": "catalog:program-2027",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "Research Fellowship 2027",
            "publication_url": publication_url,
            "benin_specific_eligibility": "NOT_STATED",
            "benin_eligibility_evidence_status": "MISSING",
            "funding_coverage": "PARTIAL_FUNDING_EXPLICIT",
            "funding_evidence_status": "CONFIRMED",
        },
        {
            "source_item_id": "web-search:source-1:official-program",
            "title": "TRANSIENT_OFFICIAL_SEARCH_TITLE_MUST_NOT_BE_STORED",
            "publication_url": "https://search.example.test/redirect",
            "official_page_inspection_status": "INSPECTED",
            "official_page_storage_allowed": True,
            "official_page_reporting_allowed": True,
            "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "official_page_url": publication_url,
            "official_page_fetched_at": "2027-01-01T09:00:00Z",
            "official_page_field_statuses": [
                {
                    "field_path": "eligibility.countries",
                    "status": "MISSING",
                    "evidence_status": "MISSING",
                    "reason": "Raw reason must not be stored.",
                }
            ],
            "official_page_facts": [
                {
                    "field_path": "funding.description",
                    "status": "EXPLICIT",
                    "value": "USD 5,000 / month; stipend support stated",
                    "source_url": publication_url,
                    "observed_at": "2027-01-01T09:00:00Z",
                    "locator": "Funding section",
                    "evidence_status": "CONFIRMED",
                }
            ],
        },
    ]

    async def fake_execute(_message: str) -> dict:
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        first = client.post("/agent/messages", json={"message": "Trouve une bourse"})
        assert first.status_code == 200
        conversation_id = first.json()["conversation_id"]
        detail = client.get(f"/agent/conversations/{conversation_id}")
        assert detail.status_code == 200
        stored = detail.json()["executions"][0]
        evidence = stored["official_page_evidence"][0]
        assert (
            evidence["catalogue_reference"]["source_item_id"] == "catalog:program-2027"
        )
        assert evidence["catalogue_reference"]["publication_url"] == publication_url
        assert (
            stored["result_summary"]["official_page_evidence_linked_to_catalogue"] == 1
        )
        assert "TRANSIENT_OFFICIAL_SEARCH_TITLE_MUST_NOT_BE_STORED" not in repr(stored)

        async def unexpected_search(_message: str) -> dict:
            raise AssertionError("Saved catalogue and official evidence must be reused")

        monkeypatch.setattr(agent_routes, "execute_instruction", unexpected_search)
        comparison = client.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Compare la fiche aux preuves officielles",
            },
        )
        assert comparison.status_code == 200
        body = comparison.json()

    assert body["execution"]["intent"] == "COMPARE_CATALOG_AND_OFFICIAL_EVIDENCE"
    assert body["result_summary"]["official_evidence_catalogue_links"] == 1
    assert "Research Fellowship 2027" in body["assistant_message"]
    assert "USD 5,000 / month; stipend support stated" in body["assistant_message"]
    assert "Admissibilité non précisée" in body["assistant_message"]
    assert "NOT_STATED" not in body["assistant_message"]
    assert body["result_summary"]["new_search_performed"] is False

    with TestClient(_app(user_id="user-b", db=db)) as other_user:
        unauthorized = other_user.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Compare la fiche aux preuves officielles",
            },
        )

    assert unauthorized.status_code == 404


def test_agent_does_not_link_one_official_page_to_ambiguous_catalogue_urls(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_ambiguous_catalogue_link_test"]
    publication_url = "https://provider.example.test/shared-page"
    execution = _execution()
    execution["results"] = [
        {
            "source_item_id": "catalog:record-one",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "First catalogue record",
            "publication_url": publication_url,
        },
        {
            "source_item_id": "catalog:record-two",
            "source_verification_status": "CATALOG_SOURCE_CLASSIFICATION",
            "title": "Second catalogue record",
            "publication_url": publication_url,
        },
        {
            "source_item_id": "web-search:source-1:ambiguous-page",
            "title": "TRANSIENT_TITLE_MUST_NOT_BE_STORED",
            "publication_url": "https://search.example.test/redirect",
            "official_page_inspection_status": "INSPECTED",
            "official_page_storage_allowed": True,
            "official_page_reporting_allowed": True,
            "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
            "official_page_url": publication_url,
            "official_page_fetched_at": "2027-01-01T09:00:00Z",
            "official_page_field_statuses": [
                {
                    "field_path": "application.deadline",
                    "status": "MISSING",
                    "evidence_status": "MISSING",
                }
            ],
            "official_page_facts": [],
        },
    ]

    async def fake_execute(_message: str) -> dict:
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)

    with TestClient(_app(user_id="user-a", db=db)) as client:
        response = client.post("/agent/messages", json={"message": "Trouve une bourse"})
        assert response.status_code == 200
        detail = client.get(
            f"/agent/conversations/{response.json()['conversation_id']}"
        )
        assert detail.status_code == 200
        stored = detail.json()["executions"][0]

    evidence = stored["official_page_evidence"][0]
    assert "catalogue_reference" not in evidence
    assert "official_page_evidence_linked_to_catalogue" not in stored["result_summary"]


def test_agent_reuses_official_page_history_to_explain_observed_changes(
    monkeypatch,
) -> None:
    mongo = AsyncMongoMockClient()
    db = mongo["eventlink_agent_official_history_test"]
    timestamps = iter(("2026-12-01T08:00:00Z", "2027-01-01T08:00:00Z"))
    values = iter(("USD 5,000 / month", "USD 6,000 / month"))

    async def fake_execute(_message: str) -> dict:
        execution = _execution()
        fetched_at = next(timestamps)
        value = next(values)
        page_url = "https://provider.example.test/fellowship"
        execution["results"] = [
            {
                "source_item_id": f"web-search:source:{fetched_at}",
                "official_page_inspection_status": "INSPECTED",
                "official_page_storage_allowed": True,
                "official_page_reporting_allowed": True,
                "official_page_provider_source_id": "01a2b801-67ad-7476-8a49-deb5da6da4ac",
                "official_page_url": page_url,
                "official_page_fetched_at": fetched_at,
                "official_page_field_statuses": [
                    {
                        "field_path": "funding.description",
                        "status": "EXPLICIT",
                        "evidence_status": "CONFIRMED",
                    }
                ],
                "official_page_facts": [
                    {
                        "field_path": "funding.description",
                        "status": "EXPLICIT",
                        "value": value,
                        "source_url": page_url,
                        "observed_at": fetched_at,
                        "locator": "body_text",
                        "evidence_status": "CONFIRMED",
                    }
                ],
            }
        ]
        return execution

    monkeypatch.setattr(agent_routes, "execute_instruction", fake_execute)
    with TestClient(_app(user_id="user-a", db=db)) as client:
        first = client.post(
            "/agent/messages", json={"message": "Recherche une opportunité"}
        )
        assert first.status_code == 200
        conversation_id = first.json()["conversation_id"]
        second = client.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Trouve une autre annonce",
            },
        )
        assert second.status_code == 200

        async def unexpected_search(_message: str) -> dict:
            raise AssertionError("Saved official-page history must be reused")

        monkeypatch.setattr(agent_routes, "execute_instruction", unexpected_search)
        history = client.post(
            "/agent/messages",
            json={
                "conversation_id": conversation_id,
                "message": "Qu'est-ce qui a changé depuis le dernier contrôle ?",
            },
        )

    assert history.status_code == 200
    body = history.json()
    assert body["execution"]["intent"] == "REVIEW_OFFICIAL_EVIDENCE_HISTORY"
    assert body["result_summary"]["official_evidence_pages_compared"] == 1
    assert "USD 5,000 / month" in body["assistant_message"]
    assert "USD 6,000 / month" in body["assistant_message"]
    assert body["result_summary"]["new_search_performed"] is False
