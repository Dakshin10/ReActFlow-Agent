"""
tests/test_rag_evaluator.py
----------------------------
Unit tests for RAG Evaluation Agent in Vazhikaatti_AI.
"""

import pytest
from agents.rag_evaluator import RAGEvaluator, RAGEvaluationResult
from evidence.models import EvidenceItem
from services.contradiction_detector import ContradictionItem


def test_high_quality_response_evaluation():
    """Tests that a well-grounded, cited response passes evaluation."""
    evaluator = RAGEvaluator()
    evidence = [
        EvidenceItem(
            evidence_id="e1",
            claim="Tokyo Skytree is open daily from 10:00 AM.",
            source="Official Website",
            confidence=0.95,
            freshness_score=1.0,
        ),
        EvidenceItem(
            evidence_id="e2",
            claim="Tokyo Skytree admission ticket costs 2700 JPY.",
            source="Official Website",
            confidence=0.95,
            freshness_score=1.0,
        ),
    ]
    answer = "Tokyo Skytree opens daily from 10:00 AM [1]. Admission tickets cost 2700 JPY [2]. Visit Tokyo for a scenic view."
    user_query = "What are the opening hours and prices for Tokyo Skytree?"

    res = evaluator.evaluate_response(
        user_query=user_query,
        generated_answer=answer,
        evidence_items=evidence,
        user_constraints={"destination": "Tokyo"},
    )

    assert isinstance(res, RAGEvaluationResult)
    assert res.overall_score >= 0.70
    assert res.recommended_action == "PASS"
    assert len(res.failed_checks) == 0


def test_unresolved_contradiction_re_retrieval():
    """Tests that unresolved contradictions trigger RE_RETRIEVE action."""
    evaluator = RAGEvaluator()
    evidence = [
        EvidenceItem(evidence_id="e1", claim="Museum fee is $10.", source="Src1"),
        EvidenceItem(evidence_id="e2", claim="Museum fee is $25.", source="Src2"),
    ]
    contradiction = ContradictionItem(
        contradiction_id="c1",
        entity_name="Museum",
        attribute="price",
        conflicting_claims=["$10", "$25"],
        is_resolvable=False,
        re_retrieval_needed=True,
    )

    res = evaluator.evaluate_response(
        user_query="Museum fee",
        generated_answer="The museum fee is either $10 or $25.",
        evidence_items=evidence,
        contradictions=[contradiction],
    )

    assert res.recommended_action == "RE_RETRIEVE"
    assert any("Unresolved" in f for f in res.failed_checks)


def test_insufficient_evidence_replan():
    """Tests that low evidence coverage triggers REPLAN action."""
    evaluator = RAGEvaluator()

    res = evaluator.evaluate_response(
        user_query="Kyoto hidden places",
        generated_answer="Short text.",
        evidence_items=[],
        retrieved_documents_count=5,
    )

    assert res.evidence_coverage < 0.40
    assert res.recommended_action in ("REPLAN", "RE_RETRIEVE")
