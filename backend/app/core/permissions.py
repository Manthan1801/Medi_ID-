from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Sequence

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db, set_pg_rls_user
from app.core.security import decode_access_token
from app.models.db_models import AuditEvent, OrganizationMembership, Profile

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user_id: str
    email: str
    full_name: str
    organization_id: Optional[str]
    role: str  # owner | pharmacist | regulator | platform_admin


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_organization_id: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "AUTH_REQUIRED", "message": "Authentication required.", "retryable": False}},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "INVALID_TOKEN", "message": "Invalid or expired session token.", "retryable": False}},
        )

    user_id = str(payload["sub"])
    result = await db.execute(select(Profile).where(Profile.id == user_id, Profile.is_active == True))
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "USER_NOT_FOUND", "message": "Account not found or inactive.", "retryable": False}},
        )

    await set_pg_rls_user(db, profile.id)

    org_id = x_organization_id or payload.get("org_id")
    role = payload.get("role", "")

    if org_id:
        mem_res = await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == profile.id,
                OrganizationMembership.organization_id == org_id,
                OrganizationMembership.is_active == True,
            )
        )
        membership = mem_res.scalar_one_or_none()
        if not membership and role != "regulator":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"error": {"code": "TENANT_ACCESS_DENIED", "message": "You do not have access to this pharmacy workspace.", "retryable": False}},
            )
        if membership:
            role = membership.role
    else:
        # Fallback to first active membership if not explicitly passed
        mem_res = await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == profile.id,
                OrganizationMembership.is_active == True,
            )
        )
        membership = mem_res.scalars().first()
        if membership:
            org_id = membership.organization_id
            role = membership.role

    return AuthContext(
        user_id=profile.id,
        email=profile.email,
        full_name=profile.full_name,
        organization_id=org_id,
        role=role or "pharmacist",
    )


def require_roles(*allowed_roles: str):
    async def _dependency(ctx: AuthContext = Depends(get_current_user)) -> AuthContext:
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error": {
                        "code": "FORBIDDEN_ROLE",
                        "message": f"Action requires one of roles: {', '.join(allowed_roles)}.",
                        "retryable": False,
                    }
                },
            )
        if ctx.role in ("owner", "pharmacist") and not ctx.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"error": {"code": "NO_ACTIVE_TENANT", "message": "No active pharmacy organization selected.", "retryable": False}},
            )
        return ctx

    return _dependency


async def record_audit_event(
    db: AsyncSession,
    *,
    action: str,
    object_type: str,
    object_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    actor_id: Optional[str] = None,
    actor_role: Optional[str] = None,
    reason: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> None:
    evt = AuditEvent(
        tenant_id=tenant_id,
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        object_type=object_type,
        object_id=object_id,
        reason=reason,
        metadata_json=metadata or {},
    )
    db.add(evt)
