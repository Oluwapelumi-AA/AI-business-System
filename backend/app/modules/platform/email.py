"""Email delivery behind an interface.

Status: only the ``console`` backend exists. It is for local development and
tests and is refused by settings validation in staging and production. A real
provider adapter (e.g. Postmark or Amazon SES) is pending a provider decision.
"""

from __future__ import annotations

import logging
import uuid
from typing import Protocol

from app.core.config import get_settings
from app.modules.platform import outbox

log = logging.getLogger("app.email")


class EmailSender(Protocol):
    async def send(self, message_id: uuid.UUID, to: str, subject: str, body: str) -> None: ...


class ConsoleEmailSender:
    """Development only: writes the email to the log instead of sending it."""

    async def send(self, message_id: uuid.UUID, to: str, subject: str, body: str) -> None:
        log.info("dev_email", extra={"message_id": str(message_id), "to": to, "subject": subject, "body_text": body})


def get_email_sender() -> EmailSender:
    backend = get_settings().email_backend
    if backend == "console":
        return ConsoleEmailSender()
    raise RuntimeError(f"Email backend '{backend}' is not implemented")


async def _handle_email(message_id: uuid.UUID, payload: dict) -> None:
    await get_email_sender().send(message_id, payload["to"], payload["subject"], payload["body"])


outbox.register_handler("email.send", _handle_email)


# ---- Templates (plain text; localisation comes with the frontend i18n work) ----


def verification_email(to: str, token: str) -> dict:
    link = f"{get_settings().app_base_url}/verify-email?token={token}"
    return {
        "to": to,
        "subject": "Verify your email address",
        "body": f"Confirm your email address by opening this link within 24 hours:\n\n{link}\n",
    }


def password_reset_email(to: str, token: str) -> dict:
    link = f"{get_settings().app_base_url}/reset-password?token={token}"
    return {
        "to": to,
        "subject": "Reset your password",
        "body": (
            "Someone asked to reset the password for this account. If it was you, open this link "
            f"within 30 minutes:\n\n{link}\n\nIf it was not you, ignore this email."
        ),
    }


def password_changed_email(to: str) -> dict:
    return {
        "to": to,
        "subject": "Your password was changed",
        "body": "Your password was changed and all sessions were signed out. If this was not you, contact support.",
    }


def invitation_email(to: str, business_name: str, token: str) -> dict:
    link = f"{get_settings().app_base_url}/invitations/accept?token={token}"
    return {
        "to": to,
        "subject": f"You have been invited to {business_name}",
        "body": f"You have been invited to join {business_name}. Accept within 7 days:\n\n{link}\n",
    }
