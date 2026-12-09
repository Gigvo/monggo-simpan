"""Billing router: Flat-rate Rupiah plans, WIB invoices, and admin payment confirmation."""

from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import SubscriptionInvoice, User
from app.schemas import InvoiceResponse, PlanSpec, SubscribePlanRequest
from app.security import get_current_user, require_admin
from app.services.audit_service import record_audit
from app.services.billing_service import (
    compute_subscription_amount,
    get_plan,
    list_plans,
)

router = APIRouter(prefix="/billing", tags=["billing"])
WIB_TZ = ZoneInfo("Asia/Jakarta")


@router.get("/plans", response_model=list[PlanSpec])
async def get_billing_plans() -> list[PlanSpec]:
    """List all flat-rate Rupiah service plans (Tabel 4.5)."""
    return list_plans()


@router.post("/subscribe", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def subscribe_plan(
    payload: SubscribePlanRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvoiceResponse:
    """Create subscription invoice; free/admin plans activate immediately, paid plans start pending."""
    plan = get_plan(payload.plan_code)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paket layanan tidak ditemukan.")
    if plan.code == "mahasiswa-starter" and not current_user.is_student_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Paket Mahasiswa / Starter membutuhkan email akademik .ac.id terverifikasi.",
        )

    amount_idr, quota_bytes = compute_subscription_amount(plan, payload.tb_quantity)
    activate_now = amount_idr == 0 or current_user.role == "admin"
    if activate_now:
        current_user.plan_code = plan.code
        current_user.quota_bytes = quota_bytes

    invoice = SubscriptionInvoice(
        user_id=current_user.id,
        plan_code=plan.code,
        amount_idr=amount_idr,
        period_month=datetime.now(WIB_TZ).strftime("%Y-%m"),
        status="paid" if activate_now else "pending",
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
        details={"plan_code": plan.code, "amount_idr": amount_idr, "status": invoice.status},
    )
    return InvoiceResponse.model_validate(invoice)


@router.post("/invoices/{invoice_id}/confirm", response_model=InvoiceResponse)
async def confirm_invoice_payment(
    invoice_id: int,
    request: Request,
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvoiceResponse:
    """Admin confirms payment for a pending invoice and activates plan quota."""
    invoice = (await db.execute(select(SubscriptionInvoice).where(SubscriptionInvoice.id == invoice_id))).scalar_one_or_none()
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice tidak ditemukan.")

    user = (await db.execute(select(User).where(User.id == invoice.user_id))).scalar_one()
    plan = get_plan(invoice.plan_code)
    if plan is not None:
        tb_qty = max(invoice.amount_idr // (plan.price_per_tb_idr or 90_000), 10) if plan.code == "enterprise-riset" else 10
        _, quota_bytes = compute_subscription_amount(plan, tb_qty)
        user.plan_code = plan.code
        user.quota_bytes = quota_bytes

    invoice.status = "paid"
    await db.commit()
    await db.refresh(invoice)

    client_ip = request.client.host if request.client else "127.0.0.1"
    await record_audit(
        db,
        actor_email=admin_user.email,
        action="INVOICE_CONFIRM_PAID",
        resource_type="invoice",
        resource_id=str(invoice.id),
        ip_address=client_ip,
        details={"tenant_email": user.email, "plan_code": invoice.plan_code},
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
