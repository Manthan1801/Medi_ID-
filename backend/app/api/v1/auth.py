from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import AuthContext, get_current_user, record_audit_event
from app.core.security import create_access_token, hash_password, verify_password
from app.models.db_models import Organization, OrganizationMembership, Profile, RegulatoryGrant
from app.models.schemas import (
    AuthTokenResponse,
    LoginRequest,
    RegisterPharmacyRequest,
    UserMembershipOut,
)

router = APIRouter(prefix="/auth", tags=["Authentication & Onboarding"])


async def _build_auth_response(db: AsyncSession, profile: Profile) -> AuthTokenResponse:
    mem_res = await db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.user_id == profile.id,
            OrganizationMembership.is_active == True,
        )
    )
    memberships = mem_res.scalars().all()

    membership_outs = [
        UserMembershipOut(
            organization_id=m.organization_id,
            organization_name=m.organization.name,
            licence_number=m.organization.licence_number,
            role=m.role,
            is_sandbox=m.organization.is_sandbox,
        )
        for m in memberships
    ]

    if memberships:
        primary = memberships[0]
        role = primary.role
        org_id = primary.organization_id
        org_name = primary.organization.name
    else:
        # Check if user has regulator grants
        reg_res = await db.execute(
            select(RegulatoryGrant).where(
                RegulatoryGrant.regulator_user_id == profile.id,
                RegulatoryGrant.is_active == True,
            )
        )
        if reg_res.scalars().first():
            role = "regulator"
            org_id = None
            org_name = "Regulatory Authority"
        else:
            role = "pharmacist"
            org_id = None
            org_name = None

    token = create_access_token(
        {"sub": profile.id, "email": profile.email, "role": role, "org_id": org_id}
    )
    return AuthTokenResponse(
        access_token=token,
        user_id=profile.id,
        email=profile.email,
        full_name=profile.full_name,
        role=role,
        organization_id=org_id,
        organization_name=org_name,
        memberships=membership_outs,
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Profile).where(Profile.email == payload.email.lower().strip()))
    profile = res.scalar_one_or_none()
    if not profile or not verify_password(payload.password, profile.password_hash or ""):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": {
                    "code": "INVALID_CREDENTIALS",
                    "message": "Invalid email or password.",
                    "retryable": True,
                }
            },
        )
    if not profile.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "ACCOUNT_DISABLED", "message": "Account is disabled.", "retryable": False}},
        )

    auth_resp = await _build_auth_response(db, profile)
    await record_audit_event(
        db,
        action="user_login",
        object_type="profile",
        object_id=profile.id,
        tenant_id=auth_resp.organization_id,
        actor_id=profile.id,
        actor_role=auth_resp.role,
    )
    await db.commit()
    return auth_resp


@router.post("/register-pharmacy", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register_pharmacy(payload: RegisterPharmacyRequest, db: AsyncSession = Depends(get_db)):
    email = payload.owner_email.lower().strip()
    existing = await db.execute(select(Profile).where(Profile.email == email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": {"code": "EMAIL_EXISTS", "message": "An account with this email already exists.", "retryable": False}},
        )

    org = Organization(
        name=payload.pharmacy_name.strip(),
        licence_number=payload.licence_number.strip(),
        address=payload.address.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        phone=payload.phone,
        email=email,
        is_verified=True,  # In production, gated by human licence verification
        is_sandbox=False,
    )
    profile = Profile(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.owner_name.strip(),
        phone=payload.phone,
    )
    db.add_all([org, profile])
    await db.flush()

    membership = OrganizationMembership(
        user_id=profile.id,
        organization_id=org.id,
        role="owner",
    )
    db.add(membership)
    await record_audit_event(
        db,
        action="pharmacy_registered",
        object_type="organization",
        object_id=org.id,
        tenant_id=org.id,
        actor_id=profile.id,
        actor_role="owner",
        metadata={"licence_number": org.licence_number},
    )
    await db.commit()
    return await _build_auth_response(db, profile)


@router.get("/me", response_model=AuthTokenResponse)
async def get_me(ctx: AuthContext = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Profile).where(Profile.id == ctx.user_id))
    profile = res.scalar_one()
    return await _build_auth_response(db, profile)
