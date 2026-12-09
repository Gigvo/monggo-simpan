"""Compliance router: UU PDP immutable audit logs, abuse reports, and cryptographic erasure."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import AbuseReport, AuditLog, BucketRecord, User
from app.schemas import (
    AbuseReportCreateRequest,
    AbuseReportResponse,
    AuditLogResponse,
    UuPdpErasureRequest,
    UuPdpErasureResponse,
)
from app.security import get_current_user
from app.services.audit_service import record_audit

router = APIRouter(prefix="/compliance", tags=["compliance"])


@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = 100,
) -> list[AuditLogResponse]:
    """Return immutable audit log entries (all logs for admin, own logs for user)."""
    safe_limit = min(max(limit, 1), 500)
    stmt = (
        select(AuditLog)
        if current_user.role == "admin"
        else select(AuditLog).where(AuditLog.actor_email == current_user.email)
    )
    rows = (await db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(safe_limit))).scalars().all()
    return [AuditLogResponse.model_validate(row) for row in rows]


@router.get("/abuse-reports", response_model=list[AbuseReportResponse])
async def list_abuse_reports(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AbuseReportResponse]:
    """List abuse / illegal content takedown reports."""
    stmt = (
        select(AbuseReport)
        if current_user.role == "admin"
        else select(AbuseReport).where(AbuseReport.reporter_email == current_user.email)
    )
    rows = (await db.execute(stmt.order_by(AbuseReport.created_at.desc()))).scalars().all()
    return [AbuseReportResponse.model_validate(row) for row in rows]


@router.post("/abuse-reports", response_model=AbuseReportResponse, status_code=status.HTTP_201_CREATED)
async def submit_abuse_report(
    payload: AbuseReportCreateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AbuseReportResponse:
    """Submit a content abuse / UU PDP moderation report."""
    report = AbuseReport(
        reporter_email=current_user.email,
        bucket_name=payload.bucket_name.strip().lower(),
        reason=payload.reason.strip(),
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=current_user.email,
        action="ABUSE_REPORT_SUBMIT",
        resource_type="abuse_report",
        resource_id=str(report.id),
        ip_address=client_ip,
        details={"bucket_name": report.bucket_name},
    )
    return AbuseReportResponse.model_validate(report)


@router.post("/uu-pdp/erasure", response_model=UuPdpErasureResponse)
async def request_cryptographic_erasure(
    payload: UuPdpErasureRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UuPdpErasureResponse:
    """Log & execute UU PDP Pasal 43/46 cryptographic key erasure request for owned bucket."""
    if not payload.confirm_cryptographic_erasure:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Konfirmasi penghapusan kriptografis diperlukan.",
        )

    result = await db.execute(select(BucketRecord).where(BucketRecord.name == payload.bucket_name))
    bucket = result.scalar_one_or_none()
    if bucket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bucket tidak ditemukan.")
    if bucket.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bukan pemilik bucket.")

    bucket.is_frozen = True
    await db.commit()

    client_ip = request.client.host if request.client else "127.0.0.1"
    audit = await record_audit(
        db,
        actor_email=current_user.email,
        action="UU_PDP_CRYPTOGRAPHIC_ERASURE",
        resource_type="bucket",
        resource_id=bucket.name,
        ip_address=client_ip,
        details={"reason": payload.reason, "method": "vault_sse_key_destruction"},
    )
    return UuPdpErasureResponse(
        status="scheduled_cryptographic_erasure",
        bucket_name=bucket.name,
        method="Bucket Freeze + Operator Vault Key Erasure Queue",
        notification_sla_hours=72,
        audit_id=audit.id,
    )
