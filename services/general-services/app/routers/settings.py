from __future__ import annotations
import uuid
from typing import Annotated, Any

import psutil
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth
from app.models.settings import GeneralSetting, AdminSettings, UserReadOnly
from app.schemas.settings import (
    AdminSettingsOut, AdminSettingsPatch,
    LockMcpOut, LockMcpRequest, MaintenanceStatusOut, MessageResponse,
    MonitorResourcesOut, SettingOut, SettingsBulkPatch,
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


# ── Public Banner ─────────────────────────────────────────────────

@router.get("/banner")
async def get_banner(db: Annotated[AsyncSession, Depends(get_db)]):
    keys = ["banner_enabled", "banner_message", "banner_type"]
    rows = await db.execute(select(GeneralSetting).where(GeneralSetting.key.in_(keys)))
    data = {s.key: _cast_value(s.value, s.value_type) for s in rows.scalars().all()}
    return {
        "enabled": data.get("banner_enabled", False),
        "message": data.get("banner_message", ""),
        "type": data.get("banner_type", "info"),
    }


# ── Public Maintenance Status ─────────────────────────────────────

@router.get("/maintenance", response_model=MaintenanceStatusOut)
async def get_maintenance_status(db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(AdminSettings).limit(1))
    row = result.scalar_one_or_none()
    if not row:
        return MaintenanceStatusOut(maintenance_mode=False, maintenance_message="", maintenance_end_time=None)
    return row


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


# ── Lock MCP ─────────────────────────────────────────────────────

@router.post("/lockmcp", response_model=LockMcpOut)
async def set_lockmcp(
    body: LockMcpRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    from app.routers.notifications import push_notification

    user_id = uuid.UUID(payload["sub"])
    await db.execute(
        update(GeneralSetting)
        .where(GeneralSetting.key == "lock_mcp")
        .values(value="true" if body.enabled else "false", updated_by=user_id)
    )
    await db.commit()

    if body.enabled:
        users = (await db.execute(
            select(UserReadOnly).where(UserReadOnly.status == "active")
        )).scalars().all()
        for user in users:
            await push_notification(
                str(user.id),
                "critical",
                "System Locked",
                "MCP connections and settings changes have been disabled by an administrator.",
            )

    action = "locked" if body.enabled else "unlocked"
    return LockMcpOut(enabled=body.enabled, message=f"MCP {action} successfully")


# ── Monitor Resources ─────────────────────────────────────────────

@router.post("/monitor_resources/check", response_model=MonitorResourcesOut)
async def check_monitor_resources(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[dict, Depends(require_auth)],
):
    from app.routers.notifications import push_notification

    keys = ["monitor_resources", "resource_alert_cpu", "resource_alert_mem"]
    rows = await db.execute(select(GeneralSetting).where(GeneralSetting.key.in_(keys)))
    cfg = {s.key: _cast_value(s.value, s.value_type) for s in rows.scalars().all()}

    if not cfg.get("monitor_resources", True):
        return MonitorResourcesOut(
            cpu_pct=0.0, mem_pct=0.0,
            cpu_threshold=0, mem_threshold=0,
            alerts=[], notifications_created=0,
        )

    cpu_threshold: int = cfg.get("resource_alert_cpu", 90)
    mem_threshold: int = cfg.get("resource_alert_mem", 85)

    cpu_pct = psutil.cpu_percent(interval=1)
    mem_pct = psutil.virtual_memory().percent

    alerts: list[str] = []
    if cpu_pct >= cpu_threshold:
        alerts.append(f"CPU {cpu_pct:.1f}% exceeds threshold {cpu_threshold}%")
    if mem_pct >= mem_threshold:
        alerts.append(f"Memory {mem_pct:.1f}% exceeds threshold {mem_threshold}%")

    notifications_created = 0
    if alerts:
        users = (await db.execute(
            select(UserReadOnly).where(UserReadOnly.status == "active")
        )).scalars().all()
        for user in users:
            for alert in alerts:
                await push_notification(str(user.id), "critical", "Resource Alert", alert)
                notifications_created += 1

    return MonitorResourcesOut(
        cpu_pct=cpu_pct,
        mem_pct=mem_pct,
        cpu_threshold=cpu_threshold,
        mem_threshold=mem_threshold,
        alerts=alerts,
        notifications_created=notifications_created,
    )
