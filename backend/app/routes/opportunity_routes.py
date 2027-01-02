"""Authenticated proxy routes for the curated external opportunity catalog."""

import logging
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.config.settings import settings
from app.database.mongodb import get_database
from app.schemas.opportunity_schemas import (
    OpportunityCatalogItemPublic,
    OpportunityCatalogPagePublic,
)
from app.schemas.opportunity_watch_schemas import (
    OpportunityWatchCreate,
    OpportunityWatchPublic,
)
from app.services.opportunity_agent_client import opportunity_agent_headers
from app.services.opportunity_watch_service import (
    delete_watch,
    list_watches,
    save_watch,
)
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
        logger.warning(
            "Impossible de lire le catalogue externe: %s", type(exc).__name__
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le catalogue d'opportunités est temporairement indisponible.",
        ) from exc


@router.post(
    "/watchlist",
    response_model=OpportunityWatchPublic,
    status_code=status.HTTP_201_CREATED,
)
async def enregistrer_suivi_opportunite(
    payload: OpportunityWatchCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> dict:
    """Save an explicit follow request; no background monitoring is implied."""
    base_url = settings.OPPORTUNITY_AGENT_BASE_URL
    try:
        async with httpx.AsyncClient(
            timeout=settings.OPPORTUNITY_AGENT_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.get(
                f"{base_url}/api/v1/opportunities/by-id/{payload.source_item_id}",
                headers=opportunity_agent_headers(),
            )
            if response.status_code == status.HTTP_404_NOT_FOUND:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Cette opportunité n'est plus disponible dans le catalogue approuvé.",
                )
            if response.status_code == status.HTTP_403_FORBIDDEN:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="La source n'autorise plus l'affichage de cette opportunité.",
                )
            response.raise_for_status()
            item = OpportunityCatalogItemPublic.model_validate(response.json())
    except HTTPException:
        raise
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Impossible de vérifier l'opportunité auprès du catalogue.",
        ) from exc
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "Opportunity lookup failed with HTTP %s.", exc.response.status_code
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le catalogue d'opportunités est temporairement indisponible.",
        ) from exc
    except (httpx.RequestError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le catalogue d'opportunités est temporairement indisponible.",
        ) from exc

    if (
        item.source_item_id != payload.source_item_id
        or item.source_id != payload.source_id
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="L'identité de l'opportunité ne correspond pas au catalogue.",
        )
    parsed_url = urlsplit(item.publication_url or "")
    if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cette opportunité ne possède pas de page officielle HTTPS exploitable.",
        )

    watch = await save_watch(
        db,
        user_id=user_id,
        source_item_id=item.source_item_id,
        source_id=item.source_id,
        publication_url=item.publication_url or "",
        title=item.title,
    )
    return watch


@router.get("/watchlist", response_model=list[OpportunityWatchPublic])
async def lister_suivis_opportunites(
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> list[dict]:
    """List only the authenticated user's saved opportunity follow requests."""
    return await list_watches(db, user_id=user_id)


@router.delete("/watchlist/{watch_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_suivi_opportunite(
    watch_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> None:
    """Remove one saved follow request owned by the authenticated user."""
    deleted = await delete_watch(db, user_id=user_id, watch_id=watch_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Suivi d'opportunité introuvable.",
        )


__all__ = ["router"]
