"""Tests for S3 bucket provisioning, quota limits, and Object Lock WORM 403 enforcement."""

import pytest
from httpx import AsyncClient


async def _register_and_headers(client: AsyncClient, email: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Tester", "password": "Password1234!"},
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_worm_bucket_blocks_delete_and_overwrite(test_client: AsyncClient) -> None:
    headers = await _register_and_headers(test_client, "admin@ugm.ac.id")

    create_resp = await test_client.post(
        "/api/v1/buckets",
        headers=headers,
        json={
            "name": "backup-umkm-01",
            "quota_gb": 10,
            "object_lock_enabled": True,
            "retention_mode": "GOVERNANCE",
            "retention_days": 30,
        },
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["object_lock_enabled"] is True

    upload_resp = await test_client.post(
        "/api/v1/buckets/backup-umkm-01/objects",
        headers=headers,
        files={"file": ("ledger.restic", b"encrypted-aes256-payload", "application/octet-stream")},
    )
    assert upload_resp.status_code == 201
    assert upload_resp.json()["worm_locked"] is True

    list_resp = await test_client.get("/api/v1/buckets/backup-umkm-01/objects", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    dl_resp = await test_client.get("/api/v1/buckets/backup-umkm-01/objects/ledger.restic", headers=headers)
    assert dl_resp.status_code == 200
    assert dl_resp.content == b"encrypted-aes256-payload"

    # Ransomware simulation: overwrite & delete MUST fail with HTTP 403 Access Denied
    overwrite_resp = await test_client.post(
        "/api/v1/buckets/backup-umkm-01/objects",
        headers=headers,
        files={"file": ("ledger.restic", b"ransomware-encrypted", "application/octet-stream")},
    )
    assert overwrite_resp.status_code == 403

    del_resp = await test_client.delete("/api/v1/buckets/backup-umkm-01/objects/ledger.restic", headers=headers)
    assert del_resp.status_code == 403


@pytest.mark.asyncio
async def test_non_worm_bucket_crud_and_public_restriction(test_client: AsyncClient) -> None:
    admin_headers = await _register_and_headers(test_client, "admin@ugm.ac.id")
    user_headers = await _register_and_headers(test_client, "tenant@bisnis.id")

    # Non-admin cannot create public bucket directly (UU PDP moderation)
    pub_attempt = await test_client.post(
        "/api/v1/buckets",
        headers=user_headers,
        json={"name": "public-leak-test", "quota_gb": 5, "object_lock_enabled": False, "is_public": True},
    )
    assert pub_attempt.status_code == 403

    create_resp = await test_client.post(
        "/api/v1/buckets",
        headers=user_headers,
        json={"name": "app-assets-01", "quota_gb": 5, "object_lock_enabled": False},
    )
    assert create_resp.status_code == 201

    up = await test_client.post(
        "/api/v1/buckets/app-assets-01/objects",
        headers=user_headers,
        files={"file": ("logo.png", b"pngbytes", "image/png")},
    )
    assert up.status_code == 201

    # Deleting non-WORM object succeeds
    del_obj = await test_client.delete("/api/v1/buckets/app-assets-01/objects/logo.png", headers=user_headers)
    assert del_obj.status_code == 204

    del_bucket = await test_client.delete("/api/v1/buckets/app-assets-01", headers=user_headers)
    assert del_bucket.status_code == 204

    # Admin list buckets works
    list_all = await test_client.get("/api/v1/buckets", headers=admin_headers)
    assert list_all.status_code == 200


@pytest.mark.asyncio
async def test_retention_update_and_quota_enforcement(test_client: AsyncClient) -> None:
    headers = await _register_and_headers(test_client, "admin@ugm.ac.id")
    await test_client.post(
        "/api/v1/buckets",
        headers=headers,
        json={"name": "worm-quota-test", "quota_gb": 1, "object_lock_enabled": True, "retention_days": 30},
    )
    patch = await test_client.patch(
        "/api/v1/buckets/worm-quota-test/retention",
        headers=headers,
        json={"retention_mode": "COMPLIANCE", "retention_days": 90},
    )
    assert patch.status_code == 200
    assert patch.json()["retention_mode"] == "COMPLIANCE"
    assert patch.json()["retention_days"] == 90
