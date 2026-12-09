"""Billing catalog (Tabel 4.5) and quota calculations."""

from app.schemas import PlanSpec

GB_BYTES = 1024**3
TB_GB = 1024

PLANS: dict[str, PlanSpec] = {
    "mahasiswa-starter": PlanSpec(
        code="mahasiswa-starter",
        name="Mahasiswa / Starter",
        quota_gb=15,
        egress_policy="Unlimited (FUP)",
        monthly_price_idr=0,
        target_segment="Mahasiswa terverifikasi KTM / .ac.id",
        features=["2 bucket", "S3 API key", "Portofolio & tugas kuliah"],
    ),
    "developer-pro": PlanSpec(
        code="developer-pro",
        name="Developer Pro",
        quota_gb=250,
        egress_policy="Unlimited",
        monthly_price_idr=35_000,
        target_segment="Developer & proyek aplikasi web",
        features=["Unlimited bucket", "Custom domain", "Versioning", "Webhook"],
    ),
    "kreator-umkm": PlanSpec(
        code="kreator-umkm",
        name="Kreator / UMKM",
        quota_gb=1024,
        egress_policy="Unlimited",
        monthly_price_idr=110_000,
        target_segment="Kreator konten & UMKM",
        features=["Automated backup Restic (3 perangkat)", "Enkripsi E2E AES-256"],
    ),
    "tim-bisnis": PlanSpec(
        code="tim-bisnis",
        name="Tim / Bisnis",
        quota_gb=5120,
        egress_policy="Unlimited",
        monthly_price_idr=475_000,
        target_segment="Tim bisnis & organisasi",
        features=["Multi-user IAM", "Object Lock WORM", "Priority support"],
    ),
    "enterprise-riset": PlanSpec(
        code="enterprise-riset",
        name="Enterprise / Riset",
        quota_gb=10240,
        egress_policy="Dedicated",
        monthly_price_idr=900_000,
        price_per_tb_idr=90_000,
        target_segment="Instansi, laboratorium & riset dataset",
        features=["SLA 99,9%", "IP whitelisting", "Dataset kampus/instansi"],
    ),
}


def list_plans() -> list[PlanSpec]:
    """Return all service packages in presentation order."""
    return list(PLANS.values())


def get_plan(plan_code: str) -> PlanSpec | None:
    """Lookup plan by code."""
    return PLANS.get(plan_code)


def compute_subscription_amount(plan: PlanSpec, tb_quantity: int = 10) -> tuple[int, int]:
    """Return (monthly_price_idr, quota_bytes) for a plan subscription."""
    if plan.code == "enterprise-riset":
        qty = max(tb_quantity, 10)
        return qty * (plan.price_per_tb_idr or 90_000), qty * TB_GB * GB_BYTES
    return plan.monthly_price_idr, plan.quota_gb * GB_BYTES
