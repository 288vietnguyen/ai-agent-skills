from fastapi import Depends, HTTPException, status, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.jwks_cache import get_public_key
from app.config import settings
from app.database import get_db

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


async def require_super_admin(payload: dict = Depends(require_auth)) -> dict:
    if payload.get("role") != "Super Admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Admin can perform this action",
        )
    return payload


def require_permission(component: str, permission_type: str):
    """Dependency factory — enforces a specific role permission on any endpoint."""
    async def _check(
        db: AsyncSession = Depends(get_db),
        payload: dict = Depends(require_auth),
    ) -> dict:
        role_name = payload.get("role", "")
        if role_name == "Super Admin":
            return payload
        from app.models.user_control import Role, Permission, RolePermission  # local to avoid circular import
        result = await db.execute(
            select(RolePermission)
            .join(Role, RolePermission.role_id == Role.id)
            .join(Permission, RolePermission.permission_id == Permission.id)
            .where(
                Role.name == role_name,
                Permission.component == component,
                Permission.permission_type == permission_type,
                RolePermission.granted == True,
            )
        )
        if not result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {component}:{permission_type}",
            )
        return payload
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
