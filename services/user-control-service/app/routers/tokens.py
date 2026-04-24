from __future__ import annotations
import uuid
from datetime import datetime
from typing import Annotated

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.deps import require_auth
from app.models.user_control import AccessToken

router = APIRouter(prefix="/tokens", tags=["tokens"])

VALID_SERVICES = {"Gitlab", "TFE", "Atlassian", "Jenkins", "Vault"}

SERVICE_META = {
    "Gitlab":    {"label": "GitLab",          "initials": "GL", "iconBg": "#FC6D2626", "iconColor": "#FC6D26", "prefix": "glpat-"},
    "TFE":       {"label": "TFE (Terraform)",  "initials": "TF", "iconBg": "#7B42BC26", "iconColor": "#7B42BC", "prefix": "tfe-"},
    "Atlassian": {"label": "Atlassian",        "initials": "At", "iconBg": "#0052CC26", "iconColor": "#0052CC", "prefix": "ATATT-"},
    "Jenkins":   {"label": "Jenkins",          "initials": "J",  "iconBg": "#D3383226", "iconColor": "#D33832", "prefix": ""},
    "Vault":     {"label": "HashiCorp Vault",  "initials": "V",  "iconBg": "#B4530926", "iconColor": "#B45309", "prefix": "hvs."},
}

SERVICE_DESC = {
    "Gitlab":    "Source code and CI/CD access",
    "TFE":       "Infrastructure provisioning access",
    "Atlassian": "Jira, Confluence and Bitbucket access",
    "Jenkins":   "CI/CD pipeline automation access",
    "Vault":     "Secrets management and key access",
}


def _fernet() -> Fernet:
    return Fernet(settings.fernet_key)


def _encrypt(value: str) -> bytes:
    return _fernet().encrypt(value.encode())


def _decrypt(data: bytes) -> str:
    return _fernet().decrypt(data).decode()


def _make_hint(service: str, value: str) -> str:
    prefix = SERVICE_META.get(service, {}).get("prefix", "")
    visible = value[len(prefix):len(prefix) + 4] if len(value) > len(prefix) else value[:4]
    total = len(value)
    return f"{prefix}{visible}{'•' * min(12, total - len(prefix) - 4)}"


class TokenOut(BaseModel):
    service: str
    label: str
    description: str
    initials: str
    iconBg: str
    iconColor: str
    masked: str
    is_active: bool
    created_at: datetime
    rotated_at: datetime | None

    class Config:
        from_attributes = True


class UpsertTokenRequest(BaseModel):
    service: str
    token_value: str


class RevealResponse(BaseModel):
    token_value: str


def _to_out(tok: AccessToken) -> TokenOut:
    meta = SERVICE_META.get(tok.service, {})
    return TokenOut(
        service=tok.service,
        label=meta.get("label", tok.service),
        description=SERVICE_DESC.get(tok.service, ""),
        initials=meta.get("initials", tok.service[:2].upper()),
        iconBg=meta.get("iconBg", "#88888826"),
        iconColor=meta.get("iconColor", "#888888"),
        masked=tok.token_hint or f"{meta.get('prefix', '')}{'•' * 16}",
        is_active=tok.is_active,
        created_at=tok.created_at,
        rotated_at=tok.rotated_at,
    )


@router.get("", response_model=list[TokenOut])
async def list_tokens(
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    user_id = uuid.UUID(payload["sub"])
    rows = await db.execute(
        select(AccessToken)
        .where(AccessToken.user_id == user_id, AccessToken.is_active == True)
        .order_by(AccessToken.created_at)
    )
    return [_to_out(t) for t in rows.scalars().all()]


@router.post("", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
async def upsert_token(
    body: UpsertTokenRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    if body.service not in VALID_SERVICES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid service: {body.service}")
    if not body.token_value.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Token value is required")

    user_id = uuid.UUID(payload["sub"])

    existing = await db.execute(
        select(AccessToken).where(
            AccessToken.user_id == user_id,
            AccessToken.service == body.service,
        )
    )
    tok = existing.scalar_one_or_none()

    encrypted = _encrypt(body.token_value)
    hint = _make_hint(body.service, body.token_value)

    if tok:
        tok.token_encrypted = encrypted
        tok.token_hint = hint
        tok.rotated_at = datetime.utcnow()
        tok.is_active = True
    else:
        tok = AccessToken(
            user_id=user_id,
            service=body.service,
            token_encrypted=encrypted,
            token_hint=hint,
        )
        db.add(tok)

    await db.commit()
    await db.refresh(tok)
    return _to_out(tok)


@router.post("/{service}/reveal", response_model=RevealResponse)
async def reveal_token(
    service: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    user_id = uuid.UUID(payload["sub"])
    result = await db.execute(
        select(AccessToken).where(
            AccessToken.user_id == user_id,
            AccessToken.service == service,
            AccessToken.is_active == True,
        )
    )
    tok = result.scalar_one_or_none()
    if not tok:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Token not found")
    return RevealResponse(token_value=_decrypt(tok.token_encrypted))


@router.delete("/{service}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_token(
    service: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    user_id = uuid.UUID(payload["sub"])
    await db.execute(
        delete(AccessToken).where(
            AccessToken.user_id == user_id,
            AccessToken.service == service,
        )
    )
    await db.commit()
