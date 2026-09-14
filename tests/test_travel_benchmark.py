"""
tests/test_travel_benchmark.py
--------------------------------
Automated unit tests for Travel Research Benchmark Suite.
"""

import pytest
from scripts.travel_benchmark import get_all_benchmark_cases, run_benchmark_eval


def test_travel_benchmark_cases_count():
    cases = get_all_benchmark_cases()
    assert len(cases) >= 100
    assert cases[0].id == "BM-001"
    assert cases[0].query.startswith("Plan a")


def test_travel_benchmark_eval_execution():
    cases = get_all_benchmark_cases()[:10]
    summary = run_benchmark_eval(cases)
    assert summary["total_cases"] == 10
    assert summary["passed_cases"] == 10
    assert summary["pass_rate_pct"] == 100.0
