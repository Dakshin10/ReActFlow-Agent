"""
agents/claim_verification_agent.py
-----------------------------------
Claim Verification Agent for Vazhikaatti_AI.

Evaluates candidate claims against retrieved evidence items, prioritizing evidence over LLM plausibility.
Supports verdicts (supported, unsupported, partially_supported, contradicted, stale, uncertain) and
recommended actions (ACCEPT, RE_RETRIEVE, DOWNGRADE_CONFIDENCE, REMOVE, ASK_USER).
Requires recent/live evidence for time-sensitive categories (prices, opening hours, weather, events, transit, closures).
"""

from __future__ import annotations

import re
import logging
from typing import Any, List, Optional, Union
from pydantic import BaseModel, Field

from evidence.models import EvidenceItem
from evidence.evidence_store import global_evidence_store

logger = logging.getLogger("claim_verification_agent")

# Time-sensitive keywords requiring recent/live evidence (freshness >= 0.7)
TIME_SENSITIVE_KEYWORDS = {
    "price", "cost", "fee", "ticket", "inr", "usd", "rupees", "dollar", "rate",
    "opening", "hours", "open", "opens", "closed", "closure", "closing",
    "weather", "forecast", "temperature", "rain", "climate",
    "event", "festival", "illumination", "exhibition",
    "train", "metro", "bus", "flight", "transit", "pass", "schedule", "duration",
    "advisory", "warning", "restriction", "visa"
}


class ClaimVerificationVerdict(BaseModel):
    """Structured verification output for a single candidate claim."""
    claim: str
    verdict: str = Field(description="'supported' | 'unsupported' | 'partially_supported' | 'contradicted' | 'stale' | 'uncertain'")
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    freshness: float = Field(default=1.0, ge=0.0, le=1.0)
    explanation: str = ""
    recommended_action: str = Field(description="'ACCEPT' | 'RE_RETRIEVE' | 'DOWNGRADE_CONFIDENCE' | 'REMOVE' | 'ASK_USER'")


class ClaimVerificationAgent:
    """Agent prioritizing evidence grounding over model plausibility."""

    def __init__(self, time_sensitive_freshness_threshold: float = 0.70):
        self.freshness_threshold = time_sensitive_freshness_threshold

    def is_time_sensitive(self, claim_text: str) -> bool:
        """Determines if a claim contains time-sensitive keywords."""
        words = re.findall(r"\w+", claim_text.lower())
        return any(w in TIME_SENSITIVE_KEYWORDS for w in words)

    def verify_claim(
        self,
        claim_text: str,
        evidence_items: Optional[list[EvidenceItem]] = None,
    ) -> ClaimVerificationVerdict:
        """
        Verifies a single candidate claim against available evidence items.
        """
        if evidence_items is None:
            evidence_items = global_evidence_store.get_all_evidence()

        claim_norm = claim_text.strip().lower()
        claim_words = set(re.findall(r"\w+", claim_norm)) - {"the", "a", "an", "is", "are", "in", "on", "at", "to", "for"}

        supporting: list[EvidenceItem] = []
        contradicting: list[EvidenceItem] = []

        for item in evidence_items:
            item_norm = item.claim.strip().lower()
            item_words = set(re.findall(r"\w+", item_norm)) - {"the", "a", "an", "is", "are", "in", "on", "at", "to", "for"}

            overlap = claim_words.intersection(item_words)
            overlap_ratio = len(overlap) / max(len(claim_words), 1)

            if overlap_ratio >= 0.5:
                # Check for direct contradictions (e.g. price difference or visa difference)
                num_claim = re.findall(r"\d+(?:\.\d+)?", claim_norm)
                num_item = re.findall(r"\d+(?:\.\d+)?", item_norm)
                if num_claim and num_item and num_claim != num_item:
                    contradicting.append(item)
                else:
                    supporting.append(item)

        supp_ids = [item.evidence_id for item in supporting]
        contra_ids = [item.evidence_id for item in contradicting]

        avg_freshness = (
            sum(item.freshness_score for item in (supporting + contradicting)) / len(supporting + contradicting)
            if (supporting + contradicting) else 1.0
        )

        time_sensitive = self.is_time_sensitive(claim_text)

        # -----------------------------------------------------------------
        # Verdict decision tree (Evidence > Model Plausibility)
        # -----------------------------------------------------------------

        # Case 1: Contradicted by evidence
        if contradicting and not supporting:
            return ClaimVerificationVerdict(
                claim=claim_text,
                verdict="contradicted",
                confidence=0.90,
                supporting_evidence_ids=[],
                contradicting_evidence_ids=contra_ids,
                freshness=avg_freshness,
                explanation=f"Claim is contradicted by evidence item(s): {[i.claim for i in contradicting]}",
                recommended_action="RE_RETRIEVE" if time_sensitive else "REMOVE",
            )

        # Case 2: Stale evidence for time-sensitive claim
        if supporting and time_sensitive and avg_freshness < self.freshness_threshold:
            return ClaimVerificationVerdict(
                claim=claim_text,
                verdict="stale",
                confidence=0.50,
                supporting_evidence_ids=supp_ids,
                contradicting_evidence_ids=contra_ids,
                freshness=avg_freshness,
                explanation=f"Time-sensitive claim relies on stale evidence (freshness={avg_freshness:.2f} < {self.freshness_threshold}).",
                recommended_action="RE_RETRIEVE",
            )

        # Case 3: Fully Supported
        if supporting and not contradicting:
            avg_conf = sum(i.confidence for i in supporting) / len(supporting)
            return ClaimVerificationVerdict(
                claim=claim_text,
                verdict="supported",
                confidence=round(min(1.0, avg_conf * avg_freshness), 2),
                supporting_evidence_ids=supp_ids,
                contradicting_evidence_ids=[],
                freshness=avg_freshness,
                explanation=f"Claim is supported by {len(supporting)} evidence item(s).",
                recommended_action="ACCEPT",
            )

        # Case 4: Partially Supported (both supporting & contradicting evidence exist)
        if supporting and contradicting:
            return ClaimVerificationVerdict(
                claim=claim_text,
                verdict="partially_supported",
                confidence=0.55,
                supporting_evidence_ids=supp_ids,
                contradicting_evidence_ids=contra_ids,
                freshness=avg_freshness,
                explanation=f"Mixed evidence: {len(supporting)} supporting vs {len(contradicting)} contradicting.",
                recommended_action="DOWNGRADE_CONFIDENCE",
            )

        # Case 5: Unsupported (0 evidence found)
        # NEVER mark as verified merely because it sounds plausible!
        return ClaimVerificationVerdict(
            claim=claim_text,
            verdict="unsupported",
            confidence=0.20,
            supporting_evidence_ids=[],
            contradicting_evidence_ids=[],
            freshness=1.0,
            explanation="No grounded evidence items found in store supporting this claim.",
            recommended_action="RE_RETRIEVE" if time_sensitive else "ASK_USER",
        )

    def verify_candidate_claims(
        self,
        claims: list[str],
        evidence_items: Optional[list[EvidenceItem]] = None,
    ) -> list[ClaimVerificationVerdict]:
        """Verifies multiple candidate claims."""
        return [self.verify_claim(c, evidence_items=evidence_items) for c in claims]


# Global instance
claim_verification_agent = ClaimVerificationAgent()
