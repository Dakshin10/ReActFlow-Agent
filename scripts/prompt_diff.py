"""
scripts/prompt_diff.py
----------------------
Prompt Diff Utility for Vazhikaatti_AI Agent Control Plane (Phase 16).

Compares two prompt versions for any agent in prompts/registry/{agent_name}/.

Usage:
    python scripts/prompt_diff.py --agent planner_agent --v1 1 --v2 2
"""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.prompt_registry import BASE_REGISTRY_DIR, get_active_prompt


def diff_prompts(agent_name: str, version1: int, version2: int) -> str:
    """
    Computes unified diff between version1 and version2 of agent_name's prompt.
    """
    path1 = BASE_REGISTRY_DIR / agent_name / f"v{version1}.txt"
    path2 = BASE_REGISTRY_DIR / agent_name / f"v{version2}.txt"

    text1 = path1.read_text(encoding="utf-8").splitlines(keepends=True) if path1.exists() else []
    text2 = path2.read_text(encoding="utf-8").splitlines(keepends=True) if path2.exists() else []

    if not text1 and not text2:
        return f"No prompt files found for agent '{agent_name}' (v{version1} and v{version2})."

    diff = difflib.unified_diff(
        text1,
        text2,
        fromfile=f"{agent_name}/v{version1}.txt",
        tofile=f"{agent_name}/v{version2}.txt",
    )

    return "".join(diff) or f"No differences found between v{version1} and v{version2} for {agent_name}."


def main():
    parser = argparse.ArgumentParser(description="Diff two prompt versions for an agent.")
    parser.add_argument("--agent", required=True, help="Agent name (e.g. planner_agent)")
    parser.add_argument("--v1", type=int, default=1, help="First version number (default: 1)")
    parser.add_argument("--v2", type=int, default=2, help="Second version number (default: 2)")

    args = parser.parse_args()
    diff_output = diff_prompts(args.agent, args.v1, args.v2)
    print(diff_output)


if __name__ == "__main__":
    main()
