"""
config/hitl_config.py
---------------------
Configuration settings for Human-in-the-Loop (HITL) safety escalation.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# Master toggle for HITL safety escalation
HITL_ENABLED: bool = os.getenv("HITL_ENABLED", "true").lower() in ("true", "1", "yes")

# Confidence threshold below which critical findings trigger human review
CONFIDENCE_THRESHOLD: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.75"))

# Categories that require confidence verification
CRITICAL_CATEGORIES: list[str] = ["visa", "medical", "border", "budget_critical"]
