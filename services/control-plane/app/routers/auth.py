"""Authentication router: register (.ac.id auto-detect), login, profile."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.services.audit_service import record_audit
from app.services.billing_service import GB_BYTES

router = APIRouter(prefix="/auth", tags=["auth"])


def is_academic_email(email: str) -> bool:
    """Detect Indonesian academic domain (.ac.id) for Mahasiswa/Starter 15 GB tier."""
    domain = email.strip().lower().split("@")[-1]
    return domain == "ac.id" or domain.endswith(".ac.id")


def _resolve_initial_role(normalized_email: str, total_users: int) -> str:
    if settings.admin_bootstrap_email:
        return "admin" if normalized_email == settings.admin_bootstrap_email.strip().lower() else "user"
    if settings.environment.lower() in {"development", "test"} and total_users == 0:
        return "admin"
    return "user"


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: UserRegisterRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Register a new user with .ac.id 15 GB student tier or 5 GB free-trial tier."""
    normalized_email = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == normalized_email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email sudah terdaftar.")

    total_users = (await db.execute(select(func.count(User.id)))).scalar_one()
    role = _resolve_initial_role(normalized_email, total_users)
    student_verified = is_academic_email(normalized_email)
    plan_code = "mahasiswa-starter" if student_verified else "free-trial"
    quota_gb = 15 if student_verified else 5

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=role,
        is_student_verified=student_verified,
        plan_code=plan_code,
        quota_bytes=quota_gb * GB_BYTES,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=user.email,
        action="USER_REGISTER",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=client_ip,
        details={"role": role, "student_verified": student_verified, "plan": plan_code},
    )

    token = create_access_token(subject=user.email, role=user.role)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse)
async def login_user(
    payload: UserLoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    """Authenticate active user with email & password and issue JWT."""
    normalized_email = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email atau password salah.")

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=user.email,
        action="USER_LOGIN",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=client_ip,
    )

    token = create_access_token(subject=user.email, role=user.role)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
async def get_profile(current_user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
    """Return currently authenticated user profile."""
    return UserResponse.model_validate(current_user)
