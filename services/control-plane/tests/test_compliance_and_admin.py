"""Tests for UU PDP compliance, audit logs, abuse reports, PUE/SLA overview, and NIST SP 800-61 containment."""

import pytest
from httpx import AsyncClient


async def _register(client: AsyncClient, email: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Operator", "password": "Password1234!"},
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_compliance_uu_pdp_and_admin_containment(test_client: AsyncClient) -> None:
    admin_headers = await _register(test_client, "operator@ugm.ac.id")
    user_headers = await _register(test_client, "user@company.id")

    # User creates bucket & access key (within 5 GB free-trial quota)
    await test_client.post(
        "/api/v1/buckets",
        headers=user_headers,
        json={"name": "tenant-data-01", "quota_gb": 5, "object_lock_enabled": False},
    )
    key_resp = await test_client.post(
        "/api/v1/keys",
        headers=user_headers,
        json={"label": "App Key", "policy_scope": "readwrite"},
    )
    access_key_id = key_resp.json()["access_key_id"]

    # Non-admin cannot invoke NIST containment
    forbid = await test_client.post(
        f"/api/v1/admin/containment/revoke-key/{access_key_id}",
        headers=user_headers,
    )
    assert forbid.status_code == 403

    # Admin runs NIST SP 800-61 containment: revoke key + freeze bucket
    rev_resp = await test_client.post(
        f"/api/v1/admin/containment/revoke-key/{access_key_id}",
        headers=admin_headers,
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["is_revoked"] is True

    freeze_resp = await test_client.post(
        "/api/v1/admin/containment/freeze-bucket/tenant-data-01?freeze=true",
        headers=admin_headers,
    )
    assert freeze_resp.status_code == 200
    assert freeze_resp.json()["is_frozen"] is True

    # Uploads to frozen bucket must be blocked with 403
    upload_blocked = await test_client.post(
        "/api/v1/buckets/tenant-data-01/objects",
        headers=user_headers,
        files={"file": ("x.txt", b"data", "text/plain")},
    )
    assert upload_blocked.status_code == 403

    # Abuse report & UU PDP cryptographic erasure
    abuse = await test_client.post(
        "/api/v1/compliance/abuse-reports",
        headers=user_headers,
        json={"bucket_name": "tenant-data-01", "reason": "Suspected unauthorized PII upload test"},
    )
    assert abuse.status_code == 201

    erasure = await test_client.post(
        "/api/v1/compliance/uu-pdp/erasure",
        headers=user_headers,
        json={
            "bucket_name": "tenant-data-01",
            "reason": "Permintaan penghapusan subjek data UU PDP",
            "confirm_cryptographic_erasure": True,
        },
    )
    assert erasure.status_code == 200
    assert erasure.json()["notification_sla_hours"] == 72

    # Admin overview: check PUE (1.70 baseline vs optimized <= 1.50) & capacity model
    overview = await test_client.get(
        "/api/v1/admin/overview?it_watts=1150&non_it_watts=550",
        headers=admin_headers,
    )
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["capacity_model"]["lab_skj"]["effective_tb"] == 2.7
    assert ov["pue"]["pue"] == 1.48
    assert ov["pue"]["within_target"] is True

    logs = await test_client.get("/api/v1/compliance/audit-logs", headers=admin_headers)
    assert logs.status_code == 200
    assert len(logs.json()) >= 5
