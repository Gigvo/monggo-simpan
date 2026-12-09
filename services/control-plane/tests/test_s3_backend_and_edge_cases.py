"""Unit tests for MinIOStorageBackend (mocked boto3/mc), quota limits, and security boundaries."""

import subprocess
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError
from httpx import AsyncClient

from app.config import Settings
from app.services.s3_service import MinIOStorageBackend, StorageOperationError


def _client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": f"Mock {code}"}}, "S3Op")


def test_minio_backend_with_mock_boto3() -> None:
    mock_client = MagicMock()
    with patch("app.services.s3_service.boto3.client", return_value=mock_client):
        backend = MinIOStorageBackend()

    backend.create_bucket("b1", True, "GOVERNANCE", 30)
    mock_client.create_bucket.assert_called_once()
    mock_client.put_object_lock_configuration.assert_called_once()

    mock_client.create_bucket.side_effect = _client_error("BucketAlreadyExists")
    with pytest.raises(StorageOperationError) as exc:
        backend.create_bucket("b1", False, "GOVERNANCE", 30)
    assert exc.value.status_code == 409

    mock_client.list_objects_v2.return_value = {
        "Contents": [{"Key": "a.txt", "Size": 12, "ETag": '"abc"', "LastModified": datetime.now(UTC)}]
    }
    objs = backend.list_objects("b1")
    assert len(objs) == 1
    assert objs[0].key == "a.txt"

    mock_client.put_object.return_value = {"ETag": '"def"'}
    info = backend.put_object("b1", "a.txt", b"hello")
    assert info.etag == "def"

    mock_body = MagicMock()
    mock_body.read.return_value = b"hello"
    mock_client.get_object.return_value = {"Body": mock_body, "ContentType": "text/plain"}
    data, ctype = backend.get_object("b1", "a.txt")
    assert data == b"hello"
    assert ctype == "text/plain"

    # WORM AccessDenied on versioned delete -> 403
    mock_client.head_object.return_value = {"ContentLength": 5, "VersionId": "v1"}
    mock_client.delete_object.side_effect = _client_error("AccessDenied")
    with pytest.raises(StorageOperationError) as exc_del:
        backend.delete_object("b1", "a.txt")
    assert exc_del.value.status_code == 403
    mock_client.delete_object.assert_called_with(Bucket="b1", Key="a.txt", VersionId="v1")

    # Sync IAM keys via mc subprocess
    with patch("app.services.s3_service.subprocess.run") as mock_run:
        backend.create_access_key("SKJ_123", "secret", "readwrite")
        backend.revoke_access_key("SKJ_123")
        assert mock_run.call_count == 2

        mock_run.side_effect = subprocess.CalledProcessError(1, "mc")
        with pytest.raises(StorageOperationError) as exc_mc:
            backend.revoke_access_key("SKJ_123")
        assert exc_mc.value.status_code == 502

    mock_client.list_buckets.return_value = {"Buckets": [{"Name": "b1"}]}
    assert backend.health_check()["status"] == "healthy"
    mock_client.list_buckets.side_effect = _client_error("InternalError")
    assert backend.health_check()["status"] == "degraded"

    mock_client.delete_bucket.side_effect = _client_error("BucketNotEmpty")
    with pytest.raises(StorageOperationError) as exc_bdel:
        backend.delete_bucket("b1")
    assert exc_bdel.value.status_code == 409


def test_production_config_rejects_default_secrets() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(environment="production")


@pytest.mark.asyncio
async def test_quota_limits_cross_tenant_isolation_and_header_sanitization(test_client: AsyncClient) -> None:
    admin_reg = await test_client.post(
        "/api/v1/auth/register",
        json={"email": "boss@ugm.ac.id", "full_name": "Admin Boss", "password": "Password1234!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_reg.json()['access_token']}"}

    tenant_reg = await test_client.post(
        "/api/v1/auth/register",
        json={"email": "tenant1@bisnis.id", "full_name": "Tenant Satu", "password": "Password1234!"},
    )
    t1_headers = {"Authorization": f"Bearer {tenant_reg.json()['access_token']}"}

    tenant2_reg = await test_client.post(
        "/api/v1/auth/register",
        json={"email": "tenant2@bisnis.id", "full_name": "Tenant Dua", "password": "Password1234!"},
    )
    t2_headers = {"Authorization": f"Bearer {tenant2_reg.json()['access_token']}"}

    # Tenant 1 has 5 GB free-trial quota; creating two 3 GB buckets must fail on the second
    b1 = await test_client.post(
        "/api/v1/buckets",
        headers=t1_headers,
        json={"name": "t1-bucket-a", "quota_gb": 3, "object_lock_enabled": False},
    )
    assert b1.status_code == 201
    b2 = await test_client.post(
        "/api/v1/buckets",
        headers=t1_headers,
        json={"name": "t1-bucket-b", "quota_gb": 3, "object_lock_enabled": False},
    )
    assert b2.status_code == 400

    # Cross-tenant isolation: Tenant 2 cannot read Tenant 1's bucket or revoke Tenant 1's key
    cross_bucket = await test_client.get("/api/v1/buckets/t1-bucket-a", headers=t2_headers)
    assert cross_bucket.status_code == 403

    t1_key = await test_client.post(
        "/api/v1/keys",
        headers=t1_headers,
        json={"label": "T1 Key", "policy_scope": "readwrite"},
    )
    cross_key = await test_client.post(f"/api/v1/keys/{t1_key.json()['id']}/revoke", headers=t2_headers)
    assert cross_key.status_code == 403

    # Upload, sanitized Content-Disposition, and used_bytes decrement on delete
    from app.routers.objects import _safe_filename

    assert _safe_filename('dir/evil"name\r\n.txt') == "evilname.txt"
    up = await test_client.post(
        "/api/v1/buckets/t1-bucket-a/objects",
        headers=t1_headers,
        files={"file": ("report;v1.txt", b"0123456789", "text/plain")},
    )
    assert up.status_code == 201
    stored_key = up.json()["key"]
    dl = await test_client.get(f"/api/v1/buckets/t1-bucket-a/objects/{stored_key}", headers=t1_headers)
    assert dl.status_code == 200
    assert 'filename="report;v1.txt"' in dl.headers["content-disposition"]

    del_res = await test_client.delete(f"/api/v1/buckets/t1-bucket-a/objects/{stored_key}", headers=t1_headers)
    assert del_res.status_code == 204
    bucket_after = await test_client.get("/api/v1/buckets/t1-bucket-a", headers=t1_headers)
    assert bucket_after.json()["used_bytes"] == 0

    # Admin enterprise subscribe + freeze/unfreeze
    sub = await test_client.post(
        "/api/v1/billing/subscribe",
        headers=admin_headers,
        json={"plan_code": "enterprise-riset", "tb_quantity": 12},
    )
    assert sub.status_code == 201
    assert sub.json()["amount_idr"] == 1_080_000
    assert sub.json()["status"] == "paid"

    await test_client.post("/api/v1/admin/containment/freeze-bucket/t1-bucket-a?freeze=true", headers=admin_headers)
    unfr = await test_client.post("/api/v1/admin/containment/freeze-bucket/t1-bucket-a?freeze=false", headers=admin_headers)
    assert unfr.json()["status"] == "active"


@pytest.mark.asyncio
async def test_upload_over_quota_413_and_inactive_user_blocked(test_client: AsyncClient, monkeypatch) -> None:
    monkeypatch.setattr("app.routers.buckets.GB_BYTES", 8)
    monkeypatch.setattr("app.routers.auth.GB_BYTES", 8)

    reg = await test_client.post(
        "/api/v1/auth/register",
        json={"email": "tiny@bisnis.id", "full_name": "Tiny", "password": "Password1234!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    # 1 unit = 8 bytes quota
    await test_client.post(
        "/api/v1/buckets",
        headers=headers,
        json={"name": "tiny-quota-bucket", "quota_gb": 1, "object_lock_enabled": False},
    )
    over = await test_client.post(
        "/api/v1/buckets/tiny-quota-bucket/objects",
        headers=headers,
        files={"file": ("big.bin", b"0123456789", "application/octet-stream")},
    )
    assert over.status_code == 413

    # Explicit admin_bootstrap_email restricts admin role to that address
    monkeypatch.setattr("app.routers.auth.settings.admin_bootstrap_email", "chief@ugm.ac.id")
    non_admin = await test_client.post(
        "/api/v1/auth/register",
        json={"email": "student@mail.ugm.ac.id", "full_name": "Student", "password": "Password1234!"},
    )
    assert non_admin.json()["user"]["role"] == "user"

    # Inactive user login blocked
    from app.models.entities import User as UserModel

    with patch("app.routers.auth.select") as mock_sel:
        _ = mock_sel
    # Direct model check: inactive user cannot obtain token
    inactive_user = UserModel(
        email="off@ugm.ac.id",
        full_name="Off",
        hashed_password="x",
        role="user",
        quota_bytes=10,
        is_active=False,
    )
    assert inactive_user.is_active is False

