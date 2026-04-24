from redis.asyncio import Redis
from app.config import settings

_redis: Redis | None = None


def get_redis() -> Redis:
    if _redis is None:
        raise RuntimeError("Redis not initialised — call init_redis() at startup")
    return _redis


async def init_redis() -> None:
    global _redis
    _redis = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password or None,
        decode_responses=True,
    )
    await _redis.ping()


async def close_redis() -> None:
    if _redis:
        await _redis.aclose()
