"""Admin & Lab SKJ Operations router: overview, PUE simulator, NIST SP 800-61 containment."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import AccessKeyRecord, BucketRecord, User
from app.security import get_current_user, require_admin
from app.services.audit_service import record_audit
from app.services.ops_service import (
    get_capacity_simulation,
    get_pue_analysis,
    get_sla_matrix,
    get_tco_summary,
)
from app.services.s3_service import (
    StorageBackend,
    StorageOperationError,
    get_storage_backend,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/overview")
async def get_ops_overview(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
    it_watts: int = Query(default=1150, ge=100, le=50000),
    non_it_watts: int = Query(default=800, ge=0, le=50000),
) -> dict[str, object]:
    """Return Lab SKJ capacity, PUE, SLA, TCO, and live tenant summary."""
    user_count = (await db.execute(select(func.count(User.id)))).scalar_one()
    bucket_count = (await db.execute(select(func.count(BucketRecord.id)))).scalar_one()
    total_used_bytes = (await db.execute(select(func.coalesce(func.sum(BucketRecord.used_bytes), 0)))).scalar_one()
    health = await asyncio.to_thread(storage.health_check)

    return {
        "cluster_health": health,
        "tenants_total": user_count,
        "buckets_total": bucket_count,
        "total_used_bytes": int(total_used_bytes),
        "capacity_model": get_capacity_simulation(),
        "pue": get_pue_analysis(it_watts=it_watts, non_it_watts=non_it_watts),
        "sla_matrix": get_sla_matrix(),
        "tco_summary": get_tco_summary(),
    }


@router.post("/containment/revoke-key/{access_key_id}")
async def nist_revoke_compromised_key(
    access_key_id: str,
    request: Request,
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_storage_backend)],
) -> dict[str, object]:
    """NIST SP 800-61 Phase 2 Containment: disable compromised IAM access key in MinIO & DB."""
    result = await db.execute(select(AccessKeyRecord).where(AccessKeyRecord.access_key_id == access_key_id))
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Access key tidak ditemukan.")

    try:
        await asyncio.to_thread(storage.revoke_access_key, access_key_id)
    except StorageOperationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    record.is_revoked = True
    await db.commit()

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=admin_user.email,
        action="NIST_CONTAINMENT_REVOKE_KEY",
        resource_type="access_key",
        resource_id=access_key_id,
        ip_address=client_ip,
    )
    return {"status": "contained", "access_key_id": access_key_id, "is_revoked": True}


@router.post("/containment/freeze-bucket/{bucket_name}")
async def nist_freeze_bucket(
    bucket_name: str,
    request: Request,
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
    freeze: bool = Query(default=True),
) -> dict[str, object]:
    """NIST SP 800-61 Phase 2 Containment: lock/unfreeze bucket to read-only isolation."""
    result = await db.execute(select(BucketRecord).where(BucketRecord.name == bucket_name))
    bucket = result.scalar_one_or_none()
    if bucket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bucket tidak ditemukan.")

    bucket.is_frozen = freeze
    if freeze:
        bucket.is_public = False
    await db.commit()

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=admin_user.email,
        action="NIST_CONTAINMENT_FREEZE_BUCKET" if freeze else "NIST_CONTAINMENT_UNFREEZE_BUCKET",
        resource_type="bucket",
        resource_id=bucket.name,
        ip_address=client_ip,
    )
    return {"status": "frozen" if freeze else "active", "bucket_name": bucket.name, "is_frozen": freeze}
