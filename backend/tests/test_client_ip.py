"""Client IP resolution behind trusted proxies (drives per-IP rate limits)."""

from __future__ import annotations

from app.core.middleware import client_ip_from

SCOPE = {"client": ("10.0.0.5", 4000)}  # the proxy's own address


def test_no_trusted_proxies_uses_socket_address():
    assert client_ip_from(SCOPE, {"x-forwarded-for": "1.2.3.4"}, 0) == "10.0.0.5"


def test_one_trusted_proxy_takes_rightmost_entry():
    # The client tried to spoof 6.6.6.6; the frontend appended the real address.
    headers = {"x-forwarded-for": "6.6.6.6, 197.210.1.20"}
    assert client_ip_from(SCOPE, headers, 1) == "197.210.1.20"


def test_two_trusted_proxies():
    headers = {"x-forwarded-for": "6.6.6.6, 197.210.1.20, 172.16.0.9"}
    assert client_ip_from(SCOPE, headers, 2) == "197.210.1.20"


def test_missing_or_malformed_header_falls_back():
    assert client_ip_from(SCOPE, {}, 1) == "10.0.0.5"
    assert client_ip_from(SCOPE, {"x-forwarded-for": "not-an-ip"}, 1) == "10.0.0.5"
    assert client_ip_from(SCOPE, {"x-forwarded-for": "1.2.3.4"}, 2) == "10.0.0.5"
