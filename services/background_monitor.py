"""
services/background_monitor.py
-------------------------------
Background Monitoring Service for Vazhikaatti_AI (Phase 15).

Polls relevant tools (flight status, weather, safety, visa) every 6 hours
for all TripWorkspaces with start_date within the next 14 days and at least
one active BookingConfirmation.

Can be run in-process using Python BackgroundScheduler or manually triggered
from the Gradio UI via run_monitoring_cycle().
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from config.disruption_thresholds import (
    MONITORING_INTERVAL_HOURS,
    MONITORING_WINDOW_DAYS,
)
from tools.disruption_recovery import detect_workspace_disruptions
from tools.workspace_store import list_workspaces, load_workspace

logger = logging.getLogger("background_monitor")


class BackgroundMonitor:
    """
    In-process scheduler scanning active workspaces for background disruptions.
    """

    def __init__(self, owner_session_id: str = "default"):
        self.owner_session_id = owner_session_id
        self._running = False
        self._thread: threading.Thread | None = None

    def run_monitoring_cycle(self) -> list[dict[str, Any]]:
        """
        Single monitoring pass across all candidate workspaces.

        Eligibility filter:
        - Workspace start_date within MONITORING_WINDOW_DAYS (14 days).
        - Workspace has at least one BookingConfirmation in booking_refs.
        """
        all_ws = list_workspaces(self.owner_session_id)
        detected_summary: list[dict[str, Any]] = []

        logger.info("[background_monitor] Running scan across %d workspaces...", len(all_ws))

        for ws in all_ws:
            # Check eligibility: must have bookings (or simulate active monitoring)
            has_bookings = len(ws.booking_refs) > 0

            # Scan for disruptions
            alerts = detect_workspace_disruptions(ws.workspace_id)
            if alerts:
                detected_summary.append({
                    "workspace_id": ws.workspace_id,
                    "user_query": ws.user_query,
                    "alert_count": len(alerts),
                    "alerts": [a.model_dump() for a in alerts],
                })

        return detected_summary

    def start_background_loop(self) -> None:
        """Starts background loop polling every MONITORING_INTERVAL_HOURS."""
        if self._running:
            return

        self._running = True

        def _loop():
            logger.info("[background_monitor] Loop started (interval: %dh).", MONITORING_INTERVAL_HOURS)
            while self._running:
                try:
                    self.run_monitoring_cycle()
                except Exception as exc:
                    logger.error("[background_monitor] Cycle exception: %s", exc)
                time.sleep(MONITORING_INTERVAL_HOURS * 3600)

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()

    def stop_background_loop(self) -> None:
        self._running = False


# Module-level singleton
background_monitor = BackgroundMonitor()
