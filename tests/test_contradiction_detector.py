"""
tests/test_contradiction_detector.py
-------------------------------------
Unit tests for Contradiction Detection component in Vazhikaatti_AI.
"""

import pytest
from services.contradiction_detector import ContradictionDetector, ContradictionItem
from evidence.models import EvidenceItem


def test_numeric_conflict_detection():
    """Tests detecting numeric price conflict (₹1200 vs ₹1800)."""
    detector = ContradictionDetector()
    item1 = EvidenceItem(
        evidence_id="e1",
        claim="Dinner at Kyoto Dining costs 1200 INR per person.",
        source="Source A",
        source_type="web",
        entities=["Kyoto Dining"],
    )
    item2 = EvidenceItem(
        evidence_id="e2",
        claim="Dinner at Kyoto Dining costs 1800 INR per person.",
        source="Source B",
        source_type="web",
        entities=["Kyoto Dining"],
    )

    contradictions = detector.detect_contradictions([item1, item2])

    assert len(contradictions) == 1
    c = contradictions[0]
    assert isinstance(c, ContradictionItem)
    assert c.attribute == "price"
    assert c.conflict_type in ("numeric", "price")
    assert len(c.conflicting_claims) == 2


def test_temporal_conflict_detection():
    """Tests detecting temporal opening hours conflict (9 AM vs 10 AM)."""
    detector = ContradictionDetector()
    item1 = EvidenceItem(
        evidence_id="e1",
        claim="Ghibli Museum opens daily at 9:00 AM.",
        source="Guidebook",
        entities=["Ghibli Museum"],
    )
    item2 = EvidenceItem(
        evidence_id="e2",
        claim="Ghibli Museum opens daily at 10:00 AM.",
        source="Blog",
        entities=["Ghibli Museum"],
    )

    contradictions = detector.detect_contradictions([item1, item2])

    assert len(contradictions) == 1
    c = contradictions[0]
    assert c.attribute == "opening_hours"
    assert c.conflict_type == "temporal"


def test_categorical_conflict_detection():
    """Tests detecting categorical visa policy conflict."""
    detector = ContradictionDetector()
    item1 = EvidenceItem(
        evidence_id="e1",
        claim="Visa required for Indian passport holders visiting Japan.",
        source="Embassy Portal",
        source_type="official",
        entities=["Japan Visa"],
    )
    item2 = EvidenceItem(
        evidence_id="e2",
        claim="Visa free entry for Indian passport holders visiting Japan.",
        source="Travel Forum",
        source_type="community",
        entities=["Japan Visa"],
    )

    contradictions = detector.detect_contradictions([item1, item2])
    assert len(contradictions) == 1
    assert contradictions[0].attribute == "visa"


def test_non_conflicting_paraphrases():
    """Verifies that paraphrased claims with matching values do NOT trigger false contradictions."""
    detector = ContradictionDetector()
    item1 = EvidenceItem(
        evidence_id="e1",
        claim="Vande Bharat train ticket costs 1450 rupees.",
        source="IRCTC",
        entities=["Vande Bharat"],
    )
    item2 = EvidenceItem(
        evidence_id="e2",
        claim="The fare for Vande Bharat is 1450 INR.",
        source="Rail Portal",
        entities=["Vande Bharat"],
    )

    contradictions = detector.detect_contradictions([item1, item2])
    assert len(contradictions) == 0  # No contradiction!


def test_stale_vs_current_resolution():
    """Tests resolving conflict in favor of fresher source."""
    detector = ContradictionDetector()
    item_stale = EvidenceItem(
        evidence_id="e1",
        claim="Tokyo Skytree ticket price is 2000 yen.",
        source="Old Blog",
        source_type="community",
        freshness_score=0.30,
        entities=["Tokyo Skytree"],
    )
    item_fresh = EvidenceItem(
        evidence_id="e2",
        claim="Tokyo Skytree ticket price is 2700 yen.",
        source="Official Site",
        source_type="official",
        freshness_score=1.00,
        entities=["Tokyo Skytree"],
    )

    contradictions = detector.detect_contradictions([item_stale, item_fresh])
    assert len(contradictions) == 1
    c = contradictions[0]
    assert c.is_resolvable is True
    assert "fresher source" in c.resolution_notes.lower()
