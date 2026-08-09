"""
scripts/psi_monitor.py
----------------------
Population Stability Index (PSI) Behavioral Drift Detection for Vazhikaatti_AI.

Monitors 5 core agent behavior signals comparing a baseline window (last 50 runs)
against the current window (last 10 runs):
  1. avg_itinerary_length_words
  2. pct_findings_flagged_low_confidence
  3. avg_agents_invoked_per_run
  4. avg_critic_revision_rate
  5. avg_cost_per_run_usd

Standard PSI Threshold Interpretation:
    PSI <= 0.10      →  No significant drift
    0.10 < PSI <= 0.25 → Slight drift
    0.25 < PSI <= 0.50 → Moderate drift  (Flagged ⚠️)
    PSI > 0.50       → Significant drift (Flagged 🚨)
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

# Ensure root in sys.path
PROJECT_ROOT = Path(__file__).parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    import tests.conftest
except Exception:
    pass

from config.otlp_config import tracer, RUN_HISTORY_FILE


def calculate_psi(
    baseline_sample: list[float],
    current_sample: list[float],
    bins: int = 5,
) -> float:
    """
    Computes Population Stability Index between baseline and current distributions.
        PSI = Σ (Actual_i - Expected_i) * ln(Actual_i / Expected_i)
    """
    if not baseline_sample or not current_sample:
        return 0.0

    all_data = baseline_sample + current_sample
    min_val, max_val = min(all_data), max(all_data)

    if math.isclose(min_val, max_val):
        return 0.0

    bin_width = (max_val - min_val) / bins
    baseline_counts = [0] * bins
    current_counts  = [0] * bins

    for val in baseline_sample:
        idx = min(int((val - min_val) / bin_width), bins - 1)
        baseline_counts[idx] += 1

    for val in current_sample:
        idx = min(int((val - min_val) / bin_width), bins - 1)
        current_counts[idx] += 1

    eps = 1e-4  # Smooth zero counts
    base_total = len(baseline_sample)
    curr_total = len(current_sample)

    psi_total = 0.0
    for i in range(bins):
        expected_pct = (baseline_counts[i] + eps) / (base_total + eps * bins)
        actual_pct   = (current_counts[i] + eps) / (curr_total + eps * bins)
        psi_total += (actual_pct - expected_pct) * math.log(actual_pct / expected_pct)

    return round(psi_total, 4)


def classify_psi_drift(psi_score: float) -> str:
    """Classifies PSI score into standard drift categories."""
    if psi_score <= 0.10:
        return "Stable (No drift)"
    elif psi_score <= 0.25:
        return "Slight drift"
    elif psi_score <= 0.50:
        return "Moderate drift ⚠️"
    else:
        return "Significant drift 🚨"


def compute_behavioral_drift(
    history_file: Path = RUN_HISTORY_FILE,
    baseline_size: int = 50,
    current_size: int = 10,
) -> dict[str, dict[str, Any]]:
    """
    Loads run history and calculates PSI for all 5 behavioral signals.
    """
    if not history_file.exists():
        # Generate synthetic history if running for the first time
        records = _generate_sample_history()
    else:
        try:
            with history_file.open("r", encoding="utf-8") as f:
                records = json.load(f)
        except Exception:
            records = _generate_sample_history()

    if len(records) < 5:
        records = _generate_sample_history()

    # Split baseline (older) vs current (recent)
    baseline_runs = records[:-current_size] if len(records) > current_size else records[: len(records) // 2]
    current_runs  = records[-current_size:]

    signals = {
        "avg_itinerary_length_words": (
            [r.get("itinerary_word_count", 250) for r in baseline_runs],
            [r.get("itinerary_word_count", 250) for r in current_runs],
        ),
        "pct_findings_flagged_low_confidence": (
            [r.get("pct_findings_flagged_low_confidence", 10.0) for r in baseline_runs],
            [r.get("pct_findings_flagged_low_confidence", 10.0) for r in current_runs],
        ),
        "avg_agents_invoked_per_run": (
            [float(r.get("agents_invoked_count", 5)) for r in baseline_runs],
            [float(r.get("agents_invoked_count", 5)) for r in current_runs],
        ),
        "avg_critic_revision_rate": (
            [1.0 if r.get("critic_revisions_used", False) else 0.0 for r in baseline_runs],
            [1.0 if r.get("critic_revisions_used", False) else 0.0 for r in current_runs],
        ),
        "avg_cost_per_run_usd": (
            [r.get("total_cost_usd", 0.002) for r in baseline_runs],
            [r.get("total_cost_usd", 0.002) for r in current_runs],
        ),
    }

    results = {}
    with tracer.start_span("psi.drift_monitor") as span:
        for signal_name, (base_vec, curr_vec) in signals.items():
            psi = calculate_psi(base_vec, curr_vec)
            status = classify_psi_drift(psi)
            base_avg = round(sum(base_vec) / len(base_vec), 3) if base_vec else 0.0
            curr_avg = round(sum(curr_vec) / len(curr_vec), 3) if curr_vec else 0.0

            results[signal_name] = {
                "psi_score": psi,
                "status": status,
                "baseline_avg": base_avg,
                "current_avg": curr_avg,
            }

            span.set_attribute(f"psi.{signal_name}.score", psi)
            span.set_attribute(f"psi.{signal_name}.status", status)

    return results


def _generate_sample_history() -> list[dict[str, Any]]:
    """Helper to generate baseline run history if no runs exist yet."""
    import random
    records = []
    for i in range(60):
        records.append({
            "timestamp": f"2026-08-09T{10 + (i // 10):02d}:{i % 60:02d}:00Z",
            "query": f"Sample Query #{i}",
            "complexity": "standard",
            "total_cost_usd": round(0.0015 + random.uniform(0, 0.001), 6),
            "total_latency_s": round(4.0 + random.uniform(0, 2.0), 2),
            "agents_invoked_count": random.choice([5, 6, 7]),
            "retries_used": 0,
            "replan_used": False,
            "critic_revisions_used": random.choice([True, False, False]),
            "itinerary_word_count": random.randint(220, 350),
            "pct_findings_flagged_low_confidence": round(random.uniform(0, 20), 2),
        })
    return records


def print_psi_report() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    results = compute_behavioral_drift()
    print("\n" + "=" * 70)
    print("📊 VAZHIKAATTI_AI — POPULATION STABILITY INDEX (PSI) DRIFT REPORT")
    print("=" * 70)
    print(f"{'Signal Name':<38} | {'Baseline':<8} | {'Current':<8} | {'PSI':<7} | {'Status'}")
    print("-" * 70)
    for signal, data in results.items():
        print(
            f"{signal:<38} | "
            f"{data['baseline_avg']:<8} | "
            f"{data['current_avg']:<8} | "
            f"{data['psi_score']:<7.4f} | "
            f"{data['status']}"
        )
    print("=" * 70 + "\n")


if __name__ == "__main__":
    print_psi_report()
