"""Contracts for user-owned opportunity watch requests."""

from pydantic import BaseModel, ConfigDict, Field


class OpportunityWatchCreate(BaseModel):
    """Minimal stable source identity; descriptive data is always reloaded."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_item_id: str = Field(min_length=1, max_length=128)
    source_id: str = Field(min_length=1, max_length=128)


class OpportunityWatchPublic(BaseModel):
    """A saved follow request, not a promise of scheduled monitoring."""

    model_config = ConfigDict(extra="forbid")

    id: str
    source_item_id: str
    source_id: str
    created_at: str
    state: str
    monitoring_available: bool


__all__ = ["OpportunityWatchCreate", "OpportunityWatchPublic"]
