"""
tools/offline_exporter.py
--------------------------
Offline Itinerary Bundle Exporter for Vazhikaatti_AI (Phase 15).

Generates a self-contained offline travel bundle containing:
1. `workspace_data.json` — raw structured itinerary, geocoded coordinates, booking refs.
2. `offline_itinerary.html` — standalone mobile-responsive HTML page with embedded CSS,
   day-by-day itinerary, coordinates & names, booking confirmation details, emergency contacts.

Packs both files into a downloadable `.zip` file under `logs/offline_bundles/`.
"""

from __future__ import annotations

import json
import logging
import os
import zipfile
from typing import Any

from tools.workspace_store import load_workspace

logger = logging.getLogger("offline_exporter")


OFFLINE_BUNDLE_DIR = "logs/offline_bundles"


def export_offline_bundle(workspace_id: str) -> str:
    """
    Exports a self-contained offline travel bundle (.zip) containing offline HTML
    and structured JSON for phone storage.

    Args:
        workspace_id: Target workspace ID.

    Returns:
        Absolute file path to generated .zip bundle.
    """
    os.makedirs(OFFLINE_BUNDLE_DIR, exist_ok=True)
    ws = load_workspace(workspace_id)

    # 1. Generate JSON payload
    data_payload = ws.model_dump()
    data_json_str = json.dumps(data_payload, indent=2)

    # 2. Render standalone HTML
    days_html_blocks = []
    for day in ws.days:
        activities_html = []
        for act in day.activities:
            lat_str = f"{act.lat:.4f}" if act.lat is not None else "N/A"
            lng_str = f"{act.lng:.4f}" if act.lng is not None else "N/A"
            activities_html.append(f"""
            <div class="activity-card">
              <div class="time">{act.start_time} - {act.end_time}</div>
              <div class="title"><strong>{act.title}</strong></div>
              <div class="details">
                📍 {act.location or 'Location unavailable'} ({lat_str}, {lng_str}) | 🚗 {act.transport_mode} | 💰 ₹{act.price_inr:,.0f}
              </div>
              <div class="desc">{act.description}</div>
            </div>
            """)
        days_html_blocks.append(f"""
        <div class="day-section">
          <h3>Day {day.day_index + 1}: {day.theme}</h3>
          <p><strong>Est. Cost:</strong> ₹{day.total_cost_inr:,.0f}</p>
          {''.join(activities_html)}
        </div>
        """)

    bookings_html = []
    for ref in ws.booking_refs:
        bookings_html.append(f"""
        <li>
          <strong>{ref.get('booking_type', 'Booking').upper()}</strong> — PNR: <code>{ref.get('pnr_reference', 'N/A')}</code>
          ({ref.get('status', 'Confirmed').upper()}) — ₹{ref.get('amount_inr', 0):,.0f}
        </li>
        """)

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Offline Itinerary — {ws.user_query}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #0f172a; color: #f8fafc; padding: 20px; line-height: 1.5; }}
    .header {{ border-bottom: 2px solid #3b82f6; padding-bottom: 15px; margin-bottom: 20px; }}
    .header h1 {{ margin: 0; color: #60a5fa; font-size: 1.5rem; }}
    .day-section {{ background: #1e293b; border-radius: 8px; padding: 15px; margin-bottom: 15px; border: 1px solid #334155; }}
    .day-section h3 {{ margin-top: 0; color: #38bdf8; }}
    .activity-card {{ background: #0f172a; border-radius: 6px; padding: 10px 12px; margin-top: 10px; border-left: 4px solid #3b82f6; }}
    .time {{ font-size: 0.85rem; color: #94a3b8; font-weight: bold; }}
    .title {{ font-size: 1rem; color: #f8fafc; margin: 4px 0; }}
    .details {{ font-size: 0.85rem; color: #cbd5e1; }}
    .desc {{ font-size: 0.85rem; color: #94a3b8; margin-top: 4px; }}
    .emergency {{ background: #451a03; border: 1px solid #b45309; color: #fef3c7; padding: 12px; border-radius: 8px; margin-top: 20px; }}
  </style>
</head>
<body>
  <div class="header">
    <h1>🧭 Vazhikaatti_AI — Offline Trip Itinerary</h1>
    <p><strong>Query:</strong> {ws.user_query} | <strong>ID:</strong> <code>{ws.workspace_id}</code></p>
  </div>

  <h2>📅 Day-by-Day Schedule</h2>
  {''.join(days_html_blocks)}

  <h2>🎫 Booking Confirmations</h2>
  <ul>
    {''.join(bookings_html) if bookings_html else '<li>No active bookings stored.</li>'}
  </ul>

  <div class="emergency">
    <h3>🆘 Emergency Contacts & Assistance</h3>
    <p><strong>Police / Emergency:</strong> 112 (India) / Local 911/112</p>
    <p><strong>Embassy / Tourist Helpline:</strong> 1363 (24x7 Multi-lingual Tourist Helpline)</p>
    <p><strong>Vazhikaatti_AI Support Session:</strong> <code>{ws.owner_session_id}</code></p>
  </div>
</body>
</html>
"""

    # 3. Create zip file
    zip_path = os.path.join(OFFLINE_BUNDLE_DIR, f"workspace_{workspace_id}_offline.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zip_file:
        zip_file.writestr("workspace_data.json", data_json_str)
        zip_file.writestr("offline_itinerary.html", html_content)

    logger.info("[offline_exporter] Created bundle at %s", zip_path)
    return os.path.abspath(zip_path)
