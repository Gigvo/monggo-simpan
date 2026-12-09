"""Billing catalog (Tabel 4.5), AWS S3 Singapore comparison, and TCO metrics (Tabel 4.6)."""

from app.schemas import AwsComparisonResponse, PlanSpec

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


def compare_with_aws_s3(
    storage_tb: float,
    egress_multiplier: float = 1.0,
    usd_to_idr: int = 16_000,
) -> AwsComparisonResponse:
    """Compare Monggo Simpan flat-rate Rupiah pricing vs AWS S3 ap-southeast-1 (Tabel 4.6).

    Report reference:
    - Blended Monggo Simpan rate: Rp100.000 / TB / bulan (Enterprise Rp90.000 / TB / bulan, Kreator Rp110.000 / TB).
    - AWS S3 Singapore storage: ~Rp400.000 / TB / bulan ($0.025/GB × 1000 GB × Rp16.000).
    - AWS S3 egress fee: $0.09 / GB × 1000 GB × egress_multiplier × usd_to_idr (= Rp1.440.000 / TB at 1× egress).
    """
    monggo_rate = 90_000 if storage_tb >= 10 else 100_000
    monggo_monthly = round(storage_tb * monggo_rate)
    aws_storage_monthly = round(storage_tb * 0.025 * 1000 * usd_to_idr)
    aws_egress_monthly = round(storage_tb * egress_multiplier * 0.09 * 1000 * usd_to_idr)
    aws_total = aws_storage_monthly + aws_egress_monthly
    savings = max(aws_total - monggo_monthly, 0)
    savings_pct = round((savings / aws_total) * 100, 2) if aws_total > 0 else 0.0

    return AwsComparisonResponse(
        storage_tb=storage_tb,
        egress_multiplier=egress_multiplier,
        monggo_monthly_idr=monggo_monthly,
        aws_storage_monthly_idr=aws_storage_monthly,
        aws_egress_monthly_idr=aws_egress_monthly,
        aws_total_monthly_idr=aws_total,
        monthly_savings_idr=savings,
        savings_percent=savings_pct,
    )
