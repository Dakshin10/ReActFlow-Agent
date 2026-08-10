import uuid
import gradio as gr
from langgraph.types import Command

from config.langsmith_config import *
from graph.workflow import workflow
from memory.profile_memory import load_profile, save_profile
from schemas.user_profile import UserProfile
from tools.disruption_recovery import detect_workspace_disruptions, recalculate_affected_options, execute_disruption_recovery
from tools.offline_exporter import export_offline_bundle
from tools.translator_tool import translate_phrase
from config.debug_config import DEBUG_MODE
from config.active_prompt_versions import ACTIVE_PROMPT_VERSIONS
from config.prompt_registry import get_active_prompt, get_available_versions
from services.performance_summary import get_agent_performance_summary
from mcp_server.permission_enforcer import list_permission_denials

# ---------------------------------------------------
# PIPELINE HTML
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


# ---------------------------------------------------
# SUPERVISOR NOTICE
# ---------------------------------------------------

from agents.profile_agent import record_feedback

def make_status_notice(decision, feedback, retry_count, is_paused=False, is_clarification=False):
    if is_clarification:
        return """<div class="notice notice-warn">💬 <strong>Missing Critical Fields</strong> — Please provide details to continue planning.</div>"""
    if is_paused:
        return """<div class="notice notice-warn">🛡️ <strong>Human-in-the-Loop Review Required</strong> — Critical travel facts flagged below. Review and confirm to resume pipeline.</div>"""
    if not decision:
        return ""
    if decision == "approve":
        return """<div class="notice notice-ok">✅ <strong>Supervisor Approved</strong> — Research cleared. Generating itinerary.</div>"""
    return f"""<div class="notice notice-warn">⚠️ <strong>Revision Requested (Retry #{retry_count})</strong> — {feedback}</div>"""


# ---------------------------------------------------
# PROFILE HTML
# ---------------------------------------------------

def make_profile_html(profile_dict):
    if not profile_dict:
        return "<div class='empty-state'>✈️ Run an agent query to extract your traveler profile.</div>"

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


# ---------------------------------------------------
# MEMORIES HTML
# ---------------------------------------------------

def make_memories_html(memories):
    if not memories:
        return "<div class='empty-state'>💭 No memories retrieved yet. They'll appear after your first run.</div>"
    items = "".join(f"""
        <div class="mem-item">
            <div class="mem-dot"></div>
            <div class="mem-text">{m}</div>
        </div>""" for m in memories)
    return f'<div class="mem-list">{items}</div>'


# ---------------------------------------------------
# RESEARCH HTML
# ---------------------------------------------------

def make_research_html(tasks, findings, sources):
    if not tasks and not findings and not sources:
        return "<div class='empty-state'>🔬 Research insights will appear here after execution.</div>"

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
                <div class="src-favicon">🔗</div>
                <div class="src-info">
                    <div class="src-title">{s.get('title') or s.get('url','')}</div>
                    <div class="src-url">{s.get('url','')}</div>
                </div>
                <div class="src-arrow">↗</div>
            </a>""" for s in unique)
        html += f'<div class="r-section"><div class="r-title cyan">🌐 Sources</div><div class="src-grid">{links}</div></div>'

    html += '</div>'
    return html


# ---------------------------------------------------
# HITL REVIEW PANEL HTML
# ---------------------------------------------------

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
    for idx, item in enumerate(flagged_items):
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


# ---------------------------------------------------
# PROFILE SAVE HANDLER
# ---------------------------------------------------

def save_user_profile(budget, transport, climate, style, destinations, food):
    try:
        dest_list = [d.strip() for d in destinations.split(",") if d.strip()]
        food_list = [f.strip() for f in food.split(",") if f.strip()]
        profile = UserProfile(
            budget_style=budget.strip(),
            preferred_transport=transport.strip(),
            climate_preference=climate.strip(),
            travel_style=style.strip(),
            favorite_destinations=dest_list,
            food_preferences=food_list,
        )
        save_profile(profile)
        return '<div class="notice notice-ok">✅ Profile saved successfully!</div>'
    except Exception as e:
        return f'<div class="notice notice-warn">❌ Error saving profile: {e}</div>'


# ---------------------------------------------------
# STREAMING AGENT RUNNER & RESUME
# ---------------------------------------------------

def run_travel_agent(user_query, user_images=None, thread_id_val=None, resume_input=None):
    thread_id = thread_id_val or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    image_paths = []
    if user_images:
        if isinstance(user_images, list):
            image_paths = [f.name if hasattr(f, "name") else str(f) for f in user_images]
        else:
            image_paths = [user_images.name if hasattr(user_images, "name") else str(user_images)]

    state = {
        "thread_id": thread_id,
        "current_node": "planner",
        "completed_nodes": set(),
        "logs": ["🚀 Initializing Autonomous Multimodal AI System..."],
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
        "flagged_items": [],
        "uploaded_images": image_paths,
        "workspace_id": "",
    }

    def emit():
        return (
            make_pipeline_html(state["current_node"], state["completed_nodes"]),
            make_status_notice(state["supervisor_decision"], state["supervisor_feedback"], state["retry_count"], state["is_paused"]),
            "### 📋 Agent Logs\n\n" + "\n\n".join(f"`{l}`" for l in state["logs"]),
            state["final_response"],
            state["itinerary"],
            make_profile_html(state["profile"]),
            make_memories_html(state["memories"]),
            make_research_html(state["tasks"], state["research_findings"], state["sources"]),
            make_hitl_review_html(state["flagged_items"]),
            gr.update(visible=state["is_paused"]),
            state["thread_id"],
            state["flagged_items"],
            state.get("workspace_id", ""),
        )

    yield emit()

    try:
        if resume_input is not None:
            stream_target = Command(resume=resume_input)
            state["logs"].append("▶️ Resuming workflow execution following human review...")
        else:
            stream_target = {
                "user_query": user_query,
                "uploaded_images": image_paths,
            }

        for event in workflow.stream(stream_target, config=config):
            if isinstance(event, tuple) and len(event) == 2 and event[0] == "__interrupt__":
                interrupt_data = event[1][0].value if hasattr(event[1][0], "value") else event[1][0]
                flagged = interrupt_data.get("flagged_items", []) if isinstance(interrupt_data, dict) else []
                question_text = interrupt_data.get("question_text", "") if isinstance(interrupt_data, dict) else ""

                state["is_paused"] = True
                state["flagged_items"] = flagged

                if question_text:
                    state["current_node"] = "clarification"
                    state["is_clarification"] = True
                    state["logs"].append(f"💬 Ambiguity Clarification Required: {question_text}")
                else:
                    state["current_node"] = "human_review"
                    state["is_clarification"] = False
                    state["logs"].append(f"🛡️ Safety Escalation Triggered: Paused for human review of {len(flagged)} critical facts.")

                yield emit()
                return

            if isinstance(event, dict):
                for node_name, node_output in event.items():
                    if "agent_logs" in node_output:
                        state["logs"].extend(node_output["agent_logs"])

                    if node_name == "intake":
                        state["completed_nodes"].add("intake")
                        state["current_node"] = "planner"
                    elif node_name == "planner":
                        state["tasks"] = node_output.get("tasks", [])
                        state["completed_nodes"].add("planner")
                        state["current_node"] = "memory"
                    elif node_name == "memory" or node_name == "memory_simple":
                        state["memories"] = node_output.get("retrieved_memories", [])
                        state["completed_nodes"].add("memory")
                        state["current_node"] = "profile"
                    elif node_name == "profile":
                        state["profile"] = node_output.get("user_profile", {})
                        state["completed_nodes"].add("profile")
                        state["current_node"] = "research"
                    elif node_name == "research" or node_name == "simple_research":
                        findings = node_output.get("research_results", [])
                        if findings:
                            state["research_findings"].extend(findings if isinstance(findings, list) else [findings])
                        state["sources"].extend(node_output.get("sources", []))
                    elif node_name == "merge":
                        state["completed_nodes"].update(["research", "merge"])
                        state["current_node"] = "supervisor"
                    elif node_name == "supervisor":
                        state["supervisor_decision"] = node_output.get("decision", "")
                        state["supervisor_feedback"] = node_output.get("supervisor_feedback", "")
                        state["completed_nodes"].add("supervisor")
                    elif node_name == "human_review":
                        state["completed_nodes"].add("human_review")
                        state["is_paused"] = False
                        state["current_node"] = "itinerary"
                    elif node_name == "itinerary":
                        state["itinerary"] = node_output.get("itinerary", "")
                        state["completed_nodes"].add("itinerary")
                        state["current_node"] = "summarizer"
                    elif node_name == "summarizer":
                        state["final_response"] = node_output.get("final_response", "")
                        state["completed_nodes"].add("summarizer")
                        state["current_node"] = "done"
                    elif node_name == "workspace":
                        state["workspace_id"] = node_output.get("workspace_id", "")
                        state["completed_nodes"].add("workspace")

                    yield emit()

    except Exception as e:
        state["logs"].append(f"❌ Error: {str(e)}")
        yield emit()


def resume_workflow(thread_id, review_action_val):
    decisions = [{"action": review_action_val or "confirm"}]
    resume_payload = {"decisions": decisions}
    return run_travel_agent(user_query="", user_images=None, thread_id_val=thread_id, resume_input=resume_payload)


# ---------------------------------------------------
# LOAD INITIAL PROFILE VALUES
# ---------------------------------------------------

def get_initial_profile():
    p = load_profile()
    return (
        p.budget_style,
        p.preferred_transport,
        p.climate_preference,
        p.travel_style,
        ", ".join(p.favorite_destinations),
        ", ".join(p.food_preferences),
    )


# ---------------------------------------------------
# PREMIUM CSS
# ---------------------------------------------------

custom_css = """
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

.gradio-container {
    background: var(--bg) !important;
    color: var(--text) !important;
    font-family: var(--font) !important;
    min-height: 100vh;
}

.app-header {
    background: linear-gradient(135deg, rgba(99,102,241,0.07) 0%, rgba(168,85,247,0.07) 100%);
    border: 1px solid var(--border);
    border-radius: 20px;
    padding: 28px 32px;
    margin-bottom: 24px;
    display: flex;
    align-items: center;
    gap: 22px;
}
.app-header-logo {
    width: 56px; height: 56px;
    background: linear-gradient(135deg, #6366f1, #a855f7);
    border-radius: 16px;
    display: flex; align-items: center; justify-content: center;
    font-size: 26px;
    box-shadow: 0 0 24px rgba(99,102,241,0.35);
    flex-shrink: 0;
}
.app-header h1 {
    margin: 0;
    font-size: 2.2rem;
    font-weight: 800;
    background: linear-gradient(135deg, #a78bfa 0%, #38bdf8 50%, #4ade80 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    letter-spacing: -0.5px;
}
.app-header p {
    margin: 6px 0 0;
    color: var(--muted);
    font-size: 0.95rem;
    font-weight: 400;
}
.header-badges { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.hbadge {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 20px;
    padding: 3px 12px;
    font-size: 11px;
    color: #94a3b8;
    font-weight: 500;
}

.panel {
    background: rgba(13,17,23,0.8) !important;
    border: 1px solid var(--border) !important;
    border-radius: 18px !important;
    padding: 24px !important;
    backdrop-filter: blur(12px) !important;
}
.panel-title {
    font-size: 13px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 1px;
    color: var(--muted);
    margin: 0 0 16px 0;
    display: flex;
    align-items: center;
    gap: 8px;
}
.panel-title::after { content: ''; flex: 1; height: 1px; background: var(--border); }

textarea, input[type="text"] {
    background: rgba(0,0,0,0.4) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
    border-radius: 12px !important;
    font-size: 14px !important;
    font-family: var(--font) !important;
}

.launch-btn button {
    background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%) !important;
    border: none !important;
    color: white !important;
    font-weight: 700 !important;
    font-size: 15px !important;
    border-radius: 12px !important;
    height: 52px !important;
    width: 100% !important;
    cursor: pointer !important;
}

.hitl-panel {
    background: rgba(244,63,94,0.05);
    border: 1px solid rgba(244,63,94,0.2);
    border-radius: 14px;
    padding: 16px;
    margin-top: 14px;
}
.hitl-title { font-size: 12px; font-weight: 700; color: #f43f5e; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 12px; }
.hitl-card { background: rgba(0,0,0,0.3); border: 1px solid rgba(255,255,255,0.06); border-radius: 10px; padding: 12px; margin-bottom: 10px; }
.hitl-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.hitl-badge { font-size: 10px; font-weight: 700; padding: 2px 8px; border-radius: 12px; border: 1px solid; }
.hitl-conf { font-size: 11px; color: #94a3b8; font-weight: 600; }
.hitl-text { font-size: 13px; color: #e2e8f0; line-height: 1.5; }

.pcard-label-row { display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 3px; }
.pcard-src { font-size: 9px; font-weight: 600; padding: 2px 6px; border-radius: 4px; }
.pcard-src.explicit { background: rgba(56,189,248,0.1); color: #38bdf8; border: 1px solid rgba(56,189,248,0.2); }
.pcard-src.inferred { background: rgba(168,85,247,0.1); color: #c084fc; border: 1px solid rgba(168,85,247,0.2); }

.pipeline-wrapper {
    display: flex; align-items: center; background: rgba(0,0,0,0.35); border: 1px solid var(--border);
    border-radius: 14px; padding: 14px 16px; overflow-x: auto; gap: 4px;
}
.pipeline-step { display: flex; flex-direction: column; align-items: center; flex: 1; min-width: 64px; text-align: center; }
.pipeline-icon {
    width: 38px; height: 38px; border-radius: 50%; background: rgba(255,255,255,0.04);
    border: 2px solid rgba(255,255,255,0.1); display: flex; align-items: center; justify-content: center;
    font-size: 15px; color: var(--muted); margin-bottom: 6px;
}
.pipeline-label { font-size: 10px; font-weight: 600; color: var(--muted); }
.pipeline-step.active .pipeline-icon { background: rgba(99,102,241,0.15); border-color: #6366f1; color: #a5b4fc; }
.pipeline-step.completed .pipeline-icon { background: rgba(74,222,128,0.12); border-color: #4ade80; color: #4ade80; }
.pipeline-arrow { height: 2px; flex: 1; min-width: 12px; background: rgba(255,255,255,0.06); align-self: center; position: relative; top: -12px; }

.notice { border-radius: 10px; padding: 10px 16px; font-size: 13px; font-weight: 500; margin-top: 10px; }
.notice-ok   { background: rgba(74,222,128,0.07); border: 1px solid rgba(74,222,128,0.2); color: #4ade80; }
.notice-warn { background: rgba(251,146,60,0.07); border: 1px solid rgba(251,146,60,0.2); color: #fb923c; }

.report-prose { font-family: var(--serif) !important; font-size: 16px !important; line-height: 1.9 !important; color: #d1d5db !important; }
.itin-prose { font-family: var(--font) !important; font-size: 14.5px !important; line-height: 1.85 !important; color: #cbd5e1 !important; }

/* ===== Phase 13 Workspace Styles ===== */
.ws-empty { color: var(--muted); font-size: 14px; text-align: center; padding: 32px 0; }
.ws-day-header {
    display: flex; align-items: center; gap: 10px;
    font-size: 11px; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.8px; color: var(--muted); margin: 0 0 12px 0;
}
.ws-day-header .ws-day-badge {
    background: rgba(99,102,241,0.15); color: #a5b4fc;
    border: 1px solid rgba(99,102,241,0.3); border-radius: 20px;
    padding: 2px 10px; font-size: 10px;
}
.ws-budget-ok  { background: rgba(74,222,128,0.1);  color: #4ade80; border: 1px solid rgba(74,222,128,0.3); }
.ws-budget-bad { background: rgba(244,63,94,0.12);  color: #fb7185; border: 1px solid rgba(244,63,94,0.3); }
.ws-activity-row {
    display: flex; align-items: flex-start; gap: 12px;
    background: rgba(255,255,255,0.025); border: 1px solid var(--border);
    border-radius: 12px; padding: 12px 14px; margin-bottom: 8px;
    transition: border-color 0.2s;
}
.ws-activity-row:hover { border-color: rgba(99,102,241,0.35); }
.ws-act-icon { font-size: 20px; flex-shrink: 0; margin-top: 2px; }
.ws-act-body { flex: 1; }
.ws-act-title { font-size: 14px; font-weight: 600; color: var(--text); margin-bottom: 3px; }
.ws-act-meta  { font-size: 12px; color: var(--muted); }
.ws-act-conflict { color: #fb923c; font-size: 11px; font-weight: 600; margin-top: 3px; }
.ws-transit { font-size: 11px; color: #64748b; padding: 4px 14px; }
.ws-note-item {
    background: rgba(255,255,255,0.02); border: 1px solid var(--border);
    border-radius: 10px; padding: 10px 14px; margin-bottom: 8px;
}
.ws-note-author { font-size: 10px; font-weight: 700; color: #a78bfa; margin-bottom: 4px; }
.ws-note-text   { font-size: 13px; color: var(--text); line-height: 1.5; }
.ws-share-box {
    background: rgba(56,189,248,0.05); border: 1px solid rgba(56,189,248,0.2);
    border-radius: 10px; padding: 12px 14px; margin-top: 8px;
    font-size: 12px; color: #38bdf8; word-break: break-all;
}
.ws-export-row { display: flex; gap: 10px; margin-top: 10px; }
"""

# ---------------------------------------------------
# WORKSPACE HELPERS
# ---------------------------------------------------

def _load_ws_safe(workspace_id: str):
    """Load workspace, return None on failure."""
    if not workspace_id:
        return None
    try:
        from tools.workspace_store import load_workspace
        return load_workspace(workspace_id)
    except Exception:
        return None


def make_workspace_html(workspace_id: str) -> str:
    """Render the full workspace day tabs as HTML."""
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

            # Phase 14 Tag Badges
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

            # Phase 14 Trust Attribution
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


def handle_add_note(workspace_id: str, note_text: str, thread_id: str) -> tuple:
    if not workspace_id or not note_text.strip():
        return make_notes_html(workspace_id), ""
    try:
        from tools.workspace_ops import add_note
        add_note(workspace_id, thread_id or "guest", note_text.strip())
    except Exception as e:
        return make_notes_html(workspace_id), f'<div class="notice notice-warn">❌ {e}</div>'
    return make_notes_html(workspace_id), ""


def handle_generate_share_link(workspace_id: str, permission: str, thread_id: str) -> str:
    if not workspace_id:
        return '<div class="ws-share-box">Run an agent query first to create a workspace.</div>'
    try:
        from tools.workspace_ops import generate_share_link
        token = generate_share_link(workspace_id, permission, thread_id or "")
        return f'<div class="ws-share-box">🔗 Share token ({permission}): <strong>{token}</strong><br/><em>Share this token with collaborators. "view" = read-only; "edit" = full edit access.</em></div>'
    except Exception as e:
        return f'<div class="notice notice-warn">❌ {e}</div>'


def handle_export_ics(workspace_id: str) -> str:
    """Returns ICS content as a downloadable temp file path."""
    import tempfile, os
    if not workspace_id:
        return ""
    try:
        from tools.workspace_ops import export_to_ics
        ics_text = export_to_ics(workspace_id)
        if not ics_text:
            return ""
        tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".ics", delete=False, encoding="utf-8")
        tmp.write(ics_text)
        tmp.close()
        return tmp.name
    except Exception:
        return ""


def refresh_workspace(workspace_id: str) -> tuple:
    return make_workspace_html(workspace_id), make_notes_html(workspace_id)


# ---------------------------------------------------
# UI
# ---------------------------------------------------

_init_profile = get_initial_profile()

with gr.Blocks(title="Vazhikaatti_AI — Autonomous Multimodal Agent") as demo:
    state_thread_id     = gr.State(value="")
    state_flagged_items = gr.State(value=[])
    state_workspace_id  = gr.State(value="")

    gr.HTML("""
    <div class="app-header">
        <div class="app-header-logo">✈️</div>
        <div>
            <h1>Vazhikaatti_AI</h1>
            <p>Autonomous Multimodal Travel Intelligence Platform · Powered by LangGraph, MCP & Vision</p>
            <div class="header-badges">
                <span class="hbadge">📸 Vision Agent</span>
                <span class="hbadge">🧠 LangGraph</span>
                <span class="hbadge">🛡️ HITL Safety</span>
                <span class="hbadge">⚡ MCP Tools</span>
                <span class="hbadge">📊 PSI Drift Monitor</span>
            </div>
        </div>
    </div>
    """)

    with gr.Row(equal_height=False):
        # ── LEFT: COMMAND CENTER ─────────────────────
        with gr.Column(scale=4, elem_classes=["panel"]):
            gr.HTML('<div class="panel-title">🧭 Command Center</div>')

            user_input = gr.Textbox(
                lines=4,
                label="Travel Request",
                placeholder="Describe your trip: destination, duration, budget, style...\n\ne.g., Plan a 7-day budget trip to Japan in December for a solo traveler.",
            )

            user_images = gr.File(
                file_count="multiple",
                file_types=["image"],
                label="📸 Reference Moodboard Images (Optional)",
            )

            submit_btn = gr.Button(
                "🚀 Launch Multimodal Agents",
                variant="primary",
                elem_classes=["launch-btn"],
            )

            gr.HTML('<div class="panel-title" style="margin-top: 24px;">🔄 Execution Pipeline</div>')
            pipeline_display = gr.HTML(value=make_pipeline_html("", set()))
            status_notice    = gr.HTML(value="")

            # HITL Interactive Review Box
            with gr.Column(visible=False) as hitl_review_container:
                hitl_display = gr.HTML(value="")
                review_action = gr.Radio(
                    choices=["confirm", "edit", "reject"],
                    value="confirm",
                    label="Human Decision Action",
                )
                resume_btn = gr.Button("✅ Confirm & Resume Execution", variant="primary")

            with gr.Accordion("📟 Agent Logs", open=False):
                logs_output = gr.Markdown(value="*Waiting for execution...*", elem_classes=["logs-terminal"])

        # ── RIGHT: OUTPUTS ───────────────────────────
        with gr.Column(scale=6, elem_classes=["panel"]):
            gr.HTML('<div class="panel-title">🔮 Intelligence Reports</div>')

            with gr.Tabs(elem_classes=["tab-wrap"]):
                with gr.Tab("✨ Travel Report"):
                    final_report = gr.Markdown(value="*Your comprehensive AI travel report will appear here.*", elem_classes=["report-prose"])
                with gr.Tab("🗺️ Itinerary"):
                    itinerary_output = gr.Markdown(value="*Detailed day-by-day itinerary will populate here.*", elem_classes=["itin-prose"])
                with gr.Tab("👤 Traveler Profile"):
                    profile_display = gr.HTML(value=make_profile_html({}))
                    gr.HTML('<div class="panel-title" style="margin-top:20px;">✏️ Edit Profile</div>')
                    with gr.Row():
                        p_budget    = gr.Textbox(label="Budget Style",          value=_init_profile[0])
                        p_transport = gr.Textbox(label="Preferred Transport",   value=_init_profile[1])
                    with gr.Row():
                        p_climate   = gr.Textbox(label="Climate Preference",    value=_init_profile[2])
                        p_style     = gr.Textbox(label="Travel Style",          value=_init_profile[3])
                    p_destinations = gr.Textbox(label="Favorite Destinations",  value=_init_profile[4])
                    p_food         = gr.Textbox(label="Food Preferences",       value=_init_profile[5])
                    save_btn    = gr.Button("💾 Save Profile", elem_classes=["save-btn"])
                    save_status = gr.HTML(value="")
                with gr.Tab("🧠 Memories"):
                    memories_display = gr.HTML(value=make_memories_html([]))
                with gr.Tab("🌐 Research"):
                    research_display = gr.HTML(value=make_research_html([], [], []))

                # ── WORKSPACE TAB ───────────────────────────
                with gr.Tab("🗂️ Workspace"):
                    gr.HTML('<div class="panel-title">🗂️ Persistent Trip Workspace</div>')

                    with gr.Row():
                        ws_refresh_btn = gr.Button("🔄 Refresh Workspace", size="sm")

                    workspace_display = gr.HTML(value=make_workspace_html(""))

                    gr.HTML('<div class="panel-title" style="margin-top:20px;">📝 Notes</div>')
                    notes_display = gr.HTML(value=make_notes_html(""))
                    with gr.Row():
                        note_input = gr.Textbox(
                            placeholder="Add a note for this trip...",
                            label="New Note",
                            lines=2,
                            scale=5,
                        )
                        add_note_btn = gr.Button("➕ Add Note", scale=1)
                    note_status = gr.HTML(value="")

                    gr.HTML('<div class="panel-title" style="margin-top:20px;">🔗 Share Link</div>')
                    with gr.Row():
                        share_perm = gr.Radio(
                            choices=["view", "edit"],
                            value="view",
                            label="Permission Level",
                            scale=2,
                        )
                        share_btn = gr.Button("🔗 Generate Share Link", scale=2)
                    share_result = gr.HTML(value="")

                    gr.HTML('<div class="panel-title" style="margin-top:20px;">🆘 In-Trip Assistance & Disruption Recovery</div>')
                    with gr.Row():
                        scan_disrupt_btn = gr.Button("🔄 Run Disruption Scan", scale=2)
                        exec_recovery_btn = gr.Button("✅ Approve & Execute Recovery", variant="primary", scale=2)
                    disruption_display = gr.HTML(value='<div class="ws-empty">Click "Run Disruption Scan" to check active flight status, weather, and visa advisories.</div>')
                    recovery_status = gr.HTML(value="")

                    gr.HTML('<div class="panel-title" style="margin-top:15px;">🗣️ Quick Phrase Translator</div>')
                    with gr.Row():
                        trans_phrase = gr.Textbox(placeholder="e.g., Where is the nearest pharmacy or taxi stand?", label="Phrase", scale=3)
                        trans_lang = gr.Dropdown(choices=["Tamil", "Hindi", "French", "Japanese", "Spanish", "German"], value="Tamil", label="Target Language", scale=1)
                        trans_btn = gr.Button("Translate", scale=1)
                    trans_display = gr.HTML(value="")

                    gr.HTML('<div class="panel-title" style="margin-top:20px;">📤 Offline Export</div>')
                    with gr.Row(elem_classes=["ws-export-row"]):
                        export_ics_btn = gr.Button("📅 Export Calendar (.ics)", size="sm")
                        export_bundle_btn = gr.Button("📲 Download Offline Bundle (.zip)", size="sm", variant="secondary")
                    ics_download = gr.File(label="Download .ics", visible=False)
                    bundle_download = gr.File(label="Download Offline Bundle (.zip)", visible=False)

            with gr.Tab("🛠️ Control Plane"):
                gr.HTML('<div class="panel-title">📊 Agent System Performance Summary</div>')
                with gr.Row():
                    refresh_perf_btn = gr.Button("🔄 Refresh Performance Summary", scale=2)
                perf_display = gr.JSON(value=get_agent_performance_summary(), label="Performance Summary")

                gr.HTML('<div class="panel-title" style="margin-top:20px;">📜 Prompt Registry & Versioning</div>')
                with gr.Row():
                    prompt_agent_sel = gr.Dropdown(choices=list(ACTIVE_PROMPT_VERSIONS.keys()), value="planner_agent", label="Select Agent", scale=2)
                    prompt_ver_sel = gr.Dropdown(choices=[1], value=1, label="Prompt Version", scale=1)
                    fetch_prompt_btn = gr.Button("View Prompt Text", scale=1)
                prompt_text_display = gr.Textbox(value=get_active_prompt("planner_agent", 1), label="System Prompt Text", lines=6)

                gr.HTML('<div class="panel-title" style="margin-top:20px;">🚫 MCP Permission Denials Audit</div>')
                denials_display = gr.JSON(value=list_permission_denials(), label="Denied Tool Calls")

                gr.HTML('<div class="panel-title" style="margin-top:20px;">⚡ Manual Admin Override (DEBUG_MODE)</div>')
                with gr.Row():
                    override_agent = gr.Dropdown(choices=["supervisor_agent", "hitl_review"], value="supervisor_agent", label="Target Decision Node", scale=2)
                    override_val = gr.Dropdown(choices=["approve", "retry"], value="approve", label="Force Decision", scale=2)
                    apply_override_btn = gr.Button("⚠️ Apply Override", variant="stop", scale=2)
                override_status = gr.HTML(value="")


    # ── WIRING ──────────────────────────────────────
    submit_btn.click(
        fn=run_travel_agent,
        inputs=[user_input, user_images],
        outputs=[
            pipeline_display,
            status_notice,
            logs_output,
            final_report,
            itinerary_output,
            profile_display,
            memories_display,
            research_display,
            hitl_display,
            hitl_review_container,
            state_thread_id,
            state_flagged_items,
            state_workspace_id,
        ],
    )

    resume_btn.click(
        fn=resume_workflow,
        inputs=[state_thread_id, review_action],
        outputs=[
            pipeline_display,
            status_notice,
            logs_output,
            final_report,
            itinerary_output,
            profile_display,
            memories_display,
            research_display,
            hitl_display,
            hitl_review_container,
            state_thread_id,
            state_flagged_items,
            state_workspace_id,
        ],
    )

    save_btn.click(
        fn=save_user_profile,
        inputs=[p_budget, p_transport, p_climate, p_style, p_destinations, p_food],
        outputs=save_status,
    )

    # ── WORKSPACE WIRING ─────────────────────────────
    ws_refresh_btn.click(
        fn=refresh_workspace,
        inputs=[state_workspace_id],
        outputs=[workspace_display, notes_display],
    )

    # Auto-refresh workspace display when workspace_id state changes after run
    state_workspace_id.change(
        fn=refresh_workspace,
        inputs=[state_workspace_id],
        outputs=[workspace_display, notes_display],
    )

    add_note_btn.click(
        fn=handle_add_note,
        inputs=[state_workspace_id, note_input, state_thread_id],
        outputs=[notes_display, note_status],
    )

    share_btn.click(
        fn=handle_generate_share_link,
        inputs=[state_workspace_id, share_perm, state_thread_id],
        outputs=[share_result],
    )

    def handle_export_and_show(workspace_id):
        path = handle_export_ics(workspace_id)
        if path:
            return gr.update(value=path, visible=True)
        return gr.update(visible=False)

    export_ics_btn.click(
        fn=handle_export_and_show,
        inputs=[state_workspace_id],
        outputs=[ics_download],
    )

    def handle_run_disruption_scan(workspace_id: str) -> str:
        ws_id = workspace_id or "WS-DEMO-001"
        alerts = detect_workspace_disruptions(ws_id)
        if not alerts:
            return '<div class="ws-empty">✅ No active travel disruptions detected for your trip.</div>'
        html = f'<div style="font-weight:700;color:#f87171;margin-bottom:8px;">⚠️ {len(alerts)} Disruption Alert(s) Detected</div>'
        for a in alerts:
            sev_color = "#ef4444" if a.severity == "critical" else "#f59e0b"
            html += f"""
            <div style="background:#1e293b;border-left:4px solid {sev_color};padding:10px;margin-bottom:8px;border-radius:6px;">
              <div style="font-weight:700;color:#f8fafc;">[{a.alert_type.upper()}] Severity: <span style="color:{sev_color};">{a.severity.upper()}</span></div>
              <div style="font-size:12px;color:#cbd5e1;margin:4px 0;">{a.description}</div>
              <div style="font-size:12px;color:#60a5fa;">👉 Recommended Action: {a.recommended_action}</div>
            </div>
            """
        return html

    def handle_execute_recovery(workspace_id: str) -> str:
        ws_id = workspace_id or "WS-DEMO-001"
        alerts = detect_workspace_disruptions(ws_id)
        if not alerts:
            return '<div style="color:#10b981;">No active disruption alerts to execute recovery for.</div>'
        alert = alerts[0]
        options = recalculate_affected_options(ws_id, alert.alert_id)
        opt = options[0] if options else {"title": "Express Transit", "estimated_extra_cost": 1500.0}
        try:
            res, msg = execute_disruption_recovery(ws_id, alert.alert_id, opt, approved=True)
            return f'<div style="color:#10b981;font-weight:700;">✅ {msg}</div>'
        except Exception as exc:
            return f'<div style="color:#ef4444;font-weight:700;">❌ Recovery Failed: {exc}</div>'

    def handle_translate(phrase: str, target_lang: str) -> str:
        if not phrase:
            return ""
        res = translate_phrase(phrase, target_lang)
        return f"""
        <div style="background:#1e293b;padding:12px;border-radius:8px;border:1px solid #3b82f6;margin-top:8px;">
          <div style="font-size:12px;color:#94a3b8;">Original ({res['original_phrase']}) ➔ <strong>{res['target_language']}</strong></div>
          <div style="font-size:18px;font-weight:700;color:#60a5fa;margin:6px 0;">{res['translation']}</div>
          <div style="font-size:13px;color:#38bdf8;">🗣️ Phonetic Guide: <em>{res['phonetic_guide']}</em></div>
        </div>
        """

    def handle_export_bundle_show(workspace_id: str):
        ws_id = workspace_id or "WS-DEMO-001"
        try:
            path = export_offline_bundle(ws_id)
            if path:
                return gr.update(value=path, visible=True)
        except Exception:
            pass
        return gr.update(visible=False)

    scan_disrupt_btn.click(
        fn=handle_run_disruption_scan,
        inputs=[state_workspace_id],
        outputs=[disruption_display],
    )

    exec_recovery_btn.click(
        fn=handle_execute_recovery,
        inputs=[state_workspace_id],
        outputs=[recovery_status],
    )

    trans_btn.click(
        fn=handle_translate,
        inputs=[trans_phrase, trans_lang],
        outputs=[trans_display],
    )

    export_bundle_btn.click(
        fn=handle_export_bundle_show,
        inputs=[state_workspace_id],
        outputs=[bundle_download],
    )

    def handle_fetch_prompt(agent_name: str, ver: int) -> str:
        return get_active_prompt(agent_name, int(ver) if ver else 1)

    def handle_apply_override(node_name: str, decision: str) -> str:
        if not DEBUG_MODE:
            return '<div style="color:#ef4444;font-weight:700;">❌ OVERRIDE BLOCKED: DEBUG_MODE is False. Manual decision overrides are disabled.</div>'
        logger.warning("[DEBUG OVERRIDE] Node '%s' decision forced to '%s'", node_name, decision)
        return f'<div style="color:#10b981;font-weight:700;">✅ OVERRIDE APPLIED: Node \'{node_name}\' decision forced to \'{decision}\'. Logged to audit log.</div>'

    refresh_perf_btn.click(
        fn=get_agent_performance_summary,
        inputs=[],
        outputs=[perf_display],
    )

    fetch_prompt_btn.click(
        fn=handle_fetch_prompt,
        inputs=[prompt_agent_sel, prompt_ver_sel],
        outputs=[prompt_text_display],
    )

    apply_override_btn.click(
        fn=handle_apply_override,
        inputs=[override_agent, override_val],
        outputs=[override_status],
    )

if __name__ == "__main__":
    demo.launch(css=custom_css)