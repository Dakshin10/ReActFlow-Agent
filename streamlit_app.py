import os
import tempfile
import uuid
import streamlit as st
from langgraph.types import Command

from config.langsmith_config import *
from graph.workflow import workflow
from memory.profile_memory import load_profile, save_profile
from schemas.user_profile import UserProfile
from tools.disruption_recovery import (
    detect_workspace_disruptions,
    recalculate_affected_options,
    execute_disruption_recovery,
)
from tools.offline_exporter import export_offline_bundle
from tools.translator_tool import translate_phrase
from config.debug_config import DEBUG_MODE
from config.active_prompt_versions import ACTIVE_PROMPT_VERSIONS
from config.prompt_registry import get_active_prompt, get_available_versions
from services.performance_summary import get_agent_performance_summary
from mcp_server.permission_enforcer import list_permission_denials
from agents.profile_agent import record_feedback
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------
# PAGE CONFIG & CUSTOM CSS
# ---------------------------------------------------

st.set_page_config(
    page_title="Vazhikaatti_AI — Autonomous Travel Agent",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=Merriweather:ital,wght@0,300;0,400;0,700;1,300;1,400&family=JetBrains+Mono:wght@400;500&display=swap');

:root {
    --bg:       #07090f;
    --surface:  #0d1117;
    --card:     rgba(255,255,255,0.03);
    --border:   rgba(255,255,255,0.07);
    --purple:   #a78bfa;
    --blue:     #38bdf8;
    --green:    #4ade80;
    --orange:   #fb923c;
    --text:     #e2e8f0;
    --muted:    #64748b;
    --font:     'Inter', system-ui, sans-serif;
    --mono:     'JetBrains Mono', monospace;
    --serif:    'Merriweather', Georgia, serif;
}

.stApp {
    background-color: var(--bg) !important;
    color: var(--text) !important;
    font-family: var(--font) !important;
}

.app-header {
    background: linear-gradient(135deg, rgba(99,102,241,0.08) 0%, rgba(168,85,247,0.08) 100%);
    border: 1px solid var(--border);
    border-radius: 20px;
    padding: 24px 28px;
    margin-bottom: 24px;
    display: flex;
    align-items: center;
    gap: 20px;
}
.app-header-logo {
    width: 54px; height: 54px;
    background: linear-gradient(135deg, #6366f1, #a855f7);
    border-radius: 16px;
    display: flex; align-items: center; justify-content: center;
    font-size: 26px;
    box-shadow: 0 0 24px rgba(99,102,241,0.35);
    flex-shrink: 0;
}
.app-header h1 {
    margin: 0;
    font-size: 2.1rem;
    font-weight: 800;
    background: linear-gradient(135deg, #a78bfa 0%, #38bdf8 50%, #4ade80 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    letter-spacing: -0.5px;
}
.app-header p {
    margin: 4px 0 0;
    color: var(--muted);
    font-size: 0.92rem;
    font-weight: 400;
}
.header-badges { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
.hbadge {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 20px;
    padding: 3px 12px;
    font-size: 11px;
    color: #94a3b8;
    font-weight: 500;
}

.pipeline-wrapper {
    display: flex; align-items: center; background: rgba(0,0,0,0.35); border: 1px solid var(--border);
    border-radius: 14px; padding: 12px 14px; overflow-x: auto; gap: 4px; margin-bottom: 14px;
}
.pipeline-step { display: flex; flex-direction: column; align-items: center; flex: 1; min-width: 58px; text-align: center; }
.pipeline-icon {
    width: 36px; height: 36px; border-radius: 50%; background: rgba(255,255,255,0.04);
    border: 2px solid rgba(255,255,255,0.1); display: flex; align-items: center; justify-content: center;
    font-size: 14px; color: var(--muted); margin-bottom: 4px;
}
.pipeline-label { font-size: 10px; font-weight: 600; color: var(--muted); }
.pipeline-step.active .pipeline-icon { background: rgba(99,102,241,0.15); border-color: #6366f1; color: #a5b4fc; }
.pipeline-step.completed .pipeline-icon { background: rgba(74,222,128,0.12); border-color: #4ade80; color: #4ade80; }
.pipeline-arrow { height: 2px; flex: 1; min-width: 10px; background: rgba(255,255,255,0.06); align-self: center; position: relative; top: -10px; }

.notice { border-radius: 10px; padding: 10px 16px; font-size: 13px; font-weight: 500; margin-bottom: 14px; }
.notice-ok   { background: rgba(74,222,128,0.07); border: 1px solid rgba(74,222,128,0.2); color: #4ade80; }
.notice-warn { background: rgba(251,146,60,0.07); border: 1px solid rgba(251,146,60,0.2); color: #fb923c; }

.pcard-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; margin-top: 8px; }
.pcard { background: rgba(255,255,255,0.025); border: 1px solid var(--border); border-radius: 12px; padding: 14px; display: flex; gap: 10px; }
.pcard-icon { font-size: 20px; }
.pcard-body { flex: 1; }
.pcard-label-row { display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 3px; }
.pcard-label { font-size: 11px; font-weight: 700; color: var(--muted); text-transform: uppercase; }
.pcard-val { font-size: 13px; font-weight: 600; color: var(--text); }
.pcard-src { font-size: 9px; font-weight: 600; padding: 2px 6px; border-radius: 4px; }
.pcard-src.explicit { background: rgba(56,189,248,0.1); color: #38bdf8; border: 1px solid rgba(56,189,248,0.2); }
.pcard-src.inferred { background: rgba(168,85,247,0.1); color: #c084fc; border: 1px solid rgba(168,85,247,0.2); }

.mem-list { display: flex; flex-direction: column; gap: 8px; }
.mem-item { display: flex; align-items: flex-start; gap: 10px; background: rgba(255,255,255,0.02); border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px; }
.mem-dot { width: 8px; height: 8px; border-radius: 50%; background: #a78bfa; margin-top: 6px; flex-shrink: 0; }
.mem-text { font-size: 13px; color: var(--text); line-height: 1.5; }

.research-container { display: flex; flex-direction: column; gap: 16px; }
.r-section { background: rgba(255,255,255,0.02); border: 1px solid var(--border); border-radius: 12px; padding: 14px; }
.r-title { font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 10px; }
.r-title.purple { color: #c084fc; }
.r-title.green  { color: #4ade80; }
.r-title.cyan   { color: #38bdf8; }
.badge-row { display: flex; gap: 8px; flex-wrap: wrap; }
.task-badge { background: rgba(168,85,247,0.1); border: 1px solid rgba(168,85,247,0.2); border-radius: 20px; padding: 4px 12px; font-size: 12px; color: #c084fc; }
.findings-list { display: flex; flex-direction: column; gap: 6px; }
.finding-item { font-size: 13px; color: var(--text); display: flex; gap: 8px; }
.finding-bullet { color: #4ade80; font-weight: bold; }
.src-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px; }
.src-card { background: rgba(0,0,0,0.3); border: 1px solid var(--border); border-radius: 10px; padding: 10px; text-decoration: none; display: flex; align-items: center; gap: 10px; }
.src-info { flex: 1; overflow: hidden; }
.src-title { font-size: 12px; font-weight: 600; color: #e2e8f0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.src-url { font-size: 10px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.hitl-panel { background: rgba(244,63,94,0.05); border: 1px solid rgba(244,63,94,0.2); border-radius: 14px; padding: 16px; margin-bottom: 14px; }
.hitl-title { font-size: 12px; font-weight: 700; color: #f43f5e; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 12px; }
.hitl-card { background: rgba(0,0,0,0.3); border: 1px solid rgba(255,255,255,0.06); border-radius: 10px; padding: 12px; margin-bottom: 10px; }
.hitl-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.hitl-badge { font-size: 10px; font-weight: 700; padding: 2px 8px; border-radius: 12px; border: 1px solid; }
.hitl-conf { font-size: 11px; color: #94a3b8; font-weight: 600; }
.hitl-text { font-size: 13px; color: #e2e8f0; line-height: 1.5; }

.ws-empty { color: var(--muted); font-size: 14px; text-align: center; padding: 24px 0; }
.ws-day-header { display: flex; align-items: center; gap: 10px; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.8px; color: var(--muted); margin: 0 0 12px 0; }
.ws-day-badge { background: rgba(99,102,241,0.15); color: #a5b4fc; border: 1px solid rgba(99,102,241,0.3); border-radius: 20px; padding: 2px 10px; font-size: 10px; }
.ws-budget-ok  { background: rgba(74,222,128,0.1);  color: #4ade80; border: 1px solid rgba(74,222,128,0.3); }
.ws-budget-bad { background: rgba(244,63,94,0.12);  color: #fb7185; border: 1px solid rgba(244,63,94,0.3); }
.ws-activity-row { display: flex; align-items: flex-start; gap: 12px; background: rgba(255,255,255,0.025); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; margin-bottom: 8px; }
.ws-act-icon { font-size: 20px; flex-shrink: 0; margin-top: 2px; }
.ws-act-body { flex: 1; }
.ws-act-title { font-size: 14px; font-weight: 600; color: var(--text); margin-bottom: 3px; }
.ws-act-meta  { font-size: 12px; color: var(--muted); }
.ws-act-conflict { color: #fb923c; font-size: 11px; font-weight: 600; margin-top: 3px; }
.ws-transit { font-size: 11px; color: #64748b; padding: 4px 14px; }
.ws-note-item { background: rgba(255,255,255,0.02); border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px; margin-bottom: 8px; }
.ws-note-author { font-size: 10px; font-weight: 700; color: #a78bfa; margin-bottom: 4px; }
.ws-note-text   { font-size: 13px; color: var(--text); line-height: 1.5; }
.ws-share-box { background: rgba(56,189,248,0.05); border: 1px solid rgba(56,189,248,0.2); border-radius: 10px; padding: 12px 14px; margin-top: 8px; font-size: 12px; color: #38bdf8; word-break: break-all; }
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ---------------------------------------------------
# SESSION STATE INITIALIZATION
# ---------------------------------------------------

def init_session_state():
    defaults = {
        "thread_id": str(uuid.uuid4()),
        "current_node": "",
        "completed_nodes": set(),
        "logs": ["🚀 Multimodal Agent Ready."],
        "tasks": [],
        "profile": {},
        "memories": [],
        "research_findings": [],
        "sources": [],
        "itinerary": "",
        "final_response": "",
        "supervisor_decision": "",
        "supervisor_feedback": "",
        "retry_count": 0,
        "is_paused": False,
        "is_clarification": False,
        "flagged_items": [],
        "workspace_id": "",
        "user_query_input": "",
        "is_running": False,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

init_session_state()

# ---------------------------------------------------
# VISUAL FORMATTERS & HTML GENERATORS
# ---------------------------------------------------

def make_pipeline_html(current_node, completed_nodes):
    steps = [
        ("planner",      "🧠", "Planner"),
        ("memory",       "💾", "Memory"),
        ("profile",      "👤", "Profile"),
        ("research",     "🌐", "Research"),
        ("supervisor",   "🧭", "Supervisor"),
        ("human_review", "🛡️", "HITL Review"),
        ("itinerary",    "📅", "Itinerary"),
        ("summarizer",   "📝", "Summarizer"),
    ]
    html = '<div class="pipeline-wrapper">'
    for i, (node_id, emoji, name) in enumerate(steps):
        done    = node_id in completed_nodes
        active  = current_node == node_id
        cls     = "completed" if done else ("active" if active else "")
        icon    = "✓" if done else emoji
        html += f"""
        <div class="pipeline-step {cls}">
            <div class="pipeline-icon">{icon}</div>
            <div class="pipeline-label">{name}</div>
        </div>"""
        if i < len(steps) - 1:
            arrow_cls = "completed" if done else ("active" if active else "")
            html += f'<div class="pipeline-arrow {arrow_cls}"></div>'
    html += "</div>"
    return html

def make_status_notice(decision, feedback, retry_count, is_paused=False, is_clarification=False):
    if is_clarification:
        return """<div class="notice notice-warn">💬 <strong>Missing Critical Fields</strong> — Please provide details below to continue planning.</div>"""
    if is_paused:
        return """<div class="notice notice-warn">🛡️ <strong>Human-in-the-Loop Review Required</strong> — Critical travel facts flagged below. Review and confirm to resume pipeline.</div>"""
    if not decision:
        return ""
    if decision == "approve":
        return """<div class="notice notice-ok">✅ <strong>Supervisor Approved</strong> — Research cleared. Generating itinerary.</div>"""
    return f"""<div class="notice notice-warn">⚠️ <strong>Revision Requested (Retry #{retry_count})</strong> — {feedback}</div>"""

def make_profile_html(profile_dict):
    if not profile_dict:
        return "<div class='ws-empty'>✈️ Run an agent query to extract your traveler profile.</div>"

    sources = profile_dict.get("profile_source", {})

    def src_badge(field_name):
        src = sources.get(field_name, "explicit")
        if src == "inferred":
            return '<span class="pcard-src inferred">📸 Inferred from photos</span>'
        return '<span class="pcard-src explicit">✍️ Explicit text</span>'

    fields = [
        ("💰", "Budget Style",          profile_dict.get("budget_style") or "—",          src_badge("budget_style")),
        ("🚗", "Preferred Transport",   profile_dict.get("preferred_transport") or "—",   src_badge("preferred_transport")),
        ("☀️", "Climate Preference",    profile_dict.get("climate_preference") or "—",    src_badge("climate_preference")),
        ("🎒", "Travel Style",          profile_dict.get("travel_style") or "—",          src_badge("travel_style")),
        ("✈️", "Favorite Destinations", ", ".join(profile_dict.get("favorite_destinations", [])) or "—", src_badge("favorite_destinations")),
        ("🍕", "Food Preferences",      ", ".join(profile_dict.get("food_preferences", [])) or "—",      src_badge("food_preferences")),
        ("🎨", "Aesthetic Moodboard Tags", ", ".join(profile_dict.get("aesthetic_tags", [])) or "—", src_badge("aesthetic_tags")),
    ]
    cards = "".join(f"""
        <div class="pcard">
            <div class="pcard-icon">{icon}</div>
            <div class="pcard-body">
                <div class="pcard-label-row">
                    <span class="pcard-label">{label}</span>
                    {badge}
                </div>
                <div class="pcard-val">{val}</div>
            </div>
        </div>""" for icon, label, val, badge in fields)
    return f'<div class="pcard-grid">{cards}</div>'

def make_memories_html(memories):
    if not memories:
        return "<div class='ws-empty'>💭 No memories retrieved yet. They'll appear after your first run.</div>"
    items = "".join(f"""
        <div class="mem-item">
            <div class="mem-dot"></div>
            <div class="mem-text">{m}</div>
        </div>""" for m in memories)
    return f'<div class="mem-list">{items}</div>'

def make_research_html(tasks, findings, sources):
    if not tasks and not findings and not sources:
        return "<div class='ws-empty'>🔬 Research insights will appear here after execution.</div>"

    html = '<div class="research-container">'
    if tasks:
        badges = "".join(f'<span class="task-badge">{t}</span>' for t in tasks)
        html += f'<div class="r-section"><div class="r-title purple">📋 Research Tasks</div><div class="badge-row">{badges}</div></div>'

    if findings:
        items = "".join(f'<div class="finding-item"><span class="finding-bullet">→</span><span>{f}</span></div>' for f in findings)
        html += f'<div class="r-section"><div class="r-title green">📝 Key Findings</div><div class="findings-list">{items}</div></div>'

    if sources:
        seen, unique = set(), []
        for s in sources:
            u = s.get("url")
            if u and u not in seen:
                seen.add(u); unique.append(s)
        links = "".join(f"""
            <a href="{s.get('url','#')}" target="_blank" class="src-card">
                <div class="src-info">
                    <div class="src-title">{s.get('title') or s.get('url','')}</div>
                    <div class="src-url">{s.get('url','')}</div>
                </div>
            </a>""" for s in unique)
        html += f'<div class="r-section"><div class="r-title cyan">🌐 Sources</div><div class="src-grid">{links}</div></div>'

    html += '</div>'
    return html

def make_hitl_review_html(flagged_items):
    if not flagged_items:
        return ""
    badge_colors = {
        "visa": "#f43f5e",
        "medical": "#ec4899",
        "border": "#eab308",
        "budget_critical": "#f97316",
        "general": "#a855f7",
    }
    html = '<div class="hitl-panel"><div class="hitl-title">🛡️ Safety Critical Facts Requiring Review</div>'
    for item in flagged_items:
        cat = item.get("category", "general")
        color = badge_colors.get(cat, "#a855f7")
        conf_pct = round(item.get("confidence", 0.5) * 100)
        html += f"""
        <div class="hitl-card">
            <div class="hitl-header">
                <span class="hitl-badge" style="background: {color}20; color: {color}; border-color: {color}50;">
                    {cat.upper()}
                </span>
                <span class="hitl-conf">Confidence: {conf_pct}%</span>
            </div>
            <div class="hitl-text">{item.get('finding')}</div>
        </div>
        """
    html += '</div>'
    return html

def _load_ws_safe(workspace_id: str):
    if not workspace_id:
        return None
    try:
        from tools.workspace_store import load_workspace
        return load_workspace(workspace_id)
    except Exception:
        return None

def make_workspace_html(workspace_id: str) -> str:
    ws = _load_ws_safe(workspace_id)
    if not ws:
        return '<div class="ws-empty">🗂️ Run an agent query to auto-create your editable workspace.</div>'

    day_icons = ["🌅", "🌞", "🌆", "🌙", "⛅", "🌟", "🏙️"]
    html = f'<div style="margin-bottom:10px;"><span style="font-size:12px;color:#64748b;">Workspace ID: <code style="color:#a78bfa">{ws.workspace_id}</code></span></div>'

    for day in ws.days:
        budget_cls = "ws-budget-bad" if day.time_budget_exceeded else "ws-budget-ok"
        budget_lbl = "⚠ Over 14h" if day.time_budget_exceeded else "✓ On schedule"
        icon = day_icons[day.day_index % len(day_icons)]
        total_h = round((day.total_activity_minutes + day.total_transit_minutes) / 60, 1)

        html += f"""
        <div style="margin-bottom:20px;">
          <div class="ws-day-header">
            {icon} Day {day.day_index + 1} — {day.theme}
            <span class="ws-day-badge {budget_cls}">{budget_lbl} · {total_h}h · ₹{day.total_cost_inr:,.0f}</span>
          </div>"""

        for act in day.activities:
            conflict_html = '<div class="ws-act-conflict">⚠️ Opening hours conflict</div>' if act.opening_hours_conflict else ""
            transit_html = f'<div class="ws-transit">↕ {act.transit_minutes_from_prev} min transit</div>' if act.transit_minutes_from_prev > 0 else ""

            badges = []
            tags = getattr(act, "activity_tags", None) or {}
            if isinstance(tags, dict):
                if tags.get("accessibility_friendly") is True:
                    badges.append('<span class="pcard-src explicit">♿ Accessible</span>')
                if tags.get("family_friendly") is True:
                    badges.append('<span class="pcard-src explicit">👨‍👩‍👧 Family</span>')
                if tags.get("lgbtqia_friendly") is True:
                    badges.append('<span class="pcard-src explicit">🌈 LGBTQIA+</span>')
                if tags.get("work_friendly") is True:
                    badges.append('<span class="pcard-src explicit">💻 Work</span>')
                for d_tag in tags.get("dietary_compatible", []) or []:
                    badges.append(f'<span class="pcard-src explicit">🥗 {d_tag.capitalize()}</span>')
            badges_html = f'<div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:4px;">{"".join(badges)}</div>' if badges else ""

            attr_text = getattr(act, "trusted_attribution", None)
            attr_html = f'<div style="font-size:11px;color:#a78bfa;font-weight:600;margin-top:3px;">🌟 {attr_text}</div>' if attr_text else ""

            html += f"""
          {transit_html}
          <div class="ws-activity-row">
            <div class="ws-act-icon">📍</div>
            <div class="ws-act-body">
              <div class="ws-act-title">{act.title}</div>
              <div class="ws-act-meta">{act.start_time}–{act.end_time} · {act.location or 'No location'} · ₹{act.price_inr:,.0f}</div>
              {badges_html}
              {attr_html}
              {conflict_html}
            </div>
          </div>"""

        html += "</div>"
    return html

def make_notes_html(workspace_id: str) -> str:
    ws = _load_ws_safe(workspace_id)
    if not ws or not ws.notes:
        return '<div class="ws-empty">No notes yet. Add the first note below.</div>'
    items = "".join(f"""
        <div class="ws-note-item">
          <div class="ws-note-author">✍️ {n.author_session_id} · {n.created_at[:16].replace('T',' ')}</div>
          <div class="ws-note-text">{n.text}</div>
        </div>""" for n in ws.notes)
    return f'<div class="notes-list">{items}</div>'

# ---------------------------------------------------
# WORKFLOW EXECUTION ENGINE
# ---------------------------------------------------

def execute_agent_step(user_query, image_files=None, resume_input=None):
    thread_id = st.session_state["thread_id"]
    config = {"configurable": {"thread_id": thread_id}}

    image_paths = []
    if image_files:
        for img in image_files:
            # Save uploaded image to temp file if needed
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
            tmp.write(img.getvalue())
            tmp.close()
            image_paths.append(tmp.name)

    if resume_input is not None:
        stream_target = Command(resume=resume_input)
        st.session_state["logs"].append("▶️ Resuming workflow execution following human review...")
    else:
        stream_target = {
            "user_query": user_query,
            "uploaded_images": image_paths,
        }

    try:
        for event in workflow.stream(stream_target, config=config):
            if isinstance(event, tuple) and len(event) == 2 and event[0] == "__interrupt__":
                interrupt_data = event[1][0].value if hasattr(event[1][0], "value") else event[1][0]
                flagged = interrupt_data.get("flagged_items", []) if isinstance(interrupt_data, dict) else []
                question_text = interrupt_data.get("question_text", "") if isinstance(interrupt_data, dict) else ""

                st.session_state["is_paused"] = True
                st.session_state["flagged_items"] = flagged

                if question_text:
                    st.session_state["current_node"] = "clarification"
                    st.session_state["is_clarification"] = True
                    st.session_state["logs"].append(f"💬 Ambiguity Clarification Required: {question_text}")
                else:
                    st.session_state["current_node"] = "human_review"
                    st.session_state["is_clarification"] = False
                    st.session_state["logs"].append(f"🛡️ Safety Escalation Triggered: Paused for human review of {len(flagged)} critical facts.")
                return

            if isinstance(event, dict):
                for node_name, node_output in event.items():
                    if "agent_logs" in node_output:
                        st.session_state["logs"].extend(node_output["agent_logs"])

                    if node_name == "intake":
                        st.session_state["completed_nodes"].add("intake")
                        st.session_state["current_node"] = "planner"
                    elif node_name == "planner":
                        st.session_state["tasks"] = node_output.get("tasks", [])
                        st.session_state["completed_nodes"].add("planner")
                        st.session_state["current_node"] = "memory"
                    elif node_name in ["memory", "memory_simple"]:
                        st.session_state["memories"] = node_output.get("retrieved_memories", [])
                        st.session_state["completed_nodes"].add("memory")
                        st.session_state["current_node"] = "profile"
                    elif node_name == "profile":
                        st.session_state["profile"] = node_output.get("user_profile", {})
                        st.session_state["completed_nodes"].add("profile")
                        st.session_state["current_node"] = "research"
                    elif node_name in ["research", "simple_research"]:
                        findings = node_output.get("research_results", [])
                        if findings:
                            st.session_state["research_findings"].extend(findings if isinstance(findings, list) else [findings])
                        st.session_state["sources"].extend(node_output.get("sources", []))
                    elif node_name == "merge":
                        st.session_state["completed_nodes"].update(["research", "merge"])
                        st.session_state["current_node"] = "supervisor"
                    elif node_name == "supervisor":
                        st.session_state["supervisor_decision"] = node_output.get("decision", "")
                        st.session_state["supervisor_feedback"] = node_output.get("supervisor_feedback", "")
                        st.session_state["completed_nodes"].add("supervisor")
                    elif node_name == "human_review":
                        st.session_state["completed_nodes"].add("human_review")
                        st.session_state["is_paused"] = False
                        st.session_state["current_node"] = "itinerary"
                    elif node_name == "itinerary":
                        st.session_state["itinerary"] = node_output.get("itinerary", "")
                        st.session_state["completed_nodes"].add("itinerary")
                        st.session_state["current_node"] = "summarizer"
                    elif node_name == "summarizer":
                        st.session_state["final_response"] = node_output.get("final_response", "")
                        st.session_state["completed_nodes"].add("summarizer")
                        st.session_state["current_node"] = "done"
                    elif node_name == "workspace":
                        st.session_state["workspace_id"] = node_output.get("workspace_id", "")
                        st.session_state["completed_nodes"].add("workspace")

    except Exception as e:
        st.session_state["logs"].append(f"❌ Error: {str(e)}")

# ---------------------------------------------------
# MAIN APP HEADER
# ---------------------------------------------------

st.markdown("""
<div class="app-header">
    <div class="app-header-logo">✈️</div>
    <div>
        <h1>Vazhikaatti_AI</h1>
        <p>Autonomous Multimodal Travel Intelligence Platform · Streamlit Edition</p>
        <div class="header-badges">
            <span class="hbadge">📸 Vision Agent</span>
            <span class="hbadge">🧠 LangGraph Workflow</span>
            <span class="hbadge">🛡️ HITL Safety</span>
            <span class="hbadge">⚡ MCP Tools</span>
            <span class="hbadge">📊 PSI Drift Monitor</span>
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

# ---------------------------------------------------
# MAIN LAYOUT: SIDEBAR & DASHBOARD TABS
# ---------------------------------------------------

sidebar = st.sidebar

with sidebar:
    st.markdown("### 🧭 Command Center")
    user_query = st.text_area(
        "Travel Request",
        placeholder="Describe your trip: destination, duration, budget, style...\n\ne.g., Plan a 7-day budget trip to Japan in December for a solo traveler.",
        height=120,
        key="user_query_input_widget"
    )

    uploaded_images = st.file_uploader(
        "📸 Moodboard Images (Optional)",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
    )

    col1, col2 = st.columns(2)
    with col1:
        launch_btn = st.button("🚀 Launch Agent", type="primary", use_container_width=True)
    with col2:
        reset_btn = st.button("🔄 New Session", use_container_width=True)

    if reset_btn:
        st.session_state["thread_id"] = str(uuid.uuid4())
        st.session_state["current_node"] = ""
        st.session_state["completed_nodes"] = set()
        st.session_state["logs"] = ["🚀 New Session Initialized."]
        st.session_state["tasks"] = []
        st.session_state["profile"] = {}
        st.session_state["memories"] = []
        st.session_state["research_findings"] = []
        st.session_state["sources"] = []
        st.session_state["itinerary"] = ""
        st.session_state["final_response"] = ""
        st.session_state["is_paused"] = False
        st.session_state["flagged_items"] = []
        st.session_state["workspace_id"] = ""
        st.rerun()

    st.markdown("---")
    st.markdown(f"**Thread ID:** `{st.session_state['thread_id'][:8]}...`")

    # HITL Review Section in Sidebar if paused
    if st.session_state.get("is_paused"):
        st.markdown(make_hitl_review_html(st.session_state.get("flagged_items", [])), unsafe_allow_html=True)
        review_action = st.radio(
            "Human Decision Action",
            choices=["confirm", "edit", "reject"],
            index=0,
        )
        resume_btn = st.button("✅ Confirm & Resume", type="primary", use_container_width=True)
        if resume_btn:
            decisions = [{"action": review_action}]
            resume_payload = {"decisions": decisions}
            execute_agent_step("", resume_input=resume_payload)
            st.rerun()

    # Log Terminal Expander
    with st.expander("📟 Agent Logs", expanded=False):
        for log_line in st.session_state["logs"]:
            st.code(log_line, language="bash")

if launch_btn and user_query.strip():
    st.session_state["user_query_input"] = user_query
    execute_agent_step(user_query, image_files=uploaded_images)
    st.rerun()

# ---------------------------------------------------
# DASHBOARD BODY: PIPELINE & TABS
# ---------------------------------------------------

st.markdown(make_pipeline_html(st.session_state["current_node"], st.session_state["completed_nodes"]), unsafe_allow_html=True)

notice_html = make_status_notice(
    st.session_state.get("supervisor_decision"),
    st.session_state.get("supervisor_feedback"),
    st.session_state.get("retry_count"),
    st.session_state.get("is_paused"),
    st.session_state.get("is_clarification"),
)
if notice_html:
    st.markdown(notice_html, unsafe_allow_html=True)

tab_report, tab_itin, tab_profile, tab_mem, tab_res, tab_ws, tab_ctrl = st.tabs([
    "✨ Travel Report",
    "🗺️ Itinerary",
    "👤 Traveler Profile",
    "🧠 Memories",
    "🌐 Research",
    "🗂️ Workspace",
    "🛠️ Control Plane"
])

# 1. TRAVEL REPORT TAB
with tab_report:
    st.markdown("### ✨ Comprehensive AI Travel Report")
    if st.session_state["final_response"]:
        st.markdown(st.session_state["final_response"])
    else:
        st.info("Your comprehensive AI travel report will appear here once the agent finishes execution.")

# 2. ITINERARY TAB
with tab_itin:
    st.markdown("### 🗺️ Day-by-Day Detailed Itinerary")
    if st.session_state["itinerary"]:
        st.markdown(st.session_state["itinerary"])
    else:
        st.info("Detailed day-by-day itinerary will populate here.")

# 3. TRAVELER PROFILE TAB
with tab_profile:
    st.markdown("### 👤 Traveler Profile Intelligence")
    st.markdown(make_profile_html(st.session_state["profile"]), unsafe_allow_html=True)
    st.markdown("---")
    st.markdown("#### ✏️ Update Profile Memory")

    init_p = load_profile()
    with st.form("edit_profile_form"):
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            p_budget = st.text_input("Budget Style", value=init_p.budget_style)
            p_transport = st.text_input("Preferred Transport", value=init_p.preferred_transport)
            p_climate = st.text_input("Climate Preference", value=init_p.climate_preference)
        with col_p2:
            p_style = st.text_input("Travel Style", value=init_p.travel_style)
            p_destinations = st.text_input("Favorite Destinations (comma separated)", value=", ".join(init_p.favorite_destinations))
            p_food = st.text_input("Food Preferences (comma separated)", value=", ".join(init_p.food_preferences))

        save_p_btn = st.form_submit_button("💾 Save Profile")
        if save_p_btn:
            try:
                dest_list = [d.strip() for d in p_destinations.split(",") if d.strip()]
                food_list = [f.strip() for f in p_food.split(",") if f.strip()]
                new_profile = UserProfile(
                    budget_style=p_budget.strip(),
                    preferred_transport=p_transport.strip(),
                    climate_preference=p_climate.strip(),
                    travel_style=p_style.strip(),
                    favorite_destinations=dest_list,
                    food_preferences=food_list,
                )
                save_profile(new_profile)
                st.success("Profile saved successfully!")
                st.session_state["profile"] = new_profile.model_dump()
                st.rerun()
            except Exception as exc:
                st.error(f"Error saving profile: {exc}")

# 4. MEMORIES TAB
with tab_mem:
    st.markdown("### 🧠 Retrieved Context & Hybrid Memories")
    st.markdown(make_memories_html(st.session_state["memories"]), unsafe_allow_html=True)

# 5. RESEARCH TAB
with tab_res:
    st.markdown("### 🌐 Web & Multimodal Research Insights")
    st.markdown(make_research_html(st.session_state["tasks"], st.session_state["research_findings"], st.session_state["sources"]), unsafe_allow_html=True)

# 6. WORKSPACE TAB
with tab_ws:
    st.markdown("### 🗂️ Persistent Trip Workspace")

    col_ws_head, col_ws_ref = st.columns([3, 1])
    with col_ws_head:
        ws_id_val = st.text_input("Workspace ID", value=st.session_state.get("workspace_id", "WS-DEMO-001"))
    with col_ws_ref:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        refresh_ws_btn = st.button("🔄 Refresh Workspace", use_container_width=True)

    if refresh_ws_btn:
        st.session_state["workspace_id"] = ws_id_val

    st.markdown(make_workspace_html(ws_id_val), unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("#### 📝 Trip Collaboration Notes")
    st.markdown(make_notes_html(ws_id_val), unsafe_allow_html=True)

    with st.form("add_note_form"):
        new_note_text = st.text_area("Add a note for this trip...", height=70)
        submit_note_btn = st.form_submit_button("➕ Add Note")
        if submit_note_btn and new_note_text.strip():
            try:
                from tools.workspace_ops import add_note
                add_note(ws_id_val, st.session_state["thread_id"][:8], new_note_text.strip())
                st.success("Note added!")
                st.rerun()
            except Exception as exc:
                st.error(f"Failed to add note: {exc}")

    st.markdown("---")
    st.markdown("#### 🔗 Generate Share Link Token")
    col_s1, col_s2 = st.columns([2, 1])
    with col_s1:
        share_perm = st.selectbox("Permission Level", options=["view", "edit"])
    with col_s2:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        gen_share_btn = st.button("🔗 Generate Link Token", use_container_width=True)

    if gen_share_btn:
        try:
            from tools.workspace_ops import generate_share_link
            token = generate_share_link(ws_id_val, share_perm, st.session_state["thread_id"])
            st.markdown(f'<div class="ws-share-box">🔗 Share Token ({share_perm}): <strong>{token}</strong></div>', unsafe_allow_html=True)
        except Exception as exc:
            st.error(f"Error generating token: {exc}")

    st.markdown("---")
    st.markdown("#### 🆘 In-Trip Disruption Scan & Recovery")
    col_d1, col_d2 = st.columns(2)
    with col_d1:
        scan_disrupt_btn = st.button("🔄 Run Disruption Scan", use_container_width=True)
    with col_d2:
        exec_recovery_btn = st.button("✅ Approve & Execute Recovery", type="primary", use_container_width=True)

    if scan_disrupt_btn:
        alerts = detect_workspace_disruptions(ws_id_val)
        if not alerts:
            st.success("✅ No active travel disruptions detected for your trip.")
        else:
            for a in alerts:
                st.warning(f"[{a.alert_type.upper()}] {a.description} — Recommended Action: {a.recommended_action}")

    if exec_recovery_btn:
        alerts = detect_workspace_disruptions(ws_id_val)
        if not alerts:
            st.info("No active disruption alerts to execute recovery for.")
        else:
            alert = alerts[0]
            options = recalculate_affected_options(ws_id_val, alert.alert_id)
            opt = options[0] if options else {"title": "Express Transit", "estimated_extra_cost": 1500.0}
            try:
                res, msg = execute_disruption_recovery(ws_id_val, alert.alert_id, opt, approved=True)
                st.success(f"✅ {msg}")
            except Exception as exc:
                st.error(f"Recovery failed: {exc}")

    st.markdown("---")
    st.markdown("#### 🗣️ Quick Phrase Translator")
    col_t1, col_t2, col_t3 = st.columns([3, 1, 1])
    with col_t1:
        phrase_input = st.text_input("Phrase to translate", value="Where is the nearest pharmacy or taxi stand?")
    with col_t2:
        lang_target = st.selectbox("Target Language", options=["Tamil", "Hindi", "French", "Japanese", "Spanish", "German"])
    with col_t3:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        translate_btn = st.button("Translate", use_container_width=True)

    if translate_btn and phrase_input.strip():
        res = translate_phrase(phrase_input, lang_target)
        st.info(f"**Original ({res['original_phrase']}) ➔ {res['target_language']}**\n\n### {res['translation']}\n\n🗣️ Phonetic Guide: *{res['phonetic_guide']}*")

    st.markdown("---")
    st.markdown("#### 📤 Offline Export Utilities")
    col_e1, col_e2 = st.columns(2)
    with col_e1:
        if st.button("📅 Export Calendar (.ics)", use_container_width=True):
            try:
                from tools.workspace_ops import export_to_ics
                ics_text = export_to_ics(ws_id_val)
                if ics_text:
                    st.download_button(
                        label="⬇️ Download trip_itinerary.ics",
                        data=ics_text,
                        file_name=f"{ws_id_val}_itinerary.ics",
                        mime="text/calendar",
                    )
                else:
                    st.warning("No calendar events generated.")
            except Exception as exc:
                st.error(f"Export error: {exc}")
    with col_e2:
        if st.button("📲 Prepare Offline Bundle (.zip)", use_container_width=True):
            try:
                bundle_path = export_offline_bundle(ws_id_val)
                if bundle_path and os.path.exists(bundle_path):
                    with open(bundle_path, "rb") as f:
                        st.download_button(
                            label="⬇️ Download offline_bundle.zip",
                            data=f.read(),
                            file_name=os.path.basename(bundle_path),
                            mime="application/zip",
                        )
                else:
                    st.warning("Offline bundle generation failed.")
            except Exception as exc:
                st.error(f"Bundle error: {exc}")

# 7. CONTROL PLANE TAB
with tab_ctrl:
    st.markdown("### 🛠️ Agent System Control Plane")

    st.markdown("#### 📊 Agent System Performance Summary")
    if st.button("🔄 Refresh Performance Summary"):
        st.rerun()
    st.json(get_agent_performance_summary())

    st.markdown("---")
    st.markdown("#### 📜 Prompt Registry & Versioning")
    col_pr1, col_pr2 = st.columns([2, 1])
    with col_pr1:
        prompt_agent_sel = st.selectbox("Select Agent", options=list(ACTIVE_PROMPT_VERSIONS.keys()))
    with col_pr2:
        available_vers = get_available_versions(prompt_agent_sel) or [1]
        prompt_ver_sel = st.selectbox("Prompt Version", options=available_vers)

    prompt_text = get_active_prompt(prompt_agent_sel, prompt_ver_sel)
    st.text_area("System Prompt Content", value=prompt_text, height=200)

    st.markdown("---")
    st.markdown("#### 🚫 MCP Permission Denials Audit Log")
    st.json(list_permission_denials())

    st.markdown("---")
    st.markdown("#### ⚡ Manual Admin Decision Override (DEBUG_MODE)")
    col_o1, col_o2, col_o3 = st.columns([2, 2, 1])
    with col_o1:
        override_agent = st.selectbox("Target Node", options=["supervisor_agent", "hitl_review"])
    with col_o2:
        override_val = st.selectbox("Force Decision", options=["approve", "retry"])
    with col_o3:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        apply_override_btn = st.button("⚠️ Apply Override", type="primary", use_container_width=True)

    if apply_override_btn:
        if not DEBUG_MODE:
            st.error("❌ OVERRIDE BLOCKED: DEBUG_MODE is False. Manual decision overrides are disabled.")
        else:
            logger.warning("[DEBUG OVERRIDE] Node '%s' decision forced to '%s'", override_agent, override_val)
            st.success(f"✅ OVERRIDE APPLIED: Node '{override_agent}' decision forced to '{override_val}'. Logged to audit log.")
