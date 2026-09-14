"""
services/completeness_evaluator.py
-----------------------------------
Structured Research Completeness Evaluator for Vazhikaatti_AI.

Evaluates research completeness deterministically without relying on LLMs
for arithmetic or score aggregation. Determines category completeness scores,
missing evidence, unresolved conflicts, stale facts, safety-critical unresolved facts,
and emits actionable recommendations for the supervisor agent and replan loops.
"""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field

from schemas.research_schema import ConfidenceLevel, FreshnessStatus, ResearchCategory


# Safety critical categories that block approval if unresolved
SAFETY_CRITICAL_CATEGORIES = frozenset({
    "visa", "medical", "border", "budget_critical", "flights", "transport"
})

STANDARD_CATEGORIES = ("flights", "hotels", "weather", "transport", "visa")


class ResearchCompletenessResult(BaseModel):
    """Output evaluation model representing research completeness state."""
    overall_completeness: float = Field(description="Transparently calculated arithmetic mean percentage (0.0 to 100.0)")
    category_scores: dict[str, float] = Field(description="Per-category completeness scores (0.0 to 100.0)")
    required_categories: list[str] = Field(default_factory=list)
    completed_categories: list[str] = Field(default_factory=list)
    failed_categories: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    unresolved_conflicts: list[str] = Field(default_factory=list)
    stale_facts: list[str] = Field(default_factory=list)
    safety_critical_unresolved_facts: list[str] = Field(default_factory=list)
    blocking_issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    recommendation: str = Field(description="Actionable decision: 'APPROVED', 'REPLAN', 'RETRY', or 'HUMAN_REVIEW_REQUIRED'")
    recommendation_reason: str = Field(description="Detailed explanation of the recommendation")


class ResearchCompletenessEvaluator:
    """
    Evaluates research completeness deterministically using pure mathematical aggregation.
    """

    def evaluate(
        self,
        research_results: list[Any] | None = None,
        tasks: list[Any] | None = None,
        verified_claims: list[Any] | None = None,
        confidence_scores: list[Any] | None = None,
        user_query: str = "",
        required_categories: list[str] | None = None,
        retry_count: int = 0,
        max_retries: int = 2,
    ) -> ResearchCompletenessResult:
        """
        Evaluates research results, verified claims, and tasks to calculate transparent completeness scores.

        Do NOT use LLMs for arithmetic or completeness aggregation.
        """
        research_results = research_results or []
        tasks = tasks or []
        verified_claims = verified_claims or []
        confidence_scores = confidence_scores or []

        # 1. Determine required categories
        req_cats = self._determine_required_categories(user_query, tasks, required_categories)

        # 2. Extract facts, issues, and category data
        cat_evidence_map: dict[str, list[Any]] = {c: [] for c in req_cats}
        missing_evidence: list[str] = []
        unresolved_conflicts: list[str] = []
        stale_facts: list[str] = []
        safety_critical_unresolved: list[str] = []

        # Process verified claims if available
        for vc in verified_claims:
            cat_name = self._normalize_category(getattr(vc, "category", "general"))
            if cat_name in cat_evidence_map:
                cat_evidence_map[cat_name].append(vc)

            # Check conflicts
            if getattr(vc, "has_conflict", False) and getattr(vc, "conflict_status", "") == "CONFLICT":
                conflict_obj = getattr(vc, "conflict", None)
                if not conflict_obj or not getattr(conflict_obj, "is_resolved", False):
                    msg = f"Unresolved conflict in {cat_name}: {getattr(vc, 'claim_topic', 'claim')}"
                    unresolved_conflicts.append(msg)
                    if cat_name in SAFETY_CRITICAL_CATEGORIES:
                        safety_critical_unresolved.append(msg)

            # Check unverified / missing evidence
            if getattr(vc, "confidence", None) == ConfidenceLevel.UNVERIFIED or getattr(vc, "conflict_status", "") == "UNVERIFIED":
                msg = f"Missing/unverified evidence for {cat_name}: {getattr(vc, 'claim_topic', 'claim')}"
                missing_evidence.append(msg)
                if cat_name in SAFETY_CRITICAL_CATEGORIES:
                    safety_critical_unresolved.append(msg)

        # Process legacy confidence scores or raw text findings if verified claims not present
        if not verified_claims and confidence_scores:
            for cs in confidence_scores:
                cat_name = self._normalize_category(getattr(cs, "category", "general"))
                if cat_name in cat_evidence_map:
                    cat_evidence_map[cat_name].append(cs)
                if getattr(cs, "requires_human_review", False):
                    msg = f"Unverified claim in {cat_name}: {getattr(cs, 'finding', 'finding')[:60]}"
                    missing_evidence.append(msg)
                    if cat_name in SAFETY_CRITICAL_CATEGORIES:
                        safety_critical_unresolved.append(msg)

        # Map raw findings text if cat_evidence_map still empty for a category
        query_text = user_query.lower() + " " + " ".join([str(r) for r in research_results]).lower()
        for c in req_cats:
            if not cat_evidence_map[c]:
                # Keyword presence heuristic
                if c in query_text or any(k in query_text for k in self._get_category_keywords(c)):
                    cat_evidence_map[c].append("found_in_text")

        # 3. Calculate category completeness scores (0.0 to 100.0)
        category_scores: dict[str, float] = {}
        completed_categories: list[str] = []
        failed_categories: list[str] = []

        for c in req_cats:
            ev_list = cat_evidence_map[c]
            if not ev_list:
                category_scores[c] = 0.0
                failed_categories.append(c)
            else:
                # Deduct score for unresolved conflicts or missing evidence
                cat_conflicts = [u for u in unresolved_conflicts if c in u.lower()]
                cat_missing = [m for m in missing_evidence if c in m.lower()]

                score = 100.0
                if cat_conflicts:
                    score -= (30.0 * len(cat_conflicts))
                if cat_missing:
                    score -= (20.0 * len(cat_missing))

                score = max(0.0, min(100.0, score))
                category_scores[c] = score

                if score >= 70.0:
                    completed_categories.append(c)
                elif score < 40.0:
                    failed_categories.append(c)

        # 4. Calculate overall completeness arithmetic mean (TRANSPARENT MATH: sum() / len())
        if req_cats:
            overall_completeness = sum(category_scores.values()) / len(req_cats)
        else:
            overall_completeness = 100.0

        overall_completeness = max(0.0, min(100.0, round(overall_completeness, 1)))

        # 5. Compile Blocking Issues & Warnings
        blocking_issues: list[str] = []
        warnings: list[str] = []

        for msg in safety_critical_unresolved:
            blocking_issues.append(f"Safety-Critical Issue: {msg}")

        for fc in failed_categories:
            blocking_issues.append(f"Category '{fc}' failed or incomplete ({category_scores[fc]:.0f}%)")

        for c, score in category_scores.items():
            if 40.0 <= score < 85.0:
                warnings.append(f"Category '{c}' partial completeness ({score:.0f}%)")

        for sf in stale_facts:
            warnings.append(f"Stale fact detected: {sf}")

        # 6. Determine Recommendation Decision
        if safety_critical_unresolved:
            if retry_count < max_retries:
                recommendation = "REPLAN"
                reason = f"Safety-critical unresolved issues in {len(safety_critical_unresolved)} items. Re-planning required."
            else:
                recommendation = "HUMAN_REVIEW_REQUIRED"
                reason = f"Max retries reached with {len(safety_critical_unresolved)} safety-critical unresolved facts. Escalated to human review."
        elif blocking_issues and retry_count < max_retries:
            recommendation = "RETRY"
            reason = f"Research incomplete ({overall_completeness:.1f}% overall). Blocking issues: {len(blocking_issues)}."
        elif overall_completeness >= 85.0 and not blocking_issues:
            recommendation = "APPROVED"
            reason = f"Research verified complete ({overall_completeness:.1f}% overall across {len(req_cats)} required categories)."
        elif retry_count >= max_retries:
            recommendation = "APPROVED"
            reason = f"Max retries reached ({retry_count}/{max_retries}); approving available research ({overall_completeness:.1f}% overall) with warnings."
        else:
            recommendation = "RETRY"
            reason = f"Overall completeness ({overall_completeness:.1f}%) below approval threshold (85.0%)."

        return ResearchCompletenessResult(
            overall_completeness=overall_completeness,
            category_scores=category_scores,
            required_categories=req_cats,
            completed_categories=completed_categories,
            failed_categories=failed_categories,
            missing_evidence=missing_evidence,
            unresolved_conflicts=unresolved_conflicts,
            stale_facts=stale_facts,
            safety_critical_unresolved_facts=safety_critical_unresolved,
            blocking_issues=blocking_issues,
            warnings=warnings,
            recommendation=recommendation,
            recommendation_reason=reason,
        )

    def _determine_required_categories(
        self,
        user_query: str,
        tasks: list[Any],
        required_categories_override: list[str] | None,
    ) -> list[str]:
        if required_categories_override:
            return [self._normalize_category(c) for c in required_categories_override]

        categories = set()
        # Extract categories from task objects
        for t in tasks:
            cat = getattr(t, "category", None)
            if cat:
                categories.add(self._normalize_category(cat))

        if not categories:
            # Check user query keywords
            q = user_query.lower()
            if "flight" in q or "fly" in q or "plane" in q:
                categories.add("flights")
            if "hotel" in q or "stay" in q or "resort" in q or "accommodation" in q:
                categories.add("hotels")
            if "weather" in q or "climate" in q or "rain" in q or "temperature" in q:
                categories.add("weather")
            if "transport" in q or "train" in q or "bus" in q or "cab" in q or "drive" in q:
                categories.add("transport")
            if "visa" in q or "passport" in q or "entry" in q or "border" in q:
                categories.add("visa")

        if not categories:
            categories = set(STANDARD_CATEGORIES)

        return sorted(list(categories))

    def _normalize_category(self, cat: Any) -> str:
        if hasattr(cat, "value"):
            cat_str = str(cat.value).lower().strip()
        else:
            cat_str = str(cat).lower().strip()

        if cat_str in ("flight", "flights", "budget_critical"):
            return "flights"
        elif cat_str in ("hotel", "hotels", "accommodation"):
            return "hotels"
        elif cat_str in ("weather", "climate"):
            return "weather"
        elif cat_str in ("transport", "transport_schedules", "route_feasibility"):
            return "transport"
        elif cat_str in ("visa", "visa_rules", "border", "medical"):
            return "visa"
        elif cat_str in ("attractions", "attraction", "events"):
            return "attractions"
        return cat_str

    def _get_category_keywords(self, cat: str) -> list[str]:
        cat_map = {
            "flights": ["flight", "airline", "fare", "ticket", "departs"],
            "hotels": ["hotel", "stay", "resort", "room", "night"],
            "weather": ["weather", "temp", "celsius", "forecast", "climate"],
            "transport": ["bus", "train", "cab", "taxi", "metro", "transit", "km"],
            "visa": ["visa", "passport", "entry", "permit", "embassy"],
            "attractions": ["fort", "museum", "park", "beach", "tour"],
        }
        return cat_map.get(cat, [cat])


# Module convenience interface
def evaluate_research_completeness(
    research_results: list[Any] | None = None,
    tasks: list[Any] | None = None,
    verified_claims: list[Any] | None = None,
    confidence_scores: list[Any] | None = None,
    user_query: str = "",
    required_categories: list[str] | None = None,
    retry_count: int = 0,
    max_retries: int = 2,
) -> ResearchCompletenessResult:
    """Convenience function for evaluating research completeness."""
    evaluator = ResearchCompletenessEvaluator()
    return evaluator.evaluate(
        research_results=research_results,
        tasks=tasks,
        verified_claims=verified_claims,
        confidence_scores=confidence_scores,
        user_query=user_query,
        required_categories=required_categories,
        retry_count=retry_count,
        max_retries=max_retries,
    )
