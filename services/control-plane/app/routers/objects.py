"""Objects router: chunked upload, list, sanitized download, and WORM-enforced delete."""

import asyncio
from pathlib import PurePosixPath
from typing import Annotated
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.routers.buckets import _get_owned_bucket
from app.schemas import ObjectItemResponse
from app.security import get_current_user
from app.services.audit_service import record_audit
from app.services.s3_service import (
    StorageBackend,
    StorageOperationError,
    get_storage_backend,
)

router = APIRouter(prefix="/buckets/{bucket_name}/objects", tags=["objects"])
UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MiB streaming check to cap per-request RAM


def _safe_filename(object_key: str) -> str:
    base = PurePosixPath(object_key).name or "download.bin"
    return base.replace('"', "").replace("\r", "").replace("\n", "")


@router.get("", response_model=list[ObjectItemResponse])
async def list_objects(
    bucket_name: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> list[ObjectItemResponse]:
    """List objects stored in a bucket."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    try:
        items = await asyncio.to_thread(storage.list_objects, bucket.name)
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return [ObjectItemResponse(**item.__dict__) for item in items]


@router.post("", response_model=ObjectItemResponse, status_code=status.HTTP_201_CREATED)
async def upload_object(
    bucket_name: str,
    request: Request,
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> ObjectItemResponse:
    """Upload object to bucket with chunked quota check and freeze enforcement."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    if bucket.is_frozen:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bucket sedang dibekukan (read-only isolation) oleh operator keamanan.",
        )

    object_key = (file.filename or "unnamed.bin").lstrip("/")
    existing_size = await asyncio.to_thread(storage.get_object_size, bucket.name, object_key) or 0
    max_allowed = bucket.quota_bytes - max(bucket.used_bytes - existing_size, 0)

    chunks: list[bytes] = []
    total_size = 0
    while chunk := await file.read(UPLOAD_CHUNK_BYTES):
        total_size += len(chunk)
        if total_size > max_allowed:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Kuota penyimpanan bucket terlampaui.",
            )
        chunks.append(chunk)
    data = b"".join(chunks)

    try:
        info = await asyncio.to_thread(
            storage.put_object,
            bucket.name,
            object_key,
            data,
            file.content_type or "application/octet-stream",
        )
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    bucket.used_bytes = max(bucket.used_bytes - existing_size, 0) + len(data)
    await db.commit()

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=current_user.email,
        action="OBJECT_PUT",
        resource_type="object",
        resource_id=f"{bucket.name}/{object_key}",
        ip_address=client_ip,
        details={"size_bytes": len(data)},
    )
    return ObjectItemResponse(**info.__dict__)


@router.get("/{object_key:path}")
async def download_object(
    bucket_name: str,
    object_key: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> Response:
    """Download object bytes with sanitized Content-Disposition header."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    try:
        data, content_type = await asyncio.to_thread(storage.get_object, bucket.name, object_key)
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    safe_name = _safe_filename(object_key)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f"attachment; filename=\"{safe_name}\"; filename*=UTF-8''{quote(safe_name)}"},
    )


@router.delete("/{object_key:path}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_object(
    bucket_name: str,
    object_key: str,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> None:
    """Delete object; returns HTTP 403 if protected by active Object Lock (WORM)."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    if bucket.is_frozen:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bucket dibekukan (read-only).")

    client_ip = request.client.host if request.client else "127.0.0.1"
    try:
        removed_bytes = await asyncio.to_thread(storage.delete_object, bucket.name, object_key)
    except StorageOperationError as exc:
        await record_audit(
            db,
            actor_email=current_user.email,
            action="OBJECT_DELETE_BLOCKED",
            resource_type="object",
            resource_id=f"{bucket.name}/{object_key}",
            status="denied",
            ip_address=client_ip,
            details={"reason": exc.message},
        )
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    bucket.used_bytes = max(bucket.used_bytes - removed_bytes, 0)
    await db.commit()

    await record_audit(
        db,
        actor_email=current_user.email,
        action="OBJECT_DELETE",
        resource_type="object",
        resource_id=f"{bucket.name}/{object_key}",
        ip_address=client_ip,
    )
