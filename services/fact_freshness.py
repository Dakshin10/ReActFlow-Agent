"""
services/fact_freshness.py
----------------------------
Travel Fact Freshness Engine for Vazhikaatti_AI.

Provides centralized, configurable TTL policies across travel fact types
(flight prices, hotel prices, weather, opening hours, visa rules, transport schedules,
attractions, destination descriptions), evaluates freshness status (FRESH, AGING, STALE, UNKNOWN),
and determines whether cached facts can be reused.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field

from schemas.research_schema import EvidenceClaim, FreshnessStatus, ResearchCategory


# ============================================================================
# 1. CONFIGURABLE TTL POLICIES
# ============================================================================

class TTLThresholds(BaseModel):
    """TTL threshold boundaries in seconds for a specific fact type."""
    fresh_ttl_seconds: float = Field(description="Max age in seconds for FRESH status")
    aging_ttl_seconds: float = Field(description="Max age in seconds for AGING status")


# Standard default TTL thresholds for all 8 travel fact types
DEFAULT_TTL_POLICIES: dict[str, TTLThresholds] = {
    "flight_prices": TTLThresholds(
        fresh_ttl_seconds=3600.0,         # 1 hour
        aging_ttl_seconds=21600.0,        # 6 hours
    ),
    "hotel_prices": TTLThresholds(
        fresh_ttl_seconds=21600.0,        # 6 hours
        aging_ttl_seconds=86400.0,        # 24 hours
    ),
    "weather": TTLThresholds(
        fresh_ttl_seconds=10800.0,        # 3 hours
        aging_ttl_seconds=43200.0,        # 12 hours
    ),
    "opening_hours": TTLThresholds(
        fresh_ttl_seconds=2592000.0,      # 30 days
        aging_ttl_seconds=7776000.0,      # 90 days
    ),
    "visa_rules": TTLThresholds(
        fresh_ttl_seconds=2592000.0,      # 30 days
        aging_ttl_seconds=15552000.0,     # 180 days
    ),
    "transport_schedules": TTLThresholds(
        fresh_ttl_seconds=604800.0,       # 7 days
        aging_ttl_seconds=2592000.0,      # 30 days
    ),
    "attractions": TTLThresholds(
        fresh_ttl_seconds=7776000.0,      # 90 days
        aging_ttl_seconds=31536000.0,     # 365 days
    ),
    "destination_descriptions": TTLThresholds(
        fresh_ttl_seconds=15552000.0,    # 180 days
        aging_ttl_seconds=31536000.0,     # 365 days
    ),
}

# Category to fact type mapper helper
CATEGORY_FACT_TYPE_MAP: dict[str, str] = {
    "visa": "visa_rules",
    "weather": "weather",
    "transport": "transport_schedules",
    "accommodation": "hotel_prices",
    "attraction": "attractions",
    "budget_critical": "flight_prices",
    "general": "destination_descriptions",
}


class FreshnessConfig(BaseModel):
    """Centralized configuration for travel fact freshness TTL policies."""
    policies: dict[str, TTLThresholds] = Field(default_factory=lambda: dict(DEFAULT_TTL_POLICIES))

    def get_ttl_policy(self, fact_type: str) -> TTLThresholds:
        """Resolves TTL thresholds for a fact type, with fallback to destination_descriptions."""
        normalized = fact_type.lower().strip().replace(" ", "_")
        if normalized in self.policies:
            return self.policies[normalized]
        # Check category mapper fallback
        mapped = CATEGORY_FACT_TYPE_MAP.get(normalized)
        if mapped and mapped in self.policies:
            return self.policies[mapped]
        return self.policies.get("destination_descriptions", TTLThresholds(fresh_ttl_seconds=86400, aging_ttl_seconds=604800))


# ============================================================================
# 2. FACT FRESHNESS ENGINE
# ============================================================================

class FactFreshnessEngine:
    """
    Centralized service to evaluate fact freshness and determine cache reusability.
    """

    def __init__(self, config: FreshnessConfig | None = None):
        self.config = config or FreshnessConfig()

    def evaluate_freshness(
        self,
        fact_type: str,
        retrieved_at: str | None = None,
        published_at: str | None = None,
        current_dt: datetime | None = None,
    ) -> FreshnessStatus:
        """
        Determines the FreshnessStatus (FRESH, AGING, STALE, UNKNOWN) for a fact based on age.
        """
        ts_str = published_at or retrieved_at
        if not ts_str or not ts_str.strip():
            return FreshnessStatus.UNKNOWN

        try:
            dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            return FreshnessStatus.UNKNOWN

        now = current_dt or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)

        age_seconds = (now - dt).total_seconds()
        if age_seconds < 0:
            # Future timestamp or current timestamp
            return FreshnessStatus.FRESH

        policy = self.config.get_ttl_policy(fact_type)

        if age_seconds <= policy.fresh_ttl_seconds:
            return FreshnessStatus.FRESH
        elif age_seconds <= policy.aging_ttl_seconds:
            return FreshnessStatus.AGING
        else:
            return FreshnessStatus.STALE

    def evaluate_claim_freshness(
        self,
        claim: EvidenceClaim,
        fact_type_override: str | None = None,
        current_dt: datetime | None = None,
    ) -> EvidenceClaim:
        """
        Populates the freshness_status field on an EvidenceClaim.
        """
        # Determine fact_type from override, structured_values, or claim category
        fact_type = fact_type_override
        if not fact_type:
            if claim.structured_values:
                for k in claim.structured_values.keys():
                    if k in ("prices", "budget_critical"):
                        fact_type = "flight_prices"
                        break
                    elif k == "visa_status":
                        fact_type = "visa_rules"
                        break
                    elif k == "transport_duration":
                        fact_type = "transport_schedules"
                        break
                    elif k == "opening_hours":
                        fact_type = "opening_hours"
                        break
            if not fact_type:
                cat_val = claim.category.value if hasattr(claim.category, "value") else str(claim.category)
                fact_type = CATEGORY_FACT_TYPE_MAP.get(cat_val.lower(), "destination_descriptions")

        claim.freshness_status = self.evaluate_freshness(
            fact_type=fact_type,
            retrieved_at=claim.retrieved_at,
            published_at=claim.published_at,
            current_dt=current_dt,
        )
        return claim

    def can_reuse_cached_fact(
        self,
        fact_type: str,
        retrieved_at: str | None = None,
        published_at: str | None = None,
        max_allowed_status: FreshnessStatus = FreshnessStatus.AGING,
        current_dt: datetime | None = None,
    ) -> bool:
        """
        Determines whether a cached fact can be reused based on freshness requirements.

        Rules:
          - UNKNOWN timestamps cannot be reused (returns False).
          - STALE facts cannot be reused (returns False).
          - If max_allowed_status is FRESH, only FRESH facts can be reused.
          - If max_allowed_status is AGING, FRESH and AGING facts can be reused.
        """
        status = self.evaluate_freshness(
            fact_type=fact_type,
            retrieved_at=retrieved_at,
            published_at=published_at,
            current_dt=current_dt,
        )

        if status == FreshnessStatus.UNKNOWN or status == FreshnessStatus.STALE:
            return False

        if max_allowed_status == FreshnessStatus.FRESH:
            return status == FreshnessStatus.FRESH

        if max_allowed_status == FreshnessStatus.AGING:
            return status in (FreshnessStatus.FRESH, FreshnessStatus.AGING)

        return False


# Module convenience instance and functions
_DEFAULT_ENGINE = FactFreshnessEngine()


def evaluate_freshness(
    fact_type: str,
    retrieved_at: str | None = None,
    published_at: str | None = None,
    current_dt: datetime | None = None,
    config: FreshnessConfig | None = None,
) -> FreshnessStatus:
    """Convenience function to evaluate freshness status."""
    engine = FactFreshnessEngine(config=config) if config else _DEFAULT_ENGINE
    return engine.evaluate_freshness(
        fact_type=fact_type,
        retrieved_at=retrieved_at,
        published_at=published_at,
        current_dt=current_dt,
    )


def can_reuse_cached_fact(
    fact_type: str,
    retrieved_at: str | None = None,
    published_at: str | None = None,
    max_allowed_status: FreshnessStatus = FreshnessStatus.AGING,
    current_dt: datetime | None = None,
    config: FreshnessConfig | None = None,
) -> bool:
    """Convenience function to test if cached fact can be reused."""
    engine = FactFreshnessEngine(config=config) if config else _DEFAULT_ENGINE
    return engine.can_reuse_cached_fact(
        fact_type=fact_type,
        retrieved_at=retrieved_at,
        published_at=published_at,
        max_allowed_status=max_allowed_status,
        current_dt=current_dt,
    )


def evaluate_claim_freshness(
    claim: EvidenceClaim,
    fact_type_override: str | None = None,
    current_dt: datetime | None = None,
    config: FreshnessConfig | None = None,
) -> EvidenceClaim:
    """Convenience function to populate freshness_status on EvidenceClaim."""
    engine = FactFreshnessEngine(config=config) if config else _DEFAULT_ENGINE
    return engine.evaluate_claim_freshness(
        claim=claim,
        fact_type_override=fact_type_override,
        current_dt=current_dt,
    )


def evaluate_fact_freshness(
    fact_type: str = "general",
    retrieved_at: str | None = None,
    published_at: str | None = None,
) -> dict[str, Any]:
    """Helper returning freshness status and numeric score."""
    status = evaluate_freshness(fact_type=fact_type, retrieved_at=retrieved_at, published_at=published_at)
    score_map = {
        FreshnessStatus.FRESH: 1.0,
        FreshnessStatus.AGING: 0.8,
        FreshnessStatus.STALE: 0.4,
        FreshnessStatus.UNKNOWN: 0.5,
    }
    return {
        "status": status.value if hasattr(status, "value") else str(status),
        "score": score_map.get(status, 0.5),
    }

