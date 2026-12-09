"""Objects router: upload, list, download, and WORM-enforced delete."""

from typing import Annotated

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
        items = storage.list_objects(bucket.name)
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
    """Upload object to bucket while enforcing bucket quota and freeze state."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    if bucket.is_frozen:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bucket sedang dibekukan (read-only isolation) oleh operator keamanan.",
        )

    data = await file.read()
    if bucket.used_bytes + len(data) > bucket.quota_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Kuota penyimpanan bucket terlampaui.",
        )

    object_key = (file.filename or "unnamed.bin").lstrip("/")
    try:
        info = storage.put_object(
            bucket_name=bucket.name,
            key=object_key,
            data=data,
            content_type=file.content_type or "application/octet-stream",
        )
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    bucket.used_bytes += len(data)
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
    """Download object bytes."""
    bucket = await _get_owned_bucket(bucket_name, current_user, db)
    try:
        data, content_type = storage.get_object(bucket.name, object_key)
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{object_key.split("/")[-1]}"'},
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
        storage.delete_object(bucket.name, object_key)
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

    await record_audit(
        db,
        actor_email=current_user.email,
        action="OBJECT_DELETE",
        resource_type="object",
        resource_id=f"{bucket.name}/{object_key}",
        ip_address=client_ip,
    )
