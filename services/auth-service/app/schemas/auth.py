from __future__ import annotations
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, field_validator


class LoginRequest(BaseModel):
    username: str
    password: str
    totp_code: str | None = None


class UserOut(BaseModel):
    id: str
    username: str
    full_name: str
    role: str
    avatar_initials: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class VerifyResponse(BaseModel):
    valid: bool
    user_id: str
    username: str
    role: str


class SessionOut(BaseModel):
    id: str
    ip_address: str | None
    user_agent: str | None
    created_at: datetime
    expires_at: datetime
    is_current: bool = False

    model_config = {"from_attributes": True}


class TotpSetupResponse(BaseModel):
    provisioning_uri: str
    secret: str


class TotpVerifyRequest(BaseModel):
    totp_code: str

    @field_validator("totp_code")
    @classmethod
    def must_be_six_digits(cls, v: str) -> str:
        if not v.isdigit() or len(v) != 6:
            raise ValueError("TOTP code must be exactly 6 digits")
        return v


class MessageResponse(BaseModel):
    message: str


class ForgotPasswordRequest(BaseModel):
    username_or_email: str
