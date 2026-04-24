from __future__ import annotations
import hashlib
import uuid
from datetime import datetime, timedelta

import bcrypt
import pyotp
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import User, Session
from app.config import settings


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def get_user_by_username(db: AsyncSession, username: str) -> User | None:
    result = await db.execute(
        select(User).where(User.username == username)
    )
    return result.scalar_one_or_none()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode(), hashed.encode())
    except Exception:
        return False


async def create_session(
    db: AsyncSession,
    user_id: uuid.UUID,
    refresh_token: str,
    ip_address: str | None,
    user_agent: str | None,
) -> Session:
    expires_at = datetime.utcnow() + timedelta(days=settings.jwt_refresh_expiry_days)
    session = Session(
        user_id=user_id,
        token_hash=_hash_token(refresh_token),
        ip_address=ip_address,
        user_agent=user_agent,
        expires_at=expires_at,
    )
    db.add(session)
    await db.flush()
    return session


async def get_session_by_token(db: AsyncSession, refresh_token: str) -> Session | None:
    token_hash = _hash_token(refresh_token)
    now = datetime.utcnow()
    result = await db.execute(
        select(Session).where(
            Session.token_hash == token_hash,
            Session.revoked_at.is_(None),
            Session.expires_at > now,
        )
    )
    return result.scalar_one_or_none()


async def revoke_session_by_token(db: AsyncSession, refresh_token: str) -> None:
    token_hash = _hash_token(refresh_token)
    await db.execute(
        update(Session)
        .where(Session.token_hash == token_hash)
        .values(revoked_at=datetime.utcnow())
    )


async def revoke_session_by_id(db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    result = await db.execute(
        update(Session)
        .where(Session.id == session_id, Session.user_id == user_id, Session.revoked_at.is_(None))
        .values(revoked_at=datetime.utcnow())
        .returning(Session.id)
    )
    return result.scalar_one_or_none() is not None


async def get_user_sessions(db: AsyncSession, user_id: uuid.UUID) -> list[Session]:
    now = datetime.utcnow()
    result = await db.execute(
        select(Session)
        .where(
            Session.user_id == user_id,
            Session.revoked_at.is_(None),
            Session.expires_at > now,
        )
        .order_by(Session.created_at.desc())
    )
    return list(result.scalars().all())


async def update_last_login(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(User)
        .where(User.id == user_id)
        .values(last_login_at=datetime.utcnow())
    )


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def get_totp_provisioning_uri(secret: str, username: str) -> str:
    return pyotp.totp.TOTP(secret).provisioning_uri(
        name=username, issuer_name="DSO MCP Controller"
    )


def verify_totp(secret: str, code: str) -> bool:
    totp = pyotp.TOTP(secret)
    return totp.verify(code, valid_window=1)


async def save_totp_secret(db: AsyncSession, user_id: uuid.UUID, secret: str) -> None:
    await db.execute(
        update(User)
        .where(User.id == user_id)
        .values(totp_secret=secret, is_2fa_enabled=True)
    )
