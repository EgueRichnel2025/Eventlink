"""Tests for shared Opportunity Agent service authentication headers."""

from app.config.settings import settings
from app.services.opportunity_agent_client import opportunity_agent_headers


def test_opportunity_agent_headers_omit_authorization_without_a_service_token(
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "")

    assert opportunity_agent_headers() == {"Accept": "application/json"}


def test_opportunity_agent_headers_send_the_configured_service_bearer(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        settings,
        "OPPORTUNITY_AGENT_SERVICE_TOKEN",
        "unit-test-service-token",
    )

    assert opportunity_agent_headers() == {
        "Accept": "application/json",
        "Authorization": "Bearer unit-test-service-token",
    }
