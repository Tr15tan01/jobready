"""
Central application configuration.

EVERYTHING that changes between environments (models, limits, providers,
feature flags) lives here and is driven by environment variables.
No AI model name, plan limit, or provider choice should ever be
hard-coded anywhere else in the codebase — import `settings` instead.
"""
import logging
from functools import lru_cache
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PLAN_LIMIT_FEATURES = (
    "RESUME_ANALYSES_MONTHLY", "JOB_MATCHES_MONTHLY", "INTERVIEW_SESSIONS_MONTHLY",
    "SPEECH_PRACTICE_MONTHLY", "RESUME_GENERATIONS_MONTHLY", "LEARNING_PLANS_MONTHLY",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ---- App -----------------------------------------------------------
    APP_NAME: str = "JobReady"
    ENVIRONMENT: str = "development"  # development | staging | production
    API_V1_PREFIX: str = "/api/v1"
    DEBUG: bool = True

    # ---- Database / Cache ----------------------------------------------
    DATABASE_URL: str = "postgresql+psycopg://jobready:jobready@localhost:5432/jobready"
    REDIS_URL: str = "redis://localhost:6379/0"

    # ---- Auth ------------------------------------------------------------
    # The backend is the sole source of truth for authentication — it
    # issues and verifies its own JWTs directly (no NextAuth or other
    # frontend-side session layer). Keeps the two apps genuinely
    # independent: any client (web, mobile, another frontend) can
    # authenticate against the same endpoints.
    AUTH_SECRET: str = "change-me-in-production"
    AUTH_JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    # Sliding session: the refresh token is re-issued on every refresh, and
    # refreshes only happen while the user is active. So a user stays signed
    # in as long as they keep using the app, and is signed out once they've
    # been idle this long — enforced server-side, not just in the browser.
    # Keep in sync with the frontend's NEXT_PUBLIC_IDLE_TIMEOUT_HOURS.
    REFRESH_TOKEN_EXPIRE_HOURS: int = 6
    EMAIL_VERIFICATION_TOKEN_EXPIRE_HOURS: int = 48
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 30

    # Where the frontend lives — used to build links in verification/reset
    # emails and as the redirect target after Google OAuth completes.
    FRONTEND_URL: str = "http://localhost:3000"

    # Feature flag: 1 = Google OAuth endpoints are registered and usable,
    # 0 = email/password only. Mirrored by the frontend's own env var so
    # the UI knows whether to show the Google button.
    GOOGLE_AUTH_ENABLED: bool = Field(default=False, alias="GOOGLE_AUTH_ENABLED")
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/google/callback"

    # Email delivery is behind a provider abstraction (services/email/) —
    # "log" (default) just logs the email content/link server-side, which
    # is enough to develop and test the full verification/reset flow
    # without a real SMTP/API key configured.
    # "resend" sends real email through https://resend.com over HTTPS (many
    # hosts, including Render's free tier, block SMTP). EMAIL_FROM must be on
    # a domain verified there, e.g. "JobReady <hello@yourdomain.com>".
    EMAIL_PROVIDER: str = "log"  # log | resend
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = ""

    # ---- CORS ------------------------------------------------------------
    CORS_ORIGINS: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        # Trailing slashes are stripped on purpose. Browsers send the Origin
        # header WITHOUT one ("https://app.vercel.app"), and CORSMiddleware
        # matches exactly — so a copy-pasted "https://app.vercel.app/" would
        # reject every preflight with a 400 and no Allow-Origin header, which
        # the browser reports as an opaque CORS error.
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def frontend_url(self) -> str:
        """FRONTEND_URL without a trailing slash, so links built as
        f"{frontend_url}/reset-password" never produce a double slash."""
        return self.FRONTEND_URL.strip().rstrip("/")

    # ---- Gemini / AI models (never hard-code a model name elsewhere) ----
    # IMPORTANT: Google closes older models to NEW API keys before their
    # announced shutdown date — the deprecation schedule alone is not
    # enough to tell whether a model works for you. Verify what your own
    # key can reach with:  python -m app.scripts.list_models
    #
    # Current GA lineup (September 2026): 3.8-flash (newest/most capable),
    # 3.7-flash, 3.6-flash (stable workhorse), 3.5-flash-lite (cheapest).
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL_DEFAULT: str = "gemini-3.6-flash"
    GEMINI_MODEL_RESUME: str = "gemini-3.6-flash"
    GEMINI_MODEL_JOB_ANALYSIS: str = "gemini-3.6-flash"
    GEMINI_MODEL_CHAT: str = "gemini-3.6-flash"
    GEMINI_MODEL_INTERVIEW: str = "gemini-3.6-flash"
    # Deeper reasoning for scoring answers — the one place a stronger
    # (pricier) model genuinely earns its cost.
    GEMINI_MODEL_EVALUATION: str = "gemini-3.8-flash"
    # low | medium | high. The user is waiting while this runs: more thinking
    # means slower feedback and a higher cost per answer.
    GEMINI_EVALUATION_THINKING: str = "low"
    # Cheapest tier, used for simple rewrite/suggestion tasks.
    GEMINI_MODEL_FAST: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    # gemini-embedding-001 supports Matryoshka truncation (768/1536/3072).
    # This MUST match the pgvector column dimension — changing it after
    # embeddings are stored requires a migration + re-embedding.
    GEMINI_EMBEDDING_DIM: int = 768
    EMBEDDINGS_ENABLED: bool = False

    # Provider selection. "gemini" uses the real API; "mock" returns
    # deterministic empty results so the whole app can be exercised
    # (upload, interview, scoring flows) without an API key or spend.
    AI_PROVIDER: str = "gemini"  # gemini | mock

    # ---- Speech provider (swappable) -------------------------------------
    SPEECH_PROVIDER: str = "gemini"  # gemini | other
    SPEECH_MODEL: str = "gemini-3.6-flash"

    # ---- Storage ----------------------------------------------------------
    STORAGE_PROVIDER: str = "local"  # local | s3 | gcs
    STORAGE_BUCKET: str = "jobready-dev"

    # ---- Billing (Paddle) ------------------------------------------------
    # Provider is swappable (section 24) — everything Paddle-specific is
    # isolated behind app/services/billing/, never referenced elsewhere.
    BILLING_PROVIDER: str = "paddle"
    PADDLE_API_KEY: str = ""
    PADDLE_WEBHOOK_SECRET: str = ""
    PADDLE_ENVIRONMENT: str = "sandbox"  # sandbox | production
    PADDLE_PRICE_ID_PREMIUM: str = ""
    PADDLE_PRICE_ID_PRO: str = ""

    # ---- Observability ------------------------------------------------------
    SENTRY_DSN: str = ""
    POSTHOG_KEY: str = ""

    # ---- Rate limiting --------------------------------------------------
    RATE_LIMIT_DEFAULT: str = "100/minute"
    RATE_LIMIT_AI: str = "20/minute"
    # Per-IP limits on the unauthenticated auth endpoints — far tighter
    # than the global default, since these are what bots hammer.
    RATE_LIMIT_REGISTER: str = "5/hour;20/day"
    RATE_LIMIT_LOGIN: str = "10/minute;50/hour"
    RATE_LIMIT_EMAIL: str = "5/hour"  # password-reset / resend-verification

    # How many reverse proxies sit in front of the API (Render/Railway/Fly
    # = 1). The client IP is then taken that many entries from the RIGHT
    # of X-Forwarded-For — the part our own proxies wrote, which a bot
    # can't forge. 0 = use the socket peer address (local dev, direct).
    # Getting this wrong means every visitor shares one rate-limit bucket.
    TRUSTED_PROXY_COUNT: int = 0

    # ---- Bot protection (registration) -----------------------------------
    # Cloudflare Turnstile — free, invisible for most humans. Leave the
    # secret blank to disable the check (local dev); set it in production.
    # The matching site key goes in the frontend's NEXT_PUBLIC_TURNSTILE_SITE_KEY.
    TURNSTILE_SECRET_KEY: str = ""
    BLOCK_DISPOSABLE_EMAILS: bool = True

    # ---- Plan limits (central config, NOT hard-coded in components) -----
    # Chosen with the cost model in app/services/costs.py so that each paid
    # plan's WORST-CASE monthly AI cost stays <= ~70% of net revenue, at
    # Gemini's standard (post-Jan-2027) pricing. tests/test_plan_economics.py
    # fails the build if a change here breaks that guarantee.
    #
    # Free is a real trial (enough to see a readiness score), paid is for an
    # active job search. A paid plan can never be stingier than a cheaper one:
    # see _paid_plans_never_offer_less below.
    FREE_RESUME_ANALYSES_MONTHLY: int = 2
    FREE_JOB_MATCHES_MONTHLY: int = 5
    FREE_INTERVIEW_SESSIONS_MONTHLY: int = 3
    FREE_SPEECH_PRACTICE_MONTHLY: int = 5
    FREE_RESUME_GENERATIONS_MONTHLY: int = 2
    FREE_LEARNING_PLANS_MONTHLY: int = 1

    PREMIUM_RESUME_ANALYSES_MONTHLY: int = 10
    PREMIUM_JOB_MATCHES_MONTHLY: int = 25
    PREMIUM_INTERVIEW_SESSIONS_MONTHLY: int = 20
    PREMIUM_SPEECH_PRACTICE_MONTHLY: int = 30
    PREMIUM_RESUME_GENERATIONS_MONTHLY: int = 8
    PREMIUM_LEARNING_PLANS_MONTHLY: int = 15

    PRO_RESUME_ANALYSES_MONTHLY: int = 25
    PRO_JOB_MATCHES_MONTHLY: int = 60
    PRO_INTERVIEW_SESSIONS_MONTHLY: int = 40
    PRO_SPEECH_PRACTICE_MONTHLY: int = 60
    PRO_RESUME_GENERATIONS_MONTHLY: int = 20
    PRO_LEARNING_PLANS_MONTHLY: int = 40

    # ---- Per-session caps -------------------------------------------------
    # Without these, a monthly SESSION limit bounds nothing: one session
    # could run 50 questions. Each answer (and each "one more try") costs
    # an evaluation, plus a transcription if spoken.
    FREE_MAX_QUESTIONS_PER_SESSION: int = 5
    FREE_MAX_EVALUATIONS_PER_SESSION: int = 6
    FREE_MAX_SPEECH_ATTEMPTS: int = 3
    PREMIUM_MAX_QUESTIONS_PER_SESSION: int = 8
    PREMIUM_MAX_EVALUATIONS_PER_SESSION: int = 10
    PREMIUM_MAX_SPEECH_ATTEMPTS: int = 5
    PRO_MAX_QUESTIONS_PER_SESSION: int = 10
    PRO_MAX_EVALUATIONS_PER_SESSION: int = 14
    PRO_MAX_SPEECH_ATTEMPTS: int = 6

    # Speech Practice topic pool per mode (each mode's bank has 36).
    # Free draws from the first N, Premium from more, Pro from all.
    FREE_SPEECH_TOPICS: int = 10
    PREMIUM_SPEECH_TOPICS: int = 24
    PRO_SPEECH_TOPICS: int = 36

    # Monthly price in USD, used by the plan-economics check.
    PREMIUM_PRICE_USD: float = 19.0
    PRO_PRICE_USD: float = 49.0

    # ---- Job match scoring weights (configurable, sum to 1.0) -----------
    MATCH_WEIGHT_REQUIRED_REQUIREMENTS: float = 0.30
    MATCH_WEIGHT_EXPERIENCE: float = 0.25
    MATCH_WEIGHT_TECHNICAL_SKILLS: float = 0.20
    MATCH_WEIGHT_RESPONSIBILITIES: float = 0.15
    MATCH_WEIGHT_PREFERRED: float = 0.10

    # ---- i18n --------------------------------------------------------------
    SUPPORTED_LOCALES: str = "en,ka,es"
    DEFAULT_LOCALE: str = "en"

    @model_validator(mode="after")
    def _paid_plans_never_offer_less(self) -> "Settings":
        """Ignore limit overrides that make a cheaper plan better than a
        dearer one. This happened in production: FREE_*=100, set for local
        testing, was copied to the server, so Free got 100 interviews and
        Premium 12. Falls back to the defaults above and logs a warning. To
        test without limits, give your own account the Pro plan in /admin."""
        for feature in PLAN_LIMIT_FEATURES:
            names = [f"{plan}_{feature}" for plan in ("FREE", "PREMIUM", "PRO")]
            free, premium, pro = (getattr(self, n) for n in names)
            if free <= premium <= pro:
                continue
            for n in names:
                object.__setattr__(self, n, type(self).model_fields[n].default)
            logging.getLogger("jobready.config").warning(
                "Ignoring %s=%s/%s/%s (free/premium/pro): a cheaper plan must not offer more. Using defaults.",
                feature, free, premium, pro,
            )
        return self

    @property
    def email_enabled(self) -> bool:
        """False while emails only go to the server log, so the UI doesn't
        promise a message that will never arrive."""
        return self.EMAIL_PROVIDER == "resend" and bool(self.RESEND_API_KEY and self.EMAIL_FROM)

    @property
    def supported_locales_list(self) -> List[str]:
        return [l.strip() for l in self.SUPPORTED_LOCALES.split(",")]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
