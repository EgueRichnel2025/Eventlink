"""Tests for the authenticated EventLink-to-Opportunity-Agent proxy."""

from app.config.settings import settings
from app.database.mongodb import get_database
from app.routes import opportunity_routes
from app.utils.dependencies import get_current_user_id
from fastapi import FastAPI
from fastapi.testclient import TestClient


class FakeUpstreamResponse:
    def __init__(self, *, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import httpx

            request = httpx.Request(
                "GET", "http://opportunity-agent.test/api/v1/opportunities"
            )
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError(
                "upstream error", request=request, response=response
            )


class FakeAsyncClient:
    response: FakeUpstreamResponse
    calls: list[dict]

    def __init__(self, *, response: FakeUpstreamResponse, **kwargs) -> None:
        self.response = response
        self.calls = []
        self.options = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return None

    async def get(self, url: str, *, params: dict | None = None, headers: dict):
        self.calls.append(
            {
                "url": url,
                "params": params,
                "headers": headers,
            }
        )
        return self.response


def _app(*, authenticated: bool) -> FastAPI:
    app = FastAPI()
    app.include_router(opportunity_routes.router)
    if authenticated:
        app.dependency_overrides[get_current_user_id] = lambda: "test-user-id"
    return app


def test_opportunity_proxy_requires_an_authenticated_eventlink_session() -> None:
    with TestClient(_app(authenticated=False)) as client:
        response = client.get("/opportunities")

    assert response.status_code == 401


def test_opportunity_proxy_validates_and_forwards_catalog_pagination(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "eventlink-test-service-token"
    )
    payload = {
        "items": [
            {
                "source_item_id": "01a29233-74a7-7608-9f93-3483853fa4d5",
                "source_id": "01a29239-ab13-711b-80ca-3e70db600b5a",
                "external_id": "365001",
                "title": "AI research opportunity",
                "agency": "National Science Foundation",
                "publication_url": "https://www.grants.gov/search-results-detail/365001",
                "published_at": "2026-12-01",
                "source_updated_at": "2026-12-03",
                "retrieved_at": "2026-12-20T08:35:00Z",
                "metadata": {
                    "applicant_types": ["Individuals"],
                    "close_date": "02/15/2027",
                },
                "classification": {
                    "classifier_version": "1.0.0",
                    "opportunity_type": "RESEARCH_FUNDING",
                    "target_audience": "INDIVIDUALS",
                    "audience_segments": ["INDIVIDUALS"],
                    "student_relevance": "INDIVIDUAL_RELEVANT",
                    "student_relevance_score": 45,
                    "international_individual_eligibility": "NOT_STATED",
                    "international_organization_eligibility": "NOT_STATED",
                    "eligibility_notice": "Éligibilité à confirmer auprès de la source officielle.",
                    "foreign_components_allowed": None,
                    "funding_coverage": "AWARD_AMOUNT_PUBLISHED",
                    "confidence": "HIGH",
                    "evidence": [
                        {
                            "field": "applicant_types",
                            "explanation": "La source accepte les demandeurs individuels.",
                        }
                    ],
                },
                "attribution": "This product uses the Grants.gov API but is not endorsed or certified by the U.S. Department of Health and Human Services.",
            }
        ],
        "limit": 10,
        "offset": 20,
        "has_more": True,
    }
    clients = []

    def fake_client(**kwargs):
        client = FakeAsyncClient(
            response=FakeUpstreamResponse(status_code=200, payload=payload),
            **kwargs,
        )
        clients.append(client)
        return client

    monkeypatch.setattr(opportunity_routes.httpx, "AsyncClient", fake_client)

    with TestClient(_app(authenticated=True)) as client:
        response = client.get(
            "/opportunities",
            params={"q": "artificial intelligence", "limit": 10, "offset": 20},
            headers={"Authorization": "Bearer test-session"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["external_id"] == "365001"
    assert body["items"][0]["metadata"]["applicant_types"] == ["Individuals"]
    assert body["items"][0]["classification"]["student_relevance_score"] == 45
    assert (
        body["items"][0]["classification"]["international_individual_eligibility"]
        == "NOT_STATED"
    )
    assert (
        body["items"][0]["classification"]["eligibility_notice"]
        == "Éligibilité à confirmer auprès de la source officielle."
    )
    assert body["has_more"] is True
    assert clients[0].calls[0]["params"] == {
        "limit": 10,
        "offset": 20,
        "q": "artificial intelligence",
    }
    assert clients[0].calls[0]["headers"] == {
        "Accept": "application/json",
        "Authorization": "Bearer eventlink-test-service-token",
    }
    assert clients[0].options["follow_redirects"] is False
    assert clients[0].options["trust_env"] is False


def test_opportunity_proxy_hides_upstream_governance_denial(monkeypatch) -> None:
    monkeypatch.setattr(
        opportunity_routes.httpx,
        "AsyncClient",
        lambda **kwargs: FakeAsyncClient(
            response=FakeUpstreamResponse(status_code=403, payload={}),
            **kwargs,
        ),
    )

    with TestClient(_app(authenticated=True)) as client:
        response = client.get(
            "/opportunities",
            headers={"Authorization": "Bearer test-session"},
        )

    assert response.status_code == 503
    assert "autorisation de publication" in response.json()["detail"]


def test_opportunity_proxy_rejects_invalid_pagination_before_upstream_call(
    monkeypatch,
) -> None:
    called = False

    def fake_client(**kwargs):
        nonlocal called
        called = True
        raise AssertionError("The upstream service must not be called.")

    monkeypatch.setattr(opportunity_routes.httpx, "AsyncClient", fake_client)

    with TestClient(_app(authenticated=True)) as client:
        response = client.get(
            "/opportunities",
            params={"limit": 500},
            headers={"Authorization": "Bearer test-session"},
        )

    assert response.status_code == 422
    assert called is False


def test_opportunity_watchlist_requires_authentication():
    with TestClient(_app(authenticated=False)) as client:
        response = client.get("/opportunities/watchlist")

    assert response.status_code == 401


def test_opportunity_watchlist_create_list_and_delete_are_user_scoped(monkeypatch):
    calls = []

    async def save(_db, *, user_id, source_item_id, source_id, publication_url, title):
        calls.append(
            ("save", user_id, source_item_id, source_id, publication_url, title)
        )
        return {
            "id": "65a000000000000000000001",
            "source_item_id": source_item_id,
            "source_id": source_id,
            "created_at": "2027-01-01T00:00:00+00:00",
            "state": "saved_waiting_for_monitoring",
            "monitoring_available": False,
        }

    async def list_saved(_db, *, user_id):
        calls.append(("list", user_id))
        return []

    async def delete(_db, *, user_id, watch_id):
        calls.append(("delete", user_id, watch_id))
        return True

    catalog_item = {
        "source_item_id": "catalog-item-1",
        "source_id": "grants-gov",
        "external_id": "365001",
        "title": "Research grant",
        "agency": "Research Agency",
        "publication_url": "https://provider.example/opportunity/365001",
        "published_at": None,
        "source_updated_at": None,
        "retrieved_at": "2027-01-01T00:00:00Z",
        "metadata": {},
        "classification": {
            "classifier_version": "1.0.0",
            "opportunity_type": "RESEARCH_FUNDING",
            "target_audience": "INDIVIDUALS",
            "audience_segments": ["INDIVIDUALS"],
            "student_relevance": "INDIVIDUAL_RELEVANT",
            "student_relevance_score": 50,
            "international_individual_eligibility": "NOT_STATED",
            "international_organization_eligibility": "NOT_STATED",
            "eligibility_notice": None,
            "foreign_components_allowed": None,
            "funding_coverage": "UNKNOWN",
            "confidence": "MEDIUM",
            "evidence": [],
        },
        "attribution": "Official source attribution.",
    }
    monkeypatch.setattr(
        opportunity_routes.httpx,
        "AsyncClient",
        lambda **kwargs: FakeAsyncClient(
            response=FakeUpstreamResponse(status_code=200, payload=catalog_item),
            **kwargs,
        ),
    )
    monkeypatch.setattr(opportunity_routes, "save_watch", save)
    monkeypatch.setattr(opportunity_routes, "list_watches", list_saved)
    monkeypatch.setattr(opportunity_routes, "delete_watch", delete)
    app = _app(authenticated=True)
    app.dependency_overrides[get_database] = lambda: object()

    with TestClient(app) as client:
        created = client.post(
            "/opportunities/watchlist",
            json={"source_item_id": "catalog-item-1", "source_id": "grants-gov"},
            headers={"Authorization": "Bearer test-session"},
        )
        listed = client.get(
            "/opportunities/watchlist",
            headers={"Authorization": "Bearer test-session"},
        )
        deleted = client.delete(
            "/opportunities/watchlist/65a000000000000000000001",
            headers={"Authorization": "Bearer test-session"},
        )

    assert created.status_code == 201
    assert created.json()["monitoring_available"] is False
    assert created.json()["state"] == "saved_waiting_for_monitoring"
    assert listed.status_code == 200 and listed.json() == []
    assert deleted.status_code == 204
    assert calls == [
        (
            "save",
            "test-user-id",
            "catalog-item-1",
            "grants-gov",
            "https://provider.example/opportunity/365001",
            "Research grant",
        ),
        ("list", "test-user-id"),
        ("delete", "test-user-id", "65a000000000000000000001"),
    ]


def test_opportunity_watchlist_rejects_unexpected_fields():
    app = _app(authenticated=True)
    app.dependency_overrides[get_database] = lambda: object()
    with TestClient(app) as client:
        response = client.post(
            "/opportunities/watchlist",
            json={
                "source_item_id": "catalog-item-1",
                "source_id": "grants-gov",
                "user_id": "attacker-controlled",
            },
            headers={"Authorization": "Bearer test-session"},
        )

    assert response.status_code == 422
