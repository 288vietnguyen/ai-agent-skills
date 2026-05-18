from __future__ import annotations
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services.jwks_cache import get_public_key
from app.config import settings

bearer = HTTPBearer(auto_error=False)


async def _decode(token: str) -> dict:
    pub_key = await get_public_key()
    try:
        return jwt.decode(
            token,
            pub_key,
            algorithms=["RS256"],
            issuer=settings.jwt_issuer,
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")


async def require_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    if not credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return await _decode(credentials.credentials)


async def ws_auth(token: Annotated[str | None, Query()] = None) -> dict:
    """WebSocket authentication via ?token= query parameter."""
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")
    return await _decode(token)


def require_roles(roles: list[str]):
    """Dependency factory: only allow JWTs whose `role` claim is in `roles`."""
    async def _checker(payload: Annotated[dict, Depends(require_auth)]) -> dict:
        if payload.get("role") not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")
        return payload
    return _checker
