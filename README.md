<div align="center">

# Vazhikaatti_AI — Autonomous Multimodal Travel Intelligence Platform

### Hierarchical Multi-Agent Architecture powered by LangGraph, MCP, Vision & RAG

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-FF6B6B?style=for-the-badge&logo=graphql&logoColor=white)](https://github.com/langchain-ai/langgraph)
[![FastMCP](https://img.shields.io/badge/FastMCP-Tool_Server-00B4D8?style=for-the-badge&logo=fastapi&logoColor=white)](https://github.com/jlowin/fastmcp)
[![Groq](https://img.shields.io/badge/Groq-LLMs_&_Vision-F55036?style=for-the-badge&logo=groq&logoColor=white)](https://groq.com)
[![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-OTLP_SigNoz-7B2CBF?style=for-the-badge&logo=opentelemetry&logoColor=white)](https://opentelemetry.io)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=for-the-badge)](LICENSE)

<br/>

> **Vazhikaatti_AI** is a production-grade, hierarchical multimodal travel intelligence system. It features complexity-aware orchestration, hybrid 3-lane vector retrieval with cross-encoder reranking, NetworkX graph multi-hop querying, Model Context Protocol (MCP) HTTP tool transport, Human-in-the-Loop safety escalations, OpenTelemetry observability with PSI drift monitoring, and Qwen2.5-VL / Llama-3.2 Vision moodboard preference seeding.

<br/>

[🚀 Quick Start](#-quick-start) · [🏗️ System Architecture](#%EF%B8%8F-system-architecture) · [🤖 Agent Nodes](#-agent-nodes) · [🛠️ MCP Tools](#%EF%B8%8F-mcp-tools) · [📊 Observability & Eval](#-observability--eval-harness) · [⚙️ Configuration](#%EF%B8%8F-configuration)

</div>

---

## 🚀 Quick Start

### Option A: Production Deployment with Docker Compose (Recommended)

1. **Clone the Repository & Set Environment Variables**:
   ```bash
   git clone https://github.com/Dakshin10/Vazhikaatti_AI.git
   cd Vazhikaatti_AI
   cp .env.example .env
   ```
   *Edit `.env` and insert your `GROQ_API_KEY` and `TAVILY_API_KEY`.*

2. **Launch full stack via Docker Compose**:
   ```bash
   docker compose up --build
   ```

3. **Access Services**:
   - **Gradio Web Interface**: [http://localhost:7860](http://localhost:7860)
   - **MCP Tool Server Endpoint**: [http://localhost:8765/mcp](http://localhost:8765/mcp)
   - **MCP Healthcheck**: [http://localhost:8765/health](http://localhost:8765/health)

---

### Option B: Local Python Virtual Environment (Dev Path)

1. **Setup Python 3.11+ environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Run Pytest Test Suite**:
   ```bash
   make test
   # or: python -m pytest tests/ -v
   ```

3. **Run RAGAS Evaluation Harness & Faithfulness Quality Gate**:
   ```bash
   make eval
   # or: python scripts/run_eval.py
   ```

4. **Launch Application Locally**:
   ```bash
   python app.py
   ```

---

## 🏗️ System Architecture

```mermaid
graph TD
    User([👤 User Request + 📸 Photos]) --> OrchestratorNode[🧠 Orchestrator Node<br/>llama-3.1-8b-instant]
    
    subgraph Phase1["Phase 1: Complexity Classification & Planning"]
        OrchestratorNode -->|SIMPLE| MemSimple[💾 Memory Simple Lane]
        OrchestratorNode -->|STANDARD / COMPLEX| ProfileNode[👤 Profile Node + 📸 Vision Agent]
    end

    subgraph Phase6["Phase 6: Multimodal Vision Seeding"]
        ProfileNode -->|Qwen2.5-VL / Llama-3.2-Vision| VisionAgent[📸 Vision Agent<br/>Extracts aesthetic_tags & travel_style]
        VisionAgent -->|Confidence >= 0.3| MergeProfile[Merge into UserProfile<br/>Explicit Text > Inferred Images]
    end

    subgraph Phase2["Phase 2: Hybrid Retrieval & Graph RAG"]
        MergeProfile --> HybridRetriever[💾 Hybrid Retriever]
        MemSimple --> HybridRetriever
        HybridRetriever --> BM25[BM25 Sparse Search]
        HybridRetriever --> Dense[ChromaDB Dense Vector]
        BM25 & Dense --> RRF[Reciprocal Rank Fusion k=60]
        RRF --> CrossEncoder[Cross-Encoder Reranker<br/>ms-marco-MiniLM-L-6-v2]
        CrossEncoder --> Top5[Top-5 Fused Context]
        HybridRetriever --> GraphStore[🕸️ NetworkX Multi-Hop Graph]
    end

    subgraph Phase3["Phase 3: FastMCP Tool Server"]
        Top5 --> ParallelWorkers[🌐 Parallel Research Workers<br/>Send map-reduce]
        ParallelWorkers --> MCPClient[⚡ MCP Client]
        MCPClient --> MCPServer[📡 MCP HTTP Server :8765]
        MCPServer --> TavilyTool[Tavily Search]
        MCPServer --> MapsTool[Google Maps / Geopy]
        MCPServer --> FlightTool[Flight Pricing]
        MCPServer --> VisaTool[Visa Requirements]
    end

    subgraph Phase4["Phase 4: HITL Safety Escalation"]
        ParallelWorkers --> FindingConf[🛡️ FindingConfidence Tagging]
        FindingConf -->|Category != General & Conf < 0.75| HITLNode[⏸️ HITL Interrupt Node]
        HITLNode -->|Resume Command| SupervisorNode[🧭 Supervisor Node]
        FindingConf -->|Conf >= 0.75| SupervisorNode
    end

    subgraph Phase1Loop["Phase 1: Replan & Critic Reflection Loop"]
        SupervisorNode -->|Needs Replan & replan_used=False| ReplanNode[🔄 Replan Node]
        ReplanNode --> OrchestratorNode
        SupervisorNode -->|Approved| ItineraryNode[📅 Itinerary Agent]
        ItineraryNode --> CriticNode[🧐 Critic Reflection Node]
        CriticNode -->|Needs Revision & critic_revision_used=False| RevisionNode[✏️ Itinerary Revision Node]
        RevisionNode --> ItineraryNode
        CriticNode -->|PASS| SummarizerNode[📝 Summarizer Agent]
    end

    subgraph Phase5["Phase 5: Observability & Quality Gate"]
        SummarizerNode --> OTLPExporter[📊 OTLP Spans & SigNoz Exporter]
        OTLPExporter --> PSIMonitor[📈 Population Stability Index Drift Monitor]
        PSIMonitor --> RAGASEval[🎯 RAGAS Quality Gate<br/>Faithfulness >= 0.85]
    end
```

---

## 🤖 Agent Nodes

| Agent / Node | Model / Provider | Function & Key Capabilities |
|---|---|---|
| **`orchestrator_node`** | Groq `llama-3.1-8b-instant` | Classifies query complexity (`SIMPLE`, `STANDARD`, `COMPLEX`) and dynamically routes state execution |
| **`planner_node`** | Groq `llama-3.3-70b-versatile` | Decomposes high-level requests into granular research sub-tasks |
| **`profile_node`** | Custom Python logic | Maintains traveler profile persistence with explicit vs inferred source tracking |
| **`vision_agent`** | Groq `llama-3.2-11b-vision-preview` | Extracts aesthetic tags and travel style from moodboard photos with confidence thresholding |
| **`research_agent`** | Multi-query decomposition | Runs parallel tool execution via FastMCP HTTP transport and calculates `FindingConfidence` scores |
| **`human_review_node`** | LangGraph `interrupt()` | Escalates safety-critical visa, medical, border, and budget claims for human verification |
| **`supervisor_node`** | Groq `llama-3.3-70b-versatile` | Evaluates research completeness and triggers replan scope adjustment if missing facts remain |
| **`critic_node`** | Groq `llama-3.3-70b-versatile` | Performs reflection quality check on generated itineraries (cap 1x revision) |
| **`summarizer_node`** | Groq `llama-3.3-70b-versatile` | Synthesizes final report, emits OTLP run metrics, and updates procedural memory patterns |

---

## 🛠️ MCP Tools

All tools are exposed via FastMCP HTTP Streamable transport at `http://localhost:8765/mcp`:

1. `tavily_search` — Real-time web intelligence and semantic search
2. `serp_search` — Google search organic results & snippet extraction
3. `maps_tool` — Geolocation distance, coordinates, and driving estimates
4. `weather_tool` — Historical and seasonal climate forecasts
5. `budget_tool` — Expense estimations across transport, dining, and lodging
6. `clothing_tool` — Packing list recommendations based on climate
7. `flight_price_tool` — Multi-carrier flight route pricing estimates
8. `visa_requirement_tool` — Country-to-country entry visa and passport validity lookup

---

## 📊 Observability & Eval Harness

### OpenTelemetry (OTLP) & SigNoz Tracing
- Custom tracer provider configured via `config/otlp_config.py`.
- Emits span attributes: `node.name`, `model.name`, `latency_ms`, `tool.name`, `input_tokens`, `output_tokens`, and `cost_usd`.

### Population Stability Index (PSI) Drift Monitor
Monitors 5 core behavioral signals comparing baseline (50 runs) vs current window (10 runs):
1. `avg_itinerary_length_words`
2. `pct_findings_flagged_low_confidence`
3. `avg_agents_invoked_per_run`
4. `avg_critic_revision_rate`
5. `avg_cost_per_run_usd`

### RAGAS Evaluation Quality Gate
- Evaluates 12 hand-authored gold queries across Faithfulness, Context Precision, Context Recall, and Groundedness using Groq 70B judge.
- **Quality Gate**: Aggregate `faithfulness >= 0.85` enforced (`failed_checks: 0`).

---

## ⚙️ Configuration

Copy `.env.example` to `.env` and fill in credentials:

```bash
# Core API Keys
GROQ_API_KEY=gsk_...
TAVILY_API_KEY=tvly-...

# MCP Transport
MCP_HOST=0.0.0.0
MCP_PORT=8765
MCP_SERVER_URL=http://localhost:8765/mcp

# Observability (Optional)
SIGNOZ_OTLP_ENDPOINT=http://localhost:4318
OTLP_SERVICE_NAME=vazhikaatti-ai
```

---

## 📄 License

MIT License © 2026 Vazhikaatti_AI Team