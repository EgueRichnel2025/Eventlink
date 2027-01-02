"""Persistence helpers for explicitly saved opportunity follow requests."""

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

NOT_SCHEDULED_STATE = "saved_waiting_for_monitoring"


def project_watch(
    document: dict[str, Any], *, now: datetime | None = None
) -> dict[str, Any]:
    """Expose stable identifiers and whether the last worker schedule is still current."""
    current_time = now or datetime.now(UTC)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=UTC)
    created_at = document["created_at"]
    if isinstance(created_at, datetime):
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        created_at_value = created_at.isoformat()
    else:
        created_at_value = str(created_at)

    state = document.get("state", NOT_SCHEDULED_STATE)
    next_check_at = document.get("next_check_at")
    if isinstance(next_check_at, datetime) and next_check_at.tzinfo is None:
        next_check_at = next_check_at.replace(tzinfo=UTC)
    monitoring_available = (
        state == "monitoring_active"
        and isinstance(next_check_at, datetime)
        and next_check_at > current_time
    )
    return {
        "id": str(document["_id"]),
        "source_item_id": document["source_item_id"],
        "source_id": document["source_id"],
        "created_at": created_at_value,
        "state": state,
        "monitoring_available": monitoring_available,
    }


async def save_watch(
    db: AsyncIOMotorDatabase,
    *,
    user_id: str,
    source_item_id: str,
    source_id: str,
    publication_url: str,
    title: str | None,
) -> dict[str, Any]:
    """Idempotently save one source item for the authenticated user."""
    now = datetime.now(UTC)
    identity = {"user_id": user_id, "source_item_id": source_item_id}
    await db.opportunity_watches.update_one(
        identity,
        {
            "$set": {
                "source_id": source_id,
                "publication_url": publication_url,
                "title": title,
            },
            "$setOnInsert": {
                **identity,
                "created_at": now,
                "state": NOT_SCHEDULED_STATE,
            },
        },
        upsert=True,
    )
    document = await db.opportunity_watches.find_one(identity)
    if document is None:  # pragma: no cover - defensive guard for database anomalies
        raise RuntimeError("La sauvegarde de l'opportunité n'a pas pu être relue.")
    return project_watch(document)


async def list_watches(
    db: AsyncIOMotorDatabase,
    *,
    user_id: str,
) -> list[dict[str, Any]]:
    documents = await (
        db.opportunity_watches.find({"user_id": user_id})
        .sort("created_at", -1)
        .to_list(length=200)
    )
    return [project_watch(document) for document in documents]


async def delete_watch(
    db: AsyncIOMotorDatabase,
    *,
    user_id: str,
    watch_id: str,
) -> bool:
    if not ObjectId.is_valid(watch_id):
        return False
    result = await db.opportunity_watches.delete_one(
        {"_id": ObjectId(watch_id), "user_id": user_id}
    )
    return result.deleted_count == 1
