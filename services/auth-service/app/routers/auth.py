from __future__ import annotations
import uuid
from datetime import timedelta, timezone, datetime
from typing import Annotated

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth
from app.redis_client import get_redis
from app.schemas.auth import (
    ForgotPasswordRequest, LoginRequest, LoginResponse, MessageResponse, RefreshResponse,
    SessionOut, TotpSetupResponse, TotpVerifyRequest, UserOut, VerifyResponse,
)
from app.services import auth_service as svc
from app.services.jwt_service import (
    create_access_token, create_refresh_token, decode_access_token, get_jwks,
)
from app.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "dso_refresh"
COOKIE_MAX_AGE = settings.jwt_refresh_expiry_days * 86400


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=token,
        httponly=True,
        secure=False,       # set True in production (HTTPS)
        samesite="lax",
        max_age=COOKIE_MAX_AGE,
        path="/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE, path="/auth")


# ── Login ────────────────────────────────────────────────────────

@router.post("/login", response_model=LoginResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    user = await svc.get_user_by_username(db, body.username)

    if not user or not svc.verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    if user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Account is {user.status}")

    # 2FA check
    if user.is_2fa_enabled:
        if not body.totp_code:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "2FA code required")
        if not user.totp_secret or not svc.verify_totp(user.totp_secret, body.totp_code):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid 2FA code")

    role_name = user.role.name if user.role else "Viewer"
    access_token, jti = create_access_token(str(user.id), user.username, role_name)
    refresh_token = create_refresh_token()

    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    await svc.create_session(db, user.id, refresh_token, ip, ua)
    await svc.update_last_login(db, user.id)
    await db.commit()

    # Cache session in Redis for fast lookup
    redis = get_redis()
    await redis.setex(f"session:{refresh_token}", COOKIE_MAX_AGE, str(user.id))

    _set_refresh_cookie(response, refresh_token)

    return LoginResponse(
        access_token=access_token,
        user=UserOut(
            id=str(user.id),
            username=user.username,
            full_name=user.full_name,
            role=role_name,
            avatar_initials=user.avatar_initials,
        ),
    )


# ── Logout ───────────────────────────────────────────────────────

@router.post("/logout", response_model=MessageResponse)
async def logout(
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
    dso_refresh: Annotated[str | None, Cookie()] = None,
):
    jti: str = payload.get("jti", "")
    exp: int = payload.get("exp", 0)

    # Blacklist the access token until its natural expiry
    redis = get_redis()
    remaining = max(0, exp - int(datetime.now(tz=timezone.utc).timestamp()))
    if remaining > 0:
        await redis.setex(f"jwt_blacklist:{jti}", remaining, "1")

    if dso_refresh:
        await redis.delete(f"session:{dso_refresh}")
        await svc.revoke_session_by_token(db, dso_refresh)
        await db.commit()

    _clear_refresh_cookie(response)
    return MessageResponse(message="Logged out successfully")


# ── Refresh ──────────────────────────────────────────────────────

@router.post("/refresh", response_model=RefreshResponse)
async def refresh(
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    dso_refresh: Annotated[str | None, Cookie()] = None,
):
    if not dso_refresh:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No refresh token")

    redis = get_redis()
    user_id_str = await redis.get(f"session:{dso_refresh}")

    if not user_id_str:
        # Fall back to DB check (Redis miss or restart)
        session = await svc.get_session_by_token(db, dso_refresh)
        if not session:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired or revoked")
        user_id_str = str(session.user_id)

    from sqlalchemy import select
    from app.models.auth import User
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id_str)))
    user = result.scalar_one_or_none()
    if not user or user.status != "active":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")

    role_name = user.role.name if user.role else "Viewer"
    new_access_token, _ = create_access_token(str(user.id), user.username, role_name)

    # Rotate refresh token
    new_refresh = create_refresh_token()
    await svc.revoke_session_by_token(db, dso_refresh)
    await redis.delete(f"session:{dso_refresh}")

    ip_hint = None
    await svc.create_session(db, user.id, new_refresh, ip_hint, None)
    await db.commit()
    await redis.setex(f"session:{new_refresh}", COOKIE_MAX_AGE, str(user.id))

    _set_refresh_cookie(response, new_refresh)
    return RefreshResponse(access_token=new_access_token)


# ── Verify (service-to-service) ──────────────────────────────────

@router.post("/verify", response_model=VerifyResponse)
async def verify(payload: Annotated[dict, Depends(require_auth)]):
    return VerifyResponse(
        valid=True,
        user_id=payload["sub"],
        username=payload["username"],
        role=payload["role"],
    )


# ── JWKS ─────────────────────────────────────────────────────────

@router.get("/.well-known/jwks.json")
async def jwks():
    return get_jwks()


# ── Sessions ─────────────────────────────────────────────────────

@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
    dso_refresh: Annotated[str | None, Cookie()] = None,
):
    user_id = uuid.UUID(payload["sub"])
    sessions = await svc.get_user_sessions(db, user_id)

    current_hash = None
    if dso_refresh:
        import hashlib
        current_hash = hashlib.sha256(dso_refresh.encode()).hexdigest()

    return [
        SessionOut(
            id=str(s.id),
            ip_address=str(s.ip_address) if s.ip_address else None,
            user_agent=s.user_agent,
            created_at=s.created_at,
            expires_at=s.expires_at,
            is_current=(s.token_hash == current_hash),
        )
        for s in sessions
    ]


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
async def revoke_session(
    session_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    user_id = uuid.UUID(payload["sub"])
    revoked = await svc.revoke_session_by_id(db, session_id, user_id)
    if not revoked:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    await db.commit()
    return MessageResponse(message="Session revoked")


# ── 2FA ──────────────────────────────────────────────────────────

@router.post("/2fa/setup", response_model=TotpSetupResponse)
async def setup_2fa(
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    user_id = uuid.UUID(payload["sub"])
    secret = svc.generate_totp_secret()
    uri = svc.get_totp_provisioning_uri(secret, payload["username"])
    # Save secret but don't enable 2FA yet — caller must verify a valid code first
    from sqlalchemy import update
    from app.models.auth import User
    await db.execute(
        update(User).where(User.id == user_id).values(totp_secret=secret)
    )
    await db.commit()
    return TotpSetupResponse(provisioning_uri=uri, secret=secret)


# ── Forgot Password (send request to admin) ──────────────────────

@router.post("/request-password-reset", response_model=MessageResponse)
async def request_password_reset(
    body: ForgotPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    import json
    from datetime import datetime, timezone
    from sqlalchemy import or_, select, text
    from app.models.auth import Role, User

    val = body.username_or_email.strip()

    result = await db.execute(
        select(User).where(or_(User.username == val, User.email == val))
    )
    user = result.scalar_one_or_none()

    if user:
        admins_result = await db.execute(
            select(User).join(Role, User.role_id == Role.id).where(Role.name == "Super Admin")
        )
        admin_users = admins_result.scalars().all()

        redis = get_redis()
        for admin in admin_users:
            notif_id = uuid.uuid4()
            now = datetime.now(tz=timezone.utc).replace(tzinfo=None)
            await db.execute(
                text(
                    "INSERT INTO audit.notifications (id, user_id, type, title, message, is_read, created_at)"
                    " VALUES (:id, :user_id, :type, :title, :message, false, :created_at)"
                ),
                {
                    "id": str(notif_id),
                    "user_id": str(admin.id),
                    "type": "password_reset_request",
                    "title": "Password Reset Request",
                    "message": f"{user.full_name} (@{user.username}) has requested a password reset.",
                    "created_at": now,
                },
            )
            payload = json.dumps({
                "id": str(notif_id),
                "type": "password_reset_request",
                "title": "Password Reset Request",
                "message": f"{user.full_name} (@{user.username}) has requested a password reset.",
                "is_read": False,
                "created_at": now.isoformat(),
            })
            await redis.publish(f"notifications:user:{admin.id}", payload)

        await db.commit()

    return MessageResponse(message="If the account exists, your request has been sent to an administrator.")


@router.post("/2fa/verify", response_model=MessageResponse)
async def verify_2fa(
    body: TotpVerifyRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    from sqlalchemy import select, update
    from app.models.auth import User
    user_id = uuid.UUID(payload["sub"])
    result = await db.execute(select(User.totp_secret).where(User.id == user_id))
    secret = result.scalar_one_or_none()
    if not secret:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "2FA setup not initiated")
    if not svc.verify_totp(secret, body.totp_code):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid TOTP code")
    await db.execute(
        update(User).where(User.id == user_id).values(is_2fa_enabled=True)
    )
    await db.commit()
    return MessageResponse(message="2FA enabled successfully")
