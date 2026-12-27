"""Authenticated proxy routes for the curated external opportunity catalog."""

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config.settings import settings
from app.schemas.opportunity_schemas import OpportunityCatalogPagePublic
from app.services.opportunity_agent_client import opportunity_agent_headers
from app.utils.dependencies import get_current_user_id

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/opportunities", tags=["Opportunités externes"])


@router.get("", response_model=OpportunityCatalogPagePublic)
async def lister_opportunites(
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10_000),
    q: str | None = Query(default=None, max_length=120),
    _user_id: str = Depends(get_current_user_id),
) -> OpportunityCatalogPagePublic:
    """Proxy the private opportunity-agent catalog for a signed-in EventLink user."""
    base_url = settings.OPPORTUNITY_AGENT_BASE_URL
    timeout = settings.OPPORTUNITY_AGENT_TIMEOUT_SECONDS

    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.get(
                f"{base_url}/api/v1/opportunities",
                params={"limit": limit, "offset": offset, "q": q},
                headers=opportunity_agent_headers(),
            )
            if response.status_code == status.HTTP_403_FORBIDDEN:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Le catalogue est en attente de son autorisation de publication.",
                )
            response.raise_for_status()
            return OpportunityCatalogPagePublic.model_validate(response.json())
    except HTTPException:
        raise
    except httpx.TimeoutException as exc:
        logger.warning("Délai dépassé lors de la lecture du catalogue externe.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le catalogue d'opportunités est temporairement indisponible.",
        ) from exc
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "Le service du catalogue externe a répondu avec HTTP %s.",
            exc.response.status_code,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le catalogue d'opportunités est temporairement indisponible.",
        ) from exc
    except (httpx.RequestError, ValueError) as exc:
        logger.warning("Impossible de lire le catalogue externe: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le catalogue d'opportunités est temporairement indisponible.",
        ) from exc


__all__ = ["router"]
