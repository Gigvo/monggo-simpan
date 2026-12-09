"""Unit tests for MinIOStorageBackend (mocked boto3), rate limiter, and edge cases."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError
from httpx import AsyncClient

from app.services.s3_service import MinIOStorageBackend, StorageOperationError


def _client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": f"Mock {code}"}}, "S3Op")


def test_minio_backend_with_mock_boto3() -> None:
    mock_client = MagicMock()
    with patch("app.services.s3_service.boto3.client", return_value=mock_client):
        backend = MinIOStorageBackend()

    # Create bucket with WORM
    backend.create_bucket("b1", True, "GOVERNANCE", 30)
    mock_client.create_bucket.assert_called_once()
    mock_client.put_object_lock_configuration.assert_called_once()

    # Duplicate bucket maps to 409
    mock_client.create_bucket.side_effect = _client_error("BucketAlreadyExists")
    with pytest.raises(StorageOperationError) as exc:
        backend.create_bucket("b1", False, "GOVERNANCE", 30)
    assert exc.value.status_code == 409

    # List objects
    mock_client.list_objects_v2.return_value = {
        "Contents": [
            {"Key": "a.txt", "Size": 12, "ETag": '"abc"', "LastModified": datetime.now(UTC)},
        ]
    }
    objs = backend.list_objects("b1")
    assert len(objs) == 1
    assert objs[0].key == "a.txt"

    # Put & get object
    mock_client.put_object.return_value = {"ETag": '"def"'}
    info = backend.put_object("b1", "a.txt", b"hello")
    assert info.etag == "def"

    mock_body = MagicMock()
    mock_body.read.return_value = b"hello"
    mock_client.get_object.return_value = {"Body": mock_body, "ContentType": "text/plain"}
    data, ctype = backend.get_object("b1", "a.txt")
    assert data == b"hello"
    assert ctype == "text/plain"

    # WORM AccessDenied on delete -> 403
    mock_client.delete_object.side_effect = _client_error("AccessDenied")
    with pytest.raises(StorageOperationError) as exc_del:
        backend.delete_object("b1", "a.txt")
    assert exc_del.value.status_code == 403

    # Health check healthy & degraded
    mock_client.list_buckets.return_value = {"Buckets": [{"Name": "b1"}]}
    assert backend.health_check()["status"] == "healthy"
    mock_client.list_buckets.side_effect = _client_error("InternalError")
    assert backend.health_check()["status"] == "degraded"

    # Delete non-empty bucket -> 409
    mock_client.delete_bucket.side_effect = _client_error("BucketNotEmpty")
    with pytest.raises(StorageOperationError) as exc_bdel:
        backend.delete_bucket("b1")
    assert exc_bdel.value.status_code == 409


@pytest.mark.asyncio
async def test_enterprise_subscription_and_unfreeze_edge_cases(test_client: AsyncClient) -> None:
    reg = await test_client.post(
        "/api/v1/auth/register",
        json={"email": "boss@ugm.ac.id", "full_name": "Admin Boss", "password": "Password1234!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Subscribe to enterprise-riset (12 TB -> 12 * 90.000 = 1.080.000)
    sub = await test_client.post(
        "/api/v1/billing/subscribe",
        headers=headers,
        json={"plan_code": "enterprise-riset", "tb_quantity": 12},
    )
    assert sub.status_code == 201
    assert sub.json()["amount_idr"] == 1_080_000

    # Create bucket & test get_bucket 200 and 404
    await test_client.post(
        "/api/v1/buckets",
        headers=headers,
        json={"name": "enterprise-ds-01", "quota_gb": 100, "object_lock_enabled": False},
    )
    got = await test_client.get("/api/v1/buckets/enterprise-ds-01", headers=headers)
    assert got.status_code == 200
    missing = await test_client.get("/api/v1/buckets/does-not-exist", headers=headers)
    assert missing.status_code == 404

    # Updating retention on non-WORM bucket returns 400
    bad_ret = await test_client.patch(
        "/api/v1/buckets/enterprise-ds-01/retention",
        headers=headers,
        json={"retention_mode": "GOVERNANCE", "retention_days": 30},
    )
    assert bad_ret.status_code == 400

    # Freeze & unfreeze
    fr = await test_client.post("/api/v1/admin/containment/freeze-bucket/enterprise-ds-01?freeze=true", headers=headers)
    assert fr.status_code == 200
    unfr = await test_client.post("/api/v1/admin/containment/freeze-bucket/enterprise-ds-01?freeze=false", headers=headers)
    assert unfr.status_code == 200
    assert unfr.json()["status"] == "active"

    # List abuse reports
    reports = await test_client.get("/api/v1/compliance/abuse-reports", headers=headers)
    assert reports.status_code == 200
