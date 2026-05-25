import gradio as gr
from config.langsmith_config import *
from graph.workflow import workflow
from memory.profile_memory import load_profile, save_profile
from schemas.user_profile import UserProfile

# ---------------------------------------------------
# PIPELINE HTML
# ---------------------------------------------------

def make_pipeline_html(current_node, completed_nodes):
    steps = [
        ("planner",    "🧠", "Planner"),
        ("memory",     "💾", "Memory"),
        ("profile",    "👤", "Profile"),
        ("research",   "🌐", "Research"),
        ("supervisor", "🧭", "Supervisor"),
        ("itinerary",  "📅", "Itinerary"),
        ("summarizer", "📝", "Summarizer"),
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

def make_status_notice(decision, feedback, retry_count):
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
    fields = [
        ("💰", "Budget Style",          profile_dict.get("budget_style") or "—"),
        ("🚗", "Preferred Transport",   profile_dict.get("preferred_transport") or "—"),
        ("☀️", "Climate Preference",    profile_dict.get("climate_preference") or "—"),
        ("🎒", "Travel Style",          profile_dict.get("travel_style") or "—"),
        ("✈️", "Favorite Destinations", ", ".join(profile_dict.get("favorite_destinations", [])) or "—"),
        ("🍕", "Food Preferences",      ", ".join(profile_dict.get("food_preferences", [])) or "—"),
    ]
    cards = "".join(f"""
        <div class="pcard">
            <div class="pcard-icon">{icon}</div>
            <div class="pcard-body">
                <div class="pcard-label">{label}</div>
                <div class="pcard-val">{val}</div>
            </div>
        </div>""" for icon, label, val in fields)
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
# STREAMING RUNNER
# ---------------------------------------------------

def run_travel_agent(user_query):
    state = {
        "current_node": "planner",
        "completed_nodes": set(),
        "logs": ["🚀 Initializing Autonomous AI System..."],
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
    }

    def emit():
        return (
            make_pipeline_html(state["current_node"], state["completed_nodes"]),
            make_status_notice(state["supervisor_decision"], state["supervisor_feedback"], state["retry_count"]),
            "### 📋 Agent Logs\n\n" + "\n\n".join(f"`{l}`" for l in state["logs"]),
            state["final_response"],
            state["itinerary"],
            make_profile_html(state["profile"]),
            make_memories_html(state["memories"]),
            make_research_html(state["tasks"], state["research_findings"], state["sources"]),
        )

    yield emit()

    try:
        for chunk in workflow.stream({"user_query": user_query}):
            for node_name, node_output in chunk.items():
                if "agent_logs" in node_output:
                    state["logs"].extend(node_output["agent_logs"])

                if node_name == "planner":
                    state["tasks"] = node_output.get("tasks", [])
                    state["completed_nodes"].add("planner")
                    state["current_node"] = "memory"
                elif node_name == "memory":
                    state["memories"] = node_output.get("retrieved_memories", [])
                    state["completed_nodes"].add("memory")
                    state["current_node"] = "profile"
                elif node_name == "profile":
                    state["profile"] = node_output.get("user_profile", {})
                    state["completed_nodes"].add("profile")
                    state["current_node"] = "research"
                elif node_name == "research":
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
                    if state["supervisor_decision"] == "approve":
                        state["current_node"] = "itinerary"
                    else:
                        state["retry_count"] += 1
                        state["current_node"] = "profile"
                        for n in ["profile", "research", "merge", "supervisor"]:
                            state["completed_nodes"].discard(n)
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

/* ─── GLOBAL ────────────────────────────────────────── */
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

/* ─── HEADER ────────────────────────────────────────── */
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
.header-badges {
    display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px;
}
.hbadge {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 20px;
    padding: 3px 12px;
    font-size: 11px;
    color: #94a3b8;
    font-weight: 500;
}

/* ─── PANELS ────────────────────────────────────────── */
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
.panel-title::after {
    content: '';
    flex: 1;
    height: 1px;
    background: var(--border);
}

/* ─── FORM INPUTS ───────────────────────────────────── */
textarea, input[type="text"] {
    background: rgba(0,0,0,0.4) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
    border-radius: 12px !important;
    font-size: 14px !important;
    font-family: var(--font) !important;
    transition: border-color 0.2s, box-shadow 0.2s !important;
    resize: vertical !important;
}
textarea:focus, input[type="text"]:focus {
    border-color: #6366f1 !important;
    box-shadow: 0 0 0 3px rgba(99,102,241,0.12) !important;
    outline: none !important;
}
label { color: #94a3b8 !important; font-size: 12px !important; font-weight: 600 !important; text-transform: uppercase !important; letter-spacing: 0.5px !important; }

/* ─── LAUNCH BUTTON ─────────────────────────────────── */
.launch-btn button {
    background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%) !important;
    border: none !important;
    color: white !important;
    font-weight: 700 !important;
    font-size: 15px !important;
    letter-spacing: 0.3px !important;
    box-shadow: 0 4px 20px rgba(99,102,241,0.35), inset 0 1px 0 rgba(255,255,255,0.12) !important;
    border-radius: 12px !important;
    height: 52px !important;
    width: 100% !important;
    transition: all 0.25s cubic-bezier(0.4,0,0.2,1) !important;
    cursor: pointer !important;
}
.launch-btn button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 8px 28px rgba(168,85,247,0.45), inset 0 1px 0 rgba(255,255,255,0.15) !important;
}
.launch-btn button:active { transform: translateY(0) !important; }

/* ─── SAVE PROFILE BUTTON ───────────────────────────── */
.save-btn button {
    background: rgba(74,222,128,0.1) !important;
    border: 1px solid rgba(74,222,128,0.3) !important;
    color: #4ade80 !important;
    font-weight: 600 !important;
    font-size: 14px !important;
    border-radius: 10px !important;
    height: 40px !important;
    width: 100% !important;
    transition: all 0.2s !important;
}
.save-btn button:hover {
    background: rgba(74,222,128,0.18) !important;
    border-color: #4ade80 !important;
    transform: translateY(-1px) !important;
}

/* ─── PIPELINE ──────────────────────────────────────── */
.pipeline-wrapper {
    display: flex;
    align-items: center;
    background: rgba(0,0,0,0.35);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px 16px;
    overflow-x: auto;
    gap: 4px;
}
.pipeline-step {
    display: flex; flex-direction: column; align-items: center;
    flex: 1; min-width: 64px; text-align: center;
}
.pipeline-icon {
    width: 38px; height: 38px;
    border-radius: 50%;
    background: rgba(255,255,255,0.04);
    border: 2px solid rgba(255,255,255,0.1);
    display: flex; align-items: center; justify-content: center;
    font-size: 15px; color: var(--muted);
    margin-bottom: 6px;
    transition: all 0.3s;
}
.pipeline-label { font-size: 10px; font-weight: 600; color: var(--muted); letter-spacing: 0.3px; }
.pipeline-step.active .pipeline-icon {
    background: rgba(99,102,241,0.15);
    border-color: #6366f1;
    color: #a5b4fc;
    box-shadow: 0 0 0 4px rgba(99,102,241,0.08), 0 0 16px rgba(99,102,241,0.4);
    animation: pulse-node 1.8s infinite;
}
.pipeline-step.active .pipeline-label { color: #a5b4fc; font-weight: 700; }
.pipeline-step.completed .pipeline-icon {
    background: rgba(74,222,128,0.12);
    border-color: #4ade80;
    color: #4ade80;
    box-shadow: 0 0 12px rgba(74,222,128,0.2);
}
.pipeline-step.completed .pipeline-label { color: #4ade80; }
.pipeline-arrow {
    height: 2px; flex: 1; min-width: 12px;
    background: rgba(255,255,255,0.06);
    align-self: center; position: relative; top: -12px;
    border-radius: 2px;
}
.pipeline-arrow.completed { background: linear-gradient(90deg, #4ade80 0%, rgba(74,222,128,0.15) 100%); }
.pipeline-arrow.active { background: linear-gradient(90deg, #6366f1 0%, rgba(99,102,241,0.1) 100%); animation: flow 1.5s infinite; }
@keyframes pulse-node {
    0%, 100% { box-shadow: 0 0 0 4px rgba(99,102,241,0.08), 0 0 16px rgba(99,102,241,0.4); }
    50%       { box-shadow: 0 0 0 8px rgba(99,102,241,0.04), 0 0 24px rgba(99,102,241,0.6); }
}
@keyframes flow {
    0%   { background-position: -200px 0; }
    100% { background-position: 200px 0; }
}

/* ─── NOTICES ───────────────────────────────────────── */
.notice {
    border-radius: 10px;
    padding: 10px 16px;
    font-size: 13px;
    font-weight: 500;
    margin-top: 10px;
}
.notice-ok   { background: rgba(74,222,128,0.07); border: 1px solid rgba(74,222,128,0.2); color: #4ade80; }
.notice-warn { background: rgba(251,146,60,0.07); border: 1px solid rgba(251,146,60,0.2); color: #fb923c; }

/* ─── LOGS TERMINAL ─────────────────────────────────── */
.logs-terminal { max-height: 240px; overflow-y: auto; }
.logs-terminal * {
    font-family: var(--mono) !important;
    font-size: 12px !important;
    line-height: 1.8 !important;
    color: #38bdf8 !important;
}

/* ─── TABS ──────────────────────────────────────────── */
.tab-wrap { border: none !important; background: transparent !important; }
.tab-wrap .tabs > .tab-nav {
    border-bottom: 1px solid var(--border) !important;
    background: transparent !important;
    padding: 0 !important;
    gap: 0 !important;
}
.tab-wrap .tabs > .tab-nav button {
    background: transparent !important;
    color: var(--muted) !important;
    border: none !important;
    border-bottom: 2px solid transparent !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    padding: 10px 18px !important;
    height: auto !important;
    border-radius: 0 !important;
    margin-bottom: -1px !important;
    transition: all 0.2s !important;
}
.tab-wrap .tabs > .tab-nav button:hover { color: #e2e8f0 !important; }
.tab-wrap .tabs > .tab-nav button.selected {
    color: var(--blue) !important;
    border-bottom-color: var(--blue) !important;
    background: rgba(56,189,248,0.04) !important;
}

/* ─── TRAVEL REPORT PROSE ───────────────────────────── */
.report-prose {
    font-family: var(--serif) !important;
    font-size: 16px !important;
    line-height: 1.9 !important;
    color: #d1d5db !important;
    max-width: 100%;
}
.report-prose h1 {
    font-size: 1.9rem !important;
    font-weight: 700 !important;
    background: linear-gradient(135deg, #a78bfa, #38bdf8) !important;
    -webkit-background-clip: text !important;
    -webkit-text-fill-color: transparent !important;
    margin: 0 0 8px !important;
    font-family: var(--font) !important;
    letter-spacing: -0.3px !important;
}
.report-prose h2 {
    font-size: 1.2rem !important;
    font-weight: 700 !important;
    color: #e2e8f0 !important;
    font-family: var(--font) !important;
    margin: 28px 0 10px !important;
    padding-bottom: 8px !important;
    border-bottom: 1px solid var(--border) !important;
    display: flex !important;
    align-items: center !important;
    gap: 8px !important;
}
.report-prose h3 {
    font-size: 1.05rem !important;
    font-weight: 600 !important;
    color: #c4b5fd !important;
    font-family: var(--font) !important;
    margin: 20px 0 8px !important;
}
.report-prose p { margin: 0 0 14px !important; }
.report-prose ul, .report-prose ol {
    margin: 0 0 14px 0 !important;
    padding-left: 22px !important;
}
.report-prose li { margin-bottom: 6px !important; }
.report-prose strong { color: #f1f5f9 !important; font-weight: 600 !important; }
.report-prose a { color: var(--blue) !important; text-decoration: underline !important; }
.report-prose code {
    background: rgba(99,102,241,0.1) !important;
    border: 1px solid rgba(99,102,241,0.2) !important;
    padding: 2px 6px !important;
    border-radius: 5px !important;
    font-size: 13px !important;
    color: #c4b5fd !important;
    font-family: var(--mono) !important;
}
.report-prose hr {
    border: none !important;
    border-top: 1px solid var(--border) !important;
    margin: 24px 0 !important;
}

/* ─── ITINERARY PROSE ───────────────────────────────── */
.itin-prose {
    font-family: var(--font) !important;
    font-size: 14.5px !important;
    line-height: 1.85 !important;
    color: #cbd5e1 !important;
}
.itin-prose h3 { color: #38bdf8 !important; font-size: 1.05rem !important; font-weight: 700 !important; margin: 20px 0 8px !important; }
.itin-prose strong { color: #f1f5f9 !important; }
.itin-prose li { margin-bottom: 5px !important; }

/* ─── PROFILE CARDS ─────────────────────────────────── */
.pcard-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
    gap: 12px;
    margin-top: 8px;
}
.pcard {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px;
    display: flex; align-items: flex-start; gap: 12px;
    transition: border-color 0.2s, transform 0.2s;
}
.pcard:hover { border-color: rgba(99,102,241,0.3); transform: translateY(-2px); }
.pcard-icon { font-size: 20px; flex-shrink: 0; line-height: 1; margin-top: 2px; }
.pcard-label { font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.6px; color: var(--muted); margin-bottom: 3px; }
.pcard-val { font-size: 14px; font-weight: 600; color: var(--text); }

/* ─── PROFILE EDIT FORM ─────────────────────────────── */
.profile-edit-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
}

/* ─── MEMORIES ──────────────────────────────────────── */
.mem-list { display: flex; flex-direction: column; gap: 10px; margin-top: 8px; }
.mem-item { display: flex; align-items: flex-start; gap: 12px; background: rgba(56,189,248,0.03); border-left: 3px solid #38bdf8; border-radius: 0 8px 8px 0; padding: 10px 14px; }
.mem-dot { width: 6px; height: 6px; border-radius: 50%; background: #38bdf8; flex-shrink: 0; margin-top: 6px; }
.mem-text { font-size: 13px; color: #cbd5e1; line-height: 1.6; }

/* ─── RESEARCH ──────────────────────────────────────── */
.research-container { display: flex; flex-direction: column; gap: 20px; }
.r-section {}
.r-title { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.8px; margin-bottom: 10px; }
.r-title.purple { color: #a78bfa; }
.r-title.green  { color: #4ade80; }
.r-title.cyan   { color: #38bdf8; }
.badge-row { display: flex; flex-wrap: wrap; gap: 8px; }
.task-badge {
    background: rgba(167,139,250,0.08);
    border: 1px solid rgba(167,139,250,0.2);
    border-radius: 20px;
    padding: 4px 14px;
    font-size: 12px;
    color: #c084fc;
    font-weight: 500;
}
.findings-list { display: flex; flex-direction: column; gap: 8px; }
.finding-item { display: flex; gap: 10px; align-items: flex-start; font-size: 13px; color: #cbd5e1; line-height: 1.5; }
.finding-bullet { color: #4ade80; font-weight: 700; flex-shrink: 0; margin-top: 1px; }
.src-grid { display: flex; flex-direction: column; gap: 8px; }
.src-card {
    display: flex; align-items: center; gap: 12px;
    background: rgba(56,189,248,0.03);
    border: 1px solid rgba(56,189,248,0.1);
    border-radius: 10px;
    padding: 10px 14px;
    text-decoration: none !important;
    transition: all 0.2s;
}
.src-card:hover { background: rgba(56,189,248,0.07); border-color: rgba(56,189,248,0.25); transform: translateX(4px); }
.src-favicon { font-size: 16px; flex-shrink: 0; }
.src-info { flex: 1; min-width: 0; }
.src-title { font-size: 13px; font-weight: 600; color: #e2e8f0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.src-url { font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.src-arrow { color: #38bdf8; font-size: 14px; flex-shrink: 0; }

/* ─── EMPTY STATE ───────────────────────────────────── */
.empty-state {
    color: var(--muted);
    font-size: 14px;
    text-align: center;
    padding: 40px 20px;
    border: 1px dashed rgba(255,255,255,0.06);
    border-radius: 12px;
    margin-top: 8px;
}

/* ─── ACCORDION ─────────────────────────────────────── */
details summary {
    color: var(--muted) !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.8px !important;
    cursor: pointer !important;
    padding: 10px 0 !important;
}

/* ─── SCROLLBARS ────────────────────────────────────── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: rgba(255,255,255,0.2); }
"""

# ---------------------------------------------------
# UI
# ---------------------------------------------------

_init_profile = get_initial_profile()

with gr.Blocks(title="ReActFlow — AI Travel Intelligence") as demo:

    # ── HEADER ──────────────────────────────────────
    gr.HTML("""
    <div class="app-header">
        <div class="app-header-logo">✈️</div>
        <div>
            <h1>ReActFlow-Agent</h1>
            <p>Autonomous Multi-Agent Travel Intelligence Platform · Powered by LangGraph</p>
            <div class="header-badges">
                <span class="hbadge">🧠 LangGraph</span>
                <span class="hbadge">🔗 Groq LLM</span>
                <span class="hbadge">🌐 Tavily Search</span>
                <span class="hbadge">💾 ChromaDB Memory</span>
                <span class="hbadge">📡 SerpAPI</span>
                <span class="hbadge">🤖 7 Parallel Agents</span>
            </div>
        </div>
    </div>
    """)

    with gr.Row(equal_height=False):

        # ── LEFT: COMMAND CENTER ─────────────────────
        with gr.Column(scale=4, elem_classes=["panel"]):

            gr.HTML('<div class="panel-title">🧭 Command Center</div>')

            user_input = gr.Textbox(
                lines=6,
                label="Travel Request",
                placeholder="Describe your trip: destination, duration, budget, style...\n\ne.g., Plan a 7-day budget trip to Japan in December for a solo student traveler who loves food and hiking.",
            )

            submit_btn = gr.Button(
                "🚀 Launch Autonomous Agents",
                variant="primary",
                elem_classes=["launch-btn"],
            )

            gr.HTML('<div class="panel-title" style="margin-top: 24px;">🔄 Execution Pipeline</div>')

            pipeline_display = gr.HTML(value=make_pipeline_html("", set()))
            status_notice    = gr.HTML(value="")

            with gr.Accordion("📟 Agent Logs", open=False):
                logs_output = gr.Markdown(
                    value="*Waiting for execution...*",
                    elem_classes=["logs-terminal"],
                )

        # ── RIGHT: OUTPUTS ───────────────────────────
        with gr.Column(scale=6, elem_classes=["panel"]):

            gr.HTML('<div class="panel-title">🔮 Intelligence Reports</div>')

            with gr.Tabs(elem_classes=["tab-wrap"]):

                # ── TRAVEL REPORT ────────────────────
                with gr.Tab("✨ Travel Report"):
                    final_report = gr.Markdown(
                        value="*Your comprehensive AI travel report will appear here. Run an agent query to begin.*",
                        elem_classes=["report-prose"],
                    )

                # ── ITINERARY ────────────────────────
                with gr.Tab("🗺️ Itinerary"):
                    itinerary_output = gr.Markdown(
                        value="*Detailed day-by-day itinerary will populate here.*",
                        elem_classes=["itin-prose"],
                    )

                # ── TRAVELER PROFILE ─────────────────
                with gr.Tab("👤 Traveler Profile"):
                    gr.HTML('<p style="font-size:12px; color:#64748b; margin:0 0 14px;">Profile is auto-extracted from your queries and persisted. You can also edit it manually below.</p>')

                    profile_display = gr.HTML(value=make_profile_html({}))

                    gr.HTML('<div class="panel-title" style="margin-top:20px;">✏️ Edit Profile</div>')

                    with gr.Row():
                        p_budget    = gr.Textbox(label="Budget Style",          value=_init_profile[0], placeholder="budget / mid-range / luxury")
                        p_transport = gr.Textbox(label="Preferred Transport",   value=_init_profile[1], placeholder="train / flight / car")
                    with gr.Row():
                        p_climate   = gr.Textbox(label="Climate Preference",    value=_init_profile[2], placeholder="cold / hot / temperate")
                        p_style     = gr.Textbox(label="Travel Style",          value=_init_profile[3], placeholder="adventure / backpacker / luxury")
                    p_destinations = gr.Textbox(label="Favorite Destinations (comma-separated)", value=_init_profile[4], placeholder="Japan, Italy, Iceland")
                    p_food         = gr.Textbox(label="Food Preferences (comma-separated)",      value=_init_profile[5], placeholder="local, sushi, vegetarian")

                    save_btn    = gr.Button("💾 Save Profile", elem_classes=["save-btn"])
                    save_status = gr.HTML(value="")

                # ── MEMORIES ─────────────────────────
                with gr.Tab("🧠 Memories"):
                    memories_display = gr.HTML(value=make_memories_html([]))

                # ── RESEARCH INSIGHTS ─────────────────
                with gr.Tab("🌐 Research"):
                    research_display = gr.HTML(value=make_research_html([], [], []))

    # ── WIRING ──────────────────────────────────────
    submit_btn.click(
        fn=run_travel_agent,
        inputs=user_input,
        outputs=[
            pipeline_display,
            status_notice,
            logs_output,
            final_report,
            itinerary_output,
            profile_display,
            memories_display,
            research_display,
        ],
    )

    save_btn.click(
        fn=save_user_profile,
        inputs=[p_budget, p_transport, p_climate, p_style, p_destinations, p_food],
        outputs=save_status,
    )

# ---------------------------------------------------
# LAUNCH
# ---------------------------------------------------
if __name__ == "__main__":
    demo.launch(css=custom_css)