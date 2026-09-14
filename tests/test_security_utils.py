"""
tests/test_security_utils.py
------------------------------
Automated unit tests for security & production readiness helpers:
1. File upload size limit and image magic bytes validation.
2. SSRF URL protection (blocking localhost, 127.0.0.1, private IPs, and cloud metadata).
3. Log sanitization (stripping API keys and Bearer tokens).
"""

import pytest
from services.security_utils import (
    validate_file_upload,
    validate_url_ssrf_safe,
    sanitize_log_message,
    MAX_UPLOAD_SIZE_BYTES,
)


def test_validate_file_upload_valid_jpeg():
    # JPEG magic bytes: FF D8 FF
    valid_jpeg_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF" + (b"\x00" * 100)
    is_valid, msg = validate_file_upload(valid_jpeg_bytes, "photo.jpg")
    assert is_valid is True
    assert msg == "Valid"


def test_validate_file_upload_invalid_magic_bytes():
    # Executable file magic bytes: MZ
    exe_bytes = b"MZ\x90\x00\x03\x00\x00\x00"
    is_valid, msg = validate_file_upload(exe_bytes, "malicious.exe")
    assert is_valid is False
    assert "not supported" in msg


def test_validate_file_upload_exceeds_max_size():
    oversized_bytes = b"\xff\xd8\xff" + (b"\x00" * (MAX_UPLOAD_SIZE_BYTES + 100))
    is_valid, msg = validate_file_upload(oversized_bytes, "huge.jpg")
    assert is_valid is False
    assert "exceeds 5MB limit" in msg


def test_ssrf_protection_localhost_and_private_ips():
    # Forbidden URLs
    forbidden = [
        "http://localhost:8000/secret",
        "http://127.0.0.1/admin",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/router",
        "http://169.254.169.254/latest/meta-data/",
    ]
    for url in forbidden:
        is_valid, msg = validate_url_ssrf_safe(url)
        assert is_valid is False
        assert "SSRF" in msg or "forbidden" in msg


def test_ssrf_protection_valid_public_url():
    valid_url = "https://goa.gov.in/travel-guidelines"
    is_valid, msg = validate_url_ssrf_safe(valid_url)
    assert is_valid is True
    assert msg == "Valid"


def test_sanitize_log_message():
    raw_log = "API Request with Authorization: Bearer secret-token-xyz123 and api_key=secret-key-999"
    sanitized = sanitize_log_message(raw_log)
    assert "secret-token-xyz123" not in sanitized
    assert "secret-key-999" not in sanitized
    assert "Bearer [REDACTED]" in sanitized
    assert "api_key=[REDACTED]" in sanitized
