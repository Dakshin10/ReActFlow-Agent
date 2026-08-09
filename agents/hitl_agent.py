"""
agents/hitl_agent.py
--------------------
Human-in-the-Loop (HITL) helper functions for safety escalation scanning
and review payload processing.
"""

from __future__ import annotations

from typing import Any
from config.hitl_config import HITL_ENABLED, CONFIDENCE_THRESHOLD, CRITICAL_CATEGORIES
from schemas.research_schema import FindingConfidence


def get_flagged_findings(state: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Scans state['confidence_scores'] and state['research_results'] for items
    that require human review.

    Returns:
        List of dicts formatted for human review:
            [{"id": idx, "finding": text, "category": cat, "confidence": conf, "source_count": cnt}]
    """
    if not HITL_ENABLED:
        return []

    confidence_scores: list[FindingConfidence] = state.get("confidence_scores", [])
    flagged = []

    if confidence_scores:
        for idx, score in enumerate(confidence_scores):
            # Check model field or recalculate
            is_critical = score.category in CRITICAL_CATEGORIES or score.category != "general"
            low_conf = score.confidence < CONFIDENCE_THRESHOLD
            if score.requires_human_review or (is_critical and low_conf):
                flagged.append({
                    "id": idx,
                    "finding": score.finding,
                    "category": score.category,
                    "confidence": score.confidence,
                    "source_count": score.source_count,
                    "has_contradictions": score.has_contradictions,
                })
    else:
        # Heuristic scan of plain research_results text for keywords if confidence_scores missing
        findings = state.get("research_results", [])
        for idx, text in enumerate(findings):
            t_lower = text.lower()
            cat = None
            if any(k in t_lower for k in ["visa", "passport", "permit", "embassy"]):
                cat = "visa"
            elif any(k in t_lower for k in ["vaccine", "altitude", "medical", "fever", "malaria"]):
                cat = "medical"
            elif any(k in t_lower for k in ["border", "crossing", "checkpoint", "customs"]):
                cat = "border"

            if cat:
                flagged.append({
                    "id": idx,
                    "finding": text,
                    "category": cat,
                    "confidence": 0.5,
                    "source_count": 1,
                    "has_contradictions": False,
                })

    return flagged


def process_review_decisions(
    original_state: dict[str, Any],
    decisions: list[dict[str, Any]],
) -> tuple[list[str], list[FindingConfidence]]:
    """
    Applies human review decisions to state's research_results and confidence_scores.

    Each decision in `decisions`:
        {"id": int, "action": "confirm"|"edit"|"reject", "edited_text": str | None}
    """
    findings: list[str] = list(original_state.get("research_results", []))
    scores: list[FindingConfidence] = list(original_state.get("confidence_scores", []))

    rejected_ids = set()

    for dec in decisions:
        item_id = dec.get("id")
        action = dec.get("action", "confirm")
        edited_text = dec.get("edited_text")

        if action == "reject":
            rejected_ids.add(item_id)
        elif action == "edit" and edited_text:
            if item_id < len(findings):
                findings[item_id] = edited_text
            if item_id < len(scores):
                scores[item_id].finding = edited_text
                scores[item_id].requires_human_review = False
                scores[item_id].confidence = 1.0  # Confirmed by human
        elif action == "confirm":
            if item_id < len(scores):
                scores[item_id].requires_human_review = False
                scores[item_id].confidence = 1.0  # Confirmed by human

    # Filter out rejected items
    new_findings = [f for idx, f in enumerate(findings) if idx not in rejected_ids]
    new_scores = [s for idx, s in enumerate(scores) if idx not in rejected_ids]

    return new_findings, new_scores
