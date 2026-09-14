"""
agents/destination_intelligence/research_planner.py
----------------------------------------------------
Dynamic research planner for Destination Intelligence System.
Calculates research depth, manages research budgets, performs incremental gap analysis,
and generates targeted search queries across 15 travel categories.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set
from pydantic import BaseModel, Field

logger = logging.getLogger("research_planner")


class ResearchDepth(str, Enum):
    LIGHT = "LIGHT"
    NORMAL = "NORMAL"
    DEEP = "DEEP"


class ResearchCategory(str, Enum):
    ATTRACTIONS = "attractions"
    RESTAURANTS = "restaurants"
    NEIGHBORHOODS = "neighborhoods"
    TRANSPORTATION = "transportation"
    EVENTS = "events"
    FESTIVALS = "festivals"
    CLOSURES = "closures"
    TEMPORARY_RESTRICTIONS = "temporary_restrictions"
    WEATHER = "weather"
    SAFETY_ADVISORIES = "safety_advisories"
    CURRENT_TRENDS = "current_trends"
    LOCAL_EXPERIENCES = "local_experiences"
    SEASONAL_INFO = "seasonal_info"
    PRICES = "prices"
    TRAVELER_REVIEWS = "traveler_reviews"


class ResearchBudget(BaseModel):
    max_sources: int = Field(default=8, ge=1)
    max_searches: int = Field(default=6, ge=1)
    max_tokens: int = Field(default=5000, ge=100)
    max_execution_time: float = Field(default=30.0, ge=1.0)

    @classmethod
    def default_for_depth(cls, depth: ResearchDepth) -> ResearchBudget:
        if depth == ResearchDepth.LIGHT:
            return cls(max_sources=3, max_searches=3, max_tokens=2000, max_execution_time=10.0)
        elif depth == ResearchDepth.DEEP:
            return cls(max_sources=20, max_searches=15, max_tokens=15000, max_execution_time=60.0)
        return cls(max_sources=8, max_searches=6, max_tokens=5000, max_execution_time=30.0)


class DestinationResearchPlan(BaseModel):
    destination: str
    depth: ResearchDepth
    budget: ResearchBudget
    target_categories: list[ResearchCategory] = Field(default_factory=list)
    targeted_queries: list[str] = Field(default_factory=list)
    already_known: list[str] = Field(default_factory=list)
    stale_categories: list[str] = Field(default_factory=list)
    missing_categories: list[str] = Field(default_factory=list)
    changed_indicators: list[str] = Field(default_factory=list)


# Category query templates
CATEGORY_QUERY_TEMPLATES: dict[ResearchCategory, str] = {
    ResearchCategory.ATTRACTIONS: "{destination} top attractions major sights must see highlights",
    ResearchCategory.RESTAURANTS: "best food dining restaurants culinary specialties in {destination}",
    ResearchCategory.NEIGHBORHOODS: "{destination} best neighborhoods areas to stay districts overview",
    ResearchCategory.TRANSPORTATION: "{destination} public transport metro trains buses transit pass options",
    ResearchCategory.EVENTS: "current upcoming events activities festival calendar {destination}",
    ResearchCategory.FESTIVALS: "cultural festivals seasonal celebrations annual events in {destination}",
    ResearchCategory.CLOSURES: "current attraction closures maintenance renovations travel disruptions {destination}",
    ResearchCategory.TEMPORARY_RESTRICTIONS: "temporary travel restrictions entry requirements advisories {destination}",
    ResearchCategory.WEATHER: "current weather climate seasonal forecast packing tips {destination}",
    ResearchCategory.SAFETY_ADVISORIES: "safety tips travel advisory scams areas to avoid {destination}",
    ResearchCategory.CURRENT_TRENDS: "latest travel trends popular new spots hot experiences {destination}",
    ResearchCategory.LOCAL_EXPERIENCES: "authentic local experiences hidden gems unique activities {destination}",
    ResearchCategory.SEASONAL_INFO: "best time to visit seasonal highlights weather conditions {destination}",
    ResearchCategory.PRICES: "typical travel costs prices daily budget ticket fees {destination}",
    ResearchCategory.TRAVELER_REVIEWS: "recent traveler tips reviews trip recommendations {destination}",
}

# Category staleness thresholds (in days)
CATEGORY_STALENESS_DAYS: dict[ResearchCategory, float] = {
    ResearchCategory.WEATHER: 1.0,
    ResearchCategory.CLOSURES: 1.0,
    ResearchCategory.TEMPORARY_RESTRICTIONS: 1.0,
    ResearchCategory.EVENTS: 3.0,
    ResearchCategory.CURRENT_TRENDS: 7.0,
    ResearchCategory.TRAVELER_REVIEWS: 7.0,
    ResearchCategory.SAFETY_ADVISORIES: 7.0,
    ResearchCategory.PRICES: 14.0,
    ResearchCategory.RESTAURANTS: 30.0,
    ResearchCategory.FESTIVALS: 30.0,
    ResearchCategory.ATTRACTIONS: 60.0,
    ResearchCategory.NEIGHBORHOODS: 60.0,
    ResearchCategory.TRANSPORTATION: 60.0,
    ResearchCategory.LOCAL_EXPERIENCES: 60.0,
    ResearchCategory.SEASONAL_INFO: 90.0,
}


class DestinationResearchPlanner:
    """Creates targeted, budget-constrained research plans with incremental gap analysis."""

    def create_plan(
        self,
        destination: str,
        depth: ResearchDepth = ResearchDepth.NORMAL,
        budget: Optional[ResearchBudget] = None,
        existing_knowledge: Optional[Dict[str, Any]] = None,
    ) -> DestinationResearchPlan:
        dest_clean = destination.strip()
        effective_budget = budget or ResearchBudget.default_for_depth(depth)

        # 1. Incremental Gap Analysis
        known_cats: set[str] = set()
        stale_cats: set[str] = set()
        missing_cats: set[str] = set()
        already_known_summary: list[str] = []

        existing_k = existing_knowledge or {}
        now = datetime.now(tz=timezone.utc)

        # Evaluate all 15 categories against existing knowledge
        for category in ResearchCategory:
            cat_val = category.value
            cat_data = existing_k.get(cat_val)

            if not cat_data:
                missing_cats.add(cat_val)
            else:
                last_updated = cat_data.get("updated_at")
                is_stale = False
                if last_updated:
                    try:
                        dt = datetime.fromisoformat(str(last_updated))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        age_days = (now - dt).total_seconds() / 86400.0
                        threshold = CATEGORY_STALENESS_DAYS.get(category, 14.0)
                        if age_days > threshold:
                            is_stale = True
                    except Exception:
                        is_stale = True
                
                if is_stale:
                    stale_cats.add(cat_val)
                else:
                    known_cats.add(cat_val)
                    already_known_summary.append(f"{cat_val}: up to date")

        # 2. Select Target Categories based on depth
        prioritized_categories = self._prioritize_categories(depth, missing_cats, stale_cats)

        # 3. Generate Targeted Queries up to max_searches budget
        queries: list[str] = []
        for cat_enum in prioritized_categories:
            if len(queries) >= effective_budget.max_searches:
                break
            template = CATEGORY_QUERY_TEMPLATES.get(cat_enum)
            if template:
                queries.append(template.format(destination=dest_clean))

        # Fallback query if no category queries generated
        if not queries:
            queries.append(f"{dest_clean} travel guide attractions food transportation safety")

        return DestinationResearchPlan(
            destination=dest_clean,
            depth=depth,
            budget=effective_budget,
            target_categories=prioritized_categories[:effective_budget.max_searches],
            targeted_queries=queries[:effective_budget.max_searches],
            already_known=already_known_summary,
            stale_categories=sorted(list(stale_cats)),
            missing_categories=sorted(list(missing_cats)),
            changed_indicators=[],
        )

    def _prioritize_categories(
        self,
        depth: ResearchDepth,
        missing: set[str],
        stale: set[str],
    ) -> list[ResearchCategory]:
        """Prioritizes research categories depending on depth and gaps."""
        # Core categories always checked first
        core = [
            ResearchCategory.ATTRACTIONS,
            ResearchCategory.RESTAURANTS,
            ResearchCategory.TRANSPORTATION,
            ResearchCategory.NEIGHBORHOODS,
            ResearchCategory.WEATHER,
            ResearchCategory.SAFETY_ADVISORIES,
        ]

        secondary = [
            ResearchCategory.CLOSURES,
            ResearchCategory.TEMPORARY_RESTRICTIONS,
            ResearchCategory.EVENTS,
            ResearchCategory.PRICES,
            ResearchCategory.LOCAL_EXPERIENCES,
        ]

        deep_only = [
            ResearchCategory.FESTIVALS,
            ResearchCategory.CURRENT_TRENDS,
            ResearchCategory.SEASONAL_INFO,
            ResearchCategory.TRAVELER_REVIEWS,
        ]

        if depth == ResearchDepth.LIGHT:
            candidates = core[:4]
        elif depth == ResearchDepth.NORMAL:
            candidates = core + secondary
        else:
            candidates = core + secondary + deep_only

        # Order candidates: missing first, then stale, then existing
        missing_or_stale = [c for c in candidates if c.value in missing or c.value in stale]
        remaining = [c for c in candidates if c not in missing_or_stale]
        return missing_or_stale + remaining
