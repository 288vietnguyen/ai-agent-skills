from __future__ import annotations
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth
from app.models.settings import GeneralSetting, AdminSettings
from app.schemas.settings import (
    AdminSettingsOut, AdminSettingsPatch,
    MessageResponse, SettingOut, SettingsBulkPatch,
)

router = APIRouter(prefix="/settings", tags=["settings"])


def _cast_value(raw: str | None, value_type: str) -> Any:
    if raw is None:
        return None
    if value_type == "boolean":
        return raw.lower() in ("true", "1", "yes")
    if value_type == "integer":
        return int(raw)
    if value_type == "json":
        import json
        return json.loads(raw)
    return raw


# ── General Settings ─────────────────────────────────────────────

@router.get("/general", response_model=list[SettingOut])
async def list_general_settings(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    rows = await db.execute(select(GeneralSetting).order_by(GeneralSetting.category, GeneralSetting.key))
    return [
        SettingOut(
            key=s.key,
            value=_cast_value(s.value, s.value_type),
            value_type=s.value_type,
            category=s.category,
            description=s.description,
        )
        for s in rows.scalars().all()
    ]


@router.patch("/general", response_model=MessageResponse)
async def update_general_settings(
    body: SettingsBulkPatch,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    user_id = uuid.UUID(payload["sub"])
    for patch in body.settings:
        result = await db.execute(select(GeneralSetting).where(GeneralSetting.key == patch.key))
        setting = result.scalar_one_or_none()
        if not setting:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Setting '{patch.key}' not found")
        await db.execute(
            update(GeneralSetting)
            .where(GeneralSetting.key == patch.key)
            .values(value=patch.value, updated_by=user_id)
        )
        await db.commit()
    return MessageResponse(message=f"Updated {len(body.settings)} setting(s)")


# ── Admin Settings ───────────────────────────────────────────────

@router.get("/admin", response_model=AdminSettingsOut)
async def get_admin_settings(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    result = await db.execute(select(AdminSettings).limit(1))
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Admin settings not initialised")
    return row


@router.patch("/admin", response_model=AdminSettingsOut)
async def update_admin_settings(
    body: AdminSettingsPatch,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    result = await db.execute(select(AdminSettings).limit(1))
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Admin settings not initialised")

    user_id = uuid.UUID(payload["sub"])
    updates = body.model_dump(exclude_none=True)
    if not updates:
        return row

    updates["updated_by"] = user_id
    await db.execute(update(AdminSettings).where(AdminSettings.id == row.id).values(**updates))
    await db.commit()
    return row
