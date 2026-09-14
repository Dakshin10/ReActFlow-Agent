"""
memory/memory_manager.py
-------------------------
Memory Manager Agent for Vazhikaatti_AI.

Decides whether newly discovered information provides future value and should be stored across:
- SEMANTIC (long-term preferences, destination knowledge)
- EPISODIC (current trip, session context)
- PROCEDURAL (reusable planning patterns, workflows)

Preserves existing MemorySaver API for LangGraph checkpointing.
"""

from __future__ import annotations

import logging
import hashlib
from typing import Any, List, Optional
from pydantic import BaseModel, Field

from langgraph.checkpoint.memory import MemorySaver
from memory.rag_memory import save_memory, retrieve_memory

logger = logging.getLogger("memory_manager")

# Preserved checkpoint instance for LangGraph backward compatibility
memory = MemorySaver()


class MemoryCandidate(BaseModel):
    """Structured memory candidate object for evaluation and storage."""
    content: str
    memory_type: str = Field(description="'SEMANTIC' | 'EPISODIC' | 'PROCEDURAL'")
    importance: float = Field(default=0.7, ge=0.0, le=1.0)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    persistence: str = Field(default="PERMANENT", description="'PERMANENT' | 'SESSION' | 'TTL'")
    ttl_days: Optional[int] = None
    source: str = "agentic_rag"
    provenance: str = "memory_manager_agent"
    deduplication_key: str = ""

    def model_post_init(self, __context: Any) -> None:
        if not self.deduplication_key:
            clean_content = self.content.strip().lower()[:150]
            self.deduplication_key = hashlib.md5(f"{self.memory_type}:{clean_content}".encode()).hexdigest()


class MemoryManagerAgent:
    """Agent evaluating future value of information and persisting to appropriate memory lanes."""

    def __init__(self, min_importance_threshold: float = 0.50):
        self.min_importance_threshold = min_importance_threshold

    def classify_and_evaluate(self, text: str, source: str = "user_interaction") -> MemoryCandidate:
        """Classifies text into SEMANTIC, EPISODIC, or PROCEDURAL and computes importance/persistence."""
        low_text = text.lower()

        if any(w in low_text for w in ["prefer", "preferred", "like", "love", "hate", "vegetarian", "allergic", "budget", "travel style", "user preference", "destination"]):
            mem_type = "SEMANTIC"
            importance = 0.90
            persistence = "PERMANENT"
            ttl = None
        elif any(w in low_text for w in ["pattern", "strategy", "workflow", "pacing", "rule", "procedure"]):
            mem_type = "PROCEDURAL"
            importance = 0.85
            persistence = "PERMANENT"
            ttl = None
        else:
            mem_type = "EPISODIC"
            importance = 0.60
            persistence = "SESSION"
            ttl = 30

        return MemoryCandidate(
            content=text,
            memory_type=mem_type,
            importance=importance,
            confidence=0.85,
            persistence=persistence,
            ttl_days=ttl,
            source=source,
            provenance="memory_manager_agent",
        )

    def evaluate_and_store_candidates(
        self,
        candidates: list[Union[MemoryCandidate, str, dict[str, Any]]],
    ) -> list[str]:
        """
        Evaluates memory candidates and stores only those providing future value.
        Applies deduplication and update/merge logic.
        """
        stored_keys: list[str] = []

        for cand in candidates:
            if isinstance(cand, str):
                item = self.classify_and_evaluate(cand)
            elif isinstance(cand, dict):
                item = MemoryCandidate(**cand)
            else:
                item = cand

            # Filter out low-importance items
            if item.importance < self.min_importance_threshold:
                logger.info("[Memory Manager] Skipped low-importance memory candidate (importance=%.2f < %.2f): '%s'", item.importance, self.min_importance_threshold, item.content[:60])
                continue

            # Deduplication & update check
            lane_map = {
                "SEMANTIC": "semantic",
                "EPISODIC": "episodic",
                "PROCEDURAL": "procedural",
            }
            lane = lane_map.get(item.memory_type.upper(), "semantic")

            # Check existing memories in lane
            existing = retrieve_memory(query=item.content, lane=lane, k=1)
            if existing and existing[0].page_content.strip().lower() == item.content.strip().lower():
                logger.info("[Memory Manager] Exact duplicate found in lane '%s'; merged/refreshed: '%s'", lane, item.content[:60])
                stored_keys.append(item.deduplication_key)
                continue

            # Persist to Chroma lane using existing save_memory API
            save_memory(text=item.content, lane=lane, source_date=None)
            stored_keys.append(item.deduplication_key)
            logger.info("[Memory Manager] Stored new %s memory in lane '%s': '%s'", item.memory_type, lane, item.content[:60])

        return stored_keys


# Global singleton instance
memory_manager_agent = MemoryManagerAgent()