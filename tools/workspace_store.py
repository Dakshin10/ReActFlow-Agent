"""
tools/workspace_store.py
------------------------
SQLite persistence layer for TripWorkspace objects (Phase 13).

Schema:
    trip_workspaces  — one row per workspace, full JSON blob.
    workspace_shares — share tokens with permission level.

Follows the same connection/table-creation pattern as booking_tools.py.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path

from schemas.workspace import TripWorkspace

logger = logging.getLogger("workspace_store")

DB_PATH = Path(__file__).parent.parent / "logs" / "workspace.db"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trip_workspaces (
                workspace_id    TEXT PRIMARY KEY,
                owner_session_id TEXT NOT NULL,
                workspace_json  TEXT NOT NULL,
                created_at      TEXT NOT NULL,
                updated_at      TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workspace_shares (
                share_token  TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                permission   TEXT NOT NULL CHECK(permission IN ('view', 'edit')),
                created_at   TEXT NOT NULL
            );
        """)
    return conn


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_workspace(ws: TripWorkspace) -> TripWorkspace:
    """
    Persists a new TripWorkspace. Raises ValueError if workspace_id already exists.
    """
    conn = _get_conn()
    ws_json = ws.model_dump_json()
    try:
        with conn:
            conn.execute(
                "INSERT INTO trip_workspaces "
                "(workspace_id, owner_session_id, workspace_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (ws.workspace_id, ws.owner_session_id, ws_json, ws.created_at, ws.updated_at),
            )
        logger.info("[workspace_store] Created workspace %s for session %s", ws.workspace_id, ws.owner_session_id)
    except sqlite3.IntegrityError as e:
        raise ValueError(f"Workspace {ws.workspace_id} already exists.") from e
    finally:
        conn.close()
    return ws


def save_workspace(ws: TripWorkspace) -> TripWorkspace:
    """
    Upserts (inserts or replaces) a workspace. Updates updated_at automatically.
    """
    ws.updated_at = _now()
    conn = _get_conn()
    ws_json = ws.model_dump_json()
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO trip_workspaces "
            "(workspace_id, owner_session_id, workspace_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (ws.workspace_id, ws.owner_session_id, ws_json, ws.created_at, ws.updated_at),
        )
    conn.close()
    logger.debug("[workspace_store] Saved workspace %s", ws.workspace_id)
    return ws


def load_workspace(workspace_id: str) -> TripWorkspace:
    """
    Loads a workspace by its primary key. Raises KeyError if not found.
    """
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT workspace_json FROM trip_workspaces WHERE workspace_id = ?",
            (workspace_id,),
        )
        row = cur.fetchone()
        if not row:
            raise KeyError(f"Workspace '{workspace_id}' not found.")
        return TripWorkspace.model_validate_json(row["workspace_json"])
    finally:
        conn.close()


def list_workspaces(owner_session_id: str) -> list[TripWorkspace]:
    """
    Returns all workspaces owned by a given session, newest first.
    """
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT workspace_json FROM trip_workspaces "
            "WHERE owner_session_id = ? ORDER BY created_at DESC",
            (owner_session_id,),
        )
        return [TripWorkspace.model_validate_json(row["workspace_json"]) for row in cur.fetchall()]
    finally:
        conn.close()


def save_share_token(workspace_id: str, token: str, permission: str) -> None:
    """
    Persists a share token for a workspace.
    """
    conn = _get_conn()
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO workspace_shares "
            "(share_token, workspace_id, permission, created_at) VALUES (?, ?, ?, ?)",
            (token, workspace_id, permission, _now()),
        )
    conn.close()


def load_by_share_token(token: str) -> tuple[TripWorkspace, str]:
    """
    Returns (TripWorkspace, permission) for a valid share token.
    Raises KeyError if token is unknown.
    """
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT workspace_id, permission FROM workspace_shares WHERE share_token = ?",
            (token,),
        )
        share_row = cur.fetchone()
        if not share_row:
            raise KeyError(f"Share token '{token}' not found.")
        workspace_id = share_row["workspace_id"]
        permission = share_row["permission"]
    finally:
        conn.close()
    ws = load_workspace(workspace_id)
    return ws, permission
