import uuid
from datetime import datetime, date
from typing import Optional, Annotated
from pydantic import BaseModel, EmailStr, ConfigDict, field_validator, BeforeValidator


def _empty_str_to_none(v):
    if isinstance(v, str) and v.strip() == "":
        return None
    return v


NullableUUID = Annotated[Optional[uuid.UUID], BeforeValidator(_empty_str_to_none)]


# ── Permissions ───────────────────────────────────────────────────────────────

class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    component: str
    permission_type: str


class RolePermissionOut(BaseModel):
    permission_id: uuid.UUID
    component: str
    permission_type: str
    granted: bool


class PermissionUpdate(BaseModel):
    granted: bool


# ── Roles ─────────────────────────────────────────────────────────────────────

class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: Optional[str] = None
    color: Optional[str] = None
    is_system: bool
    created_at: datetime
    permission_count: int = 0
    user_count: int = 0


class RoleDetailOut(RoleOut):
    permissions: list[RolePermissionOut] = []


class RoleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    color: Optional[str] = "#6366F1"


class RoleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = None


class RolePermissionsSet(BaseModel):
    permissions: list[dict]


# ── User Policy ────────────────────────────────────────────────────────────────

class UserPolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    password_policy: str
    session_timeout_min: int
    force_mfa_reset: bool
    max_login_attempts: int
    account_expiry_days: Optional[int] = None


class UserPolicyUpdate(BaseModel):
    password_policy: Optional[str] = None
    session_timeout_min: Optional[int] = None
    force_mfa_reset: Optional[bool] = None
    max_login_attempts: Optional[int] = None
    account_expiry_days: Optional[int] = None


# ── Users ─────────────────────────────────────────────────────────────────────

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_code: str
    username: str
    full_name: str
    email: str
    email_verified: bool
    role_id: Optional[uuid.UUID] = None
    role_name: Optional[str] = None
    role_color: Optional[str] = None
    status: str
    is_2fa_enabled: bool
    timezone: str
    avatar_initials: str
    member_since: Optional[date] = None
    last_login_at: Optional[datetime] = None
    created_at: datetime


class UserDetailOut(UserOut):
    policy: Optional[UserPolicyOut] = None


class UserCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    username: str
    full_name: str
    email: EmailStr
    password: str
    role_id: NullableUUID = None
    status: str = "active"
    timezone: str = "UTC"

    @field_validator("email", mode="before")
    @classmethod
    def strip_email(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v


class UserUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    role_id: NullableUUID = None
    status: Optional[str] = None
    timezone: Optional[str] = None
    is_2fa_enabled: Optional[bool] = None


class ResetPasswordPayload(BaseModel):
    new_password: str


class ChangePasswordPayload(BaseModel):
    current_password: str
    new_password: str
