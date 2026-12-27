from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: Optional[str] = Field(default=None, max_length=120)
    # Cloudflare Turnstile token — required when TURNSTILE_SECRET_KEY is set.
    captcha_token: Optional[str] = Field(default=None, max_length=4096)
    # Honeypot: hidden in the UI, so a real user always sends it empty.
    website: Optional[str] = Field(default=None, max_length=512)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: UUID
    email: str
    full_name: Optional[str]
    locale: str
    is_admin: bool
    email_verified: bool
    # False while the server has no email provider: the UI then hides
    # "verify your email", which nobody could complete.
    email_enabled: bool = False

    model_config = {"from_attributes": False}


class RequestPasswordResetRequest(BaseModel):
    email: EmailStr


class ConfirmPasswordResetRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = None
    locale: Optional[str] = None
    # "I am a ..." — the user's current or target role. Drives interview
    # practice when no specific saved job is selected.
    headline: Optional[str] = Field(default=None, max_length=120)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)
