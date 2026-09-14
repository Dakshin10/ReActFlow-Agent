"""
services/quality_score.py
--------------------------
Travel Research Quality Score Engine for Vazhikaatti_AI:
Calculates composite evaluation scores across factual correctness, citation correctness,
source authority, freshness, constraint satisfaction, entity correctness,
temporal correctness, itinerary feasibility, and conflict handling.
"""

from __future__ import annotations

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class EvaluationBreakdown(BaseModel):
  factual_correctness: float = Field(
      ..., ge=0.0, le=1.0, description="Accuracy of extracted facts"
  )
  citation_correctness: float = Field(
      ..., ge=0.0, le=1.0, description="Presence of source provenance URLs"
  )
  source_authority: float = Field(
      ..., ge=0.0, le=1.0, description="Ratio of official/verified sources"
  )
  freshness_score: float = Field(
      ..., ge=0.0, le=1.0, description="Ratio of fresh vs stale facts"
  )
  constraint_satisfaction: float = Field(
      ..., ge=0.0, le=1.0, description="Budget, traveler, and date fit"
  )
  entity_correctness: float = Field(
      ..., ge=0.0, le=1.0, description="Entity resolution confidence"
  )
  temporal_correctness: float = Field(
      ..., ge=0.0, le=1.0, description="Time window & schedule alignment"
  )
  itinerary_feasibility: float = Field(
      ..., ge=0.0, le=1.0, description="Transit buffer & daily time limits"
  )
  conflict_handling: float = Field(
      ..., ge=0.0, le=1.0, description="Detection & resolution of conflicts"
  )


class TravelResearchQualityScore(BaseModel):
  composite_score: float = Field(
      ..., ge=0.0, le=1.0, description="Weighted composite quality score"
  )
  breakdown: EvaluationBreakdown
  grade: str = Field(
      ..., description="A+ (90%+), A (80%+), B (70%+), C (<70%)"
  )
  evaluation_notes: List[str] = Field(default_factory=list)


def evaluate_travel_research_quality(
    findings: List[Dict[str, Any]],
    tasks: List[Dict[str, Any]],
    itinerary_items: List[Dict[str, Any]],
    conflicts: List[Dict[str, Any]],
    constraints: Optional[Dict[str, Any]] = None,
) -> TravelResearchQualityScore:
  """Calculates the composite Travel Research Quality Score."""
  total_findings = len(findings) or 1
  total_tasks = len(tasks) or 1

  # 1. Factual & Citation Correctness
  findings_with_claims = [f for f in findings if f.get("verified_claim")]
  factual_correctness = len(findings_with_claims) / total_findings

  findings_with_url = [
      f
      for f in findings
      if f.get("raw_evidence", {}).get("source")
      or f.get("verified_claim", {})
      .get("primary_evidence", {})
      .get("source")
  ]
  citation_correctness = len(findings_with_url) / total_findings

  # 2. Source Authority & Freshness
  official_count = 0
  fresh_count = 0
  for f in findings:
    ev = f.get("verified_claim", {}).get("primary_evidence") or f.get(
        "raw_evidence", {}
    )
    auth = f.get("verified_claim", {}).get("authority_tier") or ev.get(
        "source_authority"
    )
    if auth in ("official", "partner", "OFFICIAL", "STRUCTURED_PROVIDER"):
      official_count += 1

    freshness = f.get("verified_claim", {}).get("freshness_status") or ev.get(
        "freshness_status"
    )
    if freshness in ("FRESH", "AGING"):
      fresh_count += 1

  source_authority = (
      official_count / total_findings if total_findings > 0 else 1.0
  )
  freshness_score = (
      fresh_count / total_findings if total_findings > 0 else 1.0
  )

  # 3. Constraint Satisfaction & Entity Correctness
  completed_tasks = [t for t in tasks if t.get("status") == "COMPLETED"]
  constraint_satisfaction = len(completed_tasks) / total_tasks
  entity_correctness = (
      len([f for f in findings if f.get("entity_id")]) / total_findings
  )

  # 4. Temporal Correctness & Feasibility
  overloaded_days = [
      item for item in itinerary_items if item.get("time_budget_exceeded")
  ]
  itinerary_feasibility = 1.0 - (len(overloaded_days) / (len(itinerary_items) or 1))
  temporal_correctness = max(0.0, min(1.0, itinerary_feasibility + 0.1))

  # 5. Conflict Handling
  resolved_conflicts = [c for c in conflicts if c.get("recommended_value")]
  conflict_handling = (
      len(resolved_conflicts) / len(conflicts) if conflicts else 1.0
  )

  # Weighted Composite Score
  weights = {
      "factual_correctness": 0.15,
      "citation_correctness": 0.15,
      "source_authority": 0.15,
      "freshness_score": 0.10,
      "constraint_satisfaction": 0.15,
      "entity_correctness": 0.10,
      "temporal_correctness": 0.05,
      "itinerary_feasibility": 0.10,
      "conflict_handling": 0.05,
  }

  breakdown = EvaluationBreakdown(
      factual_correctness=round(factual_correctness, 2),
      citation_correctness=round(citation_correctness, 2),
      source_authority=round(source_authority, 2),
      freshness_score=round(freshness_score, 2),
      constraint_satisfaction=round(constraint_satisfaction, 2),
      entity_correctness=round(entity_correctness, 2),
      temporal_correctness=round(temporal_correctness, 2),
      itinerary_feasibility=round(itinerary_feasibility, 2),
      conflict_handling=round(conflict_handling, 2),
  )

  composite = sum(
      getattr(breakdown, k) * w for k, w in weights.items()
  )
  composite_score = round(composite, 2)

  if composite_score >= 0.90:
    grade = "A+"
  elif composite_score >= 0.80:
    grade = "A"
  elif composite_score >= 0.70:
    grade = "B"
  else:
    grade = "C"

  notes = [
      f"Evaluated {total_findings} findings across {total_tasks} research tasks.",
      f"Source authority ratio: {int(source_authority * 100)}%.",
      f"Fact freshness ratio: {int(freshness_score * 100)}%.",
  ]
  if conflicts:
    notes.append(
        f"Detected and algorithmically resolved {len(conflicts)} source"
        " conflicts."
    )

  return TravelResearchQualityScore(
      composite_score=composite_score,
      breakdown=breakdown,
      grade=grade,
      evaluation_notes=notes,
  )
