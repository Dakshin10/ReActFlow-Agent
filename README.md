<div align="center">

# ✈️ Vazhikaatti_AI — Autonomous Multimodal Travel Intelligence Platform

### 🌐 Hierarchical Multi-Agent Architecture powered by LangGraph, Streamlit, FastMCP, Vision, Graph RAG & In-Trip Disruption Recovery

[![Streamlit App](https://img.shields.io/badge/Streamlit-App_v1.30+-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-FF6B6B?style=for-the-badge&logo=graphql&logoColor=white)](https://github.com/langchain-ai/langgraph)
[![FastMCP](https://img.shields.io/badge/FastMCP-Tool_Server-00B4D8?style=for-the-badge&logo=fastapi&logoColor=white)](https://github.com/jlowin/fastmcp)
[![Groq](https://img.shields.io/badge/Groq-LLMs_&_Vision-F55036?style=for-the-badge&logo=groq&logoColor=white)](https://groq.com)
[![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-OTLP_SigNoz-7B2CBF?style=for-the-badge&logo=opentelemetry&logoColor=white)](https://opentelemetry.io)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=for-the-badge)](LICENSE)

<br/>

> 🌟 **Vazhikaatti_AI** (*"Guide AI"*) is an enterprise-grade, hierarchical multi-agent multimodal travel intelligence and dynamic execution platform. It integrates adaptive complexity routing (`SIMPLE`, `STANDARD`, `COMPLEX`), 3-lane hybrid vector retrieval with cross-encoder reranking, NetworkX multi-hop graph querying, FastMCP HTTP tool transport with circuit-breaker fallbacks, Human-in-the-Loop (HITL) safety escalations, persistent post-run Trip Workspaces, real-time in-trip disruption recovery, India-localized transport calculation engines, and automated OTLP telemetry with RAGAS quality gates.

<br/>

[🚀 Quick Start](#-quick-start) · [🏗️ Architecture & Control Flow](#%EF%B8%8F-architecture--control-flow) · [🤖 Full 18-Agent Suite](#-full-18-agent-suite) · [⚡ FastMCP & Engine Tools](#-fastmcp--engine-tools) · [📱 Streamlit Dashboard](#-streamlit-dashboard-tabs) · [📊 Observability & Quality Gate](#-observability--eval-harness) · [⚙️ Configuration](#%EF%B8%8F-configuration)

</div>

---

## 🎨 Feature Highlights at a Glance

| Feature Category | Icon | Primary Capabilities & Innovations |
|---|:---:|---|
| **Multimodal Intelligence** | 📸 | Vision Agent parsing reference moodboard photos (Qwen2.5-VL / Llama-3.2-Vision) to extract aesthetic tags, travel style & climate preferences. |
| **Adaptive Orchestration** | 🎯 | Dynamic complexity router classifying queries into `SIMPLE`, `STANDARD`, or `COMPLEX` paths with step-budget controls. |
| **3-Lane Hybrid Retrieval** | 💾 | RRF (Reciprocal Rank Fusion) combining Dense Vector Embeddings + BM25 Lexical Search across `Episodic`, `Semantic`, and `Procedural` memory lanes. |
| **FastMCP HTTP Tools** | ⚡ | Microservice tool transport (:8765) exposing web search, maps, weather, flights, trains, buses, ground transport, and visa lookups with audit logging. |
| **HITL Safety Escalation** | 🛡️ | Automated pause/resume triggers for high-risk facts (visas, border rules, health advisories, price spikes) with human review modal (`confirm`/`edit`/`reject`). |
| **Persistent Trip Workspaces** | 🗂️ | Dynamic SQLite trip state with activity timeline, budget health indicators, opening-hours conflict detection, and collaborator notes. |
| **In-Trip Disruption Recovery** | 🆘 | Live anomaly scanner (flight delays, weather alerts, road closures) providing 1-click recalculation and recovery execution. |
| **Offline Package Exporter** | 📲 | Bundles complete travel itineraries, tickets, and emergency guides into download-ready `.ics` calendar files and `.zip` offline packages. |
| **Quick Phrase Translator** | 🗣️ | Instant multi-lingual phrase translation with phonetic pronunciation guides (Tamil, Hindi, French, Japanese, Spanish, German). |
| **Control Plane & Audit** | 🛠️ | Real-time agent latency metrics, prompt registry version management, MCP permission audit logs, and admin overrides in `DEBUG_MODE`. |

---

## 🚀 Quick Start

> [!TIP]
> Make sure you have your API keys ready in `.env` before launching!

### Option A: Local Streamlit Environment (Recommended)

1. **Clone Repository & Setup `.env`**:
   ```bash
   git clone https://github.com/Dakshin10/Vazhikaatti_AI.git
   cd Vazhikaatti_AI
   cp .env.example .env
   ```
   *Edit `.env` to include your `GROQ_API_KEY`, `TAVILY_API_KEY`, and optional tool keys.*

2. **Initialize Python 3.11+ Virtual Environment & Install Dependencies**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Start FastMCP Backend Server**:
   ```bash
   python mcp_server/server.py
   ```
   *Server listens on `http://localhost:8765/mcp`.*

4. **Launch Streamlit Web Interface**:
   ```bash
   streamlit run streamlit_app.py --server.port 8501
   ```
   *Access dashboard in your browser at **`http://localhost:8501`** (or `http://localhost:7860`).*

5. **Run Complete Automated Test Suite (107 Tests)**:
   ```bash
   python -m pytest tests/ -v
   ```

---

### Option B: Production Docker Compose Stack

1. **Build & Run Services**:
   ```bash
   docker compose up --build
   ```

2. **Access Exposed Container Ports**:
   - **Streamlit Web Application**: [http://localhost:7860](http://localhost:7860)
   - **FastMCP Tool Server**: [http://localhost:8765/mcp](http://localhost:8765/mcp)
   - **FastMCP Health Check**: [http://localhost:8765/health](http://localhost:8765/health)

---

## 🏗️ Architecture & Control Flow

```mermaid
graph TD
    User([👤 User Request + 📸 Moodboard Photos]) --> IntakeNode[📋 Intake Node<br/>Extracts Trip Constraints & Ambiguities]

    subgraph IntakePhase["Phase 0: Intake & Clarification"]
        IntakeNode -->|Critical Ambiguities Found| ClarifyNode[💬 Clarification Node<br/>LangGraph interrupt pause]
        ClarifyNode -->|User Input Resumed| PlannerNode[🧠 Planner Node<br/>Task Decomposition]
        IntakeNode -->|Constraints Complete| PlannerNode
    end

    subgraph OrchestrationPhase["Phase 1: Complexity Routing & Preference Seeding"]
        PlannerNode --> OrchestratorNode[🎯 Orchestrator Node<br/>llama-3.1-8b-instant]
        OrchestratorNode -->|SIMPLE| MemSimple[💾 Memory Simple Lane]
        OrchestratorNode -->|STANDARD / COMPLEX| MemStandard[💾 Hybrid 3-Lane Memory<br/>Episodic + Semantic + Procedural]
        MemStandard --> ProfileNode[👤 Profile Node + 📸 Vision Agent<br/>Qwen2.5-VL / Llama-3.2-Vision]
    end

    subgraph ResearchPhase["Phase 2: Parallel FastMCP Research & Graph RAG"]
        ProfileNode --> ParallelSend[🌐 Parallel Map-Reduce Research Workers]
        MemSimple --> SimpleResearch[⚡ Simple Research Worker]
        ParallelSend & SimpleResearch --> FastMCPServer[📡 FastMCP HTTP Server :8765]
        FastMCPServer --> TavilyTool[Tavily Web Search]
        FastMCPServer --> MapsTool[Google Maps / Geopy]
        FastMCPServer --> WeatherTool[OpenWeatherMap / WeatherAPI]
        FastMCPServer --> IndiaPricing[🇮🇳 India Transport & Rail Engine]
        FastMCPServer --> SupplierFallback[🛡️ Multi-Supplier Circuit Breaker]
        ParallelSend -.->|Optional Enrichment| GraphRAG[🕸️ NetworkX Multi-Hop Graph RAG]
    end

    subgraph SafetyAndReplanPhase["Phase 3: HITL Safety & Scope Replan"]
        ParallelSend --> MergeNode[🔄 Merge & Confidence Evaluator]
        MergeNode --> SupervisorNode[🧭 Supervisor Node<br/>Research Completeness Check]
        SupervisorNode -->|Replan Triggered| ReplanNode[🔄 Scope Replan Node]
        ReplanNode --> PlannerNode
        SupervisorNode -->|Approved| ReplanCheck[✅ Replan Check Node]
        ReplanCheck -->|Category != General & Conf < 0.75| HITLNode[🛡️ HITL Interrupt Node<br/>LangGraph Safety Escalation]
        HITLNode --> ItineraryNode[📅 Itinerary Agent<br/>Multi-Variant Generation]
        ReplanCheck -->|Passed| ItineraryNode
    end

    subgraph QualityAndWorkspacePhase["Phase 4: Reflection, Persistence & Observability"]
        ItineraryNode --> CriticNode[🔍 Critic Reflection Node<br/>Profile & Feasibility Check]
        CriticNode -->|Needs Revision| RevisionNode[♻️ Itinerary Revision Node]
        RevisionNode --> ItineraryNode
        CriticNode -->|PASS| SummarizerNode[📝 Summarizer Agent<br/>Final Synthesis & Pattern Recording]
        SummarizerNode --> WorkspaceNode[🗂️ Persistent Trip Workspace Node<br/>Grounded Candidates & Day Variants]
        SummarizerNode --> OTLPTrace[📊 OTLP & SigNoz Metrics]
        OTLPTrace --> PSIMonitor[📈 PSI Drift Monitor]
        PSIMonitor --> RAGASGate[🎯 RAGAS Quality Gate<br/>Faithfulness >= 0.85]
    end
```

---

## 🤖 Full 18-Agent Suite

> [!NOTE]
> Each agent node operates as an independent actor within the LangGraph state machine (`graph/workflow.py`), producing logs, updating global state, and executing isolated tool calls.

| Agent / Node Name | Driver Function & File | Target LLM / Engine | Key Responsibilities & Functions Explained |
|---|---|---|---|
| 📋 **`intake_node`** | `run_intake_agent()` <br/>[`agents/intake_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/intake_agent.py) | Groq `llama-3.3-70b` | Parses input query into structured parameters (`destination`, `start_date`, `duration_days`, `budget_inr`, `travelers`). Flags missing critical constraints. |
| 💬 **`clarification_node`** | `run_clarification_agent()` <br/>[`agents/clarification_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/clarification_agent.py) | LangGraph `interrupt()` | Triggers execution pause when critical parameters are missing, asking targeted follow-up questions to resolve ambiguity. |
| 🧠 **`planner_node`** | `run_planner_agent()` <br/>[`agents/planner_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/planner_agent.py) | Groq `llama-3.3-70b` | Decomposes high-level requests into an array of parallel research sub-tasks (e.g. flight scan, hotel search, attraction lookup). |
| 🎯 **`orchestrator_node`** | `run_orchestration_agent()` <br/>[`agents/orchestrator.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/orchestrator.py) | Groq `llama-3.1-8b` | Evaluates query complexity and assigns execution path (`SIMPLE`, `STANDARD`, `COMPLEX`), setting max retry budgets and routing. |
| 💾 **`memory_simple_node`** | `run_memory_simple_agent()` <br/>[`memory/profile_memory.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/memory/profile_memory.py) | SQLite / Hybrid Store | Bypasses complex retrieval for `SIMPLE` queries, fetching top-3 recent preferences directly. |
| 👤 **`profile_node`** | `run_profile_agent()` <br/>[`agents/profile_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/profile_agent.py) | Custom Python Engine | Loads user profile (`budget_style`, `preferred_transport`, `climate_preference`, `favorite_destinations`), maintaining explicit text over vision inferences. |
| 📸 **`vision_agent`** | `run_vision_agent()` <br/>[`agents/vision_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/vision_agent.py) | Groq `llama-3.2-11b-vision` | Analyzes uploaded moodboard images, extracting aesthetic tags (e.g., `#coastal`, `#historical`, `#luxury`) with confidence thresholds. |
| 🌐 **`research_agent`** | `run_research_agent()` <br/>[`agents/research_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/research_agent.py) | FastMCP Client + Groq | Executes map-reduce research across FastMCP HTTP tools, tagging findings with `FindingConfidence` scores and URL sources. |
| ⚡ **`simple_research_node`**| `run_simple_research()` <br/>[`agents/research_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/research_agent.py) | Direct Tavily Call | Single-pass search worker for fast execution on low-complexity queries. |
| 🔄 **`merge_node`** | `run_merge_agent()` <br/>[`graph/workflow.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/graph/workflow.py) | State Evaluator | Combines parallel research worker outputs, deduplicates sources, and compiles unified research findings list. |
| 🧭 **`supervisor_node`** | `run_supervisor_agent()` <br/>[`agents/supervisor_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/supervisor_agent.py) | Groq `llama-3.3-70b` | Evaluates research completeness against initial plan. Emits decision: `approve` or `retry` with actionable feedback. |
| 🔄 **`replan_check_node`** | `check_replan_triggers()` <br/>[`agents/supervisor_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/supervisor_agent.py) | Heuristic Evaluator | Scans findings for closure signals, strikes, or price spikes >30% and triggers targeted replanning loop. |
| 🛡️ **`human_review_node`** | `run_human_review()` <br/>[`agents/hitl_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/hitl_agent.py) | LangGraph `interrupt()` | Pauses execution for safety-critical facts (visas, health warnings, border rules) with confidence < 0.75, awaiting human input. |
| 📅 **`itinerary_agent`** | `run_itinerary_agent()` <br/>[`agents/itinerary_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/itinerary_agent.py) | Groq `llama-3.3-70b` | Constructs detailed day-by-day itineraries with opening hours, realistic transit windows, and local pricing. |
| 🔍 **`critic_node`** | `run_critic_agent()` <br/>[`agents/critic_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/critic_agent.py) | Groq `llama-3.3-70b` | Performs reflection checks on generated itinerary, verifying budget limits, travel pace, and logical geographic ordering. |
| 🆘 **`disruption_agent`** | `detect_and_recover()` <br/>[`tools/disruption_recovery.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/disruption_recovery.py) | Anomaly Recovery Engine | Detects flight delays, weather warnings, or venue closures and recalculates instant alternative activity paths. |
| 👨‍👩‍👧 **`group_agent`** | `run_group_coordination()` <br/>[`agents/group_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/group_agent.py) | Consensus Engine | Resolves multi-traveler destination conflicts and calculates fair budget splits among group members. |
| 📝 **`summarizer_node`** | `run_summarizer_agent()` <br/>[`agents/summarizer_agent.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/agents/summarizer_agent.py) | Groq `llama-3.3-70b` | Synthesizes final Markdown report, updates procedural memory, auto-creates persistent workspace, and emits OTLP traces. |

---

## ⚡ FastMCP & Engine Tools

> [!IMPORTANT]
> All tools are implemented in [`mcp_server/server.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/mcp_server/server.py) and [`tools/`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/). They include comprehensive audit logging (`{tool_name, input, latency_ms, status}`).

### 1. FastMCP Tools (`mcp_server/server.py`)

- **`tavily_search(query: str, topic: str = "general") -> dict`**  
  *Function*: Searches the web using Tavily API for real-time travel recommendations, local attractions, and current news.
- **`serp_search(query: str) -> dict`**  
  *Function*: Performs Google searches via SerpAPI to extract organic search snippets and metadata.
- **`maps_tool(place: str) -> dict`**  
  *Function*: Resolves place names to geographic coordinates (`lat`, `lon`), address details, and bounding boxes via OpenStreetMap Nominatim.
- **`weather_tool(location: str) -> dict`**  
  *Function*: Retrieves multi-day weather forecasts, temperature ranges, humidity, wind conditions, and monsoon risk indices.
- **`budget_tool(days: int) -> dict`**  
  *Function*: Calculates estimated lodging, food, local transport, and total budget for a specified trip duration.
- **`clothing_tool(weather: str) -> list[str]`**  
  *Function*: Generates packing recommendations based on expected weather condition strings.
- **`flight_price_tool(origin: str, destination: str, departure_date: str, adults: int, max_results: int) -> dict`**  
  *Function*: Fetches flight offers between IATA airport codes via SerpAPI Google Flights engine with Tavily search fallback.
- **`visa_requirement_tool(passport_country: str, destination_country: str) -> dict`**  
  *Function*: Looks up country passport visa rules (`visa free`, `visa on arrival`, `e-visa`, `visa required`) from bundled dataset.
- **`train_search_tool(origin: str, destination: str, travel_date: str, preferred_class: str) -> dict`**  
  *Function*: Searches IRCTC Indian Railways schedules, seat availability, and class fares (1A, 2A, 3A, SL, Vande Bharat).
- **`bus_search_tool(origin: str, destination: str, travel_date: str, bus_type: str) -> dict`**  
  *Function*: Searches intercity bus aggregator schedules, ratings, and ticket pricing.
- **`ground_transport_tool(city: str, from_location: str, to_location: str, distance_km: float, vehicle_type: str) -> dict`**  
  *Function*: Computes ground transfer times and costs for cabs, autos, and metros in Indian cities.

---

### 2. Specialized Engine Utilities

- **`detect_workspace_disruptions(workspace_id: str) -> list[DisruptionAlert]`**  
  *[`tools/disruption_recovery.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/disruption_recovery.py)*: Scans active trips for flight cancellations, road closures, or bad weather.
- **`execute_disruption_recovery(workspace_id: str, alert_id: str, approved_option: dict, approved: bool) -> tuple`**  
  *[`tools/disruption_recovery.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/disruption_recovery.py)*: Applies chosen recovery option to trip workspace, adjusting times and costs.
- **`create_workspace(thread_id: str, itinerary_text: str) -> TripWorkspace`**  
  *[`tools/workspace_ops.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/workspace_ops.py)*: Parses raw Markdown itinerary into editable SQLite workspace model with activities, transit times, and budget stats.
- **`add_note(workspace_id: str, author_id: str, note_text: str)`**  
  *[`tools/workspace_ops.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/workspace_ops.py)*: Appends trip notes for collaborative trip planning.
- **`generate_share_link(workspace_id: str, permission: str, thread_id: str) -> str`**  
  *[`tools/workspace_ops.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/workspace_ops.py)*: Creates secure read-only (`view`) or editable (`edit`) share token links.
- **`export_to_ics(workspace_id: str) -> str`**  
  *[`tools/workspace_ops.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/workspace_ops.py)*: Generates iCalendar (`.ics`) file data for syncing trip activities to Google/Apple Calendar.
- **`export_offline_bundle(workspace_id: str) -> str`**  
  *[`tools/offline_exporter.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/offline_exporter.py)*: Packages workspace JSON, Markdown itinerary, tickets, and emergency guides into a downloadable `.zip` file.
- **`translate_phrase(phrase: str, target_language: str) -> dict`**  
  *[`tools/translator_tool.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/tools/translator_tool.py)*: Translates travel phrases and generates phonetic guides for local pronunciation.
- **`get_agent_performance_summary() -> dict`**  
  *[`services/performance_summary.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/services/performance_summary.py)*: Computes average agent runtime latencies, success rates, and token counts.
- **`list_permission_denials() -> list[dict]`**  
  *[`mcp_server/permission_enforcer.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/mcp_server/permission_enforcer.py)*: Audits blocked or unauthorized tool execution attempts.

---

## 📱 Streamlit Dashboard Tabs

The upgraded Streamlit interface (`streamlit_app.py`) presents 7 specialized tabs:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│  ✈️ Vazhikaatti_AI — Autonomous Multimodal Travel Intelligence Platform                │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [✨ Travel Report] [🗺️ Itinerary] [👤 Traveler Profile] [🧠 Memories] [🌐 Research]... │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

1. **✨ Travel Report**: Renders the complete, synthesized AI Travel Report with markdown formatting, key highlights, and recommended travel tips.
2. **🗺️ Itinerary**: Displays day-by-day schedules with activity start/end times, transit gaps, and location markers.
3. **👤 Traveler Profile**: Interactive grid displaying explicit vs. inferred preference cards (`Budget`, `Transport`, `Climate`, `Style`, `Destinations`, `Food`) alongside an edit/save form.
4. **🧠 Memories**: Visual list of vector memory items retrieved from `Episodic`, `Semantic`, and `Procedural` lanes.
5. **🌐 Research**: Displays research sub-tasks, key findings bullets, and click-through source link cards.
6. **🗂️ Persistent Workspace**:
   - Visual day-by-day activity timelines with time budget health (`✓ On schedule` vs. `⚠ Over 14h`).
   - Activity tag badges (`♿ Accessible`, `👨‍👩‍👧 Family`, `🥗 Dietary`, `🌈 LGBTQIA+`).
   - Interactive trip notes editor & display.
   - Share token generator for collaborators.
   - Disruption scanner & 1-click recovery execution.
   - Quick phrase translator with phonetic guide.
   - Calendar `.ics` and offline `.zip` bundle export download buttons.
7. **🛠️ Control Plane**:
   - Live agent system performance metrics JSON viewer.
   - System prompt registry & version selection viewer.
   - MCP permission denial audit log viewer.
   - Manual admin decision override trigger (when `DEBUG_MODE` is enabled).

---

## 📊 Observability & Eval Harness

### 1. OpenTelemetry (OTLP) & SigNoz Telemetry
- Configured in [`config/otlp_config.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/config/otlp_config.py).
- Records span metrics for every node invocation: `node.name`, `model.name`, `latency_ms`, `input_tokens`, `output_tokens`, and `cost_usd`.

### 2. Population Stability Index (PSI) Drift Monitor
Monitors behavioral signals across execution windows to detect system drift:
1. `avg_itinerary_length_words`
2. `pct_findings_flagged_low_confidence`
3. `avg_agents_invoked_per_run`
4. `avg_critic_revision_rate`
5. `avg_cost_per_run_usd`

### 3. RAGAS Quality Gate
- Automated evaluation harness in [`scripts/run_eval.py`](file:///d:/Dakshin_learn/Personal_Projects/Vazhikaatti_AI/scripts/run_eval.py).
- Evaluates benchmark queries on **Faithfulness**, **Context Precision**, **Context Recall**, and **Groundedness**.
- Quality gate threshold: `faithfulness >= 0.85`.

---

## ⚙️ Configuration

Create a `.env` file from `.env.example`:

```bash
# --- Core LLM Provider ---
GROQ_API_KEY=gsk_your_groq_api_key_here

# --- Web Intelligence & Tools ---
TAVILY_API_KEY=tvly-your_tavily_api_key_here
SERPAPI_API_KEY=your_serpapi_key_here
OPENWEATHER_API_KEY=your_openweather_key_here
WEATHER_API_KEY=your_weatherapi_key_here

# --- FastMCP Tool Transport ---
MCP_HOST=0.0.0.0
MCP_PORT=8765
MCP_SERVER_URL=http://localhost:8765/mcp

# --- Observability & Telemetry ---
SIGNOZ_OTLP_ENDPOINT=http://localhost:4318
OTLP_SERVICE_NAME=vazhikaatti-ai

# --- Notifications ---
WHATSAPP_API_TOKEN=your_whatsapp_token_here
```

---

## 📄 License

MIT License © 2026 Vazhikaatti_AI Team