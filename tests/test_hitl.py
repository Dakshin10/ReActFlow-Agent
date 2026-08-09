"""
tests/test_hitl.py
-------------------
Unit tests for Phase 4 Human-in-the-Loop (HITL) safety escalation.

Tests:
1. Confidence calculation heuristic (1, 2, 3+ sources, contradiction capping).
2. Graph interruption on low-confidence critical findings (visa, medical, border, budget).
3. Graph resumption via Command(resume=...) to complete execution.
"""

from __future__ import annotations

import uuid
import pytest
from unittest.mock import patch

from schemas.research_schema import FindingConfidence, ResearchResult
from schemas.user_profile import UserProfile
from agents.intake_agent import TripConstraints
from agents.research_agent import compute_finding_confidence
from graph.workflow import workflow
from langgraph.types import Command


class DummyPlanner:
    tasks = ["Check transit visa"]


class DummyOrch:
    complexity = "standard"
    skip_agents: list = []
    extra_research_passes = 0
    reasoning = "standard"


class DummySup:
    decision = "approve"
    feedback = ""


class DummyItin:
    content = "Day 1: Transit schedule"


class DummyCritic:
    verdict = "pass"
    satisfies_profile = True
    feedback = ""
    missing_elements: list = []


class DummySum:
    content = "Final Report"


class TestConfidenceCalculation:
    """Test the confidence scoring heuristic."""

    def test_single_source_low_confidence(self):
        fc = FindingConfidence(
            finding="India passport holders require visa on arrival for Thailand",
            category="visa",
            source_count=1,
            has_contradictions=False,
        )
        scored = compute_finding_confidence(fc)
        assert scored.confidence == 0.5
        assert scored.requires_human_review is True

    def test_two_sources_confidence(self):
        fc = FindingConfidence(
            finding="Vaccination needed for yellow fever",
            category="medical",
            source_count=2,
            has_contradictions=False,
        )
        scored = compute_finding_confidence(fc)
        assert scored.confidence == 0.75
        assert scored.requires_human_review is False

    def test_three_plus_sources_high_confidence(self):
        fc = FindingConfidence(
            finding="Schengen visa required for France",
            category="visa",
            source_count=3,
            has_contradictions=False,
        )
        scored = compute_finding_confidence(fc)
        assert scored.confidence == 0.9
        assert scored.requires_human_review is False

    def test_contradictions_cap_confidence(self):
        fc = FindingConfidence(
            finding="Land border closure at checkpoint X",
            category="border",
            source_count=4,
            has_contradictions=True,
        )
        scored = compute_finding_confidence(fc)
        assert scored.confidence == 0.4
        assert scored.requires_human_review is True


class TestHITLInterruptionAndResume:
    """Test that low-confidence critical findings interrupt the graph and resume properly."""

    def test_graph_interrupts_on_low_confidence_visa(self):
        thread_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": thread_id}}

        low_conf_finding = FindingConfidence(
            finding="Transit visa mandatory for 2-hour layover in Frankfurt for Indian passport",
            category="visa",
            confidence=0.5,
            source_count=1,
            requires_human_review=True,
        )

        mock_result = ResearchResult(
            findings=[low_conf_finding.finding],
            sources=[],
            confidence_scores=[low_conf_finding],
        )

        empty_profile = UserProfile()
        dummy_intake = TripConstraints(
            destination="Europe",
            start_date="2026-12-01",
            num_travelers=1,
            budget_amount=100000.0,
            ambiguous_fields=[],
        )

        initial_state = {
            "user_query": "Trip to Europe via Frankfurt",
            "tasks": ["Check transit visa"],
            "research_results": [],
            "sources": [],
            "retrieved_memories": [],
            "supervisor_feedback": "",
            "retry_count": 0,
            "decision": "approve",
            "itinerary": "",
            "user_profile": {},
            "agent_logs": [],
            "final_response": "",
            "complexity": "standard",
            "skip_agents": [],
            "extra_research_passes": 0,
            "replan_context": "",
            "replan_used": False,
            "critic_feedback": [],
            "critic_revision_used": False,
            "confidence_scores": [],
        }

        itin_called = [False]

        def mock_itin_invoke(inp):
            itin_called[0] = True
            return DummyItin()

        with patch("graph.workflow.run_intake_agent", return_value=dummy_intake), \
             patch("graph.workflow.planner_agent") as mock_planner, \
             patch("graph.workflow.orchestrator_agent") as mock_orch, \
             patch("graph.workflow.profile_agent") as mock_prof, \
             patch("graph.workflow.load_profile", return_value=empty_profile), \
             patch("graph.workflow.save_profile"), \
             patch("graph.workflow.run_research", return_value=mock_result), \
             patch("graph.workflow.supervisor_agent") as mock_sup, \
             patch("graph.workflow.itinerary_agent") as mock_itin, \
             patch("graph.workflow.critic_agent") as mock_critic, \
             patch("graph.workflow.summarizer_agent") as mock_sum:

            mock_planner.invoke.return_value = DummyPlanner()
            mock_orch.invoke.return_value = DummyOrch()
            mock_prof.invoke.return_value = empty_profile
            mock_sup.invoke.return_value = DummySup()
            mock_itin.invoke.side_effect = mock_itin_invoke
            mock_critic.invoke.return_value = DummyCritic()
            mock_sum.invoke.return_value = DummySum()

            # Run stream
            events = list(workflow.stream(initial_state, config=config))

            # Verify graph state is paused at human_review_node
            state_snapshot = workflow.get_state(config)
            assert "human_review" in state_snapshot.next, f"Expected graph to be paused at 'human_review', got next={state_snapshot.next}"

            # Verify itinerary_agent was NOT invoked before interruption
            assert not itin_called[0], "Itinerary Agent should NOT be invoked while graph is interrupted"

            # Resume execution
            resume_events = list(workflow.stream(Command(resume={"decisions": [{"id": 0, "action": "confirm"}]}), config=config))

            # Verify itinerary_agent WAS invoked after resumption
            assert itin_called[0], "Itinerary Agent SHOULD be invoked after human review resume"
