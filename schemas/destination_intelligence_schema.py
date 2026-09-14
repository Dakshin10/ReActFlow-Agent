"""
schemas/destination_intelligence_schema.py
--------------------------------------------
Canonical Pydantic Schemas for Vazhikaatti_AI Destination Intelligence Engine.

Integrates with existing research_schema.py canonical models (Source, Evidence,
EvidenceClaim, Entity, Conflict, ResearchFinding, ConfidenceLevel, SourceAuthority,
FreshnessStatus) while defining specialized destination models.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator, model_validator

from schemas.research_schema import (
    ConfidenceLevel,
    Conflict,
    Entity,
    EntityType,
    Evidence,
    EvidenceClaim,
    FreshnessStatus,
    ResearchCategory,
    ResearchFinding,
    ResearchTask,
    Source,
    SourceAuthority,
    TaskStatus,
    _parse_and_validate_iso_timestamp,
)


# ============================================================================
# 1. ENUMS & SIGNAL TYPES
# ============================================================================

class SignalType(str, Enum):
    FACT = "FACT"
    OPINION = "OPINION"
    COMMUNITY_SIGNAL = "COMMUNITY_SIGNAL"
    TREND = "TREND"
    UNVERIFIED = "UNVERIFIED"


class CommunitySignalTag(str, Enum):
    LONG_QUEUES = "long_queues"
    HIDDEN_GEM = "hidden_gem"
    TOURIST_TRAP = "tourist_trap"
    EXCELLENT_SEAFOOD = "excellent_seafood"
    CLOSED_RECENTLY = "closed_recently"
    LOCALS_RECOMMEND = "locals_recommend"
    AVOID_AFTER_DARK = "avoid_after_dark"
    BEST_TIME_TO_VISIT = "best_time_to_visit"
    RECENTLY_OPENED = "recently_opened"
    UNUSUALLY_CROWDED = "unusually_crowded"
    RESERVATION_RECOMMENDED = "reservation_recommended"


class DisruptionSeverity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


# ============================================================================
# 2. DESTINATION CORE MODELS
# ============================================================================

class Destination(BaseModel):
    """Canonical model representing a target travel destination."""
    destination_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    country: str = ""
    region: str = ""
    coordinates: tuple[float, float] | None = None
    aliases: list[str] = Field(default_factory=list)
    description: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class DestinationResearchRequest(BaseModel):
    """User input request for destination intelligence research."""
    destination: str
    start_date: str | None = None
    end_date: str | None = None
    traveler_profile: dict[str, Any] = Field(default_factory=dict)
    budget: str = "medium"  # "budget" | "medium" | "luxury"
    interests: list[str] = Field(default_factory=list)
    trip_purpose: str = "leisure"  # "leisure" | "work" | "family" | "honeymoon" | "adventure"
    itinerary_requirements: list[str] = Field(default_factory=list)


class DestinationResearchPlan(BaseModel):
    """Structured plan determining dynamic categories and research tasks."""
    plan_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    destination: str
    traveler_intent_summary: str = ""
    selected_categories: list[str] = Field(default_factory=list)
    complexity: str = "standard"
    tasks: list[ResearchTask] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)


# ============================================================================
# 3. DESTINATION SOURCES & FINDINGS
# ============================================================================

class DestinationSource(Source):
    """Extended Source model with destination-specific taxonomy and crawl depth."""
    source_category: str = "web"  # "official" | "news" | "blog" | "community" | "review"
    crawl_depth: int = 1


class DestinationFinding(ResearchFinding):
    """Extended ResearchFinding capturing destination-specific signal properties."""
    destination_id: str = ""
    signal_type: SignalType = SignalType.FACT
    source_url: str = ""
    source_authority: SourceAuthority = SourceAuthority.UNKNOWN
    retrieved_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    published_at: str | None = None
    expires_at: str | None = None
    freshness_status: FreshnessStatus = FreshnessStatus.FRESH
    provenance: str = ""

    @field_validator("retrieved_at", mode="before")
    @classmethod
    def validate_retrieved_at(cls, v: Any) -> str:
        return _parse_and_validate_iso_timestamp(v) or datetime.now(timezone.utc).isoformat()


# ============================================================================
# 4. STRUCTURED DESTINATION ENTITIES & SIGNALS
# ============================================================================

class DestinationEntity(Entity):
    """Extended Entity model representing venues, hotels, attractions, or places."""
    location: str = ""
    price_range: str = "UNVERIFIED"  # "₹" | "₹₹" | "₹₹₹" | "UNVERIFIED"
    rating: float | None = None
    opening_hours: str = "UNVERIFIED"
    status: str = "OPERATIONAL"  # "OPERATIONAL" | "TEMPORARILY_CLOSED" | "PERMANENTLY_CLOSED" | "UNVERIFIED"
    phone: str = ""
    cuisine: list[str] = Field(default_factory=list)
    signature_features: list[str] = Field(default_factory=list)
    source_url: str = ""
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    provenance: str = ""


class DestinationSignal(BaseModel):
    """Extracted public community or web signal for an entity/destination."""
    signal_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    signal_type: CommunitySignalTag
    entity_id: str | None = None
    entity_name: str
    destination: str = ""
    mention_count: int = 1
    distinct_sources_count: int = 1
    sources: list[Source] = Field(default_factory=list)
    evidence_snippets: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    source_authority: SourceAuthority = SourceAuthority.COMMUNITY
    retrieved_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class DestinationTrend(BaseModel):
    """Deterministic, explainable trend metric for a venue, dish, or place."""
    trend_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    destination: str
    entity_name: str
    entity_id: str | None = None
    category: str = "general"
    trend_summary: str = ""
    mention_count: int = 0
    distinct_sources_count: int = 0
    editorial_sources_count: int = 0
    community_sources_count: int = 0
    recency_days: int = 30
    trend_score: float = Field(default=0.0, ge=0.0, le=100.0)
    trend_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    evidence_list: list[Evidence] = Field(default_factory=list)
    is_trending: bool = False
    explanation: str = ""


class DestinationEvent(BaseModel):
    """Structured event or festival in a destination."""
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_name: str
    venue: str = ""
    location: str = ""
    start_date: str
    end_date: str | None = None
    start_time: str = ""
    ticket_info: str = "UNVERIFIED"
    price: str = "UNVERIFIED"
    booking_url: str = ""
    official_source: str = ""
    source_authority: SourceAuthority = SourceAuthority.OFFICIAL
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    freshness_status: FreshnessStatus = FreshnessStatus.FRESH
    is_within_trip_dates: bool = True


class DestinationNewsItem(BaseModel):
    """Structured local news or advisory item impacting travel."""
    news_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    headline: str
    publisher: str = ""
    publication_date: str | None = None
    affected_location: str = ""
    event_type: str = "general"
    severity: DisruptionSeverity = DisruptionSeverity.INFO
    start_date: str | None = None
    end_date: str | None = None
    traveler_impact: str = ""
    source_url: str = ""
    evidence_text: str = ""
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    is_disruption: bool = False


# ============================================================================
# 5. DESTINATION RESEARCH RUN CONTAINER
# ============================================================================

class DestinationResearchRun(BaseModel):
    """Complete Destination Intelligence research session run state."""
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    destination: str
    request: DestinationResearchRequest
    plan: DestinationResearchPlan
    findings: list[DestinationFinding] = Field(default_factory=list)
    entities: list[DestinationEntity] = Field(default_factory=list)
    signals: list[DestinationSignal] = Field(default_factory=list)
    trends: list[DestinationTrend] = Field(default_factory=list)
    events: list[DestinationEvent] = Field(default_factory=list)
    news_items: list[DestinationNewsItem] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    start_time: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    end_time: str | None = None
