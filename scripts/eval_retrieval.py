"""
scripts/eval_retrieval.py
-------------------------
Benchmark: Dense-only retrieval vs. Hybrid+Rerank retrieval.

Measures MRR@5 (Mean Reciprocal Rank at 5) on 10 hand-labeled travel queries.

Each labeled example specifies:
  - query:    The travel query string
  - relevant: A substring that MUST appear in the top-5 retrieved results
              for the query to count as a hit.

The script seeds the "semantic" ChromaDB lane with 10 labeled documents
before running, so the benchmark is self-contained (no live data required).

Usage:
    python scripts/eval_retrieval.py
"""

from __future__ import annotations

import os
import sys
import math
import textwrap

# Ensure project root is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Load API keys (needed if graph_store.py lazy-loads Groq)
from dotenv import load_dotenv
load_dotenv()

# Patch dummy key so ChromaDB/embeddings load even without real Groq key
os.environ.setdefault("GROQ_API_KEY", "benchmark-dummy-key")

# ---------------------------------------------------------------------------
# Labeled dataset — 10 travel queries + expected relevant fragment
# ---------------------------------------------------------------------------

LABELED_EXAMPLES = [
    {
        "query": "budget accommodation options in Tokyo for solo backpackers",
        "relevant": "Tokyo capsule hotel",
        "doc": (
            "Tokyo capsule hotel rooms start from ¥2,500/night. "
            "Popular hostels in Shinjuku and Asakusa offer dorm beds for ¥2,000–3,500. "
            "Best areas: Asakusa for culture, Shinjuku for nightlife access."
        ),
    },
    {
        "query": "winter weather and packing list for Japan trip",
        "relevant": "Japan winter temperature",
        "doc": (
            "Japan winter temperature ranges: Tokyo 2–12°C (Dec–Feb), Hokkaido -15–-5°C. "
            "Pack thermal layers, waterproof jacket, and sturdy walking boots. "
            "Hand warmers (kairo) available at every convenience store for ¥100."
        ),
    },
    {
        "query": "best food markets and street food in Bangkok",
        "relevant": "Bangkok street food",
        "doc": (
            "Bangkok street food highlights: Or Tor Kor Market for premium produce, "
            "Chatuchak Weekend Market for variety, Yaowarat (Chinatown) for dim sum. "
            "Average meal cost: 40–80 THB at street stalls, 150–300 THB at sit-down restaurants."
        ),
    },
    {
        "query": "train passes and rail transport in Japan",
        "relevant": "JR Pass",
        "doc": (
            "JR Pass (7-day): ¥50,000 — covers all Shinkansen routes except Nozomi/Mizuho. "
            "IC cards (Suica, Pasmo) work on local trains, subway, and buses. "
            "Purchase JR Pass before arrival; available at airports post-pandemic."
        ),
    },
    {
        "query": "visa requirements for Indian passport holder visiting Europe",
        "relevant": "Schengen visa",
        "doc": (
            "Schengen visa required for Indian passport holders visiting EU countries. "
            "Apply at embassy/VFS center 3–6 weeks before travel. "
            "Documents: bank statements (6 months), hotel bookings, travel insurance min €30,000."
        ),
    },
    {
        "query": "budget daily costs for backpacking Southeast Asia",
        "relevant": "Southeast Asia daily budget",
        "doc": (
            "Southeast Asia daily budget: Thailand ₿ $25–40/day, Vietnam $20–35/day, "
            "Cambodia $20–30/day. Budget includes hostel, local meals, transport. "
            "Avoid tourist restaurants near major sights (2–3× markup)."
        ),
    },
    {
        "query": "best time to visit Bali for good weather and fewer crowds",
        "relevant": "Bali dry season",
        "doc": (
            "Bali dry season: May–September. Peak crowds: July–August. "
            "Best compromise: May or September — sunny weather, fewer tourists, 20% cheaper hotels. "
            "Avoid December–March (wet season) for beach activities."
        ),
    },
    {
        "query": "luxury hotels and spa experiences in Maldives",
        "relevant": "Maldives overwater villa",
        "doc": (
            "Maldives overwater villa resorts: Four Seasons Landaa Giraavaru ($1,800+/night), "
            "Soneva Jani from $2,500/night with retractable roof. "
            "Budget alternative: guesthouses on local islands (Maafushi) $80–150/night."
        ),
    },
    {
        "query": "hiking trails and outdoor activities near Kyoto Japan",
        "relevant": "Arashiyama bamboo",
        "doc": (
            "Arashiyama bamboo grove hike: 30–45 min walk, free entry, best at 6–8am before crowds. "
            "Mount Kurama trail: 6km loop, 2–3 hours, passes Kurama-dera temple. "
            "Fushimi Inari: 4km torii gate trail to summit, 2–3 hours round trip."
        ),
    },
    {
        "query": "budget airline options for flying between European cities",
        "relevant": "Ryanair easyJet",
        "doc": (
            "Budget European airlines: Ryanair, easyJet, Wizz Air, Vueling. "
            "Book 6–8 weeks ahead for best prices. London–Barcelona from €20 one-way. "
            "Watch for baggage fees: Ryanair cabin bag policy changed 2024 — only personal item free."
        ),
    },
]

# ---------------------------------------------------------------------------
# Seeding and evaluation utilities
# ---------------------------------------------------------------------------

def seed_lane(docs: list[dict]) -> None:
    """Insert all labeled documents into the semantic lane."""
    from memory.rag_memory import save_memory
    print("📥 Seeding 'semantic' lane with 10 labeled documents...")
    for ex in docs:
        save_memory(ex["doc"], lane="semantic")
    print("   Done.\n")


def mrr_at_k(retrieved_docs, relevant_fragment: str, k: int = 5) -> float:
    """Compute MRR@k for a single query."""
    for rank, doc in enumerate(retrieved_docs[:k], start=1):
        if relevant_fragment.lower() in doc.page_content.lower():
            return 1.0 / rank
    return 0.0


def run_dense_baseline(query: str, k: int = 5):
    """Old dense-only similarity_search."""
    from memory.vector_store import get_lane
    store = get_lane("semantic")
    return store.similarity_search(query, k=k)


def run_hybrid(query: str, k: int = 5):
    """New hybrid retrieval pipeline."""
    from memory.hybrid_retriever import hybrid_retrieve
    return hybrid_retrieve(query, k=k, lane="semantic")


# ---------------------------------------------------------------------------
# Main benchmark
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 65)
    print("  Vazhikaatti_AI — Retrieval Benchmark: Dense vs. Hybrid+Rerank")
    print("=" * 65)
    print()

    # Seed the collection
    seed_lane(LABELED_EXAMPLES)

    dense_mrrs: list[float] = []
    hybrid_mrrs: list[float] = []

    header = f"{'#':>2}  {'Query (truncated)':45}  {'Dense':7}  {'Hybrid':7}"
    print(header)
    print("-" * len(header))

    for i, ex in enumerate(LABELED_EXAMPLES, start=1):
        query = ex["query"]
        relevant = ex["relevant"]

        # Dense-only
        try:
            dense_results = run_dense_baseline(query, k=5)
            dense_mrr = mrr_at_k(dense_results, relevant, k=5)
        except Exception as exc:
            print(f"   [WARN] Dense retrieval failed for query {i}: {exc}")
            dense_mrr = 0.0

        # Hybrid + rerank
        try:
            hybrid_results = run_hybrid(query, k=5)
            hybrid_mrr = mrr_at_k(hybrid_results, relevant, k=5)
        except Exception as exc:
            print(f"   [WARN] Hybrid retrieval failed for query {i}: {exc}")
            hybrid_mrr = 0.0

        dense_mrrs.append(dense_mrr)
        hybrid_mrrs.append(hybrid_mrr)

        truncated_query = textwrap.shorten(query, width=45, placeholder="…")
        dense_str  = f"{dense_mrr:.4f}" if dense_mrr  > 0 else "  miss"
        hybrid_str = f"{hybrid_mrr:.4f}" if hybrid_mrr > 0 else "  miss"
        improvement = "✅" if hybrid_mrr > dense_mrr else ("➡️ " if hybrid_mrr == dense_mrr else "⬇️ ")
        print(f"{i:>2}  {truncated_query:45}  {dense_str:7}  {hybrid_str:7}  {improvement}")

    print()
    mean_dense  = sum(dense_mrrs)  / len(dense_mrrs)
    mean_hybrid = sum(hybrid_mrrs) / len(hybrid_mrrs)
    delta = mean_hybrid - mean_dense
    delta_pct = (delta / max(mean_dense, 1e-9)) * 100

    print("=" * 65)
    print(f"  MRR@5  Dense-only : {mean_dense:.4f}")
    print(f"  MRR@5  Hybrid+Rerank: {mean_hybrid:.4f}  ({delta:+.4f} / {delta_pct:+.1f}%)")
    print("=" * 65)

    if mean_hybrid > mean_dense:
        print("\n  ✅ Hybrid+Rerank OUTPERFORMS dense-only retrieval.")
    elif mean_hybrid == mean_dense:
        print("\n  ➡️  Hybrid+Rerank performs EQUIVALENTLY to dense-only.")
    else:
        print("\n  ⚠️  Hybrid+Rerank underperforms — check cross-encoder or BM25 index.")


if __name__ == "__main__":
    main()
