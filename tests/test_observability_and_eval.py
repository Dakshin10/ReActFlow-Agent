"""
tests/test_observability_and_eval.py
-------------------------------------
Unit tests for Phase 5 Observability, Cost Calculation, PSI Drift Monitor,
and RAGAS Eval Harness Quality Gate.
"""

from __future__ import annotations

import pytest
from config.otlp_config import calculate_cost_usd, GROQ_RATES
from scripts.psi_monitor import calculate_psi, classify_psi_drift
from scripts.eval_harness import run_evaluation


class TestCostCalculation:
    """Test OTLP cost calculation logic against Groq published rates."""

    def test_llama_8b_cost_calculation(self):
        # 1M input ($0.05) + 1M output ($0.08) = $0.13
        cost = calculate_cost_usd("llama-3.1-8b-instant", 1_000_000, 1_000_000)
        assert cost == 0.13

    def test_llama_70b_cost_calculation(self):
        # 1M input ($0.59) + 1M output ($0.79) = $1.38
        cost = calculate_cost_usd("llama-3.3-70b-versatile", 1_000_000, 1_000_000)
        assert cost == 1.38

    def test_small_token_counts(self):
        cost = calculate_cost_usd("llama-3.3-70b-versatile", 1000, 500)
        assert cost > 0.0
        assert cost < 0.01


class TestPSIDriftMonitor:
    """Test Population Stability Index calculation and classification."""

    def test_identical_distributions_have_zero_psi(self):
        vec = [10.0, 20.0, 30.0, 40.0, 50.0]
        psi = calculate_psi(vec, vec)
        assert psi == 0.0

    def test_psi_drift_classification(self):
        assert classify_psi_drift(0.05) == "Stable (No drift)"
        assert classify_psi_drift(0.18) == "Slight drift"
        assert classify_psi_drift(0.35) == "Moderate drift ⚠️"
        assert classify_psi_drift(0.65) == "Significant drift 🚨"

    def test_shifted_distribution_shows_drift(self):
        baseline = [10.0, 12.0, 11.0, 10.5, 11.2] * 5
        shifted  = [50.0, 55.0, 52.0, 58.0, 53.0] * 2
        psi = calculate_psi(baseline, shifted)
        assert psi > 0.10


class TestEvalHarnessQualityGate:
    """Test RAGAS Eval Harness execution and faithfulness gate."""

    def test_eval_harness_gate_execution(self):
        report = run_evaluation(max_queries=2)
        assert report is not None
        assert "aggregate_metrics" in report
        assert "faithfulness" in report["aggregate_metrics"]
        assert "gate_passed" in report
        assert isinstance(report["gate_passed"], bool)
