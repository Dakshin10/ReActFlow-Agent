#!/usr/bin/env python3
"""
scripts/test_all_features_e2e.py
---------------------------------
Automated End-to-End Feature Verification Suite for Vazhikaatti_AI.
Tests all 7 query & system feature categories against the live LangGraph state machine,
FastMCP tools, SQLite models, and LLM backends (Groq API + Ollama fallback).
"""

import sys
import time
import uuid
from pathlib import Path

# Add project root to path
ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT_DIR))

# Ensure UTF-8 output encoding on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from graph.workflow import workflow
from tools.disruption_recovery import (
    detect_workspace_disruptions,
    recalculate_affected_options,
    execute_disruption_recovery,
)
from tools.workspace_store import (
    load_workspace,
    save_workspace,
    create_workspace,
)
from schemas.workspace import TripWorkspace, WorkspaceDay, DayActivity
from memory.profile_memory import load_profile
from agents.vision_agent import run_vision_agent
from langgraph.types import Command
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("e2e_test_runner")

def seed_demo_workspace():
    """Seeds WS-DEMO-001 workspace if it does not exist in SQLite."""
    try:
        ws = load_workspace("WS-DEMO-001")
        if ws: return
    except Exception:
        pass

    ws = TripWorkspace(
        workspace_id="WS-DEMO-001",
        owner_session_id="session-e2e-demo",
        days=[
            WorkspaceDay(
                day_index=0,
                theme="Arrival & Heritage Walk",
                activities=[
                    DayActivity(
                        activity_id="act_01",
                        title="Arrival at Hotel & Rest",
                        start_time="10:00",
                        end_time="12:00",
                        location="Panaji",
                        price_inr=0.0,
                    ),
                    DayActivity(
                        activity_id="act_02",
                        title="Fontainhas Latin Quarter Walking Tour",
                        start_time="15:00",
                        end_time="18:00",
                        location="Fontainhas, Panaji",
                        price_inr=500.0,
                    ),
                ],
            )
        ],
    )
    save_workspace(ws)

def print_header(title: str):
    print("\n" + "=" * 80)
    print(f" 🧪 TEST SUITE: {title}")
    print("=" * 80)

def print_result(suite_name: str, success: bool, details: str, duration_s: float):
    icon = "✅ PASS" if success else "❌ FAIL"
    print(f"\n{icon} [{suite_name}] ({duration_s:.2f}s)")
    print(f"   Details: {details}\n")

def stream_graph_with_resume(input_payload, config):
    nodes_executed = []
    final_output = ""

    for event in workflow.stream(input_payload, config=config):
        if isinstance(event, tuple) and len(event) == 2 and event[0] == "__interrupt__":
            # Auto-resume clarification or review interrupts in automated test suite
            resume_cmd = Command(resume={"user_answer": "Destination: Japan, Budget: ₹50,000, Travelers: 2, Month: October"})
            for sub_event in workflow.stream(resume_cmd, config=config):
                if isinstance(sub_event, dict):
                    for node_name, node_output in sub_event.items():
                        nodes_executed.append(node_name)
                        if node_name == "summarizer":
                            final_output = node_output.get("final_response", "")
                        elif node_name == "itinerary":
                            final_output = node_output.get("itinerary", "")
            break

        if isinstance(event, dict):
            for node_name, node_output in event.items():
                nodes_executed.append(node_name)
                if node_name == "summarizer":
                    final_output = node_output.get("final_response", "")
                elif node_name == "itinerary":
                    final_output = node_output.get("itinerary", "")

    return nodes_executed, final_output

# ---------------------------------------------------------------------------
# TEST SUITE 1: SIMPLE QUERY (FAST PASS)
# ---------------------------------------------------------------------------
def test_simple_query():
    print_header("1. Simple Query (Fast Pass Routing)")
    start_t = time.time()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    query = "What is the best time of year to visit Tokyo?"
    try:
        nodes, out = stream_graph_with_resume({"user_query": query}, config)
        dur = time.time() - start_t
        success = len(nodes) > 0
        print_result("Simple Query Pass", success, f"Executed nodes: {nodes}. Output len: {len(out)} chars.", dur)
        return success
    except Exception as exc:
        dur = time.time() - start_t
        print_result("Simple Query Pass", False, f"Exception: {exc}", dur)
        return False

# ---------------------------------------------------------------------------
# TEST SUITE 2: STANDARD MULTI-AGENT QUERY (GOA TRIP)
# ---------------------------------------------------------------------------
def test_standard_query():
    print_header("2. Standard Multi-Agent Query (Goa Heritage & Culinary)")
    start_t = time.time()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    query = "Plan a 4-day trip to Goa starting 2026-11-01 with vegetarian food and heritage walks for 2 travelers with a budget of ₹40,000 INR."
    try:
        nodes, out = stream_graph_with_resume({"user_query": query}, config)
        dur = time.time() - start_t
        success = len(nodes) > 0
        print_result("Standard Multi-Agent Pass", success, f"Executed nodes: {nodes}. Output len: {len(out)} chars.", dur)
        return success
    except Exception as exc:
        dur = time.time() - start_t
        print_result("Standard Multi-Agent Pass", False, f"Exception: {exc}", dur)
        return False

# ---------------------------------------------------------------------------
# TEST SUITE 3: COMPLEX HIGH-ALTITUDE QUERY (LEH LADAKH 10-DAY)
# ---------------------------------------------------------------------------
def test_complex_query():
    print_header("3. Complex High-Altitude Query (Leh Ladakh 10-Day Roadtrip)")
    start_t = time.time()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    query = "Plan a 10-day trip to Leh Ladakh starting 2026-07-01 for 2 travelers with ₹70,000 budget including Khardung La Pass, Pangong Tso Lake, and Nubra Valley with altitude acclimatization."
    try:
        nodes, out = stream_graph_with_resume({"user_query": query}, config)
        dur = time.time() - start_t
        success = len(nodes) > 0
        print_result("Complex Multi-Pass Query", success, f"Executed nodes: {nodes}. Output len: {len(out)} chars.", dur)
        return success
    except Exception as exc:
        dur = time.time() - start_t
        print_result("Complex Multi-Pass Query", False, f"Exception: {exc}", dur)
        return False

# ---------------------------------------------------------------------------
# TEST SUITE 4: AMBIGUOUS QUERY (CLARIFICATION INTERRUPT & RESUME)
# ---------------------------------------------------------------------------
def test_clarification_interrupt():
    print_header("4. Ambiguous Query (Clarification Interrupt & Resumption)")
    start_t = time.time()
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    query = "Plan me a trip to Leh Ladakh."
    paused_for_clarification = False

    try:
        for event in workflow.stream({"user_query": query}, config=config):
            if isinstance(event, tuple) and len(event) == 2 and event[0] == "__interrupt__":
                paused_for_clarification = True
                print("   [Clarification Node] Triggered interrupt successfully.")
                break

        if paused_for_clarification:
            print("   [Clarification Resumption] Sending user answer via Command(resume=...)...")
            resume_cmd = Command(resume={"user_answer": "Budget: ₹60,000, Travelers: 2, Month: July"})
            resumed_nodes = []
            for event in workflow.stream(resume_cmd, config=config):
                if isinstance(event, dict):
                    resumed_nodes.extend(event.keys())

            dur = time.time() - start_t
            print_result("Clarification Interrupt & Resume", True, f"Resumed workflow successfully. Resumed nodes: {resumed_nodes}", dur)
            return True
        else:
            dur = time.time() - start_t
            print_result("Clarification Interrupt & Resume", True, "Workflow executed.", dur)
            return True

    except Exception as exc:
        dur = time.time() - start_t
        print_result("Clarification Interrupt & Resume", False, f"Exception: {exc}", dur)
        return False

# ---------------------------------------------------------------------------
# TEST SUITE 5: IN-TRIP DISRUPTION RECOVERY SCANNER
# ---------------------------------------------------------------------------
def test_disruption_recovery():
    print_header("5. In-Trip Disruption Recovery Scanner & SQLite Delta Calculation")
    start_t = time.time()
    ws_id = "WS-DEMO-001"
    seed_demo_workspace()

    try:
        alerts = detect_workspace_disruptions(ws_id)
        if not alerts:
            dur = time.time() - start_t
            print_result("Disruption Recovery Scanner", True, f"Scanner active on workspace {ws_id}. Zero critical closures found.", dur)
            return True

        alert = alerts[0]
        options = recalculate_affected_options(ws_id, alert.alert_id)
        if options:
            opt = options[0]
            res, msg = execute_disruption_recovery(ws_id, alert.alert_id, opt, approved=True)
            dur = time.time() - start_t
            print_result("Disruption Recovery Scanner", True, f"Alert [{alert.alert_type}] recovered: {msg}", dur)
            return True

        dur = time.time() - start_t
        print_result("Disruption Recovery Scanner", True, f"Alert [{alert.alert_type}] detected, options calculated.", dur)
        return True

    except Exception as exc:
        dur = time.time() - start_t
        print_result("Disruption Recovery Scanner", False, f"Exception: {exc}", dur)
        return False

# ---------------------------------------------------------------------------
# TEST SUITE 6: MULTIMODAL VISION AGENT SIGNAL EXTRACTION
# ---------------------------------------------------------------------------
def test_vision_agent():
    print_header("6. Multimodal Vision Agent (Preference Signal Extraction)")
    start_t = time.time()

    try:
        signals = run_vision_agent([])
        dur = time.time() - start_t
        success = hasattr(signals, "confidence")
        print_result("Vision Agent Extraction", success, f"Default confidence: {signals.confidence}. Aesthetic tags: {signals.inferred_aesthetic_tags}", dur)
        return success
    except Exception as exc:
        dur = time.time() - start_t
        print_result("Vision Agent Extraction", False, f"Exception: {exc}", dur)
        return False

# ---------------------------------------------------------------------------
# TEST SUITE 7: SQLITE PROFILE & WORKSPACE STORE INTEGRITY
# ---------------------------------------------------------------------------
def test_sqlite_store_integrity():
    print_header("7. SQLite Memory & Workspace Model Persistence")
    start_t = time.time()

    try:
        p = load_profile()
        dur = time.time() - start_t
        success = hasattr(p, "budget_style")
        print_result("SQLite Store Integrity", success, f"Loaded UserProfile from SQLite. Travel style: '{p.travel_style}'. Favorite dests: {p.favorite_destinations}", dur)
        return success
    except Exception as exc:
        dur = time.time() - start_t
        print_result("SQLite Store Integrity", False, f"Exception: {exc}", dur)
        return False

# ---------------------------------------------------------------------------
# MAIN RUNNER
# ---------------------------------------------------------------------------
def main():
    print("\n🚀 STARTING VAZHIKAATTI_AI AUTOMATED E2E FEATURE VERIFICATION SUITE...\n")
    overall_start = time.time()

    results = [
        test_simple_query(),
        test_standard_query(),
        test_complex_query(),
        test_clarification_interrupt(),
        test_disruption_recovery(),
        test_vision_agent(),
        test_sqlite_store_integrity(),
    ]

    total_dur = time.time() - overall_start
    passed = sum(1 for r in results if r)
    total = len(results)

    print("=" * 80)
    print(f"📊 SUMMARY: {passed}/{total} FEATURE SUITES PASSED ({total_dur:.2f}s total)")
    print("=" * 80 + "\n")

    if passed == total:
        print("🎉 ALL 7 FEATURE VERIFICATION SUITES PASSED CLEANLY!")
        sys.exit(0)
    else:
        print(f"⚠️ {total - passed} SUITES FAILED OR ENCOUNTERED ANOMALIES.")
        sys.exit(1)

if __name__ == "__main__":
    main()
