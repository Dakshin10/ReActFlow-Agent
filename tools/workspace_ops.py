"""
tools/workspace_ops.py
----------------------
Edit API for the persistent TripWorkspace (Phase 13).

Public API
----------
    swap_activity      — swap one activity for another from grounded candidates
    add_stop           — insert a new activity at a given position
    remove_stop        — remove an activity by ID
    reorder_day        — reorder activities within a day by providing new ID order
    recalculate_day    — recompute transit times & flag constraint violations (auto-called by all mutators)
    generate_share_link — produce a view/edit share token
    get_workspace_map_data — return lat/lng + name + order for map rendering
    export_to_ics      — generate iCalendar (.ics) text from workspace activities

Permission model
----------------
    Every mutating call validates the actor:
    - Direct call (owner):     actor_session_id == workspace.owner_session_id — always allowed.
    - Share-token call:        actor_session_id must start with "share:<token>" where the
                               token has permission == "edit" in workspace_shares table.
    - "view" token:            PermissionError raised before any mutation.
"""

from __future__ import annotations

import json
import logging
import math
import time
import uuid
from typing import Any

from schemas.workspace import (
    DayActivity,
    TripWorkspace,
    WorkspaceDay,
    WorkspaceEdit,
    WorkspaceNote,
)
from tools.workspace_store import (
    load_by_share_token,
    load_workspace,
    save_share_token,
    save_workspace,
)

logger = logging.getLogger("workspace_ops")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MAX_DAY_MINUTES = 840          # 14 hours — time-budget gate
_URBAN_SPEED_KMH = 25.0         # heuristic average urban transit speed
_EARTH_RADIUS_KM = 6371.0


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in km between two lat/lng points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def _geocode_location(location: str) -> tuple[float | None, float | None]:
    """
    Geocode a location string using the existing maps_tool / Nominatim geocoder.
    Returns (lat, lng) or (None, None) on failure.
    Results are NOT cached here — callers cache at the activity level via lat/lng fields.
    """
    if not location:
        return None, None
    try:
        from geopy.geocoders import Nominatim
        geolocator = Nominatim(user_agent="vazhikaatti-workspace")
        geo = geolocator.geocode(location, timeout=5)
        if geo:
            return geo.latitude, geo.longitude
    except Exception as exc:
        logger.debug("[workspace_ops] Geocoding failed for '%s': %s", location, exc)
    return None, None


def _parse_hhmm(t: str) -> int:
    """Convert 'HH:MM' string to total minutes since midnight. Returns -1 on parse failure."""
    try:
        h, m = t.strip().split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return -1


def _check_edit_permission(ws: TripWorkspace, actor_session_id: str) -> None:
    """
    Raises PermissionError if the actor does not have edit rights.
    Owner: always allowed.
    share:<token>: allowed only if token has permission == 'edit'.
    """
    if actor_session_id == ws.owner_session_id:
        return
    if actor_session_id.startswith("share:"):
        token = actor_session_id[len("share:"):]
        try:
            _ws, permission = load_by_share_token(token)
            if permission == "edit":
                return
            raise PermissionError(
                f"Share token '{token}' has 'view' permission only. "
                "Workspace mutations are not allowed with a view token."
            )
        except KeyError:
            raise PermissionError(f"Unknown share token: '{token}'.")
    # Unknown actor — treat as unauthorized
    raise PermissionError(
        f"Actor '{actor_session_id}' is not the workspace owner and "
        "does not hold a valid edit share token."
    )


def _append_edit(
    ws: TripWorkspace,
    actor_session_id: str,
    operation: str,
    day_index: int | None,
    before: dict[str, Any],
    after: dict[str, Any],
) -> None:
    ws.edit_history.append(
        WorkspaceEdit(
            timestamp=_now_iso(),
            actor_session_id=actor_session_id,
            operation=operation,
            day_index=day_index,
            before=before,
            after=after,
        )
    )


def _day_snapshot(day: WorkspaceDay) -> dict[str, Any]:
    """Serialise a WorkspaceDay for the edit audit trail."""
    return json.loads(day.model_dump_json())


# ---------------------------------------------------------------------------
# recalculate_day
# ---------------------------------------------------------------------------

def recalculate_day(workspace_id: str, day_index: int) -> TripWorkspace:
    """
    Recomputes travel times and constraint flags for a single day.
    Called automatically after every mutation.

    Steps:
    1. Geocode any activity that has no lat/lng yet (uses Nominatim).
    2. Compute haversine distances between consecutive stops.
    3. Estimate transit_minutes_from_prev = distance / _URBAN_SPEED_KMH * 60.
    4. Set time_budget_exceeded if total (activity + transit) > 840 min.
    5. Set opening_hours_conflict on any activity where end_time > closing hour.
    """
    ws = load_workspace(workspace_id)
    if day_index >= len(ws.days):
        return ws

    day = ws.days[day_index]
    total_activity = 0
    total_transit = 0

    for i, act in enumerate(day.activities):
        # --- Geocode if missing ---
        if act.lat is None and act.location:
            lat, lng = _geocode_location(act.location)
            act.lat = lat
            act.lng = lng

        # --- Transit from previous stop ---
        if i == 0:
            act.transit_minutes_from_prev = 0
        else:
            prev = day.activities[i - 1]
            if (
                prev.lat is not None and prev.lng is not None
                and act.lat is not None and act.lng is not None
            ):
                dist_km = _haversine_km(prev.lat, prev.lng, act.lat, act.lng)
                transit_min = int(round(dist_km / _URBAN_SPEED_KMH * 60))
                act.transit_minutes_from_prev = max(transit_min, 5)  # min 5-min buffer
            else:
                act.transit_minutes_from_prev = 15  # default if no coords

        total_activity += act.duration_minutes
        total_transit += act.transit_minutes_from_prev

        # --- Opening-hours conflict ---
        if act.opening_hours:
            parts = act.opening_hours.split("-")
            if len(parts) == 2:
                close_min = _parse_hhmm(parts[1].strip())
                end_min = _parse_hhmm(act.end_time)
                if close_min != -1 and end_min != -1 and end_min > close_min:
                    act.opening_hours_conflict = True
                else:
                    act.opening_hours_conflict = False

    day.total_activity_minutes = total_activity
    day.total_transit_minutes = total_transit
    day.total_cost_inr = sum(a.price_inr for a in day.activities)
    day.time_budget_exceeded = (total_activity + total_transit) > _MAX_DAY_MINUTES

    ws.days[day_index] = day
    save_workspace(ws)
    return ws


# ---------------------------------------------------------------------------
# swap_activity
# ---------------------------------------------------------------------------

def swap_activity(
    workspace_id: str,
    day_index: int,
    old_activity_id: str,
    new_activity_id: str,
    actor_session_id: str,
) -> TripWorkspace:
    """
    Replaces old_activity_id with a new activity sourced from grounded_candidates.

    new_activity_id must match a candidate in ws.grounded_candidates (keyed by
    'activity_id' field). Raises ValueError if not found — arbitrary free-text
    replacements are blocked to keep recommendations grounded.
    """
    ws = load_workspace(workspace_id)
    _check_edit_permission(ws, actor_session_id)

    if day_index >= len(ws.days):
        raise ValueError(f"day_index {day_index} out of range (workspace has {len(ws.days)} days).")

    # --- Validate new activity is grounded ---
    candidate = next(
        (c for c in ws.grounded_candidates if c.get("activity_id") == new_activity_id),
        None,
    )
    if candidate is None:
        raise ValueError(
            f"new_activity_id '{new_activity_id}' not found in grounded_candidates. "
            "Only activities from the originating research results may be swapped in. "
            "Run a new research pass (Phase 14) to surface additional candidates."
        )

    day = ws.days[day_index]
    before = _day_snapshot(day)

    target_idx = next(
        (i for i, a in enumerate(day.activities) if a.activity_id == old_activity_id), None
    )
    if target_idx is None:
        raise ValueError(f"old_activity_id '{old_activity_id}' not found in day {day_index}.")

    old_act = day.activities[target_idx]
    new_act = DayActivity(
        activity_id=new_activity_id,
        title=candidate.get("title", "Activity"),
        description=candidate.get("description", ""),
        location=candidate.get("location", ""),
        start_time=old_act.start_time,  # preserve timeslot
        end_time=old_act.end_time,
        duration_minutes=candidate.get("duration_minutes", old_act.duration_minutes),
        opening_hours=candidate.get("opening_hours", ""),
        price_inr=candidate.get("price_inr", 0.0),
        transport_mode=old_act.transport_mode,
        source_finding_index=candidate.get("source_finding_index"),
    )
    day.activities[target_idx] = new_act
    ws.days[day_index] = day

    after = _day_snapshot(day)
    _append_edit(ws, actor_session_id, "swap_activity", day_index, before, after)
    save_workspace(ws)

    # Auto-recalculate
    ws = recalculate_day(workspace_id, day_index)
    return ws


# ---------------------------------------------------------------------------
# add_stop
# ---------------------------------------------------------------------------

def add_stop(
    workspace_id: str,
    day_index: int,
    activity: DayActivity,
    position: int,
    actor_session_id: str,
) -> TripWorkspace:
    """
    Inserts a new activity at the given position within a day.
    position=0 means before all existing activities.
    position >= len(activities) appends to the end.
    """
    ws = load_workspace(workspace_id)
    _check_edit_permission(ws, actor_session_id)

    if day_index >= len(ws.days):
        raise ValueError(f"day_index {day_index} out of range.")

    day = ws.days[day_index]
    before = _day_snapshot(day)

    insert_pos = max(0, min(position, len(day.activities)))
    day.activities.insert(insert_pos, activity)
    ws.days[day_index] = day

    after = _day_snapshot(day)
    _append_edit(ws, actor_session_id, "add_stop", day_index, before, after)
    save_workspace(ws)

    ws = recalculate_day(workspace_id, day_index)
    return ws


# ---------------------------------------------------------------------------
# remove_stop
# ---------------------------------------------------------------------------

def remove_stop(
    workspace_id: str,
    day_index: int,
    activity_id: str,
    actor_session_id: str,
) -> TripWorkspace:
    """Removes an activity by ID from a day."""
    ws = load_workspace(workspace_id)
    _check_edit_permission(ws, actor_session_id)

    if day_index >= len(ws.days):
        raise ValueError(f"day_index {day_index} out of range.")

    day = ws.days[day_index]
    before = _day_snapshot(day)

    original_len = len(day.activities)
    day.activities = [a for a in day.activities if a.activity_id != activity_id]
    if len(day.activities) == original_len:
        raise ValueError(f"activity_id '{activity_id}' not found in day {day_index}.")

    ws.days[day_index] = day
    after = _day_snapshot(day)
    _append_edit(ws, actor_session_id, "remove_stop", day_index, before, after)
    save_workspace(ws)

    ws = recalculate_day(workspace_id, day_index)
    return ws


# ---------------------------------------------------------------------------
# reorder_day
# ---------------------------------------------------------------------------

def reorder_day(
    workspace_id: str,
    day_index: int,
    new_order: list[str],
    actor_session_id: str,
) -> TripWorkspace:
    """
    Reorders activities within a day.

    new_order: list of activity_ids in the desired order.
    Must contain exactly the same IDs as the current day (no additions/deletions).
    """
    ws = load_workspace(workspace_id)
    _check_edit_permission(ws, actor_session_id)

    if day_index >= len(ws.days):
        raise ValueError(f"day_index {day_index} out of range.")

    day = ws.days[day_index]
    before = _day_snapshot(day)

    current_ids = {a.activity_id for a in day.activities}
    if set(new_order) != current_ids:
        raise ValueError(
            "new_order must contain exactly the same activity IDs as the current day. "
            f"Current: {sorted(current_ids)}, Received: {sorted(new_order)}"
        )

    activity_map = {a.activity_id: a for a in day.activities}
    day.activities = [activity_map[aid] for aid in new_order]
    ws.days[day_index] = day

    after = _day_snapshot(day)
    _append_edit(ws, actor_session_id, "reorder_day", day_index, before, after)
    save_workspace(ws)

    ws = recalculate_day(workspace_id, day_index)
    return ws


# ---------------------------------------------------------------------------
# add_note
# ---------------------------------------------------------------------------

def add_note(
    workspace_id: str,
    author_session_id: str,
    text: str,
) -> TripWorkspace:
    """Appends a free-text note to the workspace."""
    ws = load_workspace(workspace_id)
    # Notes are allowed for view token holders too (read is fine, notes are collaborative)
    ws.notes.append(
        WorkspaceNote(
            author_session_id=author_session_id,
            text=text,
            created_at=_now_iso(),
        )
    )
    save_workspace(ws)
    return ws


# ---------------------------------------------------------------------------
# generate_share_link
# ---------------------------------------------------------------------------

def generate_share_link(
    workspace_id: str,
    permission: str,
    owner_session_id: str,
) -> str:
    """
    Generates a share token for the workspace.

    Only the workspace owner may generate share links.
    Returns the share_token string; callers construct the full URL.
    permission must be 'view' or 'edit'.
    """
    if permission not in ("view", "edit"):
        raise ValueError(f"permission must be 'view' or 'edit', got '{permission}'.")

    ws = load_workspace(workspace_id)
    if ws.owner_session_id != owner_session_id:
        raise PermissionError("Only the workspace owner can generate share links.")

    token = f"SHARE-{uuid.uuid4().hex[:16].upper()}"
    save_share_token(workspace_id, token, permission)

    # Update the workspace's active share token
    ws.share_token = token
    ws.share_permission = permission  # type: ignore[assignment]
    save_workspace(ws)

    logger.info("[workspace_ops] Share token generated for %s: %s (%s)", workspace_id, token, permission)
    return token


# ---------------------------------------------------------------------------
# get_workspace_map_data
# ---------------------------------------------------------------------------

def get_workspace_map_data(workspace_id: str, day_index: int) -> list[dict[str, Any]]:
    """
    Returns ordered map data for a single day's activities.

    Each entry:
        {
            "order": int,           # 1-based display order
            "activity_id": str,
            "name": str,            # activity title
            "location": str,        # human-readable address
            "lat": float | None,
            "lng": float | None,
            "duration_minutes": int,
            "transit_from_prev_min": int,
        }
    """
    ws = load_workspace(workspace_id)
    if day_index >= len(ws.days):
        return []

    day = ws.days[day_index]
    return [
        {
            "order": i + 1,
            "activity_id": act.activity_id,
            "name": act.title,
            "location": act.location,
            "lat": act.lat,
            "lng": act.lng,
            "duration_minutes": act.duration_minutes,
            "transit_from_prev_min": act.transit_minutes_from_prev,
        }
        for i, act in enumerate(day.activities)
    ]


# ---------------------------------------------------------------------------
# export_to_ics
# ---------------------------------------------------------------------------

def export_to_ics(workspace_id: str) -> str:
    """
    Exports workspace activities as an iCalendar (.ics) string.

    One VEVENT per activity. Tries to detect timezone from the first geocoded
    location using timezonefinder; falls back to UTC.

    Returns the .ics content as a string. The caller is responsible for
    writing to a file or serving as a download.
    """
    ws = load_workspace(workspace_id)

    try:
        from icalendar import Calendar, Event
        import datetime as dt
    except ImportError:
        logger.warning("[workspace_ops] icalendar not installed. pip install icalendar")
        return ""

    # --- Detect timezone from first geocoded activity ---
    tz_name = "UTC"
    try:
        from timezonefinder import TimezoneFinder
        tf = TimezoneFinder()
        for day in ws.days:
            for act in day.activities:
                if act.lat is not None and act.lng is not None:
                    tz_found = tf.timezone_at(lat=act.lat, lng=act.lng)
                    if tz_found:
                        tz_name = tz_found
                        break
            else:
                continue
            break
    except Exception:
        pass

    try:
        import zoneinfo
        tz = zoneinfo.ZoneInfo(tz_name)
    except Exception:
        import datetime as dt
        tz = dt.timezone.utc

    cal = Calendar()
    cal.add("prodid", "-//Vazhikaatti_AI//TripWorkspace//EN")
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")
    cal.add("method", "PUBLISH")
    cal.add("x-wr-calname", f"Trip: {ws.user_query[:40]}")

    import datetime as dt

    # Use created_at date as trip start date; each day offsets by day_index
    try:
        base_date = dt.date.fromisoformat(ws.created_at[:10])
    except Exception:
        base_date = dt.date.today()

    for day in ws.days:
        trip_date = base_date + dt.timedelta(days=day.day_index)
        for act in day.activities:
            event = Event()
            event.add("summary", act.title)
            event.add("description", act.description or act.location)
            event.add("location", act.location)

            start_m = _parse_hhmm(act.start_time)
            end_m = _parse_hhmm(act.end_time)
            if start_m == -1:
                start_m = 9 * 60
            if end_m == -1:
                end_m = start_m + act.duration_minutes

            event.add(
                "dtstart",
                dt.datetime(
                    trip_date.year, trip_date.month, trip_date.day,
                    start_m // 60, start_m % 60,
                    tzinfo=tz,
                ),
            )
            event.add(
                "dtend",
                dt.datetime(
                    trip_date.year, trip_date.month, trip_date.day,
                    end_m // 60, end_m % 60,
                    tzinfo=tz,
                ),
            )
            event.add("uid", f"{act.activity_id}@vazhikaatti")
            cal.add_component(event)

    return cal.to_ical().decode("utf-8")


# ---------------------------------------------------------------------------
# Workspace creation helper (called from graph/workflow.py workspace_node)
# ---------------------------------------------------------------------------

def create_workspace_from_run(
    session_id: str,
    user_query: str,
    variants: list[dict[str, Any]],
    research_results: list[str],
    route_options: list[Any],
) -> TripWorkspace:
    """
    Factory: builds a TripWorkspace from the end-of-run state.

    - Picks variants[0] as the default selected_variant.
    - Converts each DayPlan (morning/afternoon/evening) into 3 DayActivity objects.
    - Builds grounded_candidates from research_results and route_options.
    """
    now = _now_iso()
    selected = variants[0] if variants else {}
    selected_days = selected.get("days", [])

    workspace_days: list[WorkspaceDay] = []
    for day_idx, dp in enumerate(selected_days):
        activities: list[DayActivity] = []
        for slot, slot_name in [
            (dp.get("morning", ""), "Morning"),
            (dp.get("afternoon", ""), "Afternoon"),
            (dp.get("evening", ""), "Evening"),
        ]:
            if not slot:
                continue
            start_hour = {"Morning": "08:00", "Afternoon": "13:00", "Evening": "18:00"}[slot_name]
            end_hour = {"Morning": "12:00", "Afternoon": "17:00", "Evening": "21:00"}[slot_name]
            activities.append(
                DayActivity(
                    title=f"Day {day_idx + 1} — {slot_name}",
                    description=slot,
                    location=dp.get("theme", ""),
                    start_time=start_hour,
                    end_time=end_hour,
                    duration_minutes=240,
                    transport_mode=dp.get("transport_mode", "train"),
                    price_inr=round(dp.get("estimated_daily_cost", 0.0) / 3, 2),
                )
            )
        workspace_days.append(
            WorkspaceDay(
                day_index=day_idx,
                theme=dp.get("theme", f"Day {day_idx + 1}"),
                activities=activities,
            )
        )

    # Build grounded candidates from research results
    grounded: list[dict[str, Any]] = []
    for i, finding in enumerate(research_results):
        # Each research result becomes a candidate with a derived ID
        grounded.append({
            "activity_id": f"RES-{i:04d}",
            "title": finding[:80] if finding else f"Research Finding #{i}",
            "description": finding,
            "location": "",
            "duration_minutes": 120,
            "price_inr": 0.0,
            "opening_hours": "",
            "source_finding_index": i,
        })

    # Add route options as transport candidates
    for i, ro in enumerate(route_options):
        ro_dict = ro if isinstance(ro, dict) else (ro.model_dump() if hasattr(ro, "model_dump") else {})
        grounded.append({
            "activity_id": f"RTE-{i:04d}",
            "title": f"Route: {ro_dict.get('mode', 'transport')} option",
            "description": str(ro_dict),
            "location": "",
            "duration_minutes": ro_dict.get("total_door_to_door_minutes", 60),
            "price_inr": ro_dict.get("total_cost", 0.0),
            "opening_hours": "",
            "source_finding_index": None,
        })

    ws = TripWorkspace(
        owner_session_id=session_id,
        user_query=user_query,
        selected_variant=selected,
        days=workspace_days,
        grounded_candidates=grounded,
        created_at=now,
        updated_at=now,
    )

    from tools.workspace_store import create_workspace
    create_workspace(ws)
    logger.info("[workspace_ops] Auto-created workspace %s for session %s", ws.workspace_id, session_id)
    return ws
