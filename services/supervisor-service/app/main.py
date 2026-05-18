import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.redis_client import init_redis, close_redis
from app.routers import tasks, process_monitor, websocket, health, execute
from app.services.queue_listener import run_queue_listener

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("supervisor-service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_redis()
    listener = asyncio.create_task(run_queue_listener())
    yield
    listener.cancel()
    await close_redis()


app = FastAPI(
    title="DSO Supervisor Service",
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

app.include_router(tasks.router)
app.include_router(execute.router)
app.include_router(process_monitor.router)
app.include_router(websocket.router)
app.include_router(health.router)
