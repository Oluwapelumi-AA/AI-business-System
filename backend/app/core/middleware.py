"""ASGI middleware: correlation IDs, client IP, security headers, body size limit,
and CSRF defence for cookie-authenticated requests."""

from __future__ import annotations

import ipaddress
import json
import re
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.request_context import set_client_ip, set_correlation_id

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9\-]{8,64}$")

SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"geolocation=(), camera=(), microphone=()"),
    (b"cache-control", b"no-store"),
]

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_HEADER = "x-requested-with"


def _json_error(status: int, code: str, message: str, correlation_id: str) -> tuple[Message, Message]:
    body = json.dumps({"error": {"code": code, "message": message, "correlation_id": correlation_id}}).encode()
    start: Message = {
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
    }
    return start, {"type": "http.response.body", "body": body}


def client_ip_from(scope: Scope, headers: dict[str, str], trusted_hops: int) -> str | None:
    """Client IP behind ``trusted_hops`` proxies. Each trusted proxy appends the address it
    saw to X-Forwarded-For, so the real client is ``trusted_hops`` entries from the right.
    Entries further left are client-controlled and never used."""
    socket_ip = scope.get("client")[0] if scope.get("client") else None
    if trusted_hops <= 0:
        return socket_ip
    chain = [p.strip() for p in headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if len(chain) < trusted_hops:
        return socket_ip  # fewer hops than configured: header is missing or forged
    candidate = chain[-trusted_hops]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return socket_ip


class RequestContextMiddleware:
    """Assigns a correlation ID, records the client IP, adds security headers,
    enforces the request body limit and the CSRF header rule."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.settings = get_settings()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode().lower(): v.decode(errors="replace") for k, v in scope.get("headers", [])}
        incoming = headers.get("x-request-id", "")
        correlation_id = incoming if _REQUEST_ID_RE.match(incoming) else str(uuid.uuid4())
        set_correlation_id(correlation_id)

        set_client_ip(client_ip_from(scope, headers, self.settings.trusted_proxy_hops))

        hsts = self.settings.is_production_like

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                h = list(message.get("headers", []))
                h.append((b"x-request-id", correlation_id.encode()))
                h.extend(SECURITY_HEADERS)
                if hsts:
                    h.append((b"strict-transport-security", b"max-age=63072000; includeSubDomains; preload"))
                message["headers"] = h
            await send(message)

        # CSRF: a request that carries the session cookie and changes state must also
        # carry a custom header. Browsers cannot add it cross-site without a CORS
        # preflight, and CORS only allows our own origins.
        method = scope.get("method", "GET")
        has_session_cookie = self.settings.session_cookie_name in headers.get("cookie", "")
        if method in UNSAFE_METHODS and has_session_cookie and headers.get(CSRF_HEADER) != "fetch":
            start, body = _json_error(403, "csrf_rejected", "Missing anti-forgery header.", correlation_id)
            await send_wrapper(start)
            await send_wrapper(body)
            return

        # Body size limit (declared and streamed).
        limit = self.settings.max_request_bytes
        declared = headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            start, body = _json_error(413, "payload_too_large", "Request body too large.", correlation_id)
            await send_wrapper(start)
            await send_wrapper(body)
            return

        received = 0

        async def receive_wrapper() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _BodyTooLarge()
            return message

        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        except _BodyTooLarge:
            start, body = _json_error(413, "payload_too_large", "Request body too large.", correlation_id)
            await send_wrapper(start)
            await send_wrapper(body)


class _BodyTooLarge(Exception):
    pass
