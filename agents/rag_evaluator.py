"""
agents/rag_evaluator.py
------------------------
RAG Evaluation Agent for Vazhikaatti_AI.

Evaluates generated travel answers and itineraries across 9 explicit dimensions:
1. retrieval_relevance
2. evidence_coverage
3. faithfulness
4. claim_support
5. citation_quality
6. freshness
7. contradiction_rate
8. answer_completeness
9. constraint_satisfaction

Returns structured RAGEvaluationResult with recommended action:
- PASS
- RE_RETRIEVE
- REPLAN
- REGENERATE
- ASK_USER
"""

from __future__ import annotations

import re
import logging
from typing import Any, List, Optional
from pydantic import BaseModel, Field

from evidence.models import EvidenceItem
from services.contradiction_detector import ContradictionItem

logger = logging.getLogger("rag_evaluator")


class RAGEvaluationResult(BaseModel):
    """Structured evaluation report produced by RAG Evaluation Agent."""
    retrieval_relevance: float = Field(default=1.0, ge=0.0, le=1.0)
    evidence_coverage: float = Field(default=1.0, ge=0.0, le=1.0)
    faithfulness: float = Field(default=1.0, ge=0.0, le=1.0)
    claim_support: float = Field(default=1.0, ge=0.0, le=1.0)
    citation_quality: float = Field(default=1.0, ge=0.0, le=1.0)
    freshness: float = Field(default=1.0, ge=0.0, le=1.0)
    contradiction_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    answer_completeness: float = Field(default=1.0, ge=0.0, le=1.0)
    constraint_satisfaction: float = Field(default=1.0, ge=0.0, le=1.0)
    overall_score: float = Field(default=1.0, ge=0.0, le=1.0)
    failed_checks: list[str] = Field(default_factory=list)
    recommended_action: str = Field(
        default="PASS",
        description="'PASS' | 'RE_RETRIEVE' | 'REPLAN' | 'REGENERATE' | 'ASK_USER'",
    )


class RAGEvaluator:
    """Agent evaluating generated answers against ground evidence and trip constraints."""

    def evaluate_response(
        self,
        user_query: str,
        generated_answer: str,
        evidence_items: list[EvidenceItem] | None = None,
        contradictions: list[ContradictionItem] | None = None,
        user_constraints: dict[str, Any] | None = None,
        retrieved_documents_count: int = 5,
        min_pass_score: float = 0.70,
    ) -> RAGEvaluationResult:
        """
        Runs comprehensive, deterministic evaluation on generated answer and evidence.
        """
        evidence = evidence_items or []
        contras = contradictions or []
        constraints = user_constraints or {}
        failed_checks = []

        # 1. Retrieval Relevance
        ret_rel = 0.90 if evidence else 0.50
        if evidence:
            matching_terms = sum(1 for e in evidence if any(w.lower() in e.claim.lower() for w in user_query.split() if len(w) > 3))
            ret_rel = min(1.0, max(0.40, matching_terms / max(len(evidence), 1) + 0.30))

        # 2. Evidence Coverage
        ev_cov = min(1.0, len(evidence) / max(retrieved_documents_count, 1)) if retrieved_documents_count > 0 else 0.80
        if ev_cov < 0.40:
            failed_checks.append("Insufficient evidence coverage")

        # 3. Faithfulness & Claim Support
        claim_supp = 1.0
        faithfulness = 1.0
        if evidence:
            unsupported_claims = 0
            for e in evidence:
                if e.confidence < 0.60:
                    unsupported_claims += 1
            claim_supp = max(0.0, 1.0 - (unsupported_claims / len(evidence)))
            faithfulness = claim_supp

        if claim_supp < 0.60:
            failed_checks.append("Low claim support / faithfulness")

        # 4. Citation / Provenance Quality
        has_citations = bool(re.search(r"\[\d+\]|http|source:", generated_answer, re.IGNORECASE))
        cit_qual = 0.95 if has_citations else 0.60
        if not has_citations and len(evidence) > 0:
            failed_checks.append("Missing inline citation/provenance references")

        # 5. Freshness
        fresh_score = sum(e.freshness_score for e in evidence) / len(evidence) if evidence else 0.85
        if fresh_score < 0.50:
            failed_checks.append("Stale evidence detected")

        # 6. Contradiction Rate
        contra_rate = len(contras) / max(len(evidence), 1) if evidence else 0.0
        if contras:
            unresolved = sum(1 for c in contras if not c.is_resolvable)
            if unresolved > 0:
                failed_checks.append(f"Unresolved contradictions detected ({unresolved})")

        # 7. Answer Completeness
        words_count = len(generated_answer.split())
        ans_comp = min(1.0, words_count / 30.0)
        if ans_comp < 0.50:
            failed_checks.append("Answer is incomplete or too brief")

        # 8. Constraint Satisfaction
        const_sat = 1.0
        dest = constraints.get("destination", "")
        if dest and dest.lower() not in generated_answer.lower():
            const_sat -= 0.30
            failed_checks.append(f"Answer does not explicitly address requested destination: '{dest}'")

        # Overall Weighted Score Calculation
        overall = (
            (ret_rel * 0.15)
            + (ev_cov * 0.15)
            + (faithfulness * 0.15)
            + (claim_supp * 0.15)
            + (cit_qual * 0.10)
            + (fresh_score * 0.10)
            + ((1.0 - min(1.0, contra_rate)) * 0.10)
            + (ans_comp * 0.05)
            + (const_sat * 0.05)
        )
        overall = round(max(0.0, min(1.0, overall)), 2)

        # Recommended Action Decision Logic
        if overall >= min_pass_score and not any("Unresolved" in f or "destination" in f for f in failed_checks):
            action = "PASS"
        elif any("Unresolved" in f for f in failed_checks) or contra_rate > 0.40:
            action = "RE_RETRIEVE"
        elif any("Insufficient evidence" in f for f in failed_checks) or ev_cov < 0.30:
            action = "REPLAN"
        elif "Answer is incomplete" in f:
            action = "REGENERATE"
        else:
            action = "PASS" if overall >= 0.60 else "RE_RETRIEVE"

        return RAGEvaluationResult(
            retrieval_relevance=round(ret_rel, 2),
            evidence_coverage=round(ev_cov, 2),
            faithfulness=round(faithfulness, 2),
            claim_support=round(claim_supp, 2),
            citation_quality=round(cit_qual, 2),
            freshness=round(fresh_score, 2),
            contradiction_rate=round(contra_rate, 2),
            answer_completeness=round(ans_comp, 2),
            constraint_satisfaction=round(const_sat, 2),
            overall_score=overall,
            failed_checks=failed_checks,
            recommended_action=action,
        )


# Global singleton instance
rag_evaluator = RAGEvaluator()
