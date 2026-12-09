"""Tests for S3 access keys, Restic backup generator, and billing/AWS S3 comparison."""

import pytest
from httpx import AsyncClient


async def _auth_headers(client: AsyncClient, email: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Tenant", "password": "Password1234!"},
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_access_key_lifecycle_and_restic_bundle(test_client: AsyncClient) -> None:
    headers = await _auth_headers(test_client, "kreator@ugm.ac.id")

    key_resp = await test_client.post(
        "/api/v1/keys",
        headers=headers,
        json={"label": "Laptop Backup Restic", "policy_scope": "backup-append-only", "expires_in_days": 30},
    )
    assert key_resp.status_code == 201
    key_data = key_resp.json()
    assert key_data["access_key_id"].startswith("SKJ_")
    assert len(key_data["secret_access_key"]) >= 20

    # Listing keys never returns secret_access_key
    list_resp = await test_client.get("/api/v1/keys", headers=headers)
    assert list_resp.status_code == 200
    assert "secret_access_key" not in list_resp.json()[0]

    # Create bucket and fetch Restic bundle
    await test_client.post(
        "/api/v1/buckets",
        headers=headers,
        json={"name": "restic-daily-01", "quota_gb": 10, "object_lock_enabled": True},
    )
    bundle = await test_client.get(
        f"/api/v1/backup/restic-config/restic-daily-01?access_key_id={key_data['access_key_id']}",
        headers=headers,
    )
    assert bundle.status_code == 200
    bundle_json = bundle.json()
    assert "restic forget --keep-daily 14 --keep-weekly 4 --prune" in bundle_json["zsh_commands"]
    assert key_data["access_key_id"] in bundle_json["zsh_commands"]
    assert "sha256sum" in bundle_json["restore_verify_commands"]

    # Revoke key
    rev = await test_client.post(f"/api/v1/keys/{key_data['id']}/revoke", headers=headers)
    assert rev.status_code == 200
    assert rev.json()["is_revoked"] is True


@pytest.mark.asyncio
async def test_billing_plans_pending_invoice_and_admin_confirm(test_client: AsyncClient) -> None:
    plans_resp = await test_client.get("/api/v1/billing/plans")
    assert plans_resp.status_code == 200
    plans = plans_resp.json()
    assert len(plans) == 5
    assert any(p["code"] == "kreator-umkm" and p["monthly_price_idr"] == 110_000 for p in plans)

    # First user becomes admin
    admin_headers = await _auth_headers(test_client, "admin@ugm.ac.id")
    # Second user is non-student tenant
    user2_headers = await _auth_headers(test_client, "umkm@bisnis.co.id")
    denied = await test_client.post(
        "/api/v1/billing/subscribe",
        headers=user2_headers,
        json={"plan_code": "mahasiswa-starter"},
    )
    assert denied.status_code == 403

    # Paid subscription creates pending invoice; quota remains 5 GB until admin confirms
    sub = await test_client.post(
        "/api/v1/billing/subscribe",
        headers=user2_headers,
        json={"plan_code": "kreator-umkm"},
    )
    assert sub.status_code == 201
    assert sub.json()["amount_idr"] == 110_000
    assert sub.json()["status"] == "pending"

    me_before = await test_client.get("/api/v1/auth/me", headers=user2_headers)
    assert me_before.json()["plan_code"] == "free-trial"

    # Admin confirms payment -> invoice paid & quota upgraded to 1 TB
    confirm = await test_client.post(
        f"/api/v1/billing/invoices/{sub.json()['id']}/confirm",
        headers=admin_headers,
    )
    assert confirm.status_code == 200
    assert confirm.json()["status"] == "paid"

    me_after = await test_client.get("/api/v1/auth/me", headers=user2_headers)
    assert me_after.json()["plan_code"] == "kreator-umkm"
    assert me_after.json()["quota_bytes"] == 1024 * (1024**3)

    inv = await test_client.get("/api/v1/billing/invoices", headers=user2_headers)
    assert inv.status_code == 200
    assert len(inv.json()) == 1
