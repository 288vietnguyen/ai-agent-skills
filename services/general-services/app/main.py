import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.redis_client import init_redis, close_redis
from app.routers import dashboard, settings as settings_router, notifications, audit, jira, health, resource_monitor
from app.services.queue_worker import run_queue_worker
from app.services.resource_monitor import run_resource_sampler

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("general-services")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_redis()
    worker = asyncio.create_task(run_queue_worker())
    sampler = asyncio.create_task(run_resource_sampler())
    yield
    worker.cancel()
    sampler.cancel()
    await close_redis()


app = FastAPI(
    title="DSO General Services",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(settings_router.router)
app.include_router(notifications.router)
app.include_router(audit.router)
app.include_router(jira.router)
app.include_router(health.router)
app.include_router(resource_monitor.router)
