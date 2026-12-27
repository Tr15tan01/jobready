"""
Layered bot defenses for sign-up. Each layer is cheap on its own; together
they stop the scripted account creation that would otherwise farm the free
tier's AI quota:

  1. Honeypot   — a hidden form field humans never see. Naive form-filling
                  bots fill every input, so any value means "bot".
  2. Turnstile  — Cloudflare's captcha, verified server-side. Invisible for
                  most real users. Disabled when TURNSTILE_SECRET_KEY is
                  blank so local dev needs no Cloudflare account.
  3. Disposable — throwaway-inbox domains are rejected; they're how one
                  person mints unlimited "unique" free accounts.

Per-IP rate limiting (core/rate_limit.py) sits in front of all of this.
"""
import logging

import httpx
from fastapi import HTTPException, status

from app.core.config import settings

logger = logging.getLogger("jobready.auth")

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

# Most common throwaway-inbox providers. Not exhaustive — it raises the
# cost of abuse rather than eliminating it; extend as abuse shows up.
DISPOSABLE_EMAIL_DOMAINS = frozenset({
    "10minutemail.com", "10minutemail.net", "20minutemail.com", "33mail.com",
    "dispostable.com", "dropmail.me", "emailondeck.com", "fakeinbox.com",
    "getairmail.com", "getnada.com", "guerrillamail.biz", "guerrillamail.com",
    "guerrillamail.de", "guerrillamail.info", "guerrillamail.net", "guerrillamail.org",
    "guerrillamailblock.com", "harakirimail.com", "inboxkitten.com", "maildrop.cc",
    "mailinator.com", "mailinator.net", "mailnesia.com", "mailsac.com", "mintemail.com",
    "mohmal.com", "mytemp.email", "nada.email", "sharklasers.com", "spam4.me",
    "spamgourmet.com", "temp-mail.io", "temp-mail.org", "tempail.com", "tempmail.com",
    "tempmail.dev", "tempmail.net", "tempmailo.com", "tempr.email", "throwawaymail.com",
    "tmail.ws", "tmpmail.net", "tmpmail.org", "trashmail.com", "trashmail.de",
    "trashmail.net", "yopmail.com", "yopmail.fr", "yopmail.net",
})

# Deliberately vague: telling a bot WHICH check it tripped helps it adapt.
_REJECTED = "We couldn't create your account. Please try again."


def check_honeypot(value: str | None) -> None:
    if value:
        logger.warning("Registration rejected: honeypot field filled")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_REJECTED)


def check_email_domain(email: str) -> None:
    if not settings.BLOCK_DISPOSABLE_EMAILS:
        return
    domain = email.rsplit("@", 1)[-1].lower()
    if domain in DISPOSABLE_EMAIL_DOMAINS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please use a permanent email address — temporary inboxes aren't supported.",
        )


async def verify_captcha(token: str | None, remote_ip: str | None) -> None:
    secret = settings.TURNSTILE_SECRET_KEY
    if not secret:
        return
    if not token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Please complete the verification check.")

    data = {"secret": secret, "response": token}
    if remote_ip:
        data["remoteip"] = remote_ip
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(TURNSTILE_VERIFY_URL, data=data)
            result = resp.json()
    except (httpx.HTTPError, ValueError):
        # Fail closed: if we can't verify, we can't tell a human from a bot.
        logger.exception("Turnstile verification request failed")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Verification is temporarily unavailable. Please try again shortly.")

    if not result.get("success"):
        logger.warning("Turnstile rejected token: %s", result.get("error-codes"))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Verification failed. Please refresh the page and try again.")
