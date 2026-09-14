"""
scripts/test_live_workflow.py
------------------------------
Runs end-to-end live tests on Vazhikaatti_AI agents, tools, and workflows.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from graph.workflow import workflow
from tools.weather_tool import get_weather
from mcp_server.tools.flight_price_tool import flight_price_tool
from mcp_server.tools.train_search_tool import train_search_tool
from tools.translator_tool import translate_phrase
from tools.disruption_recovery import detect_workspace_disruptions


def test_standalone_tools():
    print("\n--- 1. Testing Standalone Tools ---")

    print("\n[Tool Test] Weather Tool (Chennai):")
    try:
        w_res = get_weather("Chennai")
        print("RESULT:\n", w_res[:250])
        print("✅ Weather Tool Success")
    except Exception as exc:
        print(f"❌ Weather Tool Failed: {exc}")

    print("\n[Tool Test] Flight Price Tool (DEL to BOM):")
    try:
        f_res = flight_price_tool("DEL", "BOM", "2026-09-15")
        print("RESULT:\n", f_res)
        print("✅ Flight Price Tool Success")
    except Exception as exc:
        print(f"❌ Flight Price Tool Failed: {exc}")

    print("\n[Tool Test] Train Search Tool (DEL to JP):")
    try:
        t_res = train_search_tool("DEL", "JP", "2026-09-15")
        print("RESULT:\n", t_res)
        print("✅ Train Search Tool Success")
    except Exception as exc:
        print(f"❌ Train Search Tool Success")

    print("\n[Tool Test] Translator Tool:")
    try:
        tr_res = translate_phrase("Where is the train station?", "French")
        print("RESULT:\n", tr_res)
        print("✅ Translator Tool Success")
    except Exception as exc:
        print(f"❌ Translator Tool Failed: {exc}")


def run_agent_workflow_query(query: str = "Plan a budget trip to Goa", thread_id: str = None):
    thread_id = thread_id or str(uuid.uuid4())
    print(f"\n--- 2. Testing LangGraph Workflow for Query: '{query}' ---")
    config = {"configurable": {"thread_id": thread_id}}
    input_payload = {
        "user_query": query,
        "uploaded_images": [],
    }

    logs = []
    final_output = {}

    try:
        for event in workflow.stream(input_payload, config=config):
            if isinstance(event, dict):
                for node_name, node_output in event.items():
                    print(f"  → Node executed: [{node_name}]")
                    if isinstance(node_output, dict):
                        if "agent_logs" in node_output:
                            for l in node_output["agent_logs"]:
                                print(f"      Log: {l}")
                                logs.append(l)
                        if "final_response" in node_output:
                            final_output["final_response"] = node_output["final_response"]
                        if "itinerary" in node_output:
                            final_output["itinerary"] = node_output["itinerary"]
                        if "workspace_id" in node_output:
                            final_output["workspace_id"] = node_output["workspace_id"]
        print("\n✅ Workflow Completed Successfully!")
        if "workspace_id" in final_output:
            print(f"  Generated Workspace ID: {final_output['workspace_id']}")
        if "final_response" in final_output:
            print(f"  Final Response Preview:\n{final_output['final_response'][:300]}...")
        return True, final_output
    except Exception as exc:
        print(f"\n❌ Workflow Failed with Error: {exc}")
        import traceback
        traceback.print_exc()
        return False, {}


if __name__ == "__main__":
    print("=====================================================")
    print(" VAZHIKAATTI_AI — LIVE AGENT WORKFLOW TEST RUNNER")
    print("=====================================================")

    test_standalone_tools()

    print("\n=====================================================")
    print(" RUNNING REAL WORKFLOW QUERIES")
    print("=====================================================")

    # Test Query 1 (Complete constraints to bypass interrupt and test full multi-agent loop)
    q1 = "Plan a 4-day budget trip to Tokyo Japan starting 2026-10-01 for 1 traveler with a budget of $1500."
    success1, res1 = run_agent_workflow_query(q1)

    # Test Query 2
    q2 = "Plan a 3-day heritage tour to Jaipur from Delhi departing 2026-11-10 for 2 adults with a budget of 25000 INR and vegetarian food options."
    success2, res2 = run_agent_workflow_query(q2)

    print("\n=====================================================")
    print(f" TEST RUN SUMMARY: Query 1 = {'PASS' if success1 else 'FAIL'}, Query 2 = {'PASS' if success2 else 'FAIL'}")
    print("=====================================================")
