"""Access keys router: least-privilege S3 credentials synced with storage backend."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import AccessKeyRecord, User
from app.schemas import (
    AccessKeyCreatedResponse,
    AccessKeyCreateRequest,
    AccessKeyResponse,
)
from app.security import generate_s3_credentials, get_current_user, hash_password
from app.services.audit_service import record_audit
from app.services.s3_service import (
    StorageBackend,
    StorageOperationError,
    get_storage_backend,
)

router = APIRouter(prefix="/keys", tags=["keys"])


@router.get("", response_model=list[AccessKeyResponse])
async def list_keys(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AccessKeyResponse]:
    """List user's S3 access keys (secret is never stored in plaintext)."""
    rows = (
        await db.execute(
            select(AccessKeyRecord)
            .where(AccessKeyRecord.user_id == current_user.id)
            .order_by(AccessKeyRecord.created_at.desc())
        )
    ).scalars().all()
    return [AccessKeyResponse.model_validate(row) for row in rows]


@router.post("", response_model=AccessKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_key(
    payload: AccessKeyCreateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> AccessKeyCreatedResponse:
    """Create a least-privilege S3 access key in backend & DB; returns secret once."""
    access_key_id, secret_key = generate_s3_credentials()
    try:
        await asyncio.to_thread(storage.create_access_key, access_key_id, secret_key, payload.policy_scope)
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    expires_at = (
        datetime.now(UTC) + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days is not None
        else None
    )
    record = AccessKeyRecord(
        user_id=current_user.id,
        access_key_id=access_key_id,
        secret_hash=hash_password(secret_key),
        label=payload.label.strip(),
        policy_scope=payload.policy_scope,
        expires_at=expires_at,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=current_user.email,
        action="ACCESS_KEY_CREATE",
        resource_type="access_key",
        resource_id=access_key_id,
        ip_address=client_ip,
        details={"scope": payload.policy_scope},
    )
    base = AccessKeyResponse.model_validate(record)
    return AccessKeyCreatedResponse(**base.model_dump(), secret_access_key=secret_key)


@router.post("/{key_id}/revoke", response_model=AccessKeyResponse)
async def revoke_key(
    key_id: int,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> AccessKeyResponse:
    """Revoke an S3 access key immediately in backend & DB."""
    result = await db.execute(select(AccessKeyRecord).where(AccessKeyRecord.id == key_id))
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Access key tidak ditemukan.")
    if record.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tidak diizinkan mencabut key ini.")

    try:
        await asyncio.to_thread(storage.revoke_access_key, record.access_key_id)
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    record.is_revoked = True
    await db.commit()
    await db.refresh(record)

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=current_user.email,
        action="ACCESS_KEY_REVOKE",
        resource_type="access_key",
        resource_id=record.access_key_id,
        ip_address=client_ip,
    )
    return AccessKeyResponse.model_validate(record)
