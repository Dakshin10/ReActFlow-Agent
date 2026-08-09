<div align="center">


# Vazhikaatti_AI

### Hierarchical Multi-Agent AI Travel Intelligence Platform

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-FF6B6B?style=for-the-badge&logo=graphql&logoColor=white)](https://github.com/langchain-ai/langgraph)
[![Groq](https://img.shields.io/badge/Groq-LLM-F55036?style=for-the-badge&logo=groq&logoColor=white)](https://groq.com)
[![Gradio](https://img.shields.io/badge/Gradio-UI-FF7C00?style=for-the-badge&logo=gradio&logoColor=white)](https://gradio.app)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-RAG-4A90D9?style=for-the-badge&logo=databricks&logoColor=white)](https://www.trychroma.com)
[![Tavily](https://img.shields.io/badge/Tavily-Search-00B4D8?style=for-the-badge&logo=searchengin&logoColor=white)](https://tavily.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-22C55E?style=for-the-badge)](LICENSE)

<br/>

> **Vazhikaatti_AI** is a production-grade, hierarchical multi-agent system that researches, plans, and generates comprehensive, personalized travel itineraries — powered by **LangGraph**, **Groq LLMs**, **RAG memory**, and real-time web intelligence. Features complexity-aware orchestration, automatic re-planning on scope changes, and a critic-reflection loop for itinerary quality assurance.

<br/>

[🚀 Quick Start](#-quick-start) · [🏗️ Architecture](#%EF%B8%8F-architecture) · [🤖 Agents](#-agents) · [🛠️ Tools](#%EF%B8%8F-tools) · [💡 Features](#-features) · [⚙️ Configuration](#%EF%B8%8F-configuration)

</div>

---

## 💡 Features

<table>
<tr>
<td width="50%">

### 🧠 Hierarchical Orchestration
- **10 specialized AI nodes** with adaptive routing
- **Complexity classifier** — SIMPLE / STANDARD / COMPLEX
- **Parallel research workers** via `Send()` map-reduce
- **Supervisor feedback loop** with autonomous retry logic
- **Replan safety valve** for scope-changing signals
- **Critic reflection loop** for itinerary quality assurance

</td>
<td width="50%">

### 🌐 Real-Time Web Intelligence
- **Tavily Search** — AI-optimized semantic web search
- **SerpAPI Google Search** — organic results and snippets
- **Geolocation intelligence** via Maps tool
- **Weather & budget** context tools

</td>
</tr>
<tr>
<td width="50%">

### 💾 Persistent RAG Memory
- **ChromaDB vector store** — semantic similarity retrieval
- **HuggingFace embeddings** — `all-MiniLM-L6-v2`
- **Traveler profile persistence** — JSON-based user model
- **Cross-session memory** — personalization across queries

</td>
<td width="50%">

### ✨ Premium Gradio Dashboard
- **Live execution pipeline** visualizer with animations
- **Streaming agent output** — real-time node-by-node updates
- **Rich prose travel reports** with Merriweather typography
- **Editable traveler profile** with instant persistence

</td>
</tr>
</table>

---

## 🏗️ Architecture

<div align="center">

![Architecture Diagram](images/architecture.png)

</div>

### Graph Execution Flow

```
User Query
    │
    ▼
┌─────────────┐      ┌────────────────────────────────────────────────────┐
│ 🧠 Planner  │────▶│ 🎯 Orchestrator  (classifies query complexity)      │
│ Agent       │      │    SIMPLE → skip Profile, single research worker    │
│  (replan ◀──┼──┐  │    STANDARD → full 7-node pipeline                  │
│  context    │  │  │    COMPLEX  → full pipeline + extra research passes  │
└─────────────┘  │  └────────────────┬────────────────┬───────────────────┘
                 │                   │ STANDARD/COMPLEX│ SIMPLE
                 │          ┌────────▼───────┐  ┌──────▼──────────────────┐
                 │          │ 💾 Memory+     │  │ 💾 Memory (SIMPLE)      │
                 │          │    Profile     │  └──────┬──────────────────┘
                 │          └────────┬───────┘         │
                 │    Parallel Send()│                 │ single call
                 │       ┌──────────▼──────────┐  ┌───▼────────────────┐
                 │       │ 🌐 Research Workers │  │ 🌐 Research Worker │
                 │       │   × up to 3 tasks   │  │   (1 task only)    │
                 │       └──────────┬──────────┘  └───┬────────────────┘
                 │              Merge│ + Reduce        │
                 │                  └────────┬─────────┘
                 │                           ▼
                 │               ┌───────────────────────┐
                 │               │ 🧭 Supervisor Agent   │
                 │               │ approve / retry loop  │
                 │               └───────────┬───────────┘
                 │                           │ approve
                 │               ┌───────────▼───────────────────────────┐
                 │               │ 🔄 Replan Check Node                  │
                 │               │  keyword scan + 30% price spike check  │
                 └───────────────┤  replan_used cap (max 1 replan/run)   │
                   replan_context│  OR: COMPLEX extra research pass dec.  │
                                 └───────────┬───────────────────────────┘
                                             │ proceed
                             ┌───────────────▼───────────────┐
                             │       📅 Itinerary Agent      │◀─────────┐
                             └───────────────┬───────────────┘          │
                                             │                  critic_feedback
                             ┌───────────────▼───────────────────────────┐
                             │ 🔍 Critic Node (llama-3.3-70b-versatile)  │
                             │  Compares itinerary vs profile + research  │
                             │  verdict: pass → summarizer                │
                             │  verdict: revise + cap not used → itinerary│
                             │  (hard cap: 1 revision per run)            │
                             └───────────┬───────────────────────────────┘
                                         │ pass (or cap used)
                         ┌───────────────▼───────────────┐
                         │       📝 Summarizer Agent     │
                         │  (saves to RAG memory)        │
                         └───────────────┬───────────────┘
                                         │
                                         ▼
                             ✅  Final Travel Report
```

### Key Design Patterns

| Pattern | Implementation |
|---|---|
| **Map-Reduce** | `Send()` dispatches `N` parallel research tasks; `operator.add` reducer merges results |
| **State Typing** | `Annotated[list, operator.add]` on `research_results`, `sources`, `agent_logs` |
| **Supervisor Loop** | Conditional routing with retry cap (max 2), decision moved into node not router |
| **RAG Pipeline** | ChromaDB + HuggingFace embeddings for cross-session travel memory retrieval |
| **Profile Extraction** | Groq structured output → Pydantic `UserProfile` → persisted JSON |

---

## 🖥️ Interface Gallery

Here is a walk-through of the **ReActFlow-Agent** dashboard and execution workflow:

### 👤 Traveler Profile Configuration
Set your travel style, preferred transportation, food preferences, and climate style. The profile is automatically persisted locally as a JSON model and retrieved to guide all subsequent agent routing and recommendations.
<p align="center">
  <img src="images/TravellerProfile.png" alt="Traveler Profile" width="95%" style="border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.15);" />
</p>

### 🔍 Live Multi-Agent Research Execution
See the parallel agent execution live. As the planner node breaks down your query into independent tasks, parallel Groq research workers spin up, call Tavily/SerpAPI, and output live execution logs.
<p align="center">
  <img src="images/Research.png" alt="Live Research Execution" width="95%" style="border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.15);" />
</p>

### 💾 Semantic RAG Memory Retrieval
Before planning, the system performs a semantic similarity search in ChromaDB. Relevant historical preferences and past itineraries are injected as custom context to provide context-aware planning across sessions.
<p align="center">
  <img src="images/memories.png" alt="RAG Memory Context" width="95%" style="border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.15);" />
</p>

### 📅 Rich Day-by-Day Itinerary
The agent designs structured daily modules for Morning, Afternoon, Evening, Food, Transport, and Budget details.
<p align="center">
  <img src="images/itinery.png" alt="Day-by-Day Itinerary" width="95%" style="border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.15);" />
</p>

### 📄 Final Consolidated Travel Report
The end product is a beautifully synthesized markdown document containing local weather advice, attraction logs, budgeting projections, packing lists, itineraries, and citations.
<p align="center">
  <img src="images/Travel_report.png" alt="Consolidated Travel Report" width="95%" style="border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.15);" />
</p>

---

## 🤖 Agents

### 🧠 Planner Agent
**Model:** `llama-3.1-8b-instant`

Decomposes the user's raw travel query into **3 focused research sub-tasks** (capped to prevent TPM saturation). Uses structured output to return a `TravelPlan` with a `tasks: list[str]` field.

```python
Input:  { "user_query": "Plan a 7-day budget trip to Japan..." }
Output: TravelPlan(tasks=["Japan budget accommodation", "Tokyo transport", "Food guide"])
```

---

### 💾 Memory Agent
**Store:** ChromaDB + `sentence-transformers/all-MiniLM-L6-v2`

Performs semantic similarity search against all previous travel sessions and returns relevant context to personalize the current run.

```python
# Retrieval
memories = retrieve_memory(user_query)  # → List[Document]

# Storage (after summarizer)
save_memory(f"User Query:\n{query}\n\nFinal Response:\n{response}")
```

---

### 👤 Profile Agent
**Model:** `llama-3.1-8b-instant`

Extracts traveler preferences from the query and **merges them into the persistent profile**. Fields are deduplicated on lists and overwritten on scalars.

```python
class UserProfile(BaseModel):
    budget_style:          str       # "budget" | "mid-range" | "luxury"
    preferred_transport:   str       # "train" | "flight" | "car"
    climate_preference:    str       # "cold" | "hot" | "temperate"
    travel_style:          str       # "adventure" | "backpacker" | "luxury"
    favorite_destinations: list[str] # ["Japan", "Italy"]
    food_preferences:      list[str] # ["local", "sushi"]
```

---

### 🌐 Research Workers (Parallel)
**Model:** `llama-3.3-70b-versatile`

Each worker independently searches Tavily + SerpAPI and synthesizes results into a `ResearchResult` with `findings: list[str]` and `sources: list[Source]`. Results are **automatically merged** via the `operator.add` LangGraph reducer — no manual aggregation needed.

> **Why 70B here?** Smaller models (8B) fail to reliably call nested structured output schemas (`ResearchResult` containing `List[Source]`). The 70B model is essential for reliable tool-call generation.

---

### 🧭 Supervisor Agent
**Model:** `llama-3.1-8b-instant`

Quality-gates the research. Outputs `approve` or `retry`. Retry routes back to the Profile node for context re-enrichment. Hard cap at **2 retries** prevents infinite loops.

```python
class SupervisorDecision(BaseModel):
    decision: str   # "approve" | "retry"
    feedback: str   # Explanation for retry, or approval note
```

---

### 📅 Itinerary Agent
**Model:** `llama-3.3-70b-versatile`

Generates a **detailed day-by-day markdown itinerary** from the merged research findings. Each day includes Morning / Afternoon / Evening / Food / Transport / Budget sections.

---

### 📝 Summarizer Agent
**Model:** `llama-3.3-70b-versatile`

Synthesizes research findings, memories, itinerary, and sources into the **final comprehensive travel report** with all sections: Overview, Weather, Attractions, Food, Budget, Transport, Tips, Itinerary, and Sources. Saves the response to RAG memory for future sessions.

---

## 🛠️ Tools

| Tool | Description | API |
|---|---|---|
| `tavily_search` | AI-optimized semantic web search, returns clean structured results | Tavily |
| `serp_search` | Google organic search results + snippets via SerpAPI | SerpAPI |
| `maps_tool` | Geolocation, distance, and place data | Geopy |
| `weather_tool` | Weather context for destination planning | — |
| `budget_tool` | Budget estimation context | — |
| `clothing_tool` | Climate-based clothing recommendations | — |

---

## 📁 Project Structure

```
Vazhikaatti_AI/
│
├── app.py                    # Gradio dashboard + streaming runner
│
├── graph/
│   └── workflow.py           # LangGraph StateGraph definition (Phase 1 upgrade)
│
├── agents/
│   ├── planner_agent.py      # Task decomposition
│   ├── orchestrator_agent.py # ★ NEW: complexity classifier (SIMPLE/STANDARD/COMPLEX)
│   ├── profile_agent.py      # Preference extraction
│   ├── research_agent.py     # Web research + synthesis
│   ├── supervisor_agent.py   # Quality control + routing
│   ├── itinerary_agent.py    # Day-by-day schedule generation
│   ├── critic_agent.py       # ★ NEW: itinerary critic / reflection
│   ├── summarizer_agent.py   # Final report synthesis
│   └── react_agent.py        # ReAct reasoning agent (base)
│
├── tests/
│   ├── __init__.py
│   └── test_new_nodes.py     # ★ NEW: pytest suite for orchestrator/replan/critic
│
├── memory/
│   ├── rag_memory.py         # Save + retrieve from ChromaDB
│   ├── vector_store.py       # ChromaDB client initialization
│   ├── profile_memory.py     # JSON profile load/save
│   └── user_profile.json     # Persisted traveler profile
│
├── schemas/
│   ├── research_schema.py    # ResearchResult + Source models
│   ├── user_profile.py       # UserProfile Pydantic model
│   └── state.py              # Shared state types
│
├── tools/
│   ├── tavily_search.py      # Tavily web search tool
│   ├── serp_search.py        # SerpAPI Google search tool
│   ├── maps_tool.py          # Geolocation tool
│   ├── browser_tool.py       # Web scraping (deprecated)
│   ├── weather_tool.py       # Weather context tool
│   ├── budget_tool.py        # Budget estimation tool
│   └── clothing_tool.py      # Clothing recommendations
│
├── config/
│   └── langsmith_config.py   # LangSmith tracing setup
│
├── prompts/
│   └── prompts.py            # Shared prompt templates
│
├── images/                   # README assets
├── .env                      # API keys (see below)
├── .env.example              # Template
└── requirements.txt
```

---

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/Dakshin10/ReActFlow-Agent.git
cd ReActFlow-Agent
```

### 2. Create Virtual Environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure API Keys

Copy the example environment file and fill in your keys:

```bash
cp .env.example .env
```

```env
# .env
GROQ_API_KEY=gsk_...           # https://console.groq.com
TAVILY_API_KEY=tvly-...        # https://tavily.com
SERPAPI_API_KEY=...            # https://serpapi.com
LANGCHAIN_API_KEY=lsv2_...     # https://smith.langchain.com (optional tracing)
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=ReActFlow-Agent
```

### 5. Launch the App

```bash
python app.py
```

Open **http://127.0.0.1:7860** in your browser.

---

## ⚙️ Configuration

### Model Strategy

| Agent / Node | Model | Reason |
|---|---|---|
| Planner | `llama-3.1-8b-instant` | Simple list output, fast |
| **Orchestrator** | `llama-3.1-8b-instant` | Binary complexity classification, fast |
| Profile | `llama-3.1-8b-instant` | Flat Pydantic schema, fast |
| Research | `llama-3.3-70b-versatile` | Nested structured output reliability |
| Supervisor | `llama-3.1-8b-instant` | Binary decision, fast |
| Itinerary | `llama-3.3-70b-versatile` | Long-form quality markdown |
| **Critic** | `llama-3.3-70b-versatile` | Nuanced profile-vs-itinerary comparison |
| Summarizer | `llama-3.3-70b-versatile` | Comprehensive report quality |

> All agents have `max_retries=6` for automatic Groq rate-limit backoff.

### Tuning Parallelism

The planner is capped at **3 parallel research tasks** by default to stay within Groq's free-tier TPM limits. Upgrade your Groq plan to increase this:

```python
# graph/workflow.py — planner_node
tasks = result.tasks[:3]  # ← increase for paid tiers
```

---

## 🧩 LangGraph State Design

```python
class GraphState(TypedDict):
    user_query:         str
    tasks:              list
    # operator.add reducers — safe parallel merge across Send() branches
    research_results:   Annotated[list, operator.add]
    sources:            Annotated[list, operator.add]
    agent_logs:         Annotated[list, operator.add]
    retrieved_memories: list
    supervisor_feedback:str
    retry_count:        int
    decision:           str
    itinerary:          str
    user_profile:       dict
    final_response:     str
    # --- Phase 1 additions (plain scalars — NOT parallel-write targets) ---
    complexity:             str        # "simple" | "standard" | "complex"
    skip_agents:            list       # agents to skip (set by orchestrator)
    extra_research_passes:  int        # remaining extra passes (COMPLEX only)
    replan_context:         str        # injected finding text when replanning
    replan_used:            bool       # caps replanning at 1 per run
    critic_feedback:        list       # missing_elements from CriticDecision
    critic_revision_used:   bool       # caps critic revision at 1 per run
```

> **Critical:** `Annotated[list, operator.add]` is **required** on any key that receives writes from parallel `Send()` branches. Without it, LangGraph will deadlock or silently overwrite results.

---

## 🐛 Known Issues & Fixes Applied

| Issue | Root Cause | Fix |
|---|---|---|
| Graph freezes after research | Missing `operator.add` reducer on `research_results` | Added `Annotated[list, operator.add]` to all parallel keys |
| `UserProfile` 400 BadRequest | Groq returning `list[str]` fields as plain `str` | Added `Field(description="MUST be an array...")` to schema |
| Router state mutation | `state["retry_count"] += 1` inside a read-only router | Moved to `supervisor_node` return dict |
| 413 Request Too Large | Browser scraping 15,000+ chars into LLM context | Eliminated scraping; condensed to title+url+snippet only |
| 429 TPM Rate Limit | 17 parallel workers hitting Groq simultaneously | Capped planner at 3 tasks |
| Model decommissioned | `llama3-8b-8192` removed from Groq | Migrated to `llama-3.1-8b-instant` |
| Nested schema tool-call failure | 8B model can't call `ResearchResult + List[Source]` reliably | Research agent uses 70B model exclusively |

---

## 🗺️ Example Queries

```
Plan a 10-day budget winter trip to Japan for a solo college student who loves food and hiking
```
```
7-day luxury honeymoon in Maldives with underwater dining and spa experiences
```
```
3-day weekend budget city break in Amsterdam for two people who love museums and cycling
```
```
2-week backpacking route through Southeast Asia (Thailand, Vietnam, Cambodia) under $1500
```

---

## 📦 Requirements

```
gradio
langchain
langgraph
langchain-core
langchain-community
langchain-groq
langchain-tavily
langsmith
tavily-python
python-dotenv
google-search-results
beautifulsoup4
requests
chromadb
langchain-chroma
sentence-transformers
langchain-huggingface
geopy
pydantic
```

---



## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

<div align="center">

**Built with ❤️ using LangGraph · Groq · Gradio · ChromaDB**

*If you find this project useful, please consider giving it a ⭐*

</div>