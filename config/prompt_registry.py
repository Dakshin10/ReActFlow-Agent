"""
config/prompt_registry.py
--------------------------
Prompt Registry and Dynamic Prompt Loader for Vazhikaatti_AI (Phase 16).

Loads system prompts from versioned text files under prompts/registry/{agent_name}/v{version}.txt.
If prompt file does not exist, falls back gracefully to a default prompt string.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from config.active_prompt_versions import ACTIVE_PROMPT_VERSIONS

logger = logging.getLogger("prompt_registry")

BASE_REGISTRY_DIR = Path(__file__).parent.parent / "prompts" / "registry"


def get_active_prompt(agent_name: str, version: int | None = None) -> str:
    """
    Retrieves the system prompt text for a given agent and version.

    Args:
        agent_name: Name of the agent (e.g., 'planner_agent', 'supervisor_agent')
        version: Specific version integer. If None, uses active version from config.

    Returns:
        String content of the prompt file.
    """
    v = version if version is not None else ACTIVE_PROMPT_VERSIONS.get(agent_name, 1)
    prompt_path = BASE_REGISTRY_DIR / agent_name / f"v{v}.txt"

    if prompt_path.exists():
        try:
            return prompt_path.read_text(encoding="utf-8").strip()
        except Exception as exc:
            logger.warning("[prompt_registry] Could not read %s: %s", prompt_path, exc)

    logger.info("[prompt_registry] Prompt file not found at %s; returning default fallback.", prompt_path)
    return f"You are {agent_name}, an expert travel assistant for Vazhikaatti_AI."


def get_available_versions(agent_name: str) -> list[int]:
    """Returns list of available version numbers for an agent."""
    agent_dir = BASE_REGISTRY_DIR / agent_name
    if not agent_dir.exists():
        return [1]

    versions = []
    for f in agent_dir.glob("v*.txt"):
        name = f.stem  # e.g., 'v1'
        if name.startswith("v") and name[1:].isdigit():
            versions.append(int(name[1:]))

    return sorted(versions) or [1]
