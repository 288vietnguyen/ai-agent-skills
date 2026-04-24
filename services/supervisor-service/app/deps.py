from fastapi import Depends, HTTPException, status, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
import httpx

from app.services.jwks_cache import get_public_key
from app.config import settings

_bearer = HTTPBearer()


async def require_auth(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> dict:
    token = credentials.credentials
    try:
        pub_key = await get_public_key()
        payload = jwt.decode(
            token,
            pub_key,
            algorithms=["RS256"],
            issuer=settings.jwt_issuer,
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))


def require_permission(component: str, permission_type: str):
    """Fetches the caller's permissions from user-control-service and enforces the required one."""
    async def _check(
        credentials: HTTPAuthorizationCredentials = Depends(_bearer),
        payload: dict = Depends(require_auth),
    ) -> dict:
        if payload.get("role") == "Super Admin":
            return payload
        token = credentials.credentials
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{settings.user_control_service_url}/users/me/permissions",
                    headers={"Authorization": f"Bearer {token}"},
                )
            if resp.status_code == 200:
                permissions: list[str] = resp.json()
                if f"{component}:{permission_type}" in permissions:
                    return payload
        except httpx.RequestError:
            pass
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: {component}:{permission_type}",
        )
    return _check


async def ws_auth(token: str | None = Query(default=None)) -> dict:
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")
    try:
        pub_key = await get_public_key()
        return jwt.decode(
            token,
            pub_key,
            algorithms=["RS256"],
            issuer=settings.jwt_issuer,
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))
