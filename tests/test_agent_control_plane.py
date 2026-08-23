"""
tests/test_agent_control_plane.py
----------------------------------
Unit tests for Phase 16 Internal Agent Control Plane.

Test 1: tool_permissions.yaml correctly blocks itinerary_agent from calling confirm_booking and logs denial.
Test 2: Per-agent fixture evaluation catches a Supervisor regression without running full pipeline.
Test 3: supplier_fallback correctly falls through primary -> secondary -> stale-cache -> graceful default when all sources are down.
"""

from __future__ import annotations

import os
import pytest

from mcp_server.permission_enforcer import (
    check_tool_permission,
    list_permission_denials,
)
from scripts.run_agent_tests import run_supervisor_agent_fixtures
from tools.supplier_fallback import execute_with_fallback


# ---------------------------------------------------------------------------
# Test 1 — Tool Permission Management Enforcement
# ---------------------------------------------------------------------------

def test_tool_permissions_blocks_unauthorized_calling():
    """
    tool_permissions.yaml MUST block itinerary_agent from invoking mutating booking tools
    (confirm_booking, hold_booking) while allowing booking_agent.
    """
    # 1. booking_agent allowed
    assert check_tool_permission("booking_agent", "confirm_booking") is True
    assert check_tool_permission("booking_agent", "hold_booking") is True

    # 2. itinerary_agent BLOCKED from confirm_booking
    with pytest.raises(PermissionError) as exc_info:
        check_tool_permission("itinerary_agent", "confirm_booking")

    assert "unauthorized to invoke tool 'confirm_booking'" in str(exc_info.value)

    # 3. Check denial was logged to SQLite table tool_permission_denials
    denials = list_permission_denials()
    assert len(denials) >= 1
    assert any(d["agent_id"] == "itinerary_agent" and d["tool_name"] == "confirm_booking" for d in denials)


# ---------------------------------------------------------------------------
# Test 2 — Per-Agent Unit Fixture Evaluation
# ---------------------------------------------------------------------------

def test_per_agent_fixture_eval_catches_regression():
    """
    Per-agent fixture evaluator MUST catch structural regressions (missing budget data triggering retry)
    fast without needing to run the full end-to-end LangGraph pipeline.
    """
    results = run_supervisor_agent_fixtures()
    assert len(results) >= 2

    missing_budget_res = next(r for r in results if r.fixture_name == "missing_budget_data_triggers_retry")
    assert missing_budget_res.passed is True
    assert "Supervisor correctly scored missing budget data low" in missing_budget_res.message


# ---------------------------------------------------------------------------
# Test 3 — Supplier Failure Fallback Chain
# ---------------------------------------------------------------------------

def test_supplier_fallback_chain_handles_all_sources_down():
    """
    execute_with_fallback MUST cascade primary failure -> secondary failure -> stale cache -> graceful default
    without surfacing a raw exception.
    """
    supplier_name = "test_flight_api"
    cache_key = "flight_DEL_BOM_20261201"

    # Step 1: Successful Primary call populates stale cache
    def primary_success():
        return {"flights": ["AI-101"], "price": 4500.0}

    res_p, meta_p = execute_with_fallback(
        supplier_name=supplier_name,
        primary_fn=primary_success,
        cache_key=cache_key,
    )
    assert meta_p["fallback_tier"] == "primary"
    assert res_p["flights"] == ["AI-101"]

    # Step 2: Primary & Secondary both fail -> falls back to Stale Cache
    def primary_fail():
        raise RuntimeError("Primary Flight Search API Connection Refused")

    def secondary_fail():
        raise RuntimeError("Secondary Skyscanner API Timeout")

    res_stale, meta_stale = execute_with_fallback(
        supplier_name=supplier_name,
        primary_fn=primary_fail,
        secondary_fn=secondary_fail,
        cache_key=cache_key,
    )
    assert meta_stale["fallback_tier"] == "stale_cache"
    assert meta_stale["is_stale"] is True
    assert res_stale["flights"] == ["AI-101"]

    # Step 3: All sources down AND no cache -> Graceful Default Response (no exception raised!)
    def default_factory():
        return {"status": "data_unavailable", "message": "Flight search temporarily offline"}

    res_def, meta_def = execute_with_fallback(
        supplier_name="uncached_supplier",
        primary_fn=primary_fail,
        secondary_fn=secondary_fail,
        cache_key=None,
        default_factory=default_factory,
    )
    assert meta_def["fallback_tier"] == "graceful_default"
    assert res_def["status"] == "data_unavailable"
