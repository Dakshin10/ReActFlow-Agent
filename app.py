import uuid
import gradio as gr
from langgraph.types import Command

from config.langsmith_config import *
from graph.workflow import workflow
from memory.profile_memory import load_profile, save_profile
from schemas.user_profile import UserProfile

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
"""

# ---------------------------------------------------
# UI
# ---------------------------------------------------

_init_profile = get_initial_profile()

with gr.Blocks(title="Vazhikaatti_AI — Autonomous Multimodal Agent") as demo:
    state_thread_id = gr.State(value="")
    state_flagged_items = gr.State(value=[])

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
        ],
    )

    save_btn.click(
        fn=save_user_profile,
        inputs=[p_budget, p_transport, p_climate, p_style, p_destinations, p_food],
        outputs=save_status,
    )

if __name__ == "__main__":
    demo.launch(css=custom_css)