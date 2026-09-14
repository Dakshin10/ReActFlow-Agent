"""
services/research_cache.py
---------------------------
Persistent Research Cache Engine for Vazhikaatti_AI.

Provides normalized cache key construction, separate SQLite storage for
search results vs verified claims, freshness evaluation via FactFreshnessEngine,
safety-critical stale fact marking, and invalidation.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from schemas.research_schema import EvidenceClaim, FreshnessStatus, SearchResult, VerifiedClaim
from services.fact_freshness import FactFreshnessEngine, FreshnessConfig


# Safety critical categories that must be explicitly flagged if stale
SAFETY_CRITICAL_CATEGORIES = frozenset({
    "visa", "visa_rules", "medical", "border", "budget_critical", "flight_prices", "transport_schedules"
})

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "logs" / "research_cache.db"


# ============================================================================
# 1. NORMALIZED KEY BUILDER
# ============================================================================

def _normalize_string(s: Any) -> str:
    if s is None:
        return ""
    st = str(s).strip().lower()
    return re.sub(r"\s+", " ", st)


def _normalize_dict(d: dict[str, Any] | None) -> str:
    if not d:
        return ""
    items = []
    for k in sorted(d.keys()):
        # Filter out transient/irrelevant keys
        if k.lower() in ("uuid", "request_id", "session_id", "timestamp", "current_time", "_raw"):
            continue
        val = d[k]
        if isinstance(val, dict):
            norm_val = _normalize_dict(val)
        elif isinstance(val, list):
            norm_val = ",".join(sorted([_normalize_string(x) for x in val]))
        else:
            norm_val = _normalize_string(val)
        items.append(f"{_normalize_string(k)}:{norm_val}")
    return "|".join(items)


def build_cache_key(
    destination: str = "",
    category: str = "",
    query: str = "",
    dates: str | dict[str, Any] | None = None,
    travelers: int | str | dict[str, Any] | None = None,
    constraints: dict[str, Any] | None = None,
) -> str:
    """
    Constructs a canonical, deterministic SHA-256 cache key from query parameters,
    stripping transient values like session IDs and timestamps.
    """
    norm_dest = _normalize_string(destination)
    norm_cat = _normalize_string(category)
    norm_q = _normalize_string(query)

    norm_dates = _normalize_dict(dates) if isinstance(dates, dict) else _normalize_string(dates)
    norm_trav = _normalize_dict(travelers) if isinstance(travelers, dict) else _normalize_string(travelers)
    norm_constr = _normalize_dict(constraints)

    canonical_parts = [
        f"dest:{norm_dest}",
        f"cat:{norm_cat}",
        f"q:{norm_q}",
        f"dates:{norm_dates}",
        f"trav:{norm_trav}",
        f"constr:{norm_constr}",
    ]
    raw_key_string = ";".join(canonical_parts)
    return hashlib.sha256(raw_key_string.encode("utf-8")).hexdigest()


# ============================================================================
# 2. CACHE ENTRY MODEL
# ============================================================================

class CacheEntry(BaseModel):
    """Container for retrieved cache entries with freshness metadata."""
    cache_key: str
    cache_type: str  # "search_results" | "verified_claims"
    destination: str
    category: str
    query: str
    fact_type: str
    payload: list[dict[str, Any]]
    freshness_status: FreshnessStatus
    is_stale: bool
    is_reusable: bool
    is_safety_critical: bool
    created_at: str


# ============================================================================
# 3. RESEARCH CACHE ENGINE
# ============================================================================

class ResearchCache:
    """
    SQLite-backed research cache manager for search results and verified claims.
    """

    def __init__(
        self,
        db_path: str | Path | None = None,
        freshness_engine: FactFreshnessEngine | None = None,
    ):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.freshness_engine = freshness_engine or FactFreshnessEngine()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        """Initializes SQLite cache schema."""
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS research_cache (
                    cache_key TEXT PRIMARY KEY,
                    cache_type TEXT NOT NULL,
                    destination TEXT,
                    category TEXT,
                    query TEXT,
                    fact_type TEXT,
                    key_metadata TEXT,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cache_dest_cat ON research_cache(destination, category);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cache_type ON research_cache(cache_type);")
            conn.commit()

    def set(
        self,
        cache_key: str,
        cache_type: str,
        destination: str,
        category: str,
        query: str,
        payload: list[Any],
        fact_type: str | None = None,
        key_metadata: dict[str, Any] | None = None,
        created_at: str | None = None,
    ) -> str:
        """
        Stores search results or verified claims in the SQLite cache.
        """
        now_iso = created_at or datetime.now(timezone.utc).isoformat()

        # Serialize Pydantic objects or dict items
        serialized_payload = []
        for item in payload:
            if hasattr(item, "model_dump"):
                serialized_payload.append(item.model_dump(mode="json"))
            elif hasattr(item, "dict"):
                serialized_payload.append(item.dict())
            elif isinstance(item, dict):
                serialized_payload.append(item)
            else:
                serialized_payload.append(str(item))

        payload_json = json.dumps(serialized_payload)
        metadata_json = json.dumps(key_metadata or {})
        resolved_fact_type = fact_type or category

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO research_cache (
                    cache_key, cache_type, destination, category, query,
                    fact_type, key_metadata, payload, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload=excluded.payload,
                    created_at=excluded.created_at,
                    updated_at=excluded.updated_at;
                """,
                (
                    cache_key,
                    cache_type,
                    destination.strip().lower(),
                    category.strip().lower(),
                    query,
                    resolved_fact_type,
                    metadata_json,
                    payload_json,
                    now_iso,
                    now_iso,
                ),
            )
            conn.commit()

        return cache_key

    def get(
        self,
        cache_key: str,
        max_allowed_status: FreshnessStatus = FreshnessStatus.AGING,
        current_dt: datetime | None = None,
    ) -> CacheEntry | None:
        """
        Retrieves cached entry by key, evaluates freshness, and marks stale safety-critical facts.
        """
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM research_cache WHERE cache_key = ?;", (cache_key,)
            ).fetchone()

        if not row:
            return None

        created_at = row["created_at"]
        fact_type = row["fact_type"] or row["category"]
        category = row["category"] or ""
        payload_data = json.loads(row["payload"])

        freshness_status = self.freshness_engine.evaluate_freshness(
            fact_type=fact_type,
            retrieved_at=created_at,
            current_dt=current_dt,
        )

        is_stale = freshness_status in (FreshnessStatus.STALE, FreshnessStatus.UNKNOWN)
        is_safety_critical = category.lower() in SAFETY_CRITICAL_CATEGORIES or fact_type.lower() in SAFETY_CRITICAL_CATEGORIES

        # Determine reusability
        if is_stale:
            is_reusable = False
        elif max_allowed_status == FreshnessStatus.FRESH:
            is_reusable = freshness_status == FreshnessStatus.FRESH
        else:
            is_reusable = freshness_status in (FreshnessStatus.FRESH, FreshnessStatus.AGING)

        # Safety critical enforcement: NEVER mark reusable if stale
        if is_safety_critical and is_stale:
            is_reusable = False

        return CacheEntry(
            cache_key=cache_key,
            cache_type=row["cache_type"],
            destination=row["destination"],
            category=category,
            query=row["query"],
            fact_type=fact_type,
            payload=payload_data,
            freshness_status=freshness_status,
            is_stale=is_stale,
            is_reusable=is_reusable,
            is_safety_critical=is_safety_critical,
            created_at=created_at,
        )

    def freshness_check(
        self,
        cache_key: str,
        current_dt: datetime | None = None,
    ) -> FreshnessStatus:
        """Evaluates freshness status for a cache key."""
        entry = self.get(cache_key, current_dt=current_dt)
        if not entry:
            return FreshnessStatus.UNKNOWN
        return entry.freshness_status

    def invalidate(
        self,
        cache_key: str | None = None,
        destination: str | None = None,
        category: str | None = None,
    ) -> int:
        """
        Invalidates (deletes) cache entries matching key, destination, or category.
        Returns number of deleted rows.
        """
        with self._get_connection() as conn:
            if cache_key:
                cursor = conn.execute("DELETE FROM research_cache WHERE cache_key = ?;", (cache_key,))
            elif destination and category:
                cursor = conn.execute(
                    "DELETE FROM research_cache WHERE destination = ? AND category = ?;",
                    (destination.strip().lower(), category.strip().lower()),
                )
            elif destination:
                cursor = conn.execute(
                    "DELETE FROM research_cache WHERE destination = ?;", (destination.strip().lower(),)
                )
            elif category:
                cursor = conn.execute(
                    "DELETE FROM research_cache WHERE category = ?;", (category.strip().lower(),)
                )
            else:
                cursor = conn.execute("DELETE FROM research_cache;")

            conn.commit()
            return cursor.rowcount
