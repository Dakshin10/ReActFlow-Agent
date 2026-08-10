"""
notifications/whatsapp_notifier.py
----------------------------------
WhatsApp Notification Channel (Twilio API Pattern).

Dispatches notifications for:
- Clarification Interrupts
- Savings Recommendations
- Booking Confirmations
- Travel Disruption Alerts
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger("whatsapp_notifier")


def send_whatsapp_notification(
    to_phone: str,
    message_body: str,
    notification_type: str = "GENERAL",
    profile_pref: str = "whatsapp",
) -> dict[str, Any]:
    """
    Sends a WhatsApp message via Twilio API if user profile allows it.

    Args:
        to_phone: Recipient phone number (e.g. '+919876543210')
        message_body: Notification body text
        notification_type: 'CLARIFICATION' | 'SAVINGS' | 'BOOKING' | 'DISRUPTION'
        profile_pref: User notification channel preference ('whatsapp' | 'email' | 'in_app_only')

    Returns:
        Dict with status, message_sid, and dispatch details.
    """
    if profile_pref.lower() == "in_app_only":
        logger.info("[WhatsApp] Notification suppressed (User pref='in_app_only').")
        return {"status": "suppressed", "reason": "user_preference_in_app_only"}

    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    from_whatsapp = os.getenv("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")

    formatted_msg = f"🧭 *Vazhikaatti_AI Notification [{notification_type}]*\n\n{message_body}"

    if account_sid and auth_token:
        try:
            from twilio.rest import Client
            client = Client(account_sid, auth_token)
            msg = client.messages.create(
                body=formatted_msg,
                from_=from_whatsapp,
                to=f"whatsapp:{to_phone if to_phone.startswith('+') else '+' + to_phone}"
            )
            logger.info("[WhatsApp] Dispatched SID %s to %s", msg.sid, to_phone)
            return {"status": "sent", "sid": msg.sid, "type": notification_type}
        except Exception as exc:
            logger.warning("[WhatsApp] Twilio dispatch error (%s); logging notification to console.", exc)

    # Simulated fallback for sandbox/local testing
    logger.info("[WhatsApp SIMULATOR] Sent to %s: %s", to_phone, formatted_msg)
    return {
        "status": "simulated_success",
        "to": to_phone,
        "message": formatted_msg,
        "type": notification_type,
    }
