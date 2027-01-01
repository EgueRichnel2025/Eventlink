"""Validated contracts for opportunities imported from public sources."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class OpportunityClassificationEvidencePublic(BaseModel):
    """One short explanation tied to an original source field."""

    model_config = ConfigDict(extra="forbid")

    field: str
    explanation: str


class OpportunityClassificationPublic(BaseModel):
    """Transparent rule-based classification returned by the opportunity agent."""

    model_config = ConfigDict(extra="forbid")

    classifier_version: str
    opportunity_type: str
    target_audience: str
    audience_segments: list[str]
    student_relevance: str
    student_relevance_score: int | None = Field(default=None, ge=0, le=100)
    international_individual_eligibility: str
    international_organization_eligibility: str
    eligibility_notice: str | None = Field(default=None, max_length=1000)
    foreign_components_allowed: bool | None = None
    funding_coverage: str
    confidence: str
    evidence: list[OpportunityClassificationEvidencePublic]


class OpportunityCatalogItemPublic(BaseModel):
    """One cached Grants.gov opportunity with original-source provenance."""

    model_config = ConfigDict(extra="forbid")

    source_item_id: str
    source_id: str
    external_id: str | None = None
    title: str | None = None
    agency: str | None = None
    publication_url: str | None = None
    published_at: str | None = None
    source_updated_at: str | None = None
    retrieved_at: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    classification: OpportunityClassificationPublic
    attribution: str


class OpportunityCatalogPagePublic(BaseModel):
    """Paginated opportunity catalog response."""

    model_config = ConfigDict(extra="forbid")

    items: list[OpportunityCatalogItemPublic]
    limit: int
    offset: int
    has_more: bool


__all__ = [
    "OpportunityCatalogItemPublic",
    "OpportunityCatalogPagePublic",
    "OpportunityClassificationEvidencePublic",
    "OpportunityClassificationPublic",
]
