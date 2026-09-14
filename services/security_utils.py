"""
services/security_utils.py
----------------------------
Security & production-readiness utilities:
1. File upload validation (5MB size limit & image magic byte checking).
2. SSRF URL validation (blocking loopback, private IPs, and cloud metadata).
3. Log sanitization helper (stripping secrets & auth tokens).
"""

from __future__ import annotations

import re
import socket
import urllib.parse
from typing import Tuple

MAX_UPLOAD_SIZE_BYTES = 5 * 1024 * 1024  # 5MB

# Allowed image magic bytes signatures
IMAGE_MAGIC_BYTES = {
    "jpeg": [b"\xff\xd8\xff"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "gif": [b"GIF87a", b"GIF89a"],
    "webp": [b"RIFF"],
}

PRIVATE_IP_PATTERNS = [
    re.compile(r"^127\."),
    re.compile(r"^10\."),
    re.compile(r"^172\.(1[6-9]|2[0-9]|3[0-1])\."),
    re.compile(r"^192\.168\."),
    re.compile(r"^169\.254\."),
    re.compile(r"^0\."),
]


def validate_file_upload(file_bytes: bytes, filename: string = "") -> Tuple[bool, str]:
    """
    Validates file size (max 5MB) and image header magic bytes.
    Returns (is_valid, error_message).
    """
    if not file_bytes:
        return False, "File is empty"

    if len(file_bytes) > MAX_UPLOAD_SIZE_BYTES:
        return False, f"File size ({len(file_bytes)} bytes) exceeds 5MB limit"

    # Check magic bytes
    is_valid_image = False
    for fmt, signatures in IMAGE_MAGIC_BYTES.items():
        for sig in signatures:
            if file_bytes.startswith(sig):
                is_valid_image = True
                break

    if not is_valid_image:
        return False, "File format not supported. Only JPEG, PNG, GIF, and WEBP images are allowed."

    return True, "Valid"


def validate_url_ssrf_safe(url: str) -> Tuple[bool, str]:
    """
    Validates that a URL does not target localhost, private IPs, or metadata endpoints.
    """
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False, "Invalid URL scheme. Only http and https allowed."

        hostname = parsed.hostname
        if not hostname:
            return False, "Invalid hostname in URL"

        hostname_lower = hostname.lower()
        if hostname_lower in ("localhost", "127.0.0.1", "::1", "metadata.google.internal"):
            return False, f"Access to private/local host {hostname} is forbidden (SSRF protection)"

        # Check IP patterns if literal IP
        for pattern in PRIVATE_IP_PATTERNS:
            if pattern.match(hostname_lower):
                return False, f"Access to private IP space {hostname} is forbidden (SSRF protection)"

        # DNS resolution check
        try:
            resolved_ip = socket.gethostbyname(hostname_lower)
            for pattern in PRIVATE_IP_PATTERNS:
                if pattern.match(resolved_ip):
                    return False, f"Host {hostname} resolves to private IP {resolved_ip} (SSRF protection)"
        except Exception:
            # Ignore DNS resolution failures in offline/test envs
            pass

        return True, "Valid"
    except Exception as exc:
        return False, f"Invalid URL: {exc}"


def sanitize_log_message(msg: str) -> str:
    """
    Strips authorization headers, Bearer tokens, and API key secrets from log output.
    """
    if not msg:
        return msg

    # Strip Bearer tokens
    sanitized = re.sub(r"(Bearer\s+)[A-Za-z0-9_\-\.]{8,}", r"\1[REDACTED]", msg, flags=re.IGNORECASE)
    # Strip API keys in headers or query strings
    sanitized = re.sub(r"(api[-_]?key[=:\s]+)[A-Za-z0-9_\-\.]{8,}", r"\1[REDACTED]", sanitized, flags=re.IGNORECASE)
    return sanitized
