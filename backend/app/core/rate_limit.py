"""
Rate limiting via slowapi. Tiers, all env-driven (section 41):
  RATE_LIMIT_DEFAULT  — applied globally to every request.
  RATE_LIMIT_AI       — applied additionally to endpoints that trigger a
                         Gemini call, as a cheap backstop against abuse
                         beyond the plan-usage limits in services/usage.py.
  RATE_LIMIT_REGISTER / _LOGIN / _EMAIL — strict per-IP limits on the
                         unauthenticated auth endpoints bots target.

Keyed by user id when the request is authenticated (so limits track the
candidate, not just their network), falling back to IP address for
unauthenticated endpoints like /auth and the Paddle webhook.
"""
import jwt
from fastapi import Request
from slowapi import Limiter

from app.core.config import settings


def client_ip(request: Request) -> str:
    """The real client IP, honoring TRUSTED_PROXY_COUNT.

    Each proxy APPENDS the address it received the request from to
    X-Forwarded-For, so the rightmost N entries were written by our own
    infrastructure. Anything further left came from the client and can be
    forged — trusting the leftmost entry would let a bot rotate fake IPs
    and walk straight past every per-IP limit."""
    peer = request.client.host if request.client else "unknown"
    hops = settings.TRUSTED_PROXY_COUNT
    if hops <= 0:
        return peer
    forwarded = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    if len(forwarded) >= hops:
        return forwarded[-hops]
    return forwarded[0] if forwarded else peer


def ip_key(request: Request) -> str:
    return f"ip:{client_ip(request)}"


def _rate_limit_key(request: Request) -> str:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:]
        try:
            payload = jwt.decode(
                token, settings.AUTH_SECRET, algorithms=[settings.AUTH_JWT_ALGORITHM],
                options={"verify_exp": False},  # rate-limit key only — real auth check happens separately
            )
            if sub := payload.get("sub"):
                return f"user:{sub}"
        except jwt.PyJWTError:
            pass
    return ip_key(request)


limiter = Limiter(key_func=_rate_limit_key, default_limits=[settings.RATE_LIMIT_DEFAULT])
ai_rate_limit = settings.RATE_LIMIT_AI
