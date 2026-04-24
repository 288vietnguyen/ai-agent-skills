import uuid
from datetime import datetime
import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth, require_super_admin, require_permission
from app.models.user_control import User, Role, UserPolicy, Permission, RolePermission
from app.schemas.user_control import (
    UserOut, UserDetailOut, UserCreate, UserUpdate, UserPolicyUpdate, UserPolicyOut,
    ResetPasswordPayload, ChangePasswordPayload,
)

router = APIRouter(prefix="/users", tags=["users"])


def _user_code() -> str:
    import random, string
    suffix = ''.join(random.choices(string.digits, k=4))
    return f"USR-{datetime.utcnow().strftime('%Y%m%d')}-{suffix}"


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        user_code=user.user_code,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        email_verified=user.email_verified,
        role_id=user.role_id,
        role_name=user.role.name if user.role else None,
        role_color=user.role.color if user.role else None,
        status=user.status,
        is_2fa_enabled=user.is_2fa_enabled,
        timezone=user.timezone,
        avatar_initials=user.avatar_initials,
        member_since=user.member_since,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.get("/me", response_model=UserDetailOut)
async def get_me(
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_auth),
):
    import uuid as _uuid
    user_id = _uuid.UUID(payload["sub"])
    result = await db.execute(
        select(User)
        .options(selectinload(User.role), selectinload(User.policy))
        .where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    out = UserDetailOut(**_to_user_out(user).model_dump())
    if user.policy:
        out.policy = UserPolicyOut.model_validate(user.policy)
    return out


@router.patch("/me", response_model=UserOut)
async def update_me(
    body: UserUpdate,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_auth),
):
    import uuid as _uuid
    user_id = _uuid.UUID(payload["sub"])
    result = await db.execute(
        select(User).options(selectinload(User.role)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    allowed_self_fields = {"full_name", "email", "timezone", "is_2fa_enabled"}
    for field, value in body.model_dump(exclude_unset=True).items():
        if field in allowed_self_fields:
            setattr(user, field, value)
    user.updated_at = datetime.utcnow()
    await db.commit()
    result = await db.execute(
        select(User).options(selectinload(User.role)).where(User.id == user_id)
    )
    return _to_user_out(result.scalar_one())


@router.get("/me/permissions", response_model=list[str])
async def get_my_permissions(
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_auth),
):
    role_name = payload.get("role", "")
    if role_name == "Super Admin":
        result = await db.execute(select(Permission))
        return [f"{p.component}:{p.permission_type}" for p in result.scalars().all()]
    result = await db.execute(
        select(Permission)
        .join(RolePermission, Permission.id == RolePermission.permission_id)
        .join(Role, RolePermission.role_id == Role.id)
        .where(Role.name == role_name, RolePermission.granted == True)
    )
    return [f"{p.component}:{p.permission_type}" for p in result.scalars().all()]


@router.post("/me/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_my_password(
    body: ChangePasswordPayload,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_auth),
):
    import uuid as _uuid
    user_id = _uuid.UUID(payload["sub"])
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if not bcrypt.checkpw(body.current_password.encode(), user.password_hash.encode()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if len(body.new_password) < 8:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="New password must be at least 8 characters")
    user.password_hash = bcrypt.hashpw(body.new_password.encode(), bcrypt.gensalt(12)).decode()
    user.updated_at = datetime.utcnow()
    await db.commit()


@router.get("", response_model=list[UserOut])
async def list_users(
    role_id: uuid.UUID | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    search: str | None = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_permission("user_control", "view")),
):
    q = (
        select(User)
        .options(selectinload(User.role))
        .order_by(User.full_name)
        .limit(limit)
        .offset(offset)
    )
    conditions = []
    if role_id:
        conditions.append(User.role_id == role_id)
    if status_filter:
        conditions.append(User.status == status_filter)
    if search:
        conditions.append(
            User.full_name.ilike(f"%{search}%") | User.username.ilike(f"%{search}%")
        )
    if conditions:
        q = q.where(and_(*conditions))

    result = await db.execute(q)
    return [_to_user_out(u) for u in result.scalars().all()]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreate,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_permission("user_control", "admin")),
):
    hashed = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt(12)).decode()
    user = User(
        user_code=_user_code(),
        username=body.username,
        full_name=body.full_name,
        email=body.email,
        password_hash=hashed,
        role_id=body.role_id,
        status=body.status,
        timezone=body.timezone,
        created_by=uuid.UUID(payload["sub"]),
    )
    db.add(user)
    await db.commit()

    result = await db.execute(
        select(User).options(selectinload(User.role)).where(User.id == user.id)
    )
    return _to_user_out(result.scalar_one())


@router.get("/{user_id}", response_model=UserDetailOut)
async def get_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_permission("user_control", "view")),
):
    result = await db.execute(
        select(User)
        .options(selectinload(User.role), selectinload(User.policy))
        .where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    out = UserDetailOut(**_to_user_out(user).model_dump())
    if user.policy:
        out.policy = UserPolicyOut.model_validate(user.policy)
    return out


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_permission("user_control", "update")),
):
    result = await db.execute(
        select(User).options(selectinload(User.role)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    user.updated_at = datetime.utcnow()

    await db.commit()

    result = await db.execute(
        select(User).options(selectinload(User.role)).where(User.id == user_id)
    )
    return _to_user_out(result.scalar_one())


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_super_admin),
):
    if str(user_id) == payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete your own account")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.username == "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete the default admin account")
    await db.delete(user)
    await db.commit()


@router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_user_password(
    user_id: uuid.UUID,
    body: ResetPasswordPayload,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_super_admin),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.password_hash = bcrypt.hashpw(body.new_password.encode(), bcrypt.gensalt(12)).decode()
    user.updated_at = datetime.utcnow()
    await db.commit()


@router.patch("/{user_id}/policy", response_model=UserPolicyOut)
async def update_user_policy(
    user_id: uuid.UUID,
    body: UserPolicyUpdate,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_super_admin),
):
    result = await db.execute(
        select(UserPolicy).where(UserPolicy.user_id == user_id)
    )
    policy = result.scalar_one_or_none()

    if policy is None:
        policy = UserPolicy(user_id=user_id)
        db.add(policy)

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(policy, field, value)
    policy.updated_at = datetime.utcnow()

    await db.commit()
    await db.refresh(policy)
    return UserPolicyOut.model_validate(policy)
