import pytest
from streamlit_app import (
    make_pipeline_html,
    make_status_notice,
    make_profile_html,
    make_memories_html,
    make_research_html,
    make_hitl_review_html,
    make_workspace_html,
    make_notes_html,
    init_session_state,
)

def test_make_pipeline_html():
    html = make_pipeline_html("memory", {"planner"})
    assert '<div class="pipeline-wrapper">' in html
    assert "Planner" in html
    assert "completed" in html
    assert "active" in html

def test_make_status_notice():
    notice_approve = make_status_notice("approve", "", 0)
    assert "Supervisor Approved" in notice_approve

    notice_paused = make_status_notice("", "", 0, is_paused=True)
    assert "Safety Checkpoint Reached" in notice_paused

    notice_clarify = make_status_notice("", "", 0, is_clarification=True)
    assert "Missing Critical Details" in notice_clarify

def test_make_profile_html():
    empty_html = make_profile_html({})
    assert "Enter a travel request to extract your traveler profile" in empty_html

    sample_profile = {
        "budget_style": "Backpacker",
        "preferred_transport": "Public Transit",
        "favorite_destinations": ["Japan", "Iceland"],
        "food_preferences": ["Ramen"],
        "profile_source": {"budget_style": "explicit", "favorite_destinations": "inferred"},
    }
    profile_html = make_profile_html(sample_profile)
    assert "Backpacker" in profile_html
    assert "Japan, Iceland" in profile_html
    assert "Stated Preference" in profile_html
    assert "System Inferred" in profile_html

def test_make_memories_html():
    empty_html = make_memories_html([])
    assert "Memory store empty" in empty_html

    mem_html = make_memories_html(["Loves bullet trains in Tokyo", "Prefers hostels under $50"])
    assert "Loves bullet trains in Tokyo" in mem_html
    assert '<div class="mem-list">' in mem_html

def test_make_research_html():
    empty_html = make_research_html([], [], [])
    assert "Research findings and source links will populate here" in empty_html

    tasks = ["Flight price scan", "Weather check"]
    findings = ["Flights starting at $450"]
    sources = [{"url": "https://example.com/flights", "title": "Flight Deals"}]

    res_html = make_research_html(tasks, findings, sources)
    assert "Flight price scan" in res_html
    assert "Flights starting at $450" in res_html
    assert "https://example.com/flights" in res_html

def test_make_hitl_review_html():
    empty_html = make_hitl_review_html([])
    assert empty_html == ""

    flagged = [
        {"category": "visa", "confidence": 0.95, "finding": "Visa on arrival required for destination."}
    ]
    hitl_html = make_hitl_review_html(flagged)
    assert "SAFETY CHECKPOINT" in hitl_html.upper()
    assert "VISA" in hitl_html
    assert "95%" in hitl_html
    assert "Visa on arrival required for destination." in hitl_html

def test_make_workspace_and_notes_html():
    ws_html = make_workspace_html("")
    assert "Run an agent request to initialize your persistent trip control room" in ws_html

    notes_html = make_notes_html("")
    assert "No collaboration notes recorded yet" in notes_html
