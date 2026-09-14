"""
tests/test_claim_verification_agent.py
---------------------------------------
Unit tests for Claim Verification Agent in Vazhikaatti_AI.
"""

import pytest
from agents.claim_verification_agent import ClaimVerificationAgent, ClaimVerificationVerdict
from evidence.models import EvidenceItem


def test_claim_verification_supported():
    """Tests verification of a claim supported by evidence."""
    agent = ClaimVerificationAgent()
    ev = EvidenceItem(
        evidence_id="ev-1",
        claim="Tokyo Skytree is 634 meters tall.",
        supporting_text="Tokyo Skytree is 634 meters tall.",
        source="Tokyo Skytree Official",
        source_type="official",
        confidence=0.95,
        freshness_score=1.0,
    )

    verdict = agent.verify_claim("Tokyo Skytree is 634 meters tall.", evidence_items=[ev])

    assert isinstance(verdict, ClaimVerificationVerdict)
    assert verdict.verdict == "supported"
    assert verdict.confidence >= 0.85
    assert verdict.recommended_action == "ACCEPT"
    assert "ev-1" in verdict.supporting_evidence_ids


def test_claim_verification_unsupported_not_plausible():
    """Verifies that an ungrounded claim is marked unsupported (evidence over model plausibility)."""
    agent = ClaimVerificationAgent()

    # Even though "Paris is in France" sounds plausible, with 0 evidence items it must be unsupported!
    verdict = agent.verify_claim("Paris is in France.", evidence_items=[])

    assert verdict.verdict == "unsupported"
    assert verdict.confidence <= 0.30
    assert verdict.recommended_action in ("RE_RETRIEVE", "ASK_USER")


def test_claim_verification_contradicted():
    """Tests verification of a claim contradicted by evidence."""
    agent = ClaimVerificationAgent()
    ev = EvidenceItem(
        evidence_id="ev-contradict",
        claim="Ticket price is 2500 yen.",
        supporting_text="Ticket price is 2500 yen.",
        source="Official Portal",
        source_type="official",
    )

    verdict = agent.verify_claim("Ticket price is 1500 yen.", evidence_items=[ev])

    assert verdict.verdict == "contradicted"
    assert verdict.recommended_action in ("RE_RETRIEVE", "REMOVE")
    assert "ev-contradict" in verdict.contradicting_evidence_ids


def test_claim_verification_stale_time_sensitive():
    """Tests that time-sensitive claims with stale evidence return 'stale' verdict."""
    agent = ClaimVerificationAgent(time_sensitive_freshness_threshold=0.70)
    ev = EvidenceItem(
        evidence_id="ev-stale",
        claim="JR Pass price is 29650 yen per week.",
        supporting_text="JR Pass price is 29650 yen per week.",
        source="Old Travel Blog",
        source_type="community",
        freshness_score=0.40,  # Below 0.70 threshold
    )

    verdict = agent.verify_claim("JR Pass price is 29650 yen per week.", evidence_items=[ev])

    assert verdict.verdict == "stale"
    assert verdict.freshness == 0.40
    assert verdict.recommended_action == "RE_RETRIEVE"
