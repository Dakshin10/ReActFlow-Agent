"""
schemas/research_schema.py
--------------------------
Canonical Research Data Model & Schemas for Vazhikaatti_AI.

Includes strongly typed Pydantic models for queries, tasks, sources, claims,
evidence, entities, conflicts, findings, progress, and runs, while maintaining
full backward compatibility with legacy research structures.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator


# ============================================================================
# 1. ENUMS
# ============================================================================

class ConfidenceLevel(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNVERIFIED = "UNVERIFIED"

    @classmethod
    def from_score(cls, score: float) -> ConfidenceLevel:
        if score >= 0.85:
            return cls.HIGH
        elif score >= 0.65:
            return cls.MEDIUM
        elif score >= 0.4:
            return cls.LOW
        return cls.UNVERIFIED


class SourceAuthority(str, Enum):
    OFFICIAL = "OFFICIAL"
    STRUCTURED_PROVIDER = "STRUCTURED_PROVIDER"
    EDITORIAL = "EDITORIAL"
    COMMUNITY = "COMMUNITY"
    UNKNOWN = "UNKNOWN"


class ResearchCategory(str, Enum):
    VISA = "visa"
    MEDICAL = "medical"
    BORDER = "border"
    BUDGET_CRITICAL = "budget_critical"
    TRANSPORT = "transport"
    ACCOMMODATION = "accommodation"
    ATTRACTION = "attraction"
    WEATHER = "weather"
    GENERAL = "general"


class TaskCategory(str, Enum):
    FLIGHTS = "flights"
    HOTELS = "hotels"
    WEATHER = "weather"
    VISA = "visa"
    TRANSPORT = "transport"
    ATTRACTIONS = "attractions"
    RESTAURANTS = "restaurants"
    EVENTS = "events"
    SAFETY = "safety"
    ROUTE_FEASIBILITY = "route_feasibility"


class FreshnessRequirement(str, Enum):
    REALTIME = "realtime"
    RECENT_30D = "recent_30d"
    CURRENT_YEAR = "current_year"
    ANY = "any"


class FreshnessStatus(str, Enum):
    FRESH = "FRESH"
    AGING = "AGING"
    STALE = "STALE"
    UNKNOWN = "UNKNOWN"


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class EntityType(str, Enum):
    DESTINATION = "destination"
    ATTRACTION = "attraction"
    TRANSPORT_HUB = "transport_hub"
    HOTEL = "hotel"
    RESTAURANT = "restaurant"
    ORGANIZATION = "organization"


# ============================================================================
# HELPER VALIDATORS
# ============================================================================

def _parse_and_validate_iso_timestamp(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v.isoformat()
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return s
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return s
        except Exception:
            raise ValueError(f"Invalid timestamp format: '{v}'. Must be a valid ISO-8601 string.")
    raise ValueError(f"Timestamp must be a string or datetime object, got {type(v).__name__}.")


# ============================================================================
# 2. CANONICAL RESEARCH MODELS
# ============================================================================

class Source(BaseModel):
    """
    Represents a research source document or web link.
    Maintains legacy fields (title, url, content) while expanding metadata.
    """
    title: str = ""
    url: str = ""
    content: str = ""
    publisher_domain: str = ""
    authority: SourceAuthority = SourceAuthority.UNKNOWN
    retrieval_timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    publication_timestamp: str | None = None
    freshness_score: float = Field(default=1.0, ge=0.0, le=1.0)

    @field_validator("retrieval_timestamp", mode="before")
    @classmethod
    def validate_retrieval_ts(cls, v: Any) -> str:
        return _parse_and_validate_iso_timestamp(v) or datetime.now(timezone.utc).isoformat()

    @field_validator("publication_timestamp", mode="before")
    @classmethod
    def validate_publication_ts(cls, v: Any) -> str | None:
        if v is None or v == "":
            return None
        return _parse_and_validate_iso_timestamp(v)

    @model_validator(mode="after")
    def populate_domain(self) -> Source:
        if self.url:
            if not self.publisher_domain:
                try:
                    parsed = urlparse(self.url)
                    if parsed.netloc:
                        self.publisher_domain = parsed.netloc.lower()
                except Exception:
                    pass
            if self.authority == SourceAuthority.UNKNOWN:
                try:
                    from services.source_authority import evaluate_source_authority
                    eval_res = evaluate_source_authority(self.url)
                    self.authority = eval_res["authority"]
                except Exception:
                    pass
        return self


class ResearchQuery(BaseModel):
    """Represents a discrete search query issued to a research provider."""
    query_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    query_text: str
    category: ResearchCategory = ResearchCategory.GENERAL
    provenance: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, v: Any) -> str:
        return _parse_and_validate_iso_timestamp(v) or datetime.now(timezone.utc).isoformat()


class ResearchTask(BaseModel):
    """Represents a structured research specification task."""
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_name: str
    category: TaskCategory = TaskCategory.ATTRACTIONS
    objective: str = ""
    search_queries: list[str] = Field(default_factory=list)
    required_evidence: str = ""
    freshness_requirement: FreshnessRequirement = FreshnessRequirement.RECENT_30D
    minimum_acceptable_source_authority: SourceAuthority = SourceAuthority.EDITORIAL
    maximum_search_depth: int = Field(default=1, ge=1, le=3)
    priority: int = Field(default=1, ge=1, le=5)
    queries: list[ResearchQuery] = Field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    parent_task_id: str | None = None
    provenance: str = ""


class ResearchSpecification(BaseModel):
    """Structured research specification output for a query."""
    user_query: str
    complexity: str = "standard"
    tasks: list[ResearchTask] = Field(default_factory=list)
    total_task_count: int = 0


class SearchResult(BaseModel):
    """Raw search response snippet item bound to a source."""
    result_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    query_id: str = ""
    source: Source
    snippet: str = ""
    raw_data: dict[str, Any] = Field(default_factory=dict)


class Evidence(BaseModel):
    """Single item of supporting or contradicting evidence from a source."""
    evidence_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source: Source
    snippet: str
    relevance_score: float = Field(default=1.0, ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel = ConfidenceLevel.MEDIUM


class EvidenceClaim(BaseModel):
    """Fact or claim extracted from research evidence."""
    claim_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    claim_text: str
    structured_values: dict[str, Any] = Field(default_factory=dict)
    category: ResearchCategory = ResearchCategory.GENERAL
    confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM
    authority_score: float = Field(default=0.5, ge=0.0, le=1.0)
    composite_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    entity_ids: list[str] = Field(default_factory=list)
    entity_id: str | None = None
    source_url: str = ""
    source_authority: SourceAuthority = SourceAuthority.UNKNOWN
    retrieved_at: str = ""
    published_at: str | None = None
    freshness_status: FreshnessStatus = FreshnessStatus.UNKNOWN
    evidence_excerpt: str = ""
    provenance: str = ""
    supporting_evidence: list[Evidence] = Field(default_factory=list)
    conflicting_evidence: list[Evidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def sync_claim_fields(self) -> EvidenceClaim:
        if self.entity_id and self.entity_id not in self.entity_ids:
            self.entity_ids.append(self.entity_id)
        elif not self.entity_id and self.entity_ids:
            self.entity_id = self.entity_ids[0]

        if self.supporting_evidence:
            first_ev = self.supporting_evidence[0]
            if not self.evidence_excerpt and first_ev.snippet:
                self.evidence_excerpt = first_ev.snippet
            if first_ev.source:
                if not self.source_url:
                    self.source_url = first_ev.source.url
                if self.source_authority == SourceAuthority.UNKNOWN:
                    self.source_authority = first_ev.source.authority
                if not self.retrieved_at:
                    self.retrieved_at = first_ev.source.retrieval_timestamp
                if self.published_at is None:
                    self.published_at = first_ev.source.publication_timestamp
        return self


class Entity(BaseModel):
    """Extracted entity reference (destination, hub, venue, vendor)."""
    entity_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    canonical_name: str = ""
    aliases: list[str] = Field(default_factory=list)
    category: str = "destinations"
    entity_type: EntityType = EntityType.DESTINATION
    coordinates: tuple[float, float] | None = None
    address: str = ""
    official_url: str = ""
    external_ids: dict[str, str] = Field(default_factory=dict)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    description: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def populate_canonical_defaults(self) -> Entity:
        if not self.name and not self.canonical_name:
            raise ValueError("Entity must have either name or canonical_name specified")
        if not self.canonical_name and self.name:
            self.canonical_name = self.name
        elif not self.name and self.canonical_name:
            self.name = self.canonical_name
        return self


class Conflict(BaseModel):
    """Represents an explicit disagreement or contradiction between evidence items."""
    conflict_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    claim_text: str
    supporting_evidence: list[Evidence] = Field(default_factory=list)
    opposing_evidence: list[Evidence] = Field(default_factory=list)
    resolution_notes: str = ""
    is_resolved: bool = False


class VerifiedClaim(BaseModel):
    """
    Result of cross-source claim verification across independent sources.
    Captures consensus, conflicts, authority comparison, freshness, and recommended values.
    """
    verified_claim_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    claim_topic: str = ""
    category: ResearchCategory = ResearchCategory.GENERAL
    confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM
    confidence_score: float = Field(default=0.5, ge=0.0, le=1.0)
    has_conflict: bool = False
    conflict_status: str = "AGREEMENT"  # AGREEMENT | CONFLICT | SINGLE_SOURCE | UNVERIFIED
    conflict: Conflict | None = None
    sources: list[Source] = Field(default_factory=list)
    values: list[dict[str, Any]] = Field(default_factory=list)
    authority_comparison: dict[str, Any] = Field(default_factory=dict)
    recommended_value: Any | None = None
    reason: str = ""
    supporting_claims: list[EvidenceClaim] = Field(default_factory=list)
    entity_id: str | None = None
    entity_ids: list[str] = Field(default_factory=list)



class ResearchFinding(BaseModel):
    """Canonical research finding combining claims, evidence, entities, and conflicts."""
    finding_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    finding_text: str
    category: ResearchCategory = ResearchCategory.GENERAL
    confidence_level: ConfidenceLevel = ConfidenceLevel.MEDIUM
    confidence_score: float = Field(default=0.5, ge=0.0, le=1.0)
    authority_score: float = Field(default=0.5, ge=0.0, le=1.0)
    composite_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    claims: list[EvidenceClaim] = Field(default_factory=list)
    entity_ids: list[str] = Field(default_factory=list)
    entity_references: list[Entity] = Field(default_factory=list)
    supporting_evidence: list[Evidence] = Field(default_factory=list)
    conflicting_evidence: list[Evidence] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)
    requires_human_review: bool = False

    @model_validator(mode="after")
    def sync_confidence_and_review(self) -> ResearchFinding:
        if self.confidence_score is not None:
            self.confidence_level = ConfidenceLevel.from_score(self.confidence_score)
            if self.category != ResearchCategory.GENERAL and self.confidence_score < 0.75:
                self.requires_human_review = True
        return self


class ResearchProgress(BaseModel):
    """Tracks research execution progress and stats."""
    completed_tasks: int = 0
    total_tasks: int = 0
    current_task: str = ""
    sources_gathered: int = 0
    findings_count: int = 0
    percentage: float = Field(default=0.0, ge=0.0, le=100.0)


class ResearchRun(BaseModel):
    """Complete research session execution run state."""
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_query: str
    tasks: list[ResearchTask] = Field(default_factory=list)
    findings: list[ResearchFinding] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    progress: ResearchProgress = Field(default_factory=ResearchProgress)
    status: TaskStatus = TaskStatus.PENDING
    start_time: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    end_time: str | None = None

    @field_validator("start_time", mode="before")
    @classmethod
    def validate_start_time(cls, v: Any) -> str:
        return _parse_and_validate_iso_timestamp(v) or datetime.now(timezone.utc).isoformat()

    @field_validator("end_time", mode="before")
    @classmethod
    def validate_end_time(cls, v: Any) -> str | None:
        if v is None or v == "":
            return None
        return _parse_and_validate_iso_timestamp(v)


# ============================================================================
# 3. LEGACY BACKWARD COMPATIBILITY SCHEMAS
# ============================================================================

class FindingConfidence(BaseModel):
    """Legacy model for confidence tagging. Maintained for existing nodes/tests."""
    finding: str = Field(description="The exact text of the research finding")
    category: Literal["visa", "medical", "border", "budget_critical", "general"] = Field(
        default="general",
        description="Category classification: 'visa', 'medical', 'border', 'budget_critical', or 'general'"
    )
    confidence: float = Field(
        default=0.5,
        description="Calculated confidence score between 0.0 and 1.0 based on source agreement and count"
    )
    source_count: int = Field(
        default=1,
        description="Number of distinct sources supporting this finding"
    )
    has_contradictions: bool = Field(
        default=False,
        description="True if sources disagree or contradict each other regarding this fact"
    )
    requires_human_review: bool = Field(
        default=False,
        description="Derived flag: True if category is non-general AND confidence < threshold"
    )


class ActivityTags(BaseModel):
    """Legacy activity context tags model (Phase 14 Trust Discovery)."""
    accessibility_friendly: bool | None = Field(
        default=None,
        description="True if wheelchair/step-free accessible, False if explicitly not accessible, None if unknown"
    )
    family_friendly: bool | None = Field(
        default=None,
        description="True if family/kid friendly, False if not suitable for families, None if unknown"
    )
    lgbtqia_friendly: bool | None = Field(
        default=None,
        description="True if LGBTQIA+ safe space/welcoming, None if unknown"
    )
    work_friendly: bool | None = Field(
        default=None,
        description="True if wifi/quiet/laptop friendly, None if unknown"
    )
    dietary_compatible: list[str] = Field(
        default_factory=list,
        description="List of compatible dietary tags e.g. ['vegan', 'halal', 'kosher', 'gluten_free', 'vegetarian']"
    )
    source_confidence: float = Field(
        default=0.5,
        description="Confidence score for extracted tags between 0.0 and 1.0"
    )


class ResearchResult(BaseModel):
    """Legacy aggregated research result model used by research_agent.py."""
    findings: list[str] = Field(
        description="Important research findings as bullet points"
    )

    sources: list[Source] = Field(
        description="Sources used during research"
    )

    confidence_scores: list[FindingConfidence] = Field(
        default_factory=list,
        description="Confidence tags and category classifications for each finding"
    )

    activity_tags: list[ActivityTags] = Field(
        default_factory=list,
        description="Extracted activity context tags for findings"
    )