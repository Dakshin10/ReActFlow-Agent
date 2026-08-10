"""
config/debug_config.py
----------------------
Debug Configuration & Manual Override Gate for Vazhikaatti_AI Agent Control Plane (Phase 16).

DEBUG_MODE must be set to False in production environments.
Manual overrides are blocked if DEBUG_MODE is False.
"""

from __future__ import annotations

import os

DEBUG_MODE: bool = os.getenv("DEBUG_MODE", "True").lower() == "true"
