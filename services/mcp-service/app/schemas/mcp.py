import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class MCPToolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: Optional[str] = None
    inputSchema: Optional[dict] = None
    is_enabled: bool
    created_at: datetime


class MCPServerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    url: str
    host: Optional[str] = None
    port: Optional[int] = None
    status: str
    is_locked: bool
    created_at: datetime
    updated_at: datetime
    tool_count: int = 0


class MCPServerDetailOut(MCPServerOut):
    tools: list[MCPToolOut] = []


class MCPServerCreate(BaseModel):
    name: str
    url: str
    host: Optional[str] = None
    port: Optional[int] = None


class MCPServerUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = None
    status: Optional[str] = None
    is_locked: Optional[bool] = None


class MCPToolCreate(BaseModel):
    name: str
    description: Optional[str] = None
    inputSchema: Optional[dict] = None


class PingResult(BaseModel):
    status: str
    latency_ms: Optional[int] = None
    message: str


