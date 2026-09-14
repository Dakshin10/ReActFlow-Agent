"""
services/claim_verifier.py
---------------------------
Cross-Source Claim Verification Engine for Vazhikaatti_AI.

Cross-verifies EvidenceClaim objects across independent sources to compute
consensus, detect conflicts, compare authority vs freshness, adjust confidence,
and return strongly-typed VerifiedClaim objects.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from schemas.research_schema import (
    ConfidenceLevel,
    Conflict,
    Evidence,
    EvidenceClaim,
    ResearchCategory,
    Source,
    SourceAuthority,
    VerifiedClaim,
)
from services.source_authority import (
    AUTHORITY_SCORES,
    evaluate_source_authority,
    extract_domain,
)


# ============================================================================
# CONFIGURABLE CONFIDENCE SCORING SYSTEM
# ============================================================================

class VerificationConfig(BaseModel):
    """Configuration parameters for cross-source verification confidence scoring."""
    authority_weight: float = Field(default=0.35, ge=0.0, le=1.0)
    freshness_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    agreement_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    relevance_weight: float = Field(default=0.15, ge=0.0, le=1.0)
    single_source_penalty: float = Field(default=0.20, ge=0.0, le=1.0)
    stale_threshold_days: float = Field(default=365.0, ge=1.0)
    multi_source_boost: float = Field(default=0.15, ge=0.0, le=1.0)


# ============================================================================
# FRESHNESS CALCULATOR
# ============================================================================

def calculate_source_freshness(
    retrieval_timestamp: str = "",
    publication_timestamp: str | None = None,
    current_dt: datetime | None = None,
) -> float:
    """
    Computes a freshness score (0.0 to 1.0) based on age in days.

    Scores:
      - <= 30 days: 1.00
      - <= 90 days: 0.85
      - <= 180 days: 0.70
      - <= 365 days: 0.50
      - > 365 days: 0.30
      - Missing timestamp: 0.70 default
    """
    now = current_dt or datetime.now(timezone.utc)
    ts_str = publication_timestamp or retrieval_timestamp
    if not ts_str or not ts_str.strip():
        return 0.70

    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_days = (now - dt).total_seconds() / 86400.0
        if age_days < 0:
            return 1.0  # future/current timestamp
        if age_days <= 30:
            return 1.00
        elif age_days <= 90:
            return 0.85
        elif age_days <= 180:
            return 0.70
        elif age_days <= 365:
            return 0.50
        else:
            return 0.30
    except Exception:
        return 0.70


# ============================================================================
# CLAIM VALUE EQUIVALENCE HELPERS
# ============================================================================

def _normalize_value_for_comparison(val: Any) -> str:
    """Standardizes extracted values into clean string for equivalence checking."""
    if val is None:
        return ""
    if isinstance(val, (int, float)):
        return str(round(float(val), 2))
    if isinstance(val, dict):
        # Sort keys to ensure deterministic string representation, excluding metadata keys if specific value keys exist
        keys = [k for k in sorted(val.keys()) if k not in ("raw", "type")]
        if not keys:
            keys = sorted(val.keys())
        items = []
        for k in keys:
            v = val[k]
            if isinstance(v, (int, float)):
                v = str(round(float(v), 2))
            items.append(f"{k}:{v}")
        return "|".join(items)
    if isinstance(val, list):
        return "|".join(sorted([_normalize_value_for_comparison(x) for x in val]))
    return str(val).strip().lower()


def _values_are_equivalent(val1: Any, val2: Any) -> bool:
    """Returns True if two extracted structured or textual values match."""
    norm1 = _normalize_value_for_comparison(val1)
    norm2 = _normalize_value_for_comparison(val2)
    if not norm1 or not norm2:
        return False
    if norm1 == norm2:
        return True

    # Check numeric extraction equivalence if string representations differ slightly
    nums1 = re.findall(r"\d+(?:\.\d+)?", norm1)
    nums2 = re.findall(r"\d+(?:\.\d+)?", norm2)
    if nums1 and nums2 and len(nums1) == len(nums2):
        try:
            f1 = [float(x) for x in nums1]
            f2 = [float(x) for x in nums2]
            if all(abs(a - b) < 0.01 for a, b in zip(f1, f2)):
                return True
        except ValueError:
            pass
    return False


# ============================================================================
# CROSS-SOURCE CLAIM VERIFIER ENGINE
# ============================================================================

class ClaimVerifier:
    """
    Engine to verify EvidenceClaim objects across independent sources.
    """

    def __init__(self, config: VerificationConfig | None = None):
        self.config = config or VerificationConfig()

    def verify_claims(
        self,
        claims: list[EvidenceClaim],
        current_dt: datetime | None = None,
    ) -> list[VerifiedClaim]:
        """
        Cross-verifies claims across independent sources.

        Input: EvidenceClaim[]
        Output: VerifiedClaim[]
        """
        if not claims:
            return []

        # 1. Group claims by topic / attribute
        grouped_claims: dict[str, list[EvidenceClaim]] = {}
        for c in claims:
            # Topic key derived from entity_id, category, and value types
            ent_key = c.entity_id or (c.entity_ids[0] if c.entity_ids else "generic_entity")
            val_type = "general"
            if c.structured_values:
                for k, v in c.structured_values.items():
                    if isinstance(v, list) and len(v) > 0:
                        val_type = k
                        break

            cat_str = c.category.value if hasattr(c.category, "value") else str(c.category)
            topic_key = f"{ent_key}_{cat_str}_{val_type}"
            grouped_claims.setdefault(topic_key, []).append(c)

        verified_claims: list[VerifiedClaim] = []

        for topic_key, claim_group in grouped_claims.items():
            vc = self._verify_claim_group(topic_key, claim_group, current_dt)
            verified_claims.append(vc)

        return verified_claims

    def _verify_claim_group(
        self,
        topic_key: str,
        claim_group: list[EvidenceClaim],
        current_dt: datetime | None = None,
    ) -> VerifiedClaim:
        """Verifies a group of claims sharing the same topic/attribute."""
        first_claim = claim_group[0]
        cat = first_claim.category
        entity_id = first_claim.entity_id
        entity_ids = list(set([eid for c in claim_group for eid in (c.entity_ids or []) if eid]))

        # Gather all source assertions
        source_map: dict[str, dict[str, Any]] = {}
        all_sources: list[Source] = []
        supporting_evidence_list: list[Evidence] = []

        for c in claim_group:
            # Supporting evidence
            for ev in c.supporting_evidence:
                supporting_evidence_list.append(ev)
                src = ev.source
                if src and src.url:
                    domain = src.publisher_domain or extract_domain(src.url)
                    if domain not in source_map:
                        all_sources.append(src)
                        eval_res = evaluate_source_authority(src.url)
                        authority = src.authority if src.authority != SourceAuthority.UNKNOWN else eval_res["authority"]
                        auth_score = AUTHORITY_SCORES.get(authority, eval_res["score"])
                        fresh_score = calculate_source_freshness(
                            retrieval_timestamp=src.retrieval_timestamp,
                            publication_timestamp=src.publication_timestamp,
                            current_dt=current_dt,
                        )

                        # Extract value representation
                        raw_val = c.structured_values or c.claim_text
                        source_map[domain] = {
                            "source": src,
                            "domain": domain,
                            "authority": authority,
                            "authority_score": auth_score,
                            "freshness_score": fresh_score,
                            "raw_value": raw_val,
                            "snippet": c.evidence_excerpt or ev.snippet,
                            "claim": c,
                        }

        # Check for missing / unverified evidence
        has_verified_evidence = any(c.confidence != ConfidenceLevel.UNVERIFIED for c in claim_group)
        if not has_verified_evidence or not source_map:
            return VerifiedClaim(
                claim_topic=topic_key,
                category=cat,
                confidence=ConfidenceLevel.UNVERIFIED,
                confidence_score=0.0,
                has_conflict=False,
                conflict_status="UNVERIFIED",
                conflict=None,
                sources=all_sources,
                values=[],
                authority_comparison={
                    "official_sources_count": 0,
                    "unofficial_sources_count": 0,
                    "discrepancy": "Source evidence is missing or unverified",
                },
                recommended_value=None,
                reason="Claim lacks verifiable source snippet evidence or failed anti-hallucination check.",
                supporting_claims=claim_group,
                entity_id=entity_id,
                entity_ids=entity_ids,
            )

        # List of distinct domain assertions
        assertions = list(source_map.values())
        values_list = [
            {
                "source_url": a["source"].url,
                "publisher_domain": a["domain"],
                "authority": a["authority"].value,
                "authority_score": a["authority_score"],
                "freshness_score": a["freshness_score"],
                "publication_timestamp": a["source"].publication_timestamp,
                "retrieval_timestamp": a["source"].retrieval_timestamp,
                "value": a["raw_value"],
                "snippet": a["snippet"],
            }
            for a in assertions
        ]

        # Calculate authority stats
        off_count = sum(1 for a in assertions if a["authority"] == SourceAuthority.OFFICIAL)
        unoff_count = len(assertions) - off_count

        # -------------------------------------------------------------
        # CASE 1: Single Source Claim
        # -------------------------------------------------------------
        if len(assertions) == 1:
            single = assertions[0]
            base_score = (
                self.config.authority_weight * single["authority_score"]
                + self.config.freshness_weight * single["freshness_score"]
            )
            # Apply single source penalty
            final_score = max(0.0, min(0.75, base_score - self.config.single_source_penalty))
            conf_level = ConfidenceLevel.from_score(final_score)

            return VerifiedClaim(
                claim_topic=topic_key,
                category=cat,
                confidence=conf_level,
                confidence_score=round(final_score, 3),
                has_conflict=False,
                conflict_status="SINGLE_SOURCE",
                conflict=None,
                sources=all_sources,
                values=values_list,
                authority_comparison={
                    "official_sources_count": off_count,
                    "unofficial_sources_count": unoff_count,
                    "note": "Single source claim; cannot cross-verify across independent sources",
                },
                recommended_value=single["raw_value"],
                reason=f"Single source claim from {single['domain']} ({single['authority'].value}); confidence reduced due to lack of multi-source cross-verification.",
                supporting_claims=claim_group,
                entity_id=entity_id,
                entity_ids=entity_ids,
            )

        # -------------------------------------------------------------
        # CASE 2: Multi-Source Agreement vs Disagreement Check
        # -------------------------------------------------------------
        # Cluster assertions by value equivalence
        value_clusters: list[list[dict[str, Any]]] = []
        for a in assertions:
            matched = False
            for cluster in value_clusters:
                if _values_are_equivalent(a["raw_value"], cluster[0]["raw_value"]):
                    cluster.append(a)
                    matched = True
                    break
            if not matched:
                value_clusters.append([a])

        # Sub-case 2A: All sources AGREE (single value cluster)
        if len(value_clusters) == 1:
            cluster = value_clusters[0]
            avg_auth = sum(a["authority_score"] for a in cluster) / len(cluster)
            avg_fresh = sum(a["freshness_score"] for a in cluster) / len(cluster)

            base_score = (
                self.config.authority_weight * avg_auth
                + self.config.freshness_weight * avg_fresh
                + self.config.agreement_weight * 1.0
            )
            final_score = min(1.0, base_score + self.config.multi_source_boost)
            conf_level = ConfidenceLevel.from_score(final_score)
            domains_str = ", ".join([a["domain"] for a in cluster])

            return VerifiedClaim(
                claim_topic=topic_key,
                category=cat,
                confidence=conf_level,
                confidence_score=round(final_score, 3),
                has_conflict=False,
                conflict_status="AGREEMENT",
                conflict=None,
                sources=all_sources,
                values=values_list,
                authority_comparison={
                    "official_sources_count": off_count,
                    "unofficial_sources_count": unoff_count,
                    "agreement": True,
                    "domains": [a["domain"] for a in cluster],
                },
                recommended_value=cluster[0]["raw_value"],
                reason=f"Verified with high confidence across {len(cluster)} independent sources ({domains_str}) with matching values.",
                supporting_claims=claim_group,
                entity_id=entity_id,
                entity_ids=entity_ids,
            )

        # Sub-case 2B: Disagreement / Contradictory Claims (Multiple value clusters)
        # Create Conflict object — DO NOT silently select one!
        cand_scores = []
        for cluster in value_clusters:
            avg_auth = sum(a["authority_score"] for a in cluster) / len(cluster)
            avg_fresh = sum(a["freshness_score"] for a in cluster) / len(cluster)
            c_score = (
                self.config.authority_weight * avg_auth
                + self.config.freshness_weight * avg_fresh
                + (0.15 * len(cluster))
            )
            cand_scores.append((c_score, cluster))

        cand_scores.sort(key=lambda x: x[0], reverse=True)
        best_cand_score, best_cluster = cand_scores[0]
        recommended_val = best_cluster[0]["raw_value"]

        # Build evidence lists for Conflict object
        supp_ev = [c[0]["claim"].supporting_evidence[0] for c in value_clusters if c[0]["claim"].supporting_evidence]
        opp_ev = [c[0]["claim"].supporting_evidence[0] for c in value_clusters[1:] if c[0]["claim"].supporting_evidence]

        values_summary = " vs ".join([f"{c[0]['domain']}: {c[0]['raw_value']}" for c in value_clusters])
        conflict = Conflict(
            claim_text=f"Disagreement on {topic_key}: {values_summary}",
            supporting_evidence=supp_ev,
            opposing_evidence=opp_ev,
            resolution_notes=f"Conflicting values across {len(value_clusters)} source clusters.",
            is_resolved=False,
        )

        # Discounted confidence due to disagreement
        conflict_score = max(0.3, round(best_cand_score * 0.65, 3))
        conf_level = ConfidenceLevel.from_score(conflict_score)

        authority_comparison = {
            "official_sources_count": off_count,
            "unofficial_sources_count": unoff_count,
            "authority_breakdown": [
                {
                    "domain": a["domain"],
                    "authority": a["authority"].value,
                    "authority_score": a["authority_score"],
                    "freshness_score": a["freshness_score"],
                    "value": a["raw_value"],
                }
                for a in assertions
            ],
            "discrepancy": f"Conflict between {len(value_clusters)} source clusters asserting distinct values: {values_summary}",
        }

        reason_str = (
            f"Conflict detected between {len(assertions)} sources ({values_summary}). "
            f"Recommended candidate value based on composite authority ({self.config.authority_weight}) "
            f"and freshness ({self.config.freshness_weight}) weighting, but conflict is explicitly flagged."
        )

        return VerifiedClaim(
            claim_topic=topic_key,
            category=cat,
            confidence=conf_level,
            confidence_score=conflict_score,
            has_conflict=True,
            conflict_status="CONFLICT",
            conflict=conflict,
            sources=all_sources,
            values=values_list,
            authority_comparison=authority_comparison,
            recommended_value=recommended_val,
            reason=reason_str,
            supporting_claims=claim_group,
            entity_id=entity_id,
            entity_ids=entity_ids,
        )


# Convenience module interface
def verify_claims(
    claims: list[EvidenceClaim],
    config: VerificationConfig | None = None,
    current_dt: datetime | None = None,
) -> list[VerifiedClaim]:
    """Convenience function for cross-source claim verification."""
    verifier = ClaimVerifier(config=config)
    return verifier.verify_claims(claims=claims, current_dt=current_dt)
