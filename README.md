<div align="center">

# Vazhikaatti_AI — Autonomous Multimodal Travel Intelligence Platform

### Hierarchical Multi-Agent Architecture powered by LangGraph, FastMCP, Vision, Graph RAG & In-Trip Disruption Recovery

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-FF6B6B?style=for-the-badge&logo=graphql&logoColor=white)](https://github.com/langchain-ai/langgraph)
[![FastMCP](https://img.shields.io/badge/FastMCP-Tool_Server-00B4D8?style=for-the-badge&logo=fastapi&logoColor=white)](https://github.com/jlowin/fastmcp)
[![Groq](https://img.shields.io/badge/Groq-LLMs_&_Vision-F55036?style=for-the-badge&logo=groq&logoColor=white)](https://groq.com)
[![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-OTLP_SigNoz-7B2CBF?style=for-the-badge&logo=opentelemetry&logoColor=white)](https://opentelemetry.io)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=for-the-badge)](LICENSE)

<br/>

> **Vazhikaatti_AI** is an enterprise-grade, hierarchical multi-agent multimodal travel intelligence and dynamic execution platform. It integrates adaptive complexity orchestration (`SIMPLE`, `STANDARD`, `COMPLEX`), 3-lane hybrid vector retrieval with cross-encoder reranking, NetworkX multi-hop graph querying, FastMCP HTTP tool transport with circuit-breaker fallbacks, Human-in-the-Loop (HITL) safety escalations, persistent post-run Trip Workspaces, real-time in-trip disruption recovery, India-localized transport calculation engines, and automated OTLP telemetry with RAGAS quality gates.

<br/>

[🚀 Quick Start](#-quick-start) · [🏗️ Architecture & Control Flow](#%EF%B8%8F-architecture--control-flow) · [🤖 Full Agent Suite](#-full-agent-suite) · [🛠️ Tools & Engine Suite](#%EF%B8%8F-tools--engine-suite) · [📊 Observability & Eval Harness](#-observability--eval-harness) · [⚙️ Configuration](#%EF%B8%8F-configuration)

</div>

---

## 🚀 Quick Start

### Option A: Production Deployment with Docker Compose (Recommended)

1. **Clone the Repository & Setup Environment**:
   ```bash
   git clone https://github.com/Dakshin10/Vazhikaatti_AI.git
   cd Vazhikaatti_AI
   cp .env.example .env
   ```
   *Insert your `GROQ_API_KEY`, `TAVILY_API_KEY`, and optional third-party tool keys in `.env`.*

2. **Build and Launch Stack**:
   ```bash
   docker compose up --build
   ```

3. **Access Services**:
   - **Gradio Web Interface**: [http://localhost:7860](http://localhost:7860)
   - **FastMCP Tool Server**: [http://localhost:8765/mcp](http://localhost:8765/mcp)
   - **FastMCP Healthcheck**: [http://localhost:8765/health](http://localhost:8765/health)

---

### Option B: Local Virtual Environment (Developer Path)

1. **Initialize Python 3.11+ Environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Execute Full Test Suite**:
   ```bash
   python -m pytest tests/ -v
   # or via Makefile:
   make test
   ```

3. **Run RAGAS Quality Gate Evaluation**:
   ```bash
   python scripts/run_eval.py
   # or via Makefile:
   make eval
   ```

4. **Launch Application Locally**:
   ```bash
   python app.py
   ```

---

## 🏗️ Architecture & Control Flow

```mermaid
graph TD
    User([👤 User Request + 📸 Photos]) --> IntakeNode[📋 Intake Node<br/>Extracts Trip Constraints & Ambiguities]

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
        ParallelSend --> GraphRAG[🕸️ NetworkX Multi-Hop Graph RAG]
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

## 🤖 Full Agent Suite

The platform utilizes an 18-agent state machine orchestrated via LangGraph:

| Agent / Node | Model / Engine | Core Capability & Responsibilities |
|---|---|---|
| **`intake_node`** | `run_intake_agent` | Parses query constraints (destination, start date, budget, travelers) and flags missing critical fields. |
| **`clarification_node`** | LangGraph `interrupt()` | Pauses execution to solicit missing critical parameters directly from the user. |
| **`planner_node`** | Groq `llama-3.3-70b-versatile` | Decomposes high-level requests into granular, parallel research sub-tasks. |
| **`orchestrator_node`** | Groq `llama-3.1-8b-instant` | Classifies query complexity (`SIMPLE`, `STANDARD`, `COMPLEX`) and assigns execution routing & pass budgets. |
| **`profile_node`** | Custom Python Engine | Manages user preference state, maintaining explicit text preferences over inferred vision attributes. |
| **`vision_agent`** | Groq `llama-3.2-11b-vision` | Extracts aesthetic tags and travel styles from moodboard photos with confidence thresholding. |
| **`research_agent`** | Multi-Query Engine | Executes map-reduce research tasks over FastMCP, tagging findings with `FindingConfidence` scores. |
| **`simple_research_node`** | Direct FastMCP Worker | Single-pass bypass worker for rapid responses to low-complexity queries. |
| **`supervisor_node`** | Groq `llama-3.3-70b-versatile` | Evaluates research completeness and triggers scope adjustment if missing key information. |
| **`replan_check_node`** | Scope Keyword Heuristic | Detects closure signals, strikes, or price spikes >30% and triggers targeted replanning. |
| **`human_review_node`** | LangGraph `interrupt()` | Escalates safety-critical visa, medical, border, and budget claims for human verification. |
| **`itinerary_agent`** | Groq `llama-3.3-70b-versatile` | Synthesizes daily schedule variants (Balanced, Fast-Paced, Budget, Luxury) with realistic transit windows. |
| **`critic_node`** | Groq `llama-3.3-70b-versatile` | Performs reflection quality checks enforcing profile constraints, pace limits, and logical order. |
| **`disruption_agent`** | Disruption Recovery Engine | Evaluates real-time flight cancellations, severe weather alerts, or road closures and generates alternate re-routes. |
| **`group_agent`** | Group Consensus Engine | Merges conflicting preferences from multi-traveler groups and computes fair cost allocations. |
| **`savings_agent`** | Deal Optimization Engine | Identifies cost-saving opportunities, regional transit hacks, and budget trade-offs. |
| **`trust_recommendation_agent`** | Verified Review Scraper | Scores local attractions based on community feedback, safety indices, and verified reviews. |
| **`summarizer_node`** | Groq `llama-3.3-70b-versatile` | Generates final Markdown trip guide, updates procedural memory, and emits OpenTelemetry spans. |

---

## 🛠️ Tools & Engine Suite

### 1. FastMCP HTTP Tool Transport (`:8765/mcp`)
All external intelligence tool calls are exposed via FastMCP streamable transport:
- `tavily_search` — Real-time web intelligence and semantic search
- `serp_search` — Organic Google Search snippets and metadata
- `maps_tool` — Distance, coordinates, transit times, and driving estimates
- `weather_tool` — Multi-day weather forecasts via OpenWeatherMap & WeatherAPI
- `budget_tool` — Lodging, dining, and activity expense estimations
- `clothing_tool` — Climate-aware packing recommendations
- `flight_price_tool` — Google Flights & flight pricing lookups via SerpAPI
- `visa_requirement_tool` — Passport validity and visa entry requirements by country

### 2. India Regional Travel & Pricing Engine (`tools/pricing_india.py`)
- **Rail Pricing**: IRCTC 1A, 2A, 3A, Sleeper, and Vande Bharat Express fare models.
- **Local Transit**: State RTC buses, auto-rickshaw per-km pricing, and cab aggregators.
- **B2B Billing**: Integrated GST Invoice generation (`tools/gst_invoice.py`).

### 3. In-Trip Disruption Recovery (`tools/disruption_recovery.py`)
- Detects trip anomalies (cancelled flights, weather warnings, venue closures).
- Computes alternate itineraries and immediate local workarounds.

### 4. Persistent Trip Workspaces (`tools/workspace_ops.py`)
- Auto-generates structured post-run workspaces stored in JSON database.
- Supports candidate selection, day-by-day modifications, and versioning.

### 5. Multi-Supplier Fallback & Resiliency (`tools/supplier_fallback.py`)
- Circuit breaker pattern across primary, secondary, and tertiary search APIs.

### 6. Offline Trip Package Exporter (`tools/offline_exporter.py`)
- Compiles complete itineraries, maps, emergency contacts, and tickets into offline Markdown, JSON, and PDF packages.

### 7. Real-Time Translation & Local Phrasebook (`tools/translator_tool.py`)
- Contextual travel translation for emergency, transport, dining, and navigation scenarios.

---

## 📊 Observability & Eval Harness

### OpenTelemetry (OTLP) & SigNoz Integration
- Custom telemetry configured in `config/otlp_config.py`.
- Emits span attributes: `node.name`, `model.name`, `latency_ms`, `tool.name`, `input_tokens`, `output_tokens`, and `cost_usd`.

### Population Stability Index (PSI) Drift Monitor
Monitors behavioral signals across execution windows to detect system drift:
1. `avg_itinerary_length_words`
2. `pct_findings_flagged_low_confidence`
3. `avg_agents_invoked_per_run`
4. `avg_critic_revision_rate`
5. `avg_cost_per_run_usd`

### RAGAS Quality Gate
- Gold test suite of 12 benchmark travel queries.
- Metrics evaluated: **Faithfulness**, **Context Precision**, **Context Recall**, and **Groundedness**.
- Quality Gate threshold: `faithfulness >= 0.85` enforced (`failed_checks: 0`).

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