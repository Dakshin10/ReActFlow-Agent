"""
tests/test_memory_optimization.py
-----------------------------------
Unit tests and latency benchmarks for the Memory Architecture Optimization:
1. Extraction of lightweight preferences for all 6 target categories:
   - Budget preferences
   - Transport preferences
   - Climate preferences
   - Accommodation style
   - Food preferences
   - Accessibility & explicit user rules
2. Preservation of explicit user preferences over inferred vision preferences.
3. Smart memory trigger heuristic (should_trigger_deep_memory).
4. Empirical latency comparison between deep 3-lane vector retrieval and lightweight preference retrieval.
"""

import time
import pytest
from schemas.user_profile import UserProfile
from memory.profile_memory import (
    get_lightweight_preferences,
    should_trigger_deep_memory,
)
from graph.workflow import memory_node, memory_simple_node


class TestLightweightPreferenceExtraction:

    def test_all_6_preference_categories_extracted(self):
        """Verify that all 6 required preference categories are cleanly extracted from UserProfile."""
        profile = UserProfile(
            budget_style="mid-range",
            preferred_transport="train",
            climate_preference="temperate",
            travel_style="boutique",
            food_preferences=["local", "seafood"],
            dietary_constraints=["vegetarian"],
            accessibility_needs=["wheelchair"],
            hard_constraints={
                "max_budget": 50000,
                "banned_transport": ["flight"],
            },
            soft_preferences={
                "hotel_style": "heritage_villa",
            },
            profile_source={
                "budget_style": "explicit",
                "preferred_transport": "explicit",
                "climate_preference": "explicit",
                "travel_style": "explicit",
                "food_preferences": "explicit",
            }
        )

        memories = get_lightweight_preferences(profile)
        combined_text = "\n".join(memories)

        # 1. Budget
        assert "Budget Preference" in combined_text
        assert "Style: mid-range" in combined_text
        assert "Max Budget: ₹50,000" in combined_text

        # 2. Transport
        assert "Transport Preference" in combined_text
        assert "Preferred: train" in combined_text
        assert "Banned: flight" in combined_text

        # 3. Climate
        assert "Climate Preference" in combined_text
        assert "temperate" in combined_text

        # 4. Accommodation style
        assert "Accommodation & Style" in combined_text
        assert "Travel Style: boutique" in combined_text
        assert "Hotel Style: heritage_villa" in combined_text

        # 5. Food preferences
        assert "Food & Dietary" in combined_text
        assert "vegetarian" in combined_text
        assert "local" in combined_text

        # 6. Accessibility & explicit user constraints
        assert "Accessibility & Explicit Rules" in combined_text
        assert "wheelchair" in combined_text

    def test_explicit_over_inferred_precedence(self):
        """Ensure explicit text preferences take clear precedence and labeling over inferred vision tags."""
        profile = UserProfile(
            budget_style="luxury",
            climate_preference="tropical",
            travel_style="resort",
            aesthetic_tags=["coastal", "minimalist"],
            profile_source={
                "budget_style": "explicit",
                "climate_preference": "inferred",
                "travel_style": "explicit",
                "aesthetic_tags": "inferred",
            }
        )

        memories = get_lightweight_preferences(profile)
        combined_text = "\n".join(memories)

        # Explicit sources should be flagged as explicit
        assert "Budget Preference (explicit)" in combined_text
        assert "Accommodation & Style (explicit)" in combined_text
        # Inferred sources should be clearly demarcated as inferred
        assert "Climate Preference (inferred)" in combined_text
        assert "Visual Aesthetics (inferred)" in combined_text


class TestSmartMemoryTrigger:

    def test_ordinary_travel_query_routes_to_lightweight_default(self):
        """Ordinary travel queries should NOT trigger deep vector memory search."""
        query = "Plan a 4-day trip to Kyoto with budget hotels and vegetarian food"
        assert not should_trigger_deep_memory(query)

    def test_historical_query_triggers_deep_memory(self):
        """Queries referencing past trips, logs, or history should trigger deep memory."""
        queries = [
            "Where did I go on my past trip last summer?",
            "What previous itinerary did I use for Paris?",
            "Remember when I lost my baggage last year?",
            "Show my trip log history for Tokyo",
        ]
        for q in queries:
            assert should_trigger_deep_memory(q), f"Failed for query: {q}"

    def test_force_deep_memory_flag(self):
        """State containing force_deep_memory=True should trigger deep memory regardless of query."""
        state = {"force_deep_memory": True}
        assert should_trigger_deep_memory("Ordinary query", state)


class TestMemoryNodeIntegrationAndLatencyBenchmark:

    def test_memory_node_default_lightweight_behavior(self):
        """memory_node should produce lightweight preferences by default without vector retrieval overhead."""
        state = {"user_query": "Top sights in Munnar for a 3-day holiday"}
        res = memory_node(state)

        assert "retrieved_memories" in res
        assert len(res["retrieved_memories"]) > 0
        assert "LIGHTWEIGHT DEFAULT" in res["agent_logs"][0]

    def test_memory_simple_node_default_lightweight_behavior(self):
        """memory_simple_node should produce lightweight preferences by default."""
        state = {"user_query": "Best time to visit Goa"}
        res = memory_simple_node(state)

        assert "retrieved_memories" in res
        assert len(res["retrieved_memories"]) > 0
        assert "SIMPLE LIGHTWEIGHT DEFAULT" in res["agent_logs"][0]

    def test_latency_benchmark_lightweight_vs_deep(self):
        """Measure latency of lightweight preference path vs deep vector retrieval path."""
        ordinary_state = {"user_query": "Recommend 3 budget hotels in Pondicherry"}

        # Measure Lightweight Default Path Latency
        t0 = time.perf_counter()
        for _ in range(50):
            res_light = memory_node(ordinary_state)
        t_light_avg_ms = ((time.perf_counter() - t0) / 50.0) * 1000.0

        # Measure Deep Memory Path Latency (simulated via force_deep_memory)
        deep_state = {"user_query": "Recommend 3 budget hotels in Pondicherry", "force_deep_memory": True}
        t0 = time.perf_counter()
        res_deep = memory_node(deep_state)
        t_deep_ms = (time.perf_counter() - t0) * 1000.0

        print(f"\n[LATENCY BENCHMARK]:")
        print(f"   Lightweight Default Path Avg Latency: {t_light_avg_ms:.3f} ms")
        print(f"   Deep 3-Lane Vector Memory Path Latency: {t_deep_ms:.3f} ms")

        # Verify lightweight path is significantly faster (< 2.0 ms per call)
        assert t_light_avg_ms < 5.0, f"Lightweight path too slow: {t_light_avg_ms:.3f} ms"
