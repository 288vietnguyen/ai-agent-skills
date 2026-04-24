from __future__ import annotations
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.redis_client import get_redis
from app.services.jwt_service import decode_access_token

bearer = HTTPBearer()


async def require_auth(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> dict:
    token = credentials.credentials
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")

    jti: str = payload.get("jti", "")
    redis = get_redis()
    if await redis.exists(f"jwt_blacklist:{jti}"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token revoked")

    return payload
