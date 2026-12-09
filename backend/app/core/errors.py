"""Centralised error handling.

Clients get a stable shape: ``{"error": {"code", "message", "correlation_id"}}``.
Internal details, stack traces and SQL never leave the server.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_context import get_correlation_id

log = logging.getLogger("app.errors")


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str = "", *, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message or self.__class__.__doc__ or "Request failed"
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code


class NotFound(AppError):
    """Not found."""

    status_code = 404
    code = "not_found"


class Unauthenticated(AppError):
    """Authentication required."""

    status_code = 401
    code = "unauthenticated"


class Forbidden(AppError):
    """You do not have permission to do this."""

    status_code = 403
    code = "forbidden"


class Conflict(AppError):
    """The request conflicts with the current state."""

    status_code = 409
    code = "conflict"


class TooManyRequests(AppError):
    """Too many requests. Try again later."""

    status_code = 429
    code = "rate_limited"


class ValidationFailed(AppError):
    """The request is not valid."""

    status_code = 422
    code = "validation_failed"


def _body(code: str, message: str, details: list | None = None) -> dict:
    err: dict = {"code": code, "message": message, "correlation_id": get_correlation_id()}
    if details:
        err["details"] = details
    return {"error": err}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(_body(exc.code, exc.message), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Field locations and messages only; never echo submitted values (may hold passwords).
        details = [
            {"loc": [str(p) for p in e.get("loc", ())], "msg": e.get("msg", ""), "type": e.get("type", "")}
            for e in exc.errors()
        ]
        return JSONResponse(_body("validation_failed", "The request is not valid.", details), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed", 413: "payload_too_large"}.get(
            exc.status_code, "http_error"
        )
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse(_body(code, message), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", extra={"error_type": type(exc).__name__})
        return JSONResponse(_body("internal_error", "Something went wrong."), status_code=500)
