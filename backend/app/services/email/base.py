"""
Email delivery behind a provider interface (same pattern as AIService,
SpeechProvider, BillingProvider). The default "log" provider just logs
the content server-side — enough to develop and test the full
registration/verification/password-reset flow without SMTP/API keys.
Set EMAIL_PROVIDER=resend (with RESEND_API_KEY and EMAIL_FROM) to send
real email, or implement this interface for another service.
"""
import logging
from abc import ABC, abstractmethod

import httpx

from app.core.config import settings

logger = logging.getLogger("jobready.email")


class EmailProvider(ABC):
    @abstractmethod
    async def send(self, *, to: str, subject: str, body: str) -> None: ...


class LogEmailProvider(EmailProvider):
    async def send(self, *, to: str, subject: str, body: str) -> None:
        logger.info("EMAIL to=%s subject=%r\n%s", to, subject, body)


class ResendEmailProvider(EmailProvider):
    """https://resend.com over HTTPS, so it works on hosts that block SMTP."""

    async def send(self, *, to: str, subject: str, body: str) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json={"from": settings.EMAIL_FROM, "to": [to], "subject": subject, "text": body},
            )
            response.raise_for_status()


def get_email_provider() -> EmailProvider:
    if settings.EMAIL_PROVIDER == "resend":
        if not settings.email_enabled:
            raise ValueError("EMAIL_PROVIDER=resend needs RESEND_API_KEY and EMAIL_FROM")
        return ResendEmailProvider()
    if settings.EMAIL_PROVIDER == "log":
        return LogEmailProvider()
    raise ValueError(f"Unknown EMAIL_PROVIDER: {settings.EMAIL_PROVIDER}")


async def send_verification_email(email: str, token: str) -> None:
    link = f"{settings.frontend_url}/verify-email?token={token}"
    await get_email_provider().send(
        to=email, subject="Verify your JobReady email",
        body=f"Confirm your email address: {link}\n\nThis link expires in {settings.EMAIL_VERIFICATION_TOKEN_EXPIRE_HOURS} hours.",
    )


async def send_password_reset_email(email: str, token: str) -> None:
    link = f"{settings.frontend_url}/reset-password?token={token}"
    await get_email_provider().send(
        to=email, subject="Reset your JobReady password",
        body=f"Reset your password: {link}\n\nThis link expires in {settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes. If you didn't request this, ignore this email.",
    )
