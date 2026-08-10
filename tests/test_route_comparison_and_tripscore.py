"""
tests/test_route_comparison_and_tripscore.py
---------------------------------------------
Unit tests for Phase 9 Multimodal Transport Comparison & Dynamic TripScore Ranking.
"""

from __future__ import annotations

import pytest
from tools.trip_scoring import RouteOption, rank_route_options, compute_dynamic_weights
from agents.route_comparison_agent import run_route_comparison
from config.transport_rates import get_transfer_rate


class TestTripScoreRanking:
    """Test TripScore ranking formula and dynamic profile weight adaptation."""

    def test_budget_profile_ranks_train_first(self):
        flight = RouteOption(
            mode="flight",
            total_cost=6000.0,
            total_door_to_door_minutes=240,
            num_transfers=0,
            layover_risk_score=0.1,
            matches_hard_constraints=True,
        )
        train = RouteOption(
            mode="train",
            total_cost=1200.0,
            total_door_to_door_minutes=480,
            num_transfers=0,
            layover_risk_score=0.05,
            matches_hard_constraints=True,
        )

        budget_profile = {"budget_style": "budget", "pace_preference": "packed"}
        ranked = rank_route_options([flight, train], budget_profile)

        assert ranked[0].mode == "train", "Train MUST rank first for budget profile due to cost weighting"
        assert ranked[0].trip_score < ranked[1].trip_score

    def test_comfort_profile_ranks_flight_first(self):
        flight = RouteOption(
            mode="flight",
            total_cost=6000.0,
            total_door_to_door_minutes=240,
            num_transfers=0,
            layover_risk_score=0.02,
            matches_hard_constraints=True,
        )
        train = RouteOption(
            mode="train",
            total_cost=1200.0,
            total_door_to_door_minutes=960,  # 16-hour long-distance train
            num_transfers=0,
            layover_risk_score=0.15,
            matches_hard_constraints=True,
        )

        comfort_profile = {"budget_style": "luxury", "pace_preference": "relaxed", "loyalty_programs": ["IndiGo Blu"]}
        ranked = rank_route_options([flight, train], comfort_profile)

        assert ranked[0].mode == "flight", "Flight MUST rank first for comfort profile due to time/comfort weighting"

    def test_transfer_rates(self):
        assert get_transfer_rate("mumbai") == 25.0
        assert get_transfer_rate("pune") == 20.0
        assert get_transfer_rate("mysuru") == 20.0  # default fallback


class TestRouteComparisonAgent:
    """Test Route Comparison Agent returns ranked multimodal options."""

    def test_run_route_comparison_domestic(self):
        options = run_route_comparison(origin="Mumbai", destination="Delhi")
        assert len(options) >= 2
        modes = [o.mode for o in options]
        assert "flight" in modes
        assert "train" in modes
