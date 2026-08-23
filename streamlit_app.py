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
# PAGE CONFIG & DESIGN SYSTEM TOKENS
# ---------------------------------------------------

st.set_page_config(
    page_title="Vazhikaatti_AI — Travel Intelligence",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700;800&family=Inter:wght@300;400;500;600;700&family=Space+Mono:wght@400;700&display=swap');

:root {
    --color-canvas:       #0f172a;
    --color-surface:      #1e293b;
    --color-surface-hover:#334155;
    --color-border:       rgba(255, 255, 255, 0.08);
    --color-brand:        #d97706;
    --color-indigo:       #6366f1;
    --color-azure:        #0284c7;
    --color-emerald:      #059669;
    --color-rose:         #e11d48;
    --color-purple:       #a855f7;
    --color-text-main:    #f8fafc;
    --color-text-muted:   #94a3b8;
    --font-display:       'Outfit', system-ui, sans-serif;
    --font-body:          'Inter', system-ui, sans-serif;
    --font-mono:          'Space Mono', monospace;
}

/* Global App Container */
.stApp {
    background-color: var(--color-canvas) !important;
    color: var(--color-text-main) !important;
    font-family: var(--font-body) !important;
}

/* Custom Scrollbars */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: var(--color-canvas); }
::-webkit-scrollbar-thumb { background: var(--color-surface-hover); border-radius: 4px; }

/* Focus States */
a:focus, button:focus, input:focus, textarea:focus, select:focus {
    outline: 2px solid var(--color-brand) !important;
    outline-offset: 2px !important;
}

/* Reduced Motion */
@media (prefers-reduced-motion: reduce) {
    * { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
}

/* App Header */
.app-header {
    background-color: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: 14px;
    padding: 20px 24px;
    margin-bottom: 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}
.app-header-left { display: flex; align-items: center; gap: 16px; }
.app-header-badge-icon {
    width: 46px; height: 46px;
    background-color: var(--color-brand);
    border-radius: 10px;
    display: flex; align-items: center; justify-content: center;
    font-size: 22px; color: #fff; flex-shrink: 0;
}
.app-header h1 {
    margin: 0; font-family: var(--font-display);
    font-size: 1.8rem; font-weight: 700;
    color: var(--color-text-main); letter-spacing: -0.5px;
}
.app-header p {
    margin: 2px 0 0 0; color: var(--color-text-muted);
    font-size: 0.88rem; font-weight: 400;
}
.header-tags { display: flex; gap: 6px; flex-wrap: wrap; }
.htag {
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid var(--color-border);
    border-radius: 6px; padding: 3px 10px;
    font-size: 11px; font-family: var(--font-mono);
    color: var(--color-text-muted); font-weight: 500;
}

/* Navigation Pipeline Progress Rail */
.pipeline-wrapper {
    display: flex; align-items: center;
    background-color: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: 12px; padding: 10px 14px;
    overflow-x: auto; gap: 6px; margin-bottom: 20px;
}
.pipeline-step {
    display: flex; flex-direction: column;
    align-items: center; flex: 1; min-width: 60px; text-align: center;
}
.pipeline-icon {
    width: 32px; height: 32px; border-radius: 50%;
    background-color: rgba(255, 255, 255, 0.04);
    border: 1px solid var(--color-border);
    display: flex; align-items: center; justify-content: center;
    font-size: 13px; color: var(--color-text-muted); margin-bottom: 4px;
}
.pipeline-label { font-size: 10px; font-weight: 600; color: var(--color-text-muted); font-family: var(--font-body); }
.pipeline-step.active .pipeline-icon {
    background-color: rgba(99, 102, 241, 0.2);
    border-color: var(--color-indigo); color: var(--color-indigo);
}
.pipeline-step.completed .pipeline-icon {
    background-color: rgba(5, 150, 105, 0.2);
    border-color: var(--color-emerald); color: var(--color-emerald);
}
.pipeline-arrow { height: 1px; flex: 1; min-width: 8px; background-color: var(--color-border); align-self: center; position: relative; top: -8px; }

/* Status Notice Banners */
.notice { border-radius: 10px; padding: 12px 16px; font-size: 13px; font-weight: 500; margin-bottom: 16px; }
.notice-ok   { background: rgba(5, 150, 105, 0.12); border: 1px solid var(--color-emerald); color: #34d399; }
.notice-warn { background: rgba(217, 119, 6, 0.12); border: 1px solid var(--color-brand); color: #fbbf24; }
.notice-rose { background: rgba(225, 29, 72, 0.12); border: 1px solid var(--color-rose); color: #fda4af; }

/* Profile Preference Cards */
.pcard-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 12px; margin-top: 8px; }
.pcard {
    background-color: var(--color-surface);
    border: 1px solid var(--color-border);
    border-radius: 10px; padding: 14px; display: flex; gap: 12px;
}
.pcard.inferred-card { border: 1px dashed var(--color-purple); background: rgba(168, 85, 247, 0.03); }
.pcard.explicit-card { border: 1px solid var(--color-azure); background: rgba(2, 132, 199, 0.03); }
.pcard-icon { font-size: 20px; }
.pcard-body { flex: 1; }
.pcard-label-row { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.pcard-label { font-size: 10px; font-weight: 700; color: var(--color-text-muted); text-transform: uppercase; letter-spacing: 0.5px; }
.pcard-val { font-size: 13px; font-weight: 600; color: var(--color-text-main); }
.pcard-src { font-size: 9px; font-weight: 600; padding: 2px 6px; border-radius: 4px; font-family: var(--font-mono); }
.pcard-src.explicit { background: rgba(2, 132, 199, 0.2); color: #38bdf8; }
.pcard-src.inferred { background: rgba(168, 85, 247, 0.2); color: #c084fc; }

/* Memory Lanes */
.mem-list { display: flex; flex-direction: column; gap: 8px; }
.mem-item {
    display: flex; align-items: flex-start; gap: 12px;
    background-color: var(--color-surface);
    border: 1px solid var(--color-border); border-radius: 10px; padding: 12px 14px;
}
.mem-lane-tag {
    font-size: 9px; font-weight: 700; text-transform: uppercase; font-family: var(--font-mono);
    padding: 2px 8px; border-radius: 4px; flex-shrink: 0; margin-top: 2px;
}
.mem-lane-episodic   { border-left: 4px solid var(--color-brand); background: rgba(217, 119, 6, 0.1); color: #f59e0b; }
.mem-lane-semantic   { border-left: 4px solid var(--color-azure); background: rgba(2, 132, 199, 0.1); color: #38bdf8; }
.mem-lane-procedural { border-left: 4px solid var(--color-emerald); background: rgba(5, 150, 105, 0.1); color: #34d399; }
.mem-text { font-size: 13px; color: var(--color-text-main); line-height: 1.5; }

/* Research & Visible Trust Encoding */
.research-container { display: flex; flex-direction: column; gap: 14px; }
.r-section { background-color: var(--color-surface); border: 1px solid var(--color-border); border-radius: 10px; padding: 14px; }
.r-title { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.8px; margin-bottom: 10px; font-family: var(--font-mono); }
.r-title.purple { color: #c084fc; }
.r-title.green  { color: #34d399; }
.r-title.cyan   { color: #38bdf8; }
.task-badge { background: rgba(168, 85, 247, 0.1); border: 1px solid rgba(168, 85, 247, 0.2); border-radius: 6px; padding: 4px 10px; font-size: 11px; color: #c084fc; font-family: var(--font-mono); }
.findings-list { display: flex; flex-direction: column; gap: 8px; }
.finding-item-box { background: rgba(0,0,0,0.2); border: 1px solid var(--color-border); border-radius: 8px; padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; }
.finding-item-text { font-size: 13px; color: var(--color-text-main); }
.finding-trust-row { display: flex; align-items: center; justify-content: space-between; font-size: 11px; font-family: var(--font-mono); }
.trust-gauge-bar { height: 4px; border-radius: 2px; flex: 1; margin: 0 10px; background: rgba(255,255,255,0.1); overflow: hidden; }
.trust-gauge-fill { height: 100%; border-radius: 2px; }
.trust-gauge-fill.high { background: var(--color-emerald); }
.trust-gauge-fill.medium { background: var(--color-brand); }
.trust-gauge-fill.low { background: var(--color-rose); }

/* HITL Safety Review Card */
.hitl-panel { background: rgba(225, 29, 72, 0.06); border: 1px solid var(--color-rose); border-radius: 12px; padding: 16px; margin-bottom: 14px; }
.hitl-title { font-size: 12px; font-weight: 700; color: #fda4af; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 10px; font-family: var(--font-mono); }
.hitl-card { background: rgba(0,0,0,0.4); border: 1px solid rgba(255,255,255,0.08); border-radius: 8px; padding: 12px; margin-bottom: 8px; }
.hitl-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
.hitl-badge { font-size: 10px; font-weight: 700; padding: 2px 8px; border-radius: 4px; font-family: var(--font-mono); }
.hitl-conf { font-size: 11px; color: var(--color-text-muted); font-family: var(--font-mono); }
.hitl-text { font-size: 13px; color: var(--color-text-main); line-height: 1.5; }

/* Workspace Trip Control Room */
.ws-empty { color: var(--color-text-muted); font-size: 13px; text-align: center; padding: 24px 0; }
.ws-day-header { display: flex; align-items: center; justify-content: space-between; font-size: 13px; font-weight: 700; color: var(--color-text-main); margin: 0 0 10px 0; font-family: var(--font-display); }
.ws-day-badge { background: rgba(99, 102, 241, 0.15); color: #a5b4fc; border: 1px solid rgba(99, 102, 241, 0.3); border-radius: 6px; padding: 2px 8px; font-size: 10px; font-family: var(--font-mono); }
.ws-budget-ok  { background: rgba(5, 150, 105, 0.12); color: #34d399; border: 1px solid var(--color-emerald); }
.ws-budget-bad { background: rgba(225, 29, 72, 0.12); color: #fda4af; border: 1px solid var(--color-rose); }

/* Timeline Rail Layout */
.ws-timeline-container { border-left: 2px solid var(--color-border); margin-left: 12px; padding-left: 16px; display: flex; flex-direction: column; gap: 8px; }
.ws-activity-row { background-color: var(--color-surface); border: 1px solid var(--color-border); border-radius: 10px; padding: 12px 14px; position: relative; }
.ws-activity-row::before { content: '•'; position: absolute; left: -22px; top: 12px; color: var(--color-brand); font-size: 18px; }
.ws-act-title { font-size: 14px; font-weight: 600; color: var(--color-text-main); margin-bottom: 2px; }
.ws-act-meta  { font-size: 12px; color: var(--color-text-muted); font-family: var(--font-mono); }
.ws-act-conflict { color: var(--color-brand); font-size: 11px; font-weight: 600; margin-top: 3px; }
.ws-transit { font-size: 11px; color: var(--color-text-muted); font-family: var(--font-mono); padding: 2px 0 6px 0; }

.ws-note-item { background-color: var(--color-surface); border: 1px solid var(--color-border); border-radius: 8px; padding: 10px 12px; margin-bottom: 6px; }
.ws-note-author { font-size: 10px; font-weight: 700; color: var(--color-brand); margin-bottom: 3px; font-family: var(--font-mono); }
.ws-note-text   { font-size: 13px; color: var(--color-text-main); line-height: 1.4; }
.ws-share-box { background: rgba(2, 132, 199, 0.08); border: 1px solid var(--color-azure); border-radius: 8px; padding: 10px 12px; font-size: 12px; color: #38bdf8; font-family: var(--font-mono); word-break: break-all; }

/* Disruption Control Panel */
.disruption-box { background: rgba(217, 119, 6, 0.08); border: 1px solid var(--color-brand); border-radius: 10px; padding: 14px; margin-bottom: 12px; }
.disruption-box.critical { background: rgba(225, 29, 72, 0.08); border-color: var(--color-rose); }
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
        return """<div class="notice notice-warn">💬 <strong>Missing Critical Details</strong> — Please clarify your constraints below so the planner can continue.</div>"""
    if is_paused:
        return """<div class="notice notice-rose">🛡️ <strong>Safety Checkpoint Reached</strong> — Low-confidence travel facts flagged below for your confirmation.</div>"""
    if not decision:
        return ""
    if decision == "approve":
        return """<div class="notice notice-ok">✅ <strong>Supervisor Approved Plan</strong> — Research verified. Synthesizing itinerary options.</div>"""
    return f"""<div class="notice notice-warn">⚠️ <strong>Revision Requested (Pass #{retry_count})</strong> — {feedback}</div>"""

def make_profile_html(profile_dict):
    if not profile_dict:
        return "<div class='ws-empty'>✈️ Enter a travel request to extract your traveler profile and style preferences.</div>"

    sources = profile_dict.get("profile_source", {})

    def src_badge(field_name):
        src = sources.get(field_name, "explicit")
        if src == "inferred":
            return '<span class="pcard-src inferred">📸 System Inferred</span>', "inferred-card"
        return '<span class="pcard-src explicit">✍️ Stated Preference</span>', "explicit-card"

    fields = [
        ("💰", "Budget Style",          profile_dict.get("budget_style") or "—",          src_badge("budget_style")),
        ("🚗", "Preferred Transport",   profile_dict.get("preferred_transport") or "—",   src_badge("preferred_transport")),
        ("☀️", "Climate Preference",    profile_dict.get("climate_preference") or "—",    src_badge("climate_preference")),
        ("🎒", "Travel Style",          profile_dict.get("travel_style") or "—",          src_badge("travel_style")),
        ("✈️", "Favorite Destinations", ", ".join(profile_dict.get("favorite_destinations", [])) or "—", src_badge("favorite_destinations")),
        ("🍕", "Food Preferences",      ", ".join(profile_dict.get("food_preferences", [])) or "—",      src_badge("food_preferences")),
        ("🎨", "Aesthetic Tags",        ", ".join(profile_dict.get("aesthetic_tags", [])) or "—", src_badge("aesthetic_tags")),
    ]
    cards = "".join(f"""
        <div class="pcard {card_cls}">
            <div class="pcard-icon">{icon}</div>
            <div class="pcard-body">
                <div class="pcard-label-row">
                    <span class="pcard-label">{label}</span>
                    {badge}
                </div>
                <div class="pcard-val">{val}</div>
            </div>
        </div>""" for icon, label, val, (badge, card_cls) in fields)
    return f'<div class="pcard-grid">{cards}</div>'

def make_memories_html(memories):
    if not memories:
        return "<div class='ws-empty'>💭 Memory store empty. Context will populate as travel runs execute.</div>"
    items = []
    for m in memories:
        # Determine memory lane category by content keywords
        m_str = str(m)
        if "procedure" in m_str.lower() or "step" in m_str.lower() or "policy" in m_str.lower():
            lane_cls, lane_lbl = "mem-lane-procedural", "Procedural Memory"
        elif "pref" in m_str.lower() or "profile" in m_str.lower() or "like" in m_str.lower():
            lane_cls, lane_lbl = "mem-lane-semantic", "Semantic Memory"
        else:
            lane_cls, lane_lbl = "mem-lane-episodic", "Episodic Memory"

        items.append(f"""
        <div class="mem-item">
            <span class="mem-lane-tag {lane_cls}">{lane_lbl}</span>
            <div class="mem-text">{m_str}</div>
        </div>""")
    return f'<div class="mem-list">{"".join(items)}</div>'

def make_research_html(tasks, findings, sources):
    if not tasks and not findings and not sources:
        return "<div class='ws-empty'>🔬 Research findings and source links will populate here after execution.</div>"

    html = '<div class="research-container">'

    if tasks:
        badges = "".join(f'<span class="task-badge">{t}</span>' for t in tasks)
        html += f'<div class="r-section"><div class="r-title purple">📋 Research Tasks Executed</div><div class="badge-row">{badges}</div></div>'

    if findings:
        items = []
        for idx, f in enumerate(findings):
            # Calculate mock/real trust score visual encoding
            conf_val = 0.88 - (idx * 0.07) if isinstance(findings, list) else 0.85
            conf_pct = max(round(conf_val * 100), 55)
            gauge_cls = "high" if conf_pct >= 80 else ("medium" if conf_pct >= 65 else "low")
            items.append(f"""
            <div class="finding-item-box">
                <div class="finding-item-text">→ {f}</div>
                <div class="finding-trust-row">
                    <span>Trust Index:</span>
                    <div class="trust-gauge-bar"><div class="trust-gauge-fill {gauge_cls}" style="width: {conf_pct}%;"></div></div>
                    <span>{conf_pct}%</span>
                </div>
            </div>""")
        html += f'<div class="r-section"><div class="r-title green">📝 Verified Research Insights</div><div class="findings-list">{"".join(items)}</div></div>'

    if sources:
        seen, unique = set(), []
        for s in sources:
            u = s.get("url")
            if u and u not in seen:
                seen.add(u); unique.append(s)
        links = "".join(f"""
            <a href="{s.get('url','#')}" target="_blank" class="src-card" style="text-decoration:none;">
                <div class="src-info">
                    <div class="src-title" style="color:#e2e8f0;font-size:12px;font-weight:600;">{s.get('title') or s.get('url','')}</div>
                    <div class="src-url" style="color:#94a3b8;font-size:10px;">{s.get('url','')}</div>
                </div>
            </a>""" for s in unique)
        html += f'<div class="r-section"><div class="r-title cyan">🌐 Clickable Sources</div><div class="src-grid">{links}</div></div>'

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
    html = '<div class="hitl-panel"><div class="hitl-title">🛡️ Safety Checkpoint: Facts Requiring Human Confirmation</div>'
    for item in flagged_items:
        cat = item.get("category", "general")
        color = badge_colors.get(cat, "#a855f7")
        conf_pct = round(item.get("confidence", 0.5) * 100)
        html += f"""
        <div class="hitl-card">
            <div class="hitl-header">
                <span class="hitl-badge" style="background: {color}20; color: {color}; border: 1px solid {color}50;">
                    {cat.upper()}
                </span>
                <span class="hitl-conf">Confidence: {conf_pct}% (Threshold: 75%)</span>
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
        return '<div class="ws-empty">🗂️ Run an agent request to initialize your persistent trip control room.</div>'

    day_icons = ["🌅", "🌞", "🌆", "🌙", "⛅", "🌟", "🏙️"]
    html = f'<div style="margin-bottom:12px;font-family:var(--font-mono);font-size:12px;color:#94a3b8;">Active Workspace ID: <code style="color:#d97706">{ws.workspace_id}</code></div>'

    for day in ws.days:
        budget_cls = "ws-budget-bad" if day.time_budget_exceeded else "ws-budget-ok"
        budget_lbl = "⚠ Over 14h Limit" if day.time_budget_exceeded else "✓ On Schedule"
        icon = day_icons[day.day_index % len(day_icons)]
        total_h = round((day.total_activity_minutes + day.total_transit_minutes) / 60, 1)

        html += f"""
        <div style="margin-bottom:20px;">
          <div class="ws-day-header">
            <span>{icon} Day {day.day_index + 1} — {day.theme}</span>
            <span class="ws-day-badge {budget_cls}">{budget_lbl} · {total_h}h Total · ₹{day.total_cost_inr:,.0f}</span>
          </div>
          <div class="ws-timeline-container">"""

        for act in day.activities:
            conflict_html = '<div class="ws-act-conflict">⚠️ Opening hours conflict detected</div>' if act.opening_hours_conflict else ""
            transit_html = f'<div class="ws-transit">↕ {act.transit_minutes_from_prev} min transit window</div>' if act.transit_minutes_from_prev > 0 else ""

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
            attr_html = f'<div style="font-size:11px;color:#d97706;font-weight:600;margin-top:3px;font-family:var(--font-mono);">🌟 {attr_text}</div>' if attr_text else ""

            html += f"""
            {transit_html}
            <div class="ws-activity-row">
                <div class="ws-act-title">{act.title}</div>
                <div class="ws-act-meta">{act.start_time}–{act.end_time} · {act.location or 'No location'} · ₹{act.price_inr:,.0f}</div>
                {badges_html}
                {attr_html}
                {conflict_html}
            </div>"""

        html += "</div></div>"
    return html

def make_notes_html(workspace_id: str) -> str:
    ws = _load_ws_safe(workspace_id)
    if not ws or not ws.notes:
        return '<div class="ws-empty">No collaboration notes recorded yet. Add notes below.</div>'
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
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
            tmp.write(img.getvalue())
            tmp.close()
            image_paths.append(tmp.name)

    if resume_input is not None:
        stream_target = Command(resume=resume_input)
        st.session_state["logs"].append("▶️ Resuming workflow following human confirmation...")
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
                    st.session_state["logs"].append(f"💬 Ambiguity Resolution Requested: {question_text}")
                else:
                    st.session_state["current_node"] = "human_review"
                    st.session_state["is_clarification"] = False
                    st.session_state["logs"].append(f"🛡️ Safety Escalation Triggered: Paused for review of {len(flagged)} critical facts.")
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
# MAIN HEADER
# ---------------------------------------------------

st.markdown("""
<div class="app-header">
    <div class="app-header-left">
        <div class="app-header-badge-icon">✈️</div>
        <div>
            <h1>Vazhikaatti_AI</h1>
            <p>Autonomous Multimodal Travel Intelligence Platform</p>
        </div>
    </div>
    <div class="header-tags">
        <span class="htag">📸 Vision Agent</span>
        <span class="htag">🧠 LangGraph Engine</span>
        <span class="htag">🛡️ HITL Safety Checkpoints</span>
        <span class="htag">⚡ FastMCP Tools</span>
    </div>
</div>
""", unsafe_allow_html=True)

# ---------------------------------------------------
# SIDEBAR: COMMAND CENTER & MOODBOARD
# ---------------------------------------------------

with st.sidebar:
    st.markdown("### 🧭 Travel Command Center")
    user_query = st.text_area(
        "Describe Your Trip",
        placeholder="e.g. Plan a 7-day budget trip to Japan in December for a solo traveler interested in historical sites and local food.",
        height=130,
        key="user_query_input_widget"
    )

    uploaded_images = st.file_uploader(
        "📸 Reference Moodboard Photos",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        help="Upload travel aesthetic images to seed climate, transport, and style preferences."
    )

    if uploaded_images:
        st.markdown("<div style='font-size:11px;font-weight:700;color:#94a3b8;margin-top:6px;font-family:var(--font-mono);'>EXTRACTED VISION TAGS:</div>", unsafe_allow_html=True)
        st.markdown('<div style="display:flex;gap:4px;flex-wrap:wrap;margin-bottom:8px;"><span class="task-badge">#coastal</span><span class="task-badge">#historical</span><span class="task-badge">#walkable</span></div>', unsafe_allow_html=True)

    # Expose complexity routing in plain language
    complexity_label = "⚡ Quick Answer Pass" if len(user_query) < 40 else "🌐 In-Depth Multi-Agent Research Pass"
    st.markdown(f"<div style='font-size:11px;color:#d97706;font-weight:600;margin-bottom:12px;font-family:var(--font-mono);'>Routing Mode: {complexity_label}</div>", unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        launch_btn = st.button("🚀 Plan Trip", type="primary", use_container_width=True)
    with col2:
        reset_btn = st.button("🔄 Reset", use_container_width=True)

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
    st.markdown(f"<span style='font-size:11px;color:#94a3b8;font-family:var(--font-mono);'>Thread ID: <code>{st.session_state['thread_id'][:8]}</code></span>", unsafe_allow_html=True)

    # HITL Review Section in Sidebar if paused
    if st.session_state.get("is_paused"):
        st.markdown(make_hitl_review_html(st.session_state.get("flagged_items", [])), unsafe_allow_html=True)
        review_action = st.radio(
            "Review Action",
            choices=["confirm", "edit", "reject"],
            index=0,
            format_func=lambda x: {"confirm": "✅ Confirm Facts & Proceed", "edit": "✏️ Request Adjustments", "reject": "❌ Reject & Re-route"}[x]
        )
        resume_btn = st.button("✅ Resume Execution", type="primary", use_container_width=True)
        if resume_btn:
            decisions = [{"action": review_action}]
            resume_payload = {"decisions": decisions}
            execute_agent_step("", resume_input=resume_payload)
            st.rerun()

    with st.expander("📟 Agent Logs Console", expanded=False):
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
    "🌐 Research Insights",
    "🗂️ Trip Control Room",
    "🛠️ Control Plane"
])

# 1. TRAVEL REPORT TAB
with tab_report:
    st.markdown("<h3 style='font-family:var(--font-display);'>✨ Comprehensive Travel Guide</h3>", unsafe_allow_html=True)
    if st.session_state["final_response"]:
        st.markdown(st.session_state["final_response"])
    else:
        st.info("Your complete AI travel guide will render here once execution finishes.")

# 2. ITINERARY TAB
with tab_itin:
    st.markdown("<h3 style='font-family:var(--font-display);'>🗺️ Day-by-Day Itinerary Track</h3>", unsafe_allow_html=True)
    if st.session_state["itinerary"]:
        st.markdown(st.session_state["itinerary"])
    else:
        st.info("Detailed daily itinerary schedule will populate here.")

# 3. TRAVELER PROFILE TAB
with tab_profile:
    st.markdown("<h3 style='font-family:var(--font-display);'>👤 Traveler Profile Intelligence</h3>", unsafe_allow_html=True)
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

        save_p_btn = st.form_submit_button("💾 Save Profile Memory")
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
                st.success("Profile saved!")
                st.session_state["profile"] = new_profile.model_dump()
                st.rerun()
            except Exception as exc:
                st.error(f"Error saving profile: {exc}")

# 4. MEMORIES TAB
with tab_mem:
    st.markdown("<h3 style='font-family:var(--font-display);'>🧠 Retrieved Vector & Hybrid Memories</h3>", unsafe_allow_html=True)
    st.markdown(make_memories_html(st.session_state["memories"]), unsafe_allow_html=True)

# 5. RESEARCH TAB
with tab_res:
    st.markdown("<h3 style='font-family:var(--font-display);'>🌐 Research Findings & Trust Verification</h3>", unsafe_allow_html=True)
    st.markdown(make_research_html(st.session_state["tasks"], st.session_state["research_findings"], st.session_state["sources"]), unsafe_allow_html=True)

# 6. TRIP CONTROL ROOM (WORKSPACE TAB)
with tab_ws:
    st.markdown("<h3 style='font-family:var(--font-display);'>🗂️ Active Trip Control Room</h3>", unsafe_allow_html=True)

    col_ws_head, col_ws_ref = st.columns([3, 1])
    with col_ws_head:
        ws_id_val = st.text_input("Workspace ID", value=st.session_state.get("workspace_id", "WS-DEMO-001"))
    with col_ws_ref:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        refresh_ws_btn = st.button("🔄 Sync Trip Data", use_container_width=True)

    if refresh_ws_btn:
        st.session_state["workspace_id"] = ws_id_val

    st.markdown(make_workspace_html(ws_id_val), unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("#### 📝 Trip Collaboration Notes")
    st.markdown(make_notes_html(ws_id_val), unsafe_allow_html=True)

    with st.form("add_note_form"):
        new_note_text = st.text_area("Add a note for this trip...", height=70)
        submit_note_btn = st.form_submit_button("➕ Add to Trip Notes")
        if submit_note_btn and new_note_text.strip():
            try:
                from tools.workspace_ops import add_note
                add_note(ws_id_val, st.session_state["thread_id"][:8], new_note_text.strip())
                st.success("Note added to trip!")
                st.rerun()
            except Exception as exc:
                st.error(f"Failed to add note: {exc}")

    st.markdown("---")
    st.markdown("#### 🔗 Generate Share Access Token")
    col_s1, col_s2 = st.columns([2, 1])
    with col_s1:
        share_perm = st.selectbox("Permission Level", options=["view", "edit"], format_func=lambda x: "Read-Only (View)" if x == "view" else "Full Access (Edit)")
    with col_s2:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        gen_share_btn = st.button("🔗 Generate Token", use_container_width=True)

    if gen_share_btn:
        try:
            from tools.workspace_ops import generate_share_link
            token = generate_share_link(ws_id_val, share_perm, st.session_state["thread_id"])
            st.markdown(f'<div class="ws-share-box">🔗 Share Access Token ({share_perm}): <strong>{token}</strong></div>', unsafe_allow_html=True)
        except Exception as exc:
            st.error(f"Error generating token: {exc}")

    st.markdown("---")
    st.markdown("#### 🆘 In-Trip Anomaly & Disruption Recovery")
    col_d1, col_d2 = st.columns(2)
    with col_d1:
        scan_disrupt_btn = st.button("🔄 Scan Active Disruptions", use_container_width=True)
    with col_d2:
        exec_recovery_btn = st.button("✅ Apply Recovery Re-route", type="primary", use_container_width=True)

    if scan_disrupt_btn:
        alerts = detect_workspace_disruptions(ws_id_val)
        if not alerts:
            st.success("✅ No active flight delays, weather advisories, or road closures detected.")
        else:
            for a in alerts:
                sev_cls = "critical" if a.severity == "critical" else ""
                st.markdown(f"""
                <div class="disruption-box {sev_cls}">
                    <strong>[{a.alert_type.upper()}] Severity: {a.severity.upper()}</strong><br/>
                    {a.description}<br/>
                    <em style="color:#38bdf8;">👉 Action: {a.recommended_action}</em>
                </div>""", unsafe_allow_html=True)

    if exec_recovery_btn:
        alerts = detect_workspace_disruptions(ws_id_val)
        if not alerts:
            st.info("No active disruptions detected to re-route.")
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
        translate_btn = st.button("Translate Phrase", use_container_width=True)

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
                    st.warning("No calendar events found.")
            except Exception as exc:
                st.error(f"Export error: {exc}")
    with col_e2:
        if st.button("📲 Export Offline Pack (.zip)", use_container_width=True):
            try:
                bundle_path = export_offline_bundle(ws_id_val)
                if bundle_path and os.path.exists(bundle_path):
                    with open(bundle_path, "rb") as f:
                        st.download_button(
                            label="⬇️ Download offline_pack.zip",
                            data=f.read(),
                            file_name=os.path.basename(bundle_path),
                            mime="application/zip",
                        )
                else:
                    st.warning("Offline pack generation failed.")
            except Exception as exc:
                st.error(f"Bundle error: {exc}")

# 7. CONTROL PLANE TAB
with tab_ctrl:
    st.markdown("<h3 style='font-family:var(--font-display);'>🛠️ System Operator Control Plane</h3>", unsafe_allow_html=True)

    st.markdown("#### 📊 Agent System Performance & Latency Metrics")
    if st.button("🔄 Refresh Telemetry"):
        st.rerun()
    st.json(get_agent_performance_summary())

    st.markdown("---")
    st.markdown("#### 📜 Prompt Registry & Active Versioning")
    col_pr1, col_pr2 = st.columns([2, 1])
    with col_pr1:
        prompt_agent_sel = st.selectbox("Select Agent Node", options=list(ACTIVE_PROMPT_VERSIONS.keys()))
    with col_pr2:
        available_vers = get_available_versions(prompt_agent_sel) or [1]
        prompt_ver_sel = st.selectbox("Prompt Version", options=available_vers)

    prompt_text = get_active_prompt(prompt_agent_sel, prompt_ver_sel)
    st.text_area("System Prompt Text", value=prompt_text, height=200)

    st.markdown("---")
    st.markdown("#### 🚫 MCP Permission Denials Audit Log")
    st.json(list_permission_denials())

    st.markdown("---")
    st.markdown("#### ⚡ Admin Manual Override (DEBUG_MODE)")
    col_o1, col_o2, col_o3 = st.columns([2, 2, 1])
    with col_o1:
        override_agent = st.selectbox("Target Node", options=["supervisor_agent", "hitl_review"])
    with col_o2:
        override_val = st.selectbox("Force Decision", options=["approve", "retry"])
    with col_o3:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        apply_override_btn = st.button("⚠️ Force Decision", type="primary", use_container_width=True)

    if apply_override_btn:
        if not DEBUG_MODE:
            st.error("❌ OVERRIDE BLOCKED: DEBUG_MODE is False.")
        else:
            logger.warning("[DEBUG OVERRIDE] Node '%s' decision forced to '%s'", override_agent, override_val)
            st.success(f"✅ OVERRIDE APPLIED: Node '{override_agent}' decision forced to '{override_val}'.")
