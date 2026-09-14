"""
services/contradiction_detector.py
-----------------------------------
Contradiction Detection Component for Vazhikaatti_AI.

Identifies, classifies, and resolves material conflicts across multi-source evidence
covering numeric, temporal, categorical, and freshness discrepancies.
"""

from __future__ import annotations

import re
import uuid
import logging
from typing import Any, List, Optional
from pydantic import BaseModel, Field

from evidence.models import EvidenceItem
from services.source_authority import evaluate_source_authority, AUTHORITY_SCORES
from services.claim_verifier import calculate_source_freshness

logger = logging.getLogger("contradiction_detector")


class ContradictionItem(BaseModel):
    """Structured object representing a detected conflict across sources."""
    contradiction_id: str
    entity_name: str
    attribute: str = "general"  # "price" | "opening_hours" | "duration" | "visa" | "general"
    conflicting_claims: list[str] = Field(default_factory=list)
    conflicting_sources: list[str] = Field(default_factory=list)
    source_values: list[dict[str, Any]] = Field(default_factory=list)
    conflict_type: str = "numeric"  # "numeric" | "temporal" | "categorical" | "freshness"
    is_resolvable: bool = False
    resolved_value: Optional[Any] = None
    resolution_notes: str = ""
    re_retrieval_needed: bool = False


class ContradictionDetector:
    """Detects and resolves material contradictions across multi-source claims."""

    def normalize_claim(self, claim_text: str) -> str:
        """Normalizes claim text for entity and attribute matching."""
        text = claim_text.strip().lower()
        return re.sub(r"\s+", " ", text)

    def extract_entity_and_attribute(self, text: str) -> tuple[str, str]:
        """Extracts entity name and attribute type from claim text."""
        norm = self.normalize_claim(text)
        words = re.findall(r"\b[A-Z][a-zA-Z0-9_]+\b", text)
        entity = words[0] if words else "GenericEntity"

        attribute = "general"
        if any(w in norm for w in ["price", "cost", "fee", "₹", "$", "inr", "rupees"]):
            attribute = "price"
        elif any(w in norm for w in ["open", "opens", "hours", "close", "operating"]):
            attribute = "opening_hours"
        elif any(w in norm for w in ["duration", "hours", "mins", "minutes", "travel time"]):
            attribute = "duration"
        elif any(w in norm for w in ["visa", "entry"]):
            attribute = "visa"

        return entity, attribute

    def detect_contradictions(
        self,
        evidence_items: list[EvidenceItem],
    ) -> list[ContradictionItem]:
        """
        Processes evidence items, clusters claims by entity and attribute, and identifies contradictions.
        """
        if len(evidence_items) < 2:
            return []

        # 1. Group claims by entity and attribute
        grouped: dict[tuple[str, str], list[EvidenceItem]] = {}
        for item in evidence_items:
            ent = (item.entities[0] if item.entities else "GenericEntity").strip().lower()
            _, attr = self.extract_entity_and_attribute(item.claim)
            key = (ent, attr)
            grouped.setdefault(key, []).append(item)

        contradictions: list[ContradictionItem] = []

        for (ent, attr), items in grouped.items():
            if len(items) < 2:
                continue

            # Compare values across items in group
            conflict_found, c_type, notes, resolved_val, resolvable, re_retrieve = self._compare_item_group(items, attr)

            if conflict_found:
                c_id = f"contra-{uuid.uuid4().hex[:8]}"
                source_vals = []
                for item in items:
                    auth_eval = evaluate_source_authority(item.source_url or item.source)
                    source_vals.append({
                        "source": item.source,
                        "claim": item.claim,
                        "authority": auth_eval["authority"].value if hasattr(auth_eval["authority"], "value") else str(auth_eval["authority"]),
                        "authority_score": auth_eval["score"],
                        "freshness_score": item.freshness_score,
                    })

                item_obj = ContradictionItem(
                    contradiction_id=c_id,
                    entity_name=ent.capitalize(),
                    attribute=attr,
                    conflicting_claims=[i.claim for i in items],
                    conflicting_sources=[i.source for i in items],
                    source_values=source_vals,
                    conflict_type=c_type,
                    is_resolvable=resolvable,
                    resolved_value=resolved_val,
                    resolution_notes=notes,
                    re_retrieval_needed=re_retrieve,
                )
                contradictions.append(item_obj)

        return contradictions

    def _compare_item_group(
        self,
        items: list[EvidenceItem],
        attribute: str,
    ) -> tuple[bool, str, str, Any, bool, bool]:
        """
        Compares a group of evidence items.
        Returns: (conflict_found, conflict_type, resolution_notes, resolved_val, is_resolvable, re_retrieval_needed)
        """
        # Extract numerical / temporal figures
        nums_by_item = []
        for i in items:
            nums = re.findall(r"\d+(?:\.\d+)?", i.claim)
            nums_by_item.append(set(float(n) for n in nums))

        # Check for numeric comparison
        has_numbers = any(len(s) > 0 for s in nums_by_item)
        if has_numbers:
            all_same_nums = len(set(frozenset(s) for s in nums_by_item)) <= 1
            if all_same_nums:
                return False, "none", "Paraphrased claims with equivalent numerical values", None, True, False

        # Categorical conflict check
        categorical_opposites = [
            ("required", "free"),
            ("required", "not required"),
            ("visa required", "visa free"),
            ("allowed", "banned"),
            ("allowed", "prohibited"),
            ("open", "closed"),
            ("yes", "no"),
        ]
        norm_claims = [i.claim.lower() for i in items]
        is_categorical_conflict = False
        for opt1, opt2 in categorical_opposites:
            if any(opt1 in nc for nc in norm_claims) and any(opt2 in nc for nc in norm_claims):
                is_categorical_conflict = True
                break

        if not has_numbers and not is_categorical_conflict and attribute != "visa":
            # Paraphrased non-numeric claims without opposing keywords
            return False, "none", "Paraphrased claims without material conflict", None, True, False

        # Sort items by composite (authority * freshness)
        ranked = []
        for item in items:
            auth_eval = evaluate_source_authority(item.source_url or item.source)
            comp_score = auth_eval["score"] * item.freshness_score
            ranked.append((comp_score, item, auth_eval["score"], item.freshness_score))

        ranked.sort(key=lambda x: x[0], reverse=True)
        best = ranked[0]
        second = ranked[1]

        conflict_type = "numeric"
        if attribute in ("opening_hours", "duration"):
            conflict_type = "temporal"
        elif attribute == "visa" or is_categorical_conflict:
            conflict_type = "categorical"

        # Stale vs Current Resolution
        if best[3] > second[3] + 0.3:
            # Freshness clearly wins
            notes = f"Resolved conflict in favor of fresher source ({best[1].source}, freshness={best[3]:.2f} vs {second[3]:.2f})."
            return True, conflict_type, notes, best[1].claim, True, False

        # Authority Resolution
        if best[2] > second[2] + 0.2:
            notes = f"Resolved conflict in favor of higher authority source ({best[1].source}, authority={best[2]:.2f} vs {second[2]:.2f})."
            return True, conflict_type, notes, best[1].claim, True, False

        # Unresolvable conflict -> Requires re-retrieval
        notes = f"Unresolved {conflict_type} conflict between sources with similar reliability. Re-retrieval triggered."
        return True, conflict_type, notes, None, False, True


# Global instance
contradiction_detector = ContradictionDetector()
