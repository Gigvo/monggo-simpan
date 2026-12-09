"""Buckets router: S3 bucket provisioning, aggregate quota enforcement, and WORM Object Lock settings."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import BucketRecord, User
from app.schemas import (
    BucketCreateRequest,
    BucketResponse,
    BucketRetentionUpdateRequest,
)
from app.security import get_current_user
from app.services.audit_service import record_audit
from app.services.billing_service import GB_BYTES
from app.services.s3_service import (
    StorageBackend,
    StorageOperationError,
    get_storage_backend,
)

router = APIRouter(prefix="/buckets", tags=["buckets"])


async def _get_owned_bucket(bucket_name: str, user: User, db: AsyncSession) -> BucketRecord:
    result = await db.execute(select(BucketRecord).where(BucketRecord.name == bucket_name))
    bucket = result.scalar_one_or_none()
    if bucket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bucket tidak ditemukan.")
    if bucket.owner_id != user.id and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tidak memiliki akses ke bucket ini.")
    return bucket


@router.get("", response_model=list[BucketResponse])
async def list_buckets(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[BucketResponse]:
    """List buckets owned by current user (or all buckets for Lab SKJ admin)."""
    stmt = select(BucketRecord) if current_user.role == "admin" else select(BucketRecord).where(BucketRecord.owner_id == current_user.id)
    rows = (await db.execute(stmt.order_by(BucketRecord.created_at.desc()))).scalars().all()
    return [BucketResponse.model_validate(row) for row in rows]


@router.post("", response_model=BucketResponse, status_code=status.HTTP_201_CREATED)
async def create_bucket(
    payload: BucketCreateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> BucketResponse:
    """Create a new S3 bucket while enforcing total per-user quota across buckets."""
    if payload.is_public and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Pembatasan UU PDP: public bucket memerlukan persetujuan admin Lab SKJ.",
        )

    existing = await db.execute(select(BucketRecord).where(BucketRecord.name == payload.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Nama bucket sudah digunakan.")

    allocated_total = (
        await db.execute(select(func.coalesce(func.sum(BucketRecord.quota_bytes), 0)).where(BucketRecord.owner_id == current_user.id))
    ).scalar_one()
    remaining_bytes = current_user.quota_bytes - int(allocated_total)
    requested_bytes = payload.quota_gb * GB_BYTES
    if requested_bytes > remaining_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Sisa kuota paket tidak mencukupi (tersisa {max(remaining_bytes // GB_BYTES, 0)} GB).",
        )

    try:
        await asyncio.to_thread(
            storage.create_bucket,
            payload.name,
            payload.object_lock_enabled,
            payload.retention_mode,
            payload.retention_days,
        )
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    record = BucketRecord(
        name=payload.name,
        owner_id=current_user.id,
        quota_bytes=requested_bytes,
        used_bytes=0,
        object_lock_enabled=payload.object_lock_enabled,
        retention_mode=payload.retention_mode,
        retention_days=payload.retention_days,
        is_public=payload.is_public,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=current_user.email,
        action="BUCKET_CREATE",
        resource_type="bucket",
        resource_id=record.name,
        ip_address=client_ip,
        details={"worm": record.object_lock_enabled, "retention_days": record.retention_days},
    )
    return BucketResponse.model_validate(record)


@router.get("/{bucket_name}", response_model=BucketResponse)
async def get_bucket(
    bucket_name: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BucketResponse:
    """Retrieve metadata for a single bucket."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    return BucketResponse.model_validate(bucket)


@router.patch("/{bucket_name}/retention", response_model=BucketResponse)
async def update_retention(
    bucket_name: str,
    payload: BucketRetentionUpdateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> BucketResponse:
    """Update default Object Lock WORM retention policy."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    if not bucket.object_lock_enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Object Lock tidak aktif pada bucket ini.")

    try:
        await asyncio.to_thread(storage.update_bucket_retention, bucket.name, payload.retention_mode, payload.retention_days)
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    bucket.retention_mode = payload.retention_mode
    bucket.retention_days = payload.retention_days
    await db.commit()
    await db.refresh(bucket)

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=current_user.email,
        action="BUCKET_RETENTION_UPDATE",
        resource_type="bucket",
        resource_id=bucket.name,
        ip_address=client_ip,
        details={"mode": payload.retention_mode, "days": payload.retention_days},
    )
    return BucketResponse.model_validate(bucket)


@router.delete("/{bucket_name}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_bucket(
    bucket_name: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> None:
    """Delete an empty bucket."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    try:
        await asyncio.to_thread(storage.delete_bucket, bucket.name)
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    await db.delete(bucket)
    await db.commit()

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=current_user.email,
        action="BUCKET_DELETE",
        resource_type="bucket",
        resource_id=bucket_name,
        ip_address=client_ip,
    )
