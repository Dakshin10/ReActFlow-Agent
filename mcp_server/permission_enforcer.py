"""
mcp_server/permission_enforcer.py
----------------------------------
Tool Permission Enforcer for Vazhikaatti_AI MCP Server (Phase 16).

Enforces per-agent tool call authorization defined in mcp_server/tool_permissions.yaml.
Logs unauthorized attempts to SQLite `tool_permission_denials` audit table and raises PermissionError.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import time
from pathlib import Path
from typing import Any
import yaml

logger = logging.getLogger("permission_enforcer")

MANIFEST_PATH = Path(__file__).parent / "tool_permissions.yaml"
DB_PATH = Path(__file__).parent.parent / "logs" / "booking_transactions.db"


def _get_db_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tool_permission_denials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                reason TEXT NOT NULL
            );
        """)
    return conn


def load_permissions_manifest() -> dict[str, list[str]]:
    """Loads tool_permissions.yaml manifest mapping agent_id -> list[tool_name]."""
    if not MANIFEST_PATH.exists():
        logger.warning("[permission_enforcer] Manifest %s not found.", MANIFEST_PATH)
        return {}
    try:
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            return data if isinstance(data, dict) else {}
    except Exception as exc:
        logger.error("[permission_enforcer] Error reading manifest: %s", exc)
        return {}


def log_permission_denial(agent_id: str, tool_name: str, reason: str) -> None:
    """Logs permission denial event to SQLite database."""
    conn = _get_db_connection()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with conn:
        conn.execute(
            "INSERT INTO tool_permission_denials (timestamp, agent_id, tool_name, reason) VALUES (?, ?, ?, ?)",
            (now_iso, agent_id, tool_name, reason),
        )
    conn.close()
    logger.warning("[PERMISSION DENIED] agent_id='%s' tool_name='%s' reason='%s'", agent_id, tool_name, reason)


def check_tool_permission(agent_id: str, tool_name: str) -> bool:
    """
    Checks if agent_id is authorized to call tool_name.

    Returns:
        True if authorized.

    Raises:
        PermissionError if unauthorized (and logs denial to audit DB).
    """
    manifest = load_permissions_manifest()
    allowed_tools = manifest.get(agent_id, [])

    if tool_name in allowed_tools:
        return True

    reason = f"Agent '{agent_id}' is not listed as authorized for tool '{tool_name}' in tool_permissions.yaml."
    log_permission_denial(agent_id, tool_name, reason)
    raise PermissionError(
        f"TOOL PERMISSION DENIED: Agent '{agent_id}' is unauthorized to invoke tool '{tool_name}'. "
        f"Allowed tools for {agent_id}: {allowed_tools}"
    )


def list_permission_denials() -> list[dict[str, Any]]:
    """Returns list of recorded tool permission denials."""
    conn = _get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM tool_permission_denials ORDER BY id DESC LIMIT 50")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows
