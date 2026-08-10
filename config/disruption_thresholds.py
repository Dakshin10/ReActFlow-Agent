"""
config/disruption_thresholds.py
--------------------------------
Configuration thresholds for Phase 15 In-Trip Disruption Monitoring & Assistance.

Thresholds:
- DOMESTIC_BUFFER_MINUTES      : Minimum layover buffer for domestic connecting flights (45m)
- INTERNATIONAL_BUFFER_MINUTES : Minimum layover buffer for international connecting flights (90m)
- MONITORING_WINDOW_DAYS       : Window (days) before trip start_date to initiate background monitoring (14d)
- MONITORING_INTERVAL_HOURS    : Interval (hours) between background tool polling runs (6h)
"""

from __future__ import annotations

DOMESTIC_BUFFER_MINUTES: int = 45
INTERNATIONAL_BUFFER_MINUTES: int = 90
MONITORING_WINDOW_DAYS: int = 14
MONITORING_INTERVAL_HOURS: int = 6
