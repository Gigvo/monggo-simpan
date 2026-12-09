"""Pydantic v2 request and response schemas for Monggo Simpan."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class UserRegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    is_student_verified: bool
    plan_code: str
    quota_bytes: int
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class BucketCreateRequest(BaseModel):
    name: str = Field(min_length=3, max_length=63)
    quota_gb: int = Field(default=250, ge=1, le=50000)
    object_lock_enabled: bool = True
    retention_mode: Literal["GOVERNANCE", "COMPLIANCE"] = "GOVERNANCE"
    retention_days: int = Field(default=30, ge=1, le=3650)
    is_public: bool = False

    @field_validator("name")
    @classmethod
    def validate_s3_bucket_name(cls, value: str) -> str:
        lower = value.strip().lower()
        allowed = set("abcdefghijklmnopqrstuvwxyz0123456789-")
        if not all(ch in allowed for ch in lower) or lower.startswith("-") or lower.endswith("-"):
            raise ValueError("Nama bucket S3 hanya boleh berisi huruf kecil, angka, dan tanda hubung (-).")
        return lower


class BucketRetentionUpdateRequest(BaseModel):
    retention_mode: Literal["GOVERNANCE", "COMPLIANCE"] = "GOVERNANCE"
    retention_days: int = Field(ge=1, le=3650)


class BucketResponse(BaseModel):
    id: int
    name: str
    owner_id: int
    quota_bytes: int
    used_bytes: int
    object_lock_enabled: bool
    retention_mode: str
    retention_days: int
    is_public: bool
    is_frozen: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ObjectItemResponse(BaseModel):
    key: str
    size_bytes: int
    etag: str
    last_modified: str
    retention_until: str | None = None
    worm_locked: bool = False


class AccessKeyCreateRequest(BaseModel):
    label: str = Field(min_length=2, max_length=100)
    policy_scope: Literal["readwrite", "readonly", "backup-append-only"] = "readwrite"
    expires_in_days: int | None = Field(default=90, ge=1, le=365)


class AccessKeyResponse(BaseModel):
    id: int
    access_key_id: str
    label: str
    policy_scope: str
    expires_at: datetime | None
    is_revoked: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AccessKeyCreatedResponse(AccessKeyResponse):
    secret_access_key: str


class ResticBundleResponse(BaseModel):
    bucket_name: str
    repository_uri: str
    zsh_commands: str
    restore_verify_commands: str
    systemd_service: str
    systemd_timer: str


class PlanSpec(BaseModel):
    code: str
    name: str
    quota_gb: int
    egress_policy: str
    monthly_price_idr: int
    price_per_tb_idr: int | None = None
    target_segment: str
    features: list[str]


class AwsComparisonRequest(BaseModel):
    storage_tb: float = Field(default=1.0, ge=0.1, le=1000.0)
    egress_multiplier: float = Field(default=1.0, ge=0.0, le=10.0)
    usd_to_idr: int = Field(default=16000, ge=10000, le=30000)


class AwsComparisonResponse(BaseModel):
    storage_tb: float
    egress_multiplier: float
    monggo_monthly_idr: int
    aws_storage_monthly_idr: int
    aws_egress_monthly_idr: int
    aws_total_monthly_idr: int
    monthly_savings_idr: int
    savings_percent: float


class SubscribePlanRequest(BaseModel):
    plan_code: str
    tb_quantity: int = Field(default=10, ge=10, le=500)


class InvoiceResponse(BaseModel):
    id: int
    plan_code: str
    amount_idr: int
    period_month: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditLogResponse(BaseModel):
    id: int
    actor_email: str
    action: str
    resource_type: str
    resource_id: str
    status: str
    ip_address: str
    details_json: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AbuseReportCreateRequest(BaseModel):
    bucket_name: str = Field(min_length=3, max_length=63)
    reason: str = Field(min_length=10, max_length=2000)


class AbuseReportResponse(BaseModel):
    id: int
    reporter_email: str
    bucket_name: str
    reason: str
    status: str
    resolution_notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class UuPdpErasureRequest(BaseModel):
    bucket_name: str = Field(min_length=3, max_length=63)
    reason: str = Field(min_length=5, max_length=500)
    confirm_cryptographic_erasure: bool = True


class UuPdpErasureResponse(BaseModel):
    status: str
    bucket_name: str
    method: str
    notification_sla_hours: int
    audit_id: int
