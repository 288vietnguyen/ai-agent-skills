import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_auth
from app.models.user_control import Role, Permission, RolePermission, User
from app.schemas.user_control import (
    RoleOut, RoleDetailOut, RoleCreate, RoleUpdate, RolePermissionOut,
    PermissionOut, PermissionUpdate,
)

router = APIRouter(tags=["roles"])


async def _enrich_role(db: AsyncSession, role: Role) -> RoleOut:
    perm_count = await db.scalar(
        select(func.count()).select_from(RolePermission).where(
            RolePermission.role_id == role.id, RolePermission.granted == True
        )
    )
    user_count = await db.scalar(
        select(func.count()).select_from(User).where(User.role_id == role.id)
    )
    out = RoleOut.model_validate(role)
    out.permission_count = perm_count or 0
    out.user_count = user_count or 0
    return out


@router.get("/roles", response_model=list[RoleOut])
async def list_roles(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(select(Role).order_by(Role.name))
    return [await _enrich_role(db, r) for r in result.scalars().all()]


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
async def create_role(
    body: RoleCreate,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_auth),
):
    role = Role(
        name=body.name,
        description=body.description,
        color=body.color,
        created_by=uuid.UUID(payload["sub"]),
    )
    db.add(role)
    await db.commit()
    await db.refresh(role)
    return await _enrich_role(db, role)


@router.get("/roles/{role_id}", response_model=RoleDetailOut)
async def get_role(
    role_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(
        select(Role)
        .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        .where(Role.id == role_id)
    )
    role = result.scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    out = RoleDetailOut.model_validate(role)
    out.permission_count = sum(1 for rp in role.role_permissions if rp.granted)
    out.user_count = await db.scalar(
        select(func.count()).select_from(User).where(User.role_id == role_id)
    ) or 0
    out.permissions = [
        RolePermissionOut(
            permission_id=rp.permission_id,
            component=rp.permission.component,
            permission_type=rp.permission.permission_type,
            granted=rp.granted,
        )
        for rp in role.role_permissions
    ]
    return out


@router.patch("/roles/{role_id}", response_model=RoleOut)
async def update_role(
    role_id: uuid.UUID,
    body: RoleUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(select(Role).where(Role.id == role_id))
    role = result.scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(role, field, value)
    role.updated_at = datetime.utcnow()

    await db.commit()
    await db.refresh(role)
    return await _enrich_role(db, role)


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(
    role_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(select(Role).where(Role.id == role_id))
    role = result.scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
    if role.is_system:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot delete system role")
    await db.delete(role)
    await db.commit()


@router.get("/permissions", response_model=list[PermissionOut])
async def list_permissions(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_auth),
):
    result = await db.execute(
        select(Permission).order_by(Permission.component, Permission.permission_type)
    )
    return [PermissionOut.model_validate(p) for p in result.scalars().all()]


@router.patch("/roles/{role_id}/permissions/{permission_id}", response_model=RolePermissionOut)
async def patch_role_permission(
    role_id: uuid.UUID,
    permission_id: uuid.UUID,
    body: PermissionUpdate,
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_auth),
):
    # Upsert
    result = await db.execute(
        select(RolePermission).where(
            RolePermission.role_id == role_id,
            RolePermission.permission_id == permission_id,
        )
    )
    rp = result.scalar_one_or_none()
    if rp is None:
        rp = RolePermission(
            role_id=role_id,
            permission_id=permission_id,
            granted=body.granted,
            updated_by=uuid.UUID(payload["sub"]),
        )
        db.add(rp)
    else:
        rp.granted = body.granted
        rp.updated_at = datetime.utcnow()
        rp.updated_by = uuid.UUID(payload["sub"])

    await db.commit()

    perm_result = await db.execute(select(Permission).where(Permission.id == permission_id))
    perm = perm_result.scalar_one_or_none()
    if not perm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission not found")

    return RolePermissionOut(
        permission_id=permission_id,
        component=perm.component,
        permission_type=perm.permission_type,
        granted=rp.granted,
    )


@router.put("/roles/{role_id}/permissions", status_code=status.HTTP_200_OK)
async def replace_role_permissions(
    role_id: uuid.UUID,
    body: list[dict],
    db: AsyncSession = Depends(get_db),
    payload: dict = Depends(require_auth),
):
    # Delete existing, bulk insert new
    existing = await db.execute(
        select(RolePermission).where(RolePermission.role_id == role_id)
    )
    for rp in existing.scalars().all():
        await db.delete(rp)
    await db.flush()

    for item in body:
        db.add(RolePermission(
            role_id=role_id,
            permission_id=uuid.UUID(item["permission_id"]),
            granted=item.get("granted", True),
            updated_by=uuid.UUID(payload["sub"]),
        ))

    await db.commit()
    return {"message": f"Updated {len(body)} permission(s) for role"}
