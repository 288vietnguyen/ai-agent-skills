import json
import uuid
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query

from app.deps import ws_auth
from app.redis_client import get_redis

router = APIRouter(tags=["websocket"])

TASK_EVENTS_CHANNEL = "tasks:events:{task_id}"
AGENTS_CHANNEL = "agents:events"


@router.websocket("/ws/tasks/{task_id}")
async def ws_task_events(
    websocket: WebSocket,
    task_id: uuid.UUID,
    token: str | None = Query(default=None),
):
    await ws_auth(token)
    await websocket.accept()

    redis = get_redis()
    channel = TASK_EVENTS_CHANNEL.format(task_id=str(task_id))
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


@router.websocket("/ws/agents")
async def ws_agent_events(
    websocket: WebSocket,
    token: str | None = Query(default=None),
):
    await ws_auth(token)
    await websocket.accept()

    redis = get_redis()
    pubsub = redis.pubsub()
    await pubsub.subscribe(AGENTS_CHANNEL)

    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                await websocket.send_text(message["data"])
    except WebSocketDisconnect:
        pass
    finally:
        await pubsub.unsubscribe(AGENTS_CHANNEL)
        await pubsub.aclose()
