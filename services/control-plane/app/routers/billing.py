"""Billing router: Flat-rate Rupiah plans, AWS S3 egress comparison, and invoices."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import SubscriptionInvoice, User
from app.schemas import (
    AwsComparisonRequest,
    AwsComparisonResponse,
    InvoiceResponse,
    PlanSpec,
    SubscribePlanRequest,
)
from app.security import get_current_user
from app.services.audit_service import record_audit
from app.services.billing_service import (
    compare_with_aws_s3,
    compute_subscription_amount,
    get_plan,
    list_plans,
)

router = APIRouter(prefix="/billing", tags=["billing"])


@router.get("/plans", response_model=list[PlanSpec])
async def get_billing_plans() -> list[PlanSpec]:
    """List all flat-rate Rupiah service plans (Tabel 4.5)."""
    return list_plans()


@router.post("/compare-aws", response_model=AwsComparisonResponse)
async def compare_aws_pricing(payload: AwsComparisonRequest) -> AwsComparisonResponse:
    """Calculate monthly savings vs AWS S3 Singapore (ap-southeast-1) including egress fee."""
    return compare_with_aws_s3(
        storage_tb=payload.storage_tb,
        egress_multiplier=payload.egress_multiplier,
        usd_to_idr=payload.usd_to_idr,
    )


@router.post("/subscribe", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def subscribe_plan(
    payload: SubscribePlanRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvoiceResponse:
    """Activate/upgrade user's subscription plan and generate invoice."""
    plan = get_plan(payload.plan_code)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paket layanan tidak ditemukan.")
    if plan.code == "mahasiswa-starter" and not current_user.is_student_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Paket Mahasiswa / Starter membutuhkan email akademik .ac.id terverifikasi.",
        )

    amount_idr, quota_bytes = compute_subscription_amount(plan, payload.tb_quantity)
    current_user.plan_code = plan.code
    current_user.quota_bytes = quota_bytes

    invoice = SubscriptionInvoice(
        user_id=current_user.id,
        plan_code=plan.code,
        amount_idr=amount_idr,
        period_month=datetime.now(UTC).strftime("%Y-%m"),
        status="paid",
    )
    db.add(invoice)
    await db.commit()
    await db.refresh(invoice)

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=current_user.email,
        action="PLAN_SUBSCRIBE",
        resource_type="invoice",
        resource_id=str(invoice.id),
        ip_address=client_ip,
        details={"plan_code": plan.code, "amount_idr": amount_idr},
    )
    return InvoiceResponse.model_validate(invoice)


@router.get("/invoices", response_model=list[InvoiceResponse])
async def list_invoices(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[InvoiceResponse]:
    """List current user's billing invoices."""
    rows = (
        await db.execute(
            select(SubscriptionInvoice)
            .where(SubscriptionInvoice.user_id == current_user.id)
            .order_by(SubscriptionInvoice.created_at.desc())
        )
    ).scalars().all()
    return [InvoiceResponse.model_validate(row) for row in rows]
