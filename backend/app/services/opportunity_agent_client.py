"""Shared HTTP configuration for the private Opportunity Agent service."""

from app.config.settings import settings


def opportunity_agent_headers() -> dict[str, str]:
    """Build catalog request headers without exposing credentials to logs."""
    headers = {"Accept": "application/json"}
    service_token = settings.OPPORTUNITY_AGENT_SERVICE_TOKEN
    if service_token:
        headers["Authorization"] = f"Bearer {service_token}"
    return headers


__all__ = ["opportunity_agent_headers"]
