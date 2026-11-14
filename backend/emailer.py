"""Send transactional emails (verification, password reset, invitations).

Locally this goes to Mailpit (docker-compose), which catches everything at http://localhost:8025.
In production SMTP_* points at the real provider. Without SMTP_HOST, emails are only logged.
"""
import logging
import os
import smtplib
from email.message import EmailMessage

from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)

SMTP_HOST = os.environ.get("SMTP_HOST")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD")
SMTP_TLS = os.environ.get("SMTP_TLS", "false").lower() == "true"
MAIL_FROM = os.environ.get("MAIL_FROM", "Cinex360 <noreply@cinex360.local>")
APP_URL = os.environ.get("APP_URL", "http://localhost:3000").rstrip("/")


def link(path: str) -> str:
    return f"{APP_URL}{path}"


def _send_sync(to: str, subject: str, text: str) -> None:
    msg = EmailMessage()
    msg["From"] = MAIL_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as smtp:
        if SMTP_TLS:
            smtp.starttls()
        if SMTP_USER:
            smtp.login(SMTP_USER, SMTP_PASSWORD or "")
        smtp.send_message(msg)


async def send(to: str, subject: str, text: str) -> None:
    """Send an email. Failures are logged, not raised: the user can always ask for it again."""
    if not SMTP_HOST:
        logger.warning("SMTP not configured; email to %s not sent: %s", to, subject)
        return
    try:
        await run_in_threadpool(_send_sync, to, subject, text)
    except (OSError, smtplib.SMTPException) as e:
        logger.error("Could not send email to %s (%s): %s", to, subject, e)


SIGNATURE = "\n\nCinex360\n"


def verify_email(name: str, url: str) -> tuple[str, str]:
    return ("Confirm your email for Cinex360",
            f"Hi {name},\n\nPlease confirm your email address by opening this link:\n\n{url}\n\n"
            "The link works for 48 hours. If you didn't create a Cinex360 account, you can ignore this email." + SIGNATURE)


def reset_password(name: str, url: str) -> tuple[str, str]:
    return ("Reset your Cinex360 password",
            f"Hi {name},\n\nSomeone (hopefully you) asked to reset your Cinex360 password. Open this link to choose a new one:\n\n{url}\n\n"
            "The link works once, for 30 minutes. If you didn't ask for this, you can ignore this email; your password stays the same." + SIGNATURE)


def invitation(inviter: str, business: str, role: str, url: str) -> tuple[str, str]:
    return (f"{inviter} invited you to {business} on Cinex360",
            f"Hi,\n\n{inviter} has invited you to join {business} on Cinex360 as {role}.\n\n"
            f"Accept the invitation and set your password here:\n\n{url}\n\nThe invitation works for 7 days." + SIGNATURE)
