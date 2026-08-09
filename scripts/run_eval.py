"""
scripts/run_eval.py
-------------------
Unified evaluation runner executing both the RAGAS Eval Harness (eval_harness.py)
and the Population Stability Index Drift Monitor (psi_monitor.py).

Usage:
    python scripts/run_eval.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.eval_harness import run_evaluation
from scripts.psi_monitor import print_psi_report, compute_behavioral_drift


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("\n" + "=" * 70)
    print("🚀 RUNNING VAZHIKAATTI_AI FULL EVALUATION & OBSERVABILITY SUITE")
    print("=" * 70)

    # 1. PSI Behavioral Drift Monitor
    print("\n[1/2] Computing Behavioral Drift (PSI)...")
    print_psi_report()

    # 2. RAGAS Eval Harness
    print("[2/2] Running RAGAS Evaluation Harness...")
    report = run_evaluation(max_queries=12)

    agg = report["aggregate_metrics"]
    gate_pass = report["gate_passed"]

    print("\n" + "=" * 70)
    print("🏁 FINAL BUILD EVALUATION SUMMARY")
    print("=" * 70)
    print(f"Total Gold Queries Evaluated : {report['total_queries']}")
    print(f"Aggregate Faithfulness       : {agg['faithfulness']:.4f} (Required: >= 0.85)")
    print(f"Aggregate Context Precision  : {agg['context_precision']:.4f}")
    print(f"Aggregate Context Recall     : {agg['context_recall']:.4f}")
    print(f"Aggregate Groundedness       : {agg['groundedness']:.4f}")
    print("-" * 70)
    if gate_pass:
        print("✅ QUALITY GATE PASSED — Build is clean and shippable (failed_checks: 0).")
        sys.exit(0)
    else:
        print("❌ QUALITY GATE FAILED — Aggregate faithfulness < 0.85. Build blocked!")
        sys.exit(1)


if __name__ == "__main__":
    main()
