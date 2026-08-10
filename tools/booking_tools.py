"""
tools/booking_tools.py
----------------------
Typed, Safety-Critical Booking Tool Layer for Vazhikaatti_AI.

Enforces:
1. Strict Pydantic parameter schemas (LLMs never construct arbitrary booking API calls).
2. SQLite idempotency transaction DB (re-trying a call with the same idempotency_key returns original hold/booking).
3. Hard Approval Token Gate (confirm_booking raises ValueError if approval_token is invalid/missing).
4. Redacted Audit Logging (writes every call to booking_audit_log).
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Literal
from pydantic import BaseModel, Field

logger = logging.getLogger("booking_tools")

DB_PATH = Path(__file__).parent.parent / "logs" / "booking_transactions.db"


def _get_db_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS booking_transactions (
                idempotency_key TEXT PRIMARY KEY,
                action TEXT NOT NULL,
                result_json TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS booking_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                params_json TEXT NOT NULL,
                result_status TEXT NOT NULL,
                idempotency_key TEXT
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS approval_tokens (
                token TEXT PRIMARY KEY,
                summary_id TEXT NOT NULL,
                total_cost float NOT NULL,
                created_at TEXT NOT NULL,
                used BOOLEAN DEFAULT 0
            );
        """)
    return conn


def _audit_log(tool_name: str, params: dict[str, Any], status: str, idempotency_key: str | None = None) -> None:
    conn = _get_db_connection()
    try:
        # Redact sensitive parameters
        redacted_params = {k: ("***REDACTED***" if "card" in k.lower() or "secret" in k.lower() or "token" in k.lower() else v) for k, v in params.items()}
        with conn:
            conn.execute(
                "INSERT INTO booking_audit_log (timestamp, tool_name, params_json, result_status, idempotency_key) VALUES (?, ?, ?, ?, ?)",
                (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), tool_name, json.dumps(redacted_params), status, idempotency_key)
            )
    except Exception as exc:
        logger.warning("[Booking Tools] Failed to audit log: %s", exc)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Typed Parameter & Result Schemas
# ---------------------------------------------------------------------------

class FlightSearchParams(BaseModel):
    origin: str
    destination: str
    departure_date: str
    adults: int = 1


class FlightOption(BaseModel):
    flight_id: str
    airline: str
    origin: str
    destination: str
    departure_time: str
    arrival_time: str
    price_inr: float


class HotelSearchParams(BaseModel):
    city: str
    check_in: str
    check_out: str
    guests: int = 1
    price_tier: str = "mid-range"  # 'budget', 'mid-range', 'luxury'


class HotelOption(BaseModel):
    hotel_id: str
    name: str
    city: str
    price_per_night_inr: float
    rating: float


class ActivitySearchParams(BaseModel):
    city: str
    category: str = "sightseeing"


class ActivityOption(BaseModel):
    activity_id: str
    title: str
    city: str
    price_inr: float


class PriceBreakdown(BaseModel):
    variant_type: str
    flight_cost: float
    hotel_cost: float
    activity_cost: float
    convenience_fee_inr: float = 250.0
    gst_tax_inr: float = 0.0
    total_cost_inr: float
    currency: str = "INR"


class BookingSummary(BaseModel):
    summary_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    variant_type: str
    total_cost_inr: float
    supported_payment_methods: list[str] = Field(default_factory=lambda: ["UPI", "Credit/Debit Card", "Netbanking"])


class ApprovalRequest(BaseModel):
    summary_id: str
    approval_token: str
    booking_summary: BookingSummary
    created_at: str


class BookingHold(BaseModel):
    hold_id: str
    option_id: str
    hold_duration_minutes: int
    expires_at: str
    status: str = "HELD"


class BookingConfirmation(BaseModel):
    booking_id: str
    hold_id: str
    approval_token: str
    status: str = "CONFIRMED"
    confirmed_at: str


class CancellationResult(BaseModel):
    booking_id: str
    status: str = "CANCELLED"
    refund_amount_inr: float


class ModificationResult(BaseModel):
    booking_id: str
    changes: dict[str, Any]
    status: str = "MODIFIED"


# ---------------------------------------------------------------------------
# Typed Booking Functions with Idempotency & Approval Gate
# ---------------------------------------------------------------------------

def search_flights(params: FlightSearchParams) -> list[FlightOption]:
    _audit_log("search_flights", params.model_dump(), "success")
    return [
        FlightOption(
            flight_id="FL-6E201",
            airline="IndiGo",
            origin=params.origin,
            destination=params.destination,
            departure_time="06:00",
            arrival_time="08:15",
            price_inr=5200.0,
        ),
        FlightOption(
            flight_id="FL-AI102",
            airline="Air India",
            origin=params.origin,
            destination=params.destination,
            departure_time="10:30",
            arrival_time="12:45",
            price_inr=6100.0,
        ),
    ]


def search_hotels(params: HotelSearchParams) -> list[HotelOption]:
    _audit_log("search_hotels", params.model_dump(), "success")
    tier_mult = 1.0 if params.price_tier == "budget" else (1.8 if params.price_tier == "mid-range" else 4.0)
    return [
        HotelOption(
            hotel_id="HT-101",
            name=f"Grand {params.city.capitalize()} Hotel",
            city=params.city,
            price_per_night_inr=round(2500.0 * tier_mult, 2),
            rating=4.5,
        )
    ]


def search_activities(params: ActivitySearchParams) -> list[ActivityOption]:
    _audit_log("search_activities", params.model_dump(), "success")
    return [
        ActivityOption(
            activity_id="ACT-01",
            title=f"{params.city.capitalize()} Heritage Walking Tour",
            city=params.city,
            price_inr=750.0,
        )
    ]


def price_trip(itinerary_variant: Any) -> PriceBreakdown:
    tot = getattr(itinerary_variant, "total_cost", 20000.0)
    f_cost = round(tot * 0.4, 2)
    h_cost = round(tot * 0.4, 2)
    a_cost = round(tot * 0.2, 2)
    gst = round(tot * 0.18, 2)
    breakdown = PriceBreakdown(
        variant_type=getattr(itinerary_variant, "variant_type", "balanced"),
        flight_cost=f_cost,
        hotel_cost=h_cost,
        activity_cost=a_cost,
        convenience_fee_inr=250.0,
        gst_tax_inr=gst,
        total_cost_inr=round(tot + gst + 250.0, 2),
    )
    _audit_log("price_trip", breakdown.model_dump(), "success")
    return breakdown


def request_user_approval(booking_summary: BookingSummary) -> ApprovalRequest:
    token = f"APP-TOK-{uuid.uuid4().hex[:12].upper()}"
    conn = _get_db_connection()
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with conn:
        conn.execute(
            "INSERT INTO approval_tokens (token, summary_id, total_cost, created_at) VALUES (?, ?, ?, ?)",
            (token, booking_summary.summary_id, booking_summary.total_cost_inr, timestamp)
        )
    conn.close()

    req = ApprovalRequest(
        summary_id=booking_summary.summary_id,
        approval_token=token,
        booking_summary=booking_summary,
        created_at=timestamp,
    )
    _audit_log("request_user_approval", req.model_dump(), "success")
    return req


def hold_booking(option_id: str, hold_duration_minutes: int, idempotency_key: str) -> BookingHold:
    conn = _get_db_connection()
    # Check idempotency table
    cur = conn.cursor()
    cur.execute("SELECT result_json FROM booking_transactions WHERE idempotency_key = ?", (idempotency_key,))
    row = cur.fetchone()
    if row:
        conn.close()
        _audit_log("hold_booking", {"option_id": option_id, "cached": True}, "idempotent_hit", idempotency_key)
        return BookingHold(**json.loads(row["result_json"]))

    hold_id = f"HOLD-{uuid.uuid4().hex[:8].upper()}"
    exp_time = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + hold_duration_minutes * 60))
    hold = BookingHold(
        hold_id=hold_id,
        option_id=option_id,
        hold_duration_minutes=hold_duration_minutes,
        expires_at=exp_time,
    )

    with conn:
        conn.execute(
            "INSERT INTO booking_transactions (idempotency_key, action, result_json, timestamp) VALUES (?, ?, ?, ?)",
            (idempotency_key, "hold_booking", json.dumps(hold.model_dump()), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        )
    conn.close()
    _audit_log("hold_booking", hold.model_dump(), "success", idempotency_key)
    return hold


def confirm_booking(hold_id: str, approval_token: str, idempotency_key: str) -> BookingConfirmation:
    """
    HARD SAFETY GATE: Rejects calls without a valid user approval token!
    """
    conn = _get_db_connection()

    # 1. Validate Approval Token Gate
    cur = conn.cursor()
    cur.execute("SELECT token, used FROM approval_tokens WHERE token = ?", (approval_token,))
    token_row = cur.fetchone()
    if not token_row:
        conn.close()
        _audit_log("confirm_booking", {"hold_id": hold_id, "token": approval_token}, "REJECTED_INVALID_TOKEN", idempotency_key)
        raise ValueError(f"CRITICAL SAFETY GATE BREACH: confirm_booking rejected! Invalid approval_token '{approval_token}'. User approval required.")

    # 2. Check Idempotency Table
    cur.execute("SELECT result_json FROM booking_transactions WHERE idempotency_key = ?", (idempotency_key,))
    row = cur.fetchone()
    if row:
        conn.close()
        _audit_log("confirm_booking", {"hold_id": hold_id, "cached": True}, "idempotent_hit", idempotency_key)
        return BookingConfirmation(**json.loads(row["result_json"]))

    # 3. Process Confirmation
    confirm_id = f"BKG-{uuid.uuid4().hex[:8].upper()}"
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conf = BookingConfirmation(
        booking_id=confirm_id,
        hold_id=hold_id,
        approval_token=approval_token,
        status="CONFIRMED",
        confirmed_at=timestamp,
    )

    with conn:
        conn.execute("UPDATE approval_tokens SET used = 1 WHERE token = ?", (approval_token,))
        conn.execute(
            "INSERT INTO booking_transactions (idempotency_key, action, result_json, timestamp) VALUES (?, ?, ?, ?)",
            (idempotency_key, "confirm_booking", json.dumps(conf.model_dump()), timestamp)
        )
    conn.close()
    _audit_log("confirm_booking", conf.model_dump(), "success", idempotency_key)
    return conf


def cancel_booking(booking_id: str, idempotency_key: str) -> CancellationResult:
    conn = _get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT result_json FROM booking_transactions WHERE idempotency_key = ?", (idempotency_key,))
    row = cur.fetchone()
    if row:
        conn.close()
        return CancellationResult(**json.loads(row["result_json"]))

    res = CancellationResult(booking_id=booking_id, status="CANCELLED", refund_amount_inr=5000.0)
    with conn:
        conn.execute(
            "INSERT INTO booking_transactions (idempotency_key, action, result_json, timestamp) VALUES (?, ?, ?, ?)",
            (idempotency_key, "cancel_booking", json.dumps(res.model_dump()), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        )
    conn.close()
    _audit_log("cancel_booking", res.model_dump(), "success", idempotency_key)
    return res


def modify_booking(booking_id: str, changes: dict[str, Any], idempotency_key: str) -> ModificationResult:
    conn = _get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT result_json FROM booking_transactions WHERE idempotency_key = ?", (idempotency_key,))
    row = cur.fetchone()
    if row:
        conn.close()
        return ModificationResult(**json.loads(row["result_json"]))

    res = ModificationResult(booking_id=booking_id, changes=changes, status="MODIFIED")
    with conn:
        conn.execute(
            "INSERT INTO booking_transactions (idempotency_key, action, result_json, timestamp) VALUES (?, ?, ?, ?)",
            (idempotency_key, "modify_booking", json.dumps(res.model_dump()), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        )
    conn.close()
    _audit_log("modify_booking", res.model_dump(), "success", idempotency_key)
    return res
