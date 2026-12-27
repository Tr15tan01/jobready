"""
Registration bot defenses: honeypot, disposable-email block, Turnstile
verification, proxy-aware client IP, and the per-IP sign-up rate limit.
None of these need a database or network — Turnstile is stubbed.
"""
import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core import rate_limit
from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.services.auth import bot_protection


def _request(peer: str, xff: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


# ---- Honeypot / disposable email ------------------------------------------

def test_honeypot_empty_passes():
    bot_protection.check_honeypot(None)
    bot_protection.check_honeypot("")


def test_honeypot_filled_rejected():
    with pytest.raises(HTTPException) as exc:
        bot_protection.check_honeypot("http://spam.example")
    assert exc.value.status_code == 400


def test_disposable_email_rejected():
    with pytest.raises(HTTPException):
        bot_protection.check_email_domain("bot@Mailinator.com")


def test_regular_email_allowed():
    bot_protection.check_email_domain("candidate@gmail.com")


def test_disposable_check_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "BLOCK_DISPOSABLE_EMAILS", False)
    bot_protection.check_email_domain("bot@mailinator.com")


# ---- Turnstile ---------------------------------------------------------------

def _stub_turnstile(monkeypatch, *, json=None, exc=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if exc:
            raise exc
        return httpx.Response(200, json=json)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(bot_protection.httpx, "AsyncClient",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))


async def test_captcha_skipped_when_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "TURNSTILE_SECRET_KEY", "")
    await bot_protection.verify_captcha(None, "1.2.3.4")


async def test_captcha_required_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "TURNSTILE_SECRET_KEY", "secret")
    with pytest.raises(HTTPException) as exc:
        await bot_protection.verify_captcha(None, "1.2.3.4")
    assert exc.value.status_code == 400


async def test_captcha_success(monkeypatch):
    monkeypatch.setattr(settings, "TURNSTILE_SECRET_KEY", "secret")
    _stub_turnstile(monkeypatch, json={"success": True})
    await bot_protection.verify_captcha("good-token", "1.2.3.4")


async def test_captcha_rejected_token(monkeypatch):
    monkeypatch.setattr(settings, "TURNSTILE_SECRET_KEY", "secret")
    _stub_turnstile(monkeypatch, json={"success": False, "error-codes": ["invalid-input-response"]})
    with pytest.raises(HTTPException) as exc:
        await bot_protection.verify_captcha("bad-token", "1.2.3.4")
    assert exc.value.status_code == 400


async def test_captcha_fails_closed_on_network_error(monkeypatch):
    monkeypatch.setattr(settings, "TURNSTILE_SECRET_KEY", "secret")
    _stub_turnstile(monkeypatch, exc=httpx.ConnectError("down"))
    with pytest.raises(HTTPException) as exc:
        await bot_protection.verify_captcha("token", "1.2.3.4")
    assert exc.value.status_code == 503


# ---- Client IP behind proxies ------------------------------------------------

def test_client_ip_ignores_forwarded_header_without_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 0)
    assert rate_limit.client_ip(_request("10.0.0.1", "6.6.6.6")) == "10.0.0.1"


def test_client_ip_uses_entry_written_by_our_proxy(monkeypatch):
    """A bot prepends a fake IP; our one proxy appends the real one. We
    must pick the real one, or the bot rotates past every per-IP limit."""
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 1)
    assert rate_limit.client_ip(_request("10.0.0.1", "6.6.6.6, 203.0.113.7")) == "203.0.113.7"


def test_client_ip_two_proxies(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 2)
    assert rate_limit.client_ip(_request("10.0.0.1", "6.6.6.6, 203.0.113.7, 10.0.0.9")) == "203.0.113.7"


# ---- Endpoint wiring -----------------------------------------------------------

@pytest.fixture
def client():
    async def no_db():
        yield None  # every request below is rejected before touching the DB

    app.dependency_overrides[get_db] = no_db
    rate_limit.limiter.reset()
    yield TestClient(app)
    app.dependency_overrides.clear()
    rate_limit.limiter.reset()


def _register(client, **extra):
    body = {"email": "a@example.com", "password": "password123", **extra}
    return client.post(f"{settings.API_V1_PREFIX}/auth/register", json=body)


def test_register_rejects_honeypot(client):
    assert _register(client, website="spam").status_code == 400


def test_register_rejects_disposable_email(client):
    assert _register(client, email="bot@yopmail.com").status_code == 400


def test_register_is_rate_limited_per_ip(client):
    per_hour = int(settings.RATE_LIMIT_REGISTER.split("/")[0])
    for _ in range(per_hour):
        assert _register(client, website="spam").status_code == 400
    assert _register(client, website="spam").status_code == 429
