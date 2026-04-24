from __future__ import annotations
import asyncio
import json
import uuid
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, AsyncSessionLocal
from app.deps import require_auth, ws_auth
from app.models.settings import Notification
from app.redis_client import get_redis
from app.schemas.settings import MessageResponse, NotificationOut, NotificationStats

router = APIRouter(tags=["notifications"])

NOTIF_CHANNEL = "notifications:user:{user_id}"


# ── REST ─────────────────────────────────────────────────────────

@router.get("/notifications/stats", response_model=NotificationStats)
async def notification_stats(
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    user_id = uuid.UUID(payload["sub"])
    since_24h = datetime.utcnow() - timedelta(hours=24)

    total_24h = await db.scalar(
        select(func.count()).where(
            Notification.user_id == user_id,
            Notification.created_at >= since_24h,
        )
    ) or 0

    unread = await db.scalar(
        select(func.count()).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
    ) or 0

    total = await db.scalar(
        select(func.count()).where(Notification.user_id == user_id)
    ) or 0

    # critical = unread notifications whose type contains "critical" or "error"
    critical = await db.scalar(
        select(func.count()).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
            Notification.type.in_(["critical", "error"]),
        )
    ) or 0

    acknowledged_pct = round((total - unread) / total * 100) if total > 0 else 100

    return NotificationStats(
        total_24h=total_24h,
        critical=critical,
        unread=unread,
        acknowledged_pct=acknowledged_pct,
    )


@router.get("/notifications", response_model=list[NotificationOut])
async def list_notifications(
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
    unread_only: bool = False,
    limit: int = 100,
    offset: int = 0,
):
    user_id = uuid.UUID(payload["sub"])
    q = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        q = q.where(Notification.is_read.is_(False))
    q = q.order_by(Notification.created_at.desc()).limit(limit).offset(offset)
    rows = await db.execute(q)
    return [
        NotificationOut(
            id=str(n.id),
            type=n.type,
            title=n.title,
            message=n.message,
            is_read=n.is_read,
            created_at=n.created_at,
        )
        for n in rows.scalars().all()
    ]


@router.patch("/notifications/{notification_id}/read", response_model=MessageResponse)
async def mark_read(
    notification_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    from datetime import timezone
    user_id = uuid.UUID(payload["sub"])
    await db.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user_id)
        .values(is_read=True, read_at=datetime.now(tz=timezone.utc).replace(tzinfo=None))
    )
    await db.commit()
    return MessageResponse(message="Marked as read")


@router.patch("/notifications/read-all", response_model=MessageResponse)
async def mark_all_read(
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[dict, Depends(require_auth)],
):
    from datetime import timezone
    user_id = uuid.UUID(payload["sub"])
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=datetime.now(tz=timezone.utc).replace(tzinfo=None))
    )
    await db.commit()
    return MessageResponse(message="All notifications marked as read")


# ── WebSocket ─────────────────────────────────────────────────────

@router.websocket("/ws/notifications")
async def ws_notifications(websocket: WebSocket, token: str | None = None):
    try:
        payload = await ws_auth(token)
    except Exception:
        await websocket.close(code=4001)
        return

    user_id = payload["sub"]
    channel = NOTIF_CHANNEL.format(user_id=user_id)

    await websocket.accept()
    redis = get_redis()
    pubsub = redis.pubsub()
    await pubsub.subscribe(channel)

    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                await websocket.send_text(message["data"])
    except WebSocketDisconnect:
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()


# ── Helper: publish a notification (called internally) ───────────

async def push_notification(user_id: str, notif_type: str, title: str, message: str) -> None:
    """Create a DB record and push to Redis pub/sub for connected WS clients."""
    notif = Notification(
        user_id=uuid.UUID(user_id),
        type=notif_type,
        title=title,
        message=message,
    )
    async with AsyncSessionLocal() as db:
        db.add(notif)
        await db.commit()
        await db.refresh(notif)

    payload = json.dumps({
        "id": str(notif.id),
        "type": notif.type,
        "title": notif.title,
        "message": notif.message,
        "is_read": False,
        "created_at": notif.created_at.isoformat(),
        "severity": "info",
    })
    redis = get_redis()
    await redis.publish(NOTIF_CHANNEL.format(user_id=user_id), payload)
