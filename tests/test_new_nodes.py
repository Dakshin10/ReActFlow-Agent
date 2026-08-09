"""
Unit tests for the new orchestrator, replan, and critic nodes.

All LLM calls are mocked — no API keys required to run these tests.

Run with:
    pytest tests/test_new_nodes.py -v
"""

import os
import pytest

# ---------------------------------------------------------------------------
# Patch GROQ_API_KEY before any agent modules are imported.
# This prevents ChatGroq() from raising GroqError at module-load time
# when running tests without a real .env in the shell environment.
# The value is a dummy — all actual LLM invoke() calls are mocked below.
# ---------------------------------------------------------------------------
os.environ.setdefault("GROQ_API_KEY", "test-dummy-key-for-unit-tests")

from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# Helpers — minimal valid GraphState-like dicts for each test
# ---------------------------------------------------------------------------

def _base_state(**overrides):
    """Return a minimal state dict with all required fields set to safe defaults."""
    state = {
        "user_query": "3-day trip to Paris",
        "tasks": ["Paris attractions", "Paris budget tips", "Paris transport"],
        "research_results": ["Eiffel Tower is a must-visit."],
        "sources": [],
        "retrieved_memories": [],
        "supervisor_feedback": "",
        "retry_count": 0,
        "decision": "approve",
        "itinerary": "Day 1: Eiffel Tower...",
        "user_profile": {"travel_style": "adventure", "budget_style": "mid-range"},
        "agent_logs": [],
        "final_response": "",
        # New fields
        "complexity": "standard",
        "skip_agents": [],
        "extra_research_passes": 0,
        "replan_context": "",
        "replan_used": False,
        "critic_feedback": [],
        "critic_revision_used": False,
    }
    state.update(overrides)
    return state


# ===========================================================================
# TEST 1 — orchestrator_node classifies a SIMPLE query correctly
# ===========================================================================

class TestOrchestratorNode:
    """Verify orchestrator_node sets complexity and skip_agents correctly."""

    def test_simple_classification(self):
        """
        A short, single-city query should be classified as SIMPLE.
        The orchestrator should mark 'profile_agent' in skip_agents and
        set extra_research_passes to 0.
        """
        from agents.orchestrator_agent import OrchestratorDecision
        from graph.workflow import orchestrator_node

        # Build the mock decision object that the LLM would return
        mock_decision = OrchestratorDecision(
            complexity="simple",
            skip_agents=["profile_agent"],
            extra_research_passes=0,
            reasoning="Single city (Paris), trip < 5 days — no complex routing needed.",
        )

        simple_state = _base_state(user_query="Weekend trip to Paris for 2 days")

        # Patch the orchestrator_agent chain at the graph.workflow import site
        with patch("graph.workflow.orchestrator_agent") as mock_agent:
            mock_agent.invoke.return_value = mock_decision

            result = orchestrator_node(simple_state)

        # Assertions
        assert result["complexity"] == "simple", (
            f"Expected 'simple', got '{result['complexity']}'"
        )
        assert "profile_agent" in result["skip_agents"], (
            f"Expected 'profile_agent' in skip_agents, got {result['skip_agents']}"
        )
        assert result["extra_research_passes"] == 0, (
            f"Expected 0 extra passes for SIMPLE, got {result['extra_research_passes']}"
        )
        # Confirm a log entry was emitted
        assert len(result["agent_logs"]) == 1
        assert "SIMPLE" in result["agent_logs"][0]

    def test_complex_classification(self):
        """
        A multi-country, long-duration query should be classified as COMPLEX
        with extra_research_passes > 0.
        """
        from agents.orchestrator_agent import OrchestratorDecision
        from graph.workflow import orchestrator_node

        mock_decision = OrchestratorDecision(
            complexity="complex",
            skip_agents=[],
            extra_research_passes=1,
            reasoning="Multi-country (Europe), 15 days, budget constraints mentioned.",
        )

        complex_state = _base_state(
            user_query=(
                "15-day budget backpacking trip across France, Italy, and Spain "
                "spending less than $1200 total"
            )
        )

        with patch("graph.workflow.orchestrator_agent") as mock_agent:
            mock_agent.invoke.return_value = mock_decision

            result = orchestrator_node(complex_state)

        assert result["complexity"] == "complex"
        assert result["extra_research_passes"] == 1
        assert result["skip_agents"] == []

    def test_standard_classification_default(self):
        """
        An ambiguous query should default to STANDARD with no skips.
        """
        from agents.orchestrator_agent import OrchestratorDecision
        from graph.workflow import orchestrator_node

        mock_decision = OrchestratorDecision(
            complexity="standard",
            skip_agents=[],
            extra_research_passes=0,
            reasoning="7-day single country trip — standard pipeline.",
        )

        state = _base_state(user_query="7-day trip to Japan")

        with patch("graph.workflow.orchestrator_agent") as mock_agent:
            mock_agent.invoke.return_value = mock_decision

            result = orchestrator_node(state)

        assert result["complexity"] == "standard"
        assert result["skip_agents"] == []
        assert result["extra_research_passes"] == 0


# ===========================================================================
# TEST 2 — replan_check_node enforces the 1-replan cap
# ===========================================================================

class TestReplanCapEnforced:
    """Verify that replan_check_node will NOT trigger a second replan."""

    def test_replan_blocked_when_already_used(self):
        """
        If replan_used is True and a keyword hit is found,
        replan_check_node must NOT set replan_context again —
        it should emit a warning log and proceed without replanning.
        """
        from graph.workflow import replan_check_node, replan_router

        # State where a keyword hit exists but replan is already used
        state = _base_state(
            replan_used=True,
            replan_context="airport closed due to strike",
            agent_logs=[
                "🌐 Research Agent completed task: Paris transport",
                "Finding: Main airport closed due to strike — alternative routes needed.",
            ],
        )

        result = replan_check_node(state)

        # replan_context must NOT be modified (no new replan triggered)
        assert "replan_context" not in result or result.get("replan_context") is None or \
               "triggering replan" not in (result.get("agent_logs", [""])[0].lower()), (
            "replan_check_node should not re-trigger replan when cap is already used"
        )

        # The log must mention cap enforcement
        logs = result.get("agent_logs", [])
        assert logs, "Expected at least one log entry"
        assert any("cap" in log.lower() or "already" in log.lower() for log in logs), (
            f"Expected cap enforcement message in logs, got: {logs}"
        )

        # The router must send to itinerary, not planner
        # Merge the result into the state to simulate state update
        merged = {**state, **result}
        route = replan_router(merged)
        assert route == "itinerary", (
            f"Expected route 'itinerary' when replan cap is used, got '{route}'"
        )

    def test_replan_triggers_first_time(self):
        """
        If replan_used is False and a keyword hit is found, the replan
        SHOULD trigger (replan_used set to True, replan_context set).
        """
        from graph.workflow import replan_check_node, replan_router

        state = _base_state(
            replan_used=False,
            agent_logs=[
                "Finding: Main train station closed due to strike — limited access.",
            ],
        )

        result = replan_check_node(state)

        # Should have set replan_context and replan_used
        assert result.get("replan_used") is True, (
            "replan_used should be True after first replan trigger"
        )
        assert result.get("replan_context"), (
            "replan_context should be non-empty after first replan trigger"
        )

        # Router should send to planner
        merged = {**state, **result}
        route = replan_router(merged)
        assert route == "planner", (
            f"Expected route 'planner' on first replan trigger, got '{route}'"
        )

    def test_replan_skipped_when_no_keywords(self):
        """
        If no keywords are found, replan_check_node should proceed to itinerary.
        """
        from graph.workflow import replan_check_node, replan_router

        state = _base_state(
            replan_used=False,
            agent_logs=[
                "Finding: Eiffel Tower is open daily 9am-11pm.",
                "Finding: Metro pass available at €20/day.",
            ],
        )

        result = replan_check_node(state)

        assert not result.get("replan_used"), \
            "replan_used should remain False when no keywords found"
        assert not result.get("replan_context"), \
            "replan_context should be empty when no keywords found"

        merged = {**state, **result}
        route = replan_router(merged)
        assert route == "itinerary"


# ===========================================================================
# TEST 3 — critic_router enforces the 1-revision cap
# ===========================================================================

class TestCriticRevisionCapEnforced:
    """Verify that critic_router never routes to itinerary_revise twice."""

    def test_revision_blocked_when_cap_used(self):
        """
        Even if verdict is 'revise', if critic_revision_used is True,
        critic_router must route to 'summarizer'.
        """
        from graph.workflow import critic_router

        state = _base_state(
            critic_revision_used=True,
            critic_feedback=["no hiking day despite hiking preference"],
            agent_logs=[
                "🔍 Critic verdict: [REVISE]. Satisfies profile: False. "
                "Missing: ['no hiking day despite hiking preference']"
            ],
        )

        route = critic_router(state)

        assert route == "summarizer", (
            f"Expected 'summarizer' when critic revision cap is used, got '{route}'"
        )

    def test_revision_allowed_first_time(self):
        """
        If verdict is 'revise' and critic_revision_used is False,
        critic_router should route to 'itinerary_revise'.
        """
        from graph.workflow import critic_router

        state = _base_state(
            critic_revision_used=False,
            critic_feedback=["no budget-friendly options despite budget style"],
            agent_logs=[
                "🔍 Critic verdict: [REVISE]. Satisfies profile: False. "
                "Missing: ['no budget-friendly options despite budget style']"
            ],
        )

        route = critic_router(state)

        assert route == "itinerary_revise", (
            f"Expected 'itinerary_revise' on first revise, got '{route}'"
        )

    def test_pass_verdict_always_goes_to_summarizer(self):
        """
        If verdict is 'pass', critic_router should always route to 'summarizer'
        regardless of critic_revision_used.
        """
        from graph.workflow import critic_router

        for revision_used in [True, False]:
            state = _base_state(
                critic_revision_used=revision_used,
                agent_logs=[
                    "🔍 Critic verdict: [PASS]. Satisfies profile: True. Missing: none"
                ],
            )

            route = critic_router(state)

            assert route == "summarizer", (
                f"Expected 'summarizer' for PASS verdict (revision_used={revision_used}), "
                f"got '{route}'"
            )

    def test_itinerary_revision_node_sets_flag(self):
        """
        itinerary_revision_node must set critic_revision_used = True.
        """
        from graph.workflow import itinerary_revision_node

        state = _base_state(critic_revision_used=False)
        result = itinerary_revision_node(state)

        assert result.get("critic_revision_used") is True, (
            "itinerary_revision_node must set critic_revision_used = True"
        )
        assert result.get("agent_logs"), "Expected log entry from itinerary_revision_node"


# ===========================================================================
# TEST 4 — orchestrator_router directs correctly
# ===========================================================================

class TestOrchestratorRouter:
    """Verify orchestrator_router directs to correct next node."""

    def test_simple_routes_to_memory_simple(self):
        from graph.workflow import orchestrator_router
        state = _base_state(complexity="simple")
        assert orchestrator_router(state) == "memory_simple"

    def test_standard_routes_to_memory(self):
        from graph.workflow import orchestrator_router
        state = _base_state(complexity="standard")
        assert orchestrator_router(state) == "memory"

    def test_complex_routes_to_memory(self):
        from graph.workflow import orchestrator_router
        state = _base_state(complexity="complex")
        assert orchestrator_router(state) == "memory"

    def test_missing_complexity_defaults_to_memory(self):
        """Missing complexity should default to standard path (memory)."""
        from graph.workflow import orchestrator_router
        state = _base_state()
        state.pop("complexity", None)
        # orchestrator_router uses state.get("complexity", "standard")
        assert orchestrator_router(state) == "memory"
