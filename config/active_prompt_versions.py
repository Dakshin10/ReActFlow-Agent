"""
config/active_prompt_versions.py
--------------------------------
Active Prompt Version Mapping for Vazhikaatti_AI Agent Control Plane (Phase 16).

Maps each agent to its current active system prompt version stored in prompts/registry/{agent_name}/v{version}.txt.
"""

from __future__ import annotations

ACTIVE_PROMPT_VERSIONS: dict[str, int] = {
    "planner_agent": 1,
    "intake_agent": 1,
    "research_worker": 1,
    "supervisor_agent": 1,
    "critic_agent": 1,
    "optimizer_agent": 1,
    "booking_agent": 1,
    "savings_agent": 1,
    "group_agent": 1,
    "disruption_agent": 1,
    "vision_agent": 1,
    "trust_recommendation_agent": 1,
    "react_agent": 1,
}
