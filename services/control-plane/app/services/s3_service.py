"""S3 Storage Backend abstraction (MinIO EC:4 + In-Memory test backend)."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.config import settings


class StorageOperationError(Exception):
    """Domain exception for S3 backend errors."""

    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class StoredObjectInfo:
    key: str
    size_bytes: int
    etag: str
    last_modified: str
    retention_until: str | None = None
    worm_locked: bool = False


class StorageBackend(Protocol):
    """Abstract interface for S3-compatible object operations."""

    def create_bucket(
        self,
        bucket_name: str,
        object_lock_enabled: bool,
        retention_mode: str,
        retention_days: int,
    ) -> None: ...

    def update_bucket_retention(self, bucket_name: str, retention_mode: str, retention_days: int) -> None: ...

    def delete_bucket(self, bucket_name: str) -> None: ...

    def list_objects(self, bucket_name: str) -> list[StoredObjectInfo]: ...

    def put_object(self, bucket_name: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> StoredObjectInfo: ...

    def get_object(self, bucket_name: str, key: str) -> tuple[bytes, str]: ...

    def delete_object(self, bucket_name: str, key: str) -> None: ...

    def health_check(self) -> dict[str, object]: ...


class InMemoryStorageBackend:
    """Deterministic in-memory S3 backend enforcing Object Lock WORM semantics."""

    def __init__(self) -> None:
        self._buckets: dict[str, dict[str, object]] = {}
        self._objects: dict[str, dict[str, dict[str, object]]] = {}

    def create_bucket(
        self,
        bucket_name: str,
        object_lock_enabled: bool,
        retention_mode: str,
        retention_days: int,
    ) -> None:
        if bucket_name in self._buckets:
            raise StorageOperationError(f"Bucket '{bucket_name}' sudah ada.", status_code=409)
        self._buckets[bucket_name] = {
            "object_lock_enabled": object_lock_enabled,
            "retention_mode": retention_mode,
            "retention_days": retention_days,
        }
        self._objects[bucket_name] = {}

    def update_bucket_retention(self, bucket_name: str, retention_mode: str, retention_days: int) -> None:
        bucket = self._buckets.get(bucket_name)
        if not bucket:
            raise StorageOperationError(f"Bucket '{bucket_name}' tidak ditemukan.", status_code=404)
        self._buckets[bucket_name] = {
            **bucket,
            "retention_mode": retention_mode,
            "retention_days": retention_days,
        }

    def delete_bucket(self, bucket_name: str) -> None:
        if bucket_name not in self._buckets:
            return
        if self._objects.get(bucket_name):
            raise StorageOperationError("Bucket tidak kosong; hapus objek terlebih dahulu.", status_code=409)
        del self._buckets[bucket_name]
        del self._objects[bucket_name]

    def list_objects(self, bucket_name: str) -> list[StoredObjectInfo]:
        objs = self._objects.get(bucket_name)
        if objs is None:
            raise StorageOperationError(f"Bucket '{bucket_name}' tidak ditemukan.", status_code=404)
        now = datetime.now(UTC)
        items: list[StoredObjectInfo] = []
        for key, meta in sorted(objs.items()):
            retain_dt: datetime | None = meta.get("retain_until_dt")  # type: ignore[assignment]
            locked = retain_dt is not None and retain_dt > now
            items.append(
                StoredObjectInfo(
                    key=key,
                    size_bytes=int(meta["size_bytes"]),  # type: ignore[arg-type]
                    etag=str(meta["etag"]),
                    last_modified=str(meta["last_modified"]),
                    retention_until=retain_dt.isoformat() if retain_dt else None,
                    worm_locked=locked,
                )
            )
        return items

    def put_object(
        self,
        bucket_name: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StoredObjectInfo:
        bucket = self._buckets.get(bucket_name)
        if not bucket:
            raise StorageOperationError(f"Bucket '{bucket_name}' tidak ditemukan.", status_code=404)

        existing = self._objects[bucket_name].get(key)
        now = datetime.now(UTC)
        if existing:
            retain_dt: datetime | None = existing.get("retain_until_dt")  # type: ignore[assignment]
            if retain_dt is not None and retain_dt > now:
                raise StorageOperationError(
                    "Access Denied: Objek dilindungi Object Lock (WORM) dan tidak dapat ditimpa sebelum masa retensi berakhir.",
                    status_code=403,
                )

        retain_until: datetime | None = None
        if bucket["object_lock_enabled"]:
            retain_until = now + timedelta(days=int(bucket["retention_days"]))  # type: ignore[arg-type]

        etag = hashlib.md5(data, usedforsecurity=False).hexdigest()
        last_mod = now.isoformat()
        self._objects[bucket_name][key] = {
            "data": data,
            "content_type": content_type,
            "size_bytes": len(data),
            "etag": etag,
            "last_modified": last_mod,
            "retain_until_dt": retain_until,
        }
        return StoredObjectInfo(
            key=key,
            size_bytes=len(data),
            etag=etag,
            last_modified=last_mod,
            retention_until=retain_until.isoformat() if retain_until else None,
            worm_locked=retain_until is not None,
        )

    def get_object(self, bucket_name: str, key: str) -> tuple[bytes, str]:
        objs = self._objects.get(bucket_name)
        if objs is None or key not in objs:
            raise StorageOperationError(f"Objek '{key}' tidak ditemukan pada bucket '{bucket_name}'.", status_code=404)
        meta = objs[key]
        return bytes(meta["data"]), str(meta["content_type"])  # type: ignore[arg-type]

    def delete_object(self, bucket_name: str, key: str) -> None:
        objs = self._objects.get(bucket_name)
        if objs is None or key not in objs:
            raise StorageOperationError(f"Objek '{key}' tidak ditemukan.", status_code=404)
        meta = objs[key]
        retain_dt: datetime | None = meta.get("retain_until_dt")  # type: ignore[assignment]
        if retain_dt is not None and retain_dt > datetime.now(UTC):
            raise StorageOperationError(
                "Access Denied (HTTP 403): Penghapusan ditolak oleh kebijakan Object Lock (WORM).",
                status_code=403,
            )
        del objs[key]

    def health_check(self) -> dict[str, object]:
        return {
            "backend": "memory",
            "status": "healthy",
            "buckets_count": len(self._buckets),
        }


class MinIOStorageBackend:
    """Live boto3 S3 client communicating with MinIO Distributed EC:4."""

    def __init__(self) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_internal_endpoint,
            aws_access_key_id=settings.minio_root_user,
            aws_secret_access_key=settings.minio_root_password,
            verify=settings.s3_verify_ssl,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def create_bucket(
        self,
        bucket_name: str,
        object_lock_enabled: bool,
        retention_mode: str,
        retention_days: int,
    ) -> None:
        try:
            self._client.create_bucket(
                Bucket=bucket_name,
                ObjectLockEnabledForBucket=object_lock_enabled,
            )
            if object_lock_enabled:
                self.update_bucket_retention(bucket_name, retention_mode, retention_days)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            status_code = 409 if code in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"} else 502
            raise StorageOperationError(f"MinIO error ({code}): {exc}", status_code=status_code) from exc

    def update_bucket_retention(self, bucket_name: str, retention_mode: str, retention_days: int) -> None:
        try:
            self._client.put_object_lock_configuration(
                Bucket=bucket_name,
                ObjectLockConfiguration={
                    "ObjectLockEnabled": "Enabled",
                    "Rule": {"DefaultRetention": {"Mode": retention_mode, "Days": retention_days}},
                },
            )
        except ClientError as exc:
            raise StorageOperationError(f"Gagal memperbarui retensi WORM: {exc}", status_code=502) from exc

    def delete_bucket(self, bucket_name: str) -> None:
        try:
            self._client.delete_bucket(Bucket=bucket_name)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            status_code = 409 if code == "BucketNotEmpty" else 502
            raise StorageOperationError(f"Gagal menghapus bucket: {exc}", status_code=status_code) from exc

    def list_objects(self, bucket_name: str) -> list[StoredObjectInfo]:
        try:
            resp = self._client.list_objects_v2(Bucket=bucket_name)
        except ClientError as exc:
            raise StorageOperationError(f"Gagal membaca isi bucket: {exc}", status_code=502) from exc
        items: list[StoredObjectInfo] = []
        for obj in resp.get("Contents", []):
            items.append(
                StoredObjectInfo(
                    key=obj["Key"],
                    size_bytes=obj["Size"],
                    etag=obj["ETag"].strip('"'),
                    last_modified=obj["LastModified"].isoformat(),
                )
            )
        return items

    def put_object(
        self,
        bucket_name: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StoredObjectInfo:
        try:
            resp = self._client.put_object(Bucket=bucket_name, Key=key, Body=data, ContentType=content_type)
            return StoredObjectInfo(
                key=key,
                size_bytes=len(data),
                etag=resp.get("ETag", "").strip('"'),
                last_modified=datetime.now(UTC).isoformat(),
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            status_code = 403 if code == "AccessDenied" else 502
            raise StorageOperationError(f"Gagal mengunggah objek ({code}): {exc}", status_code=status_code) from exc

    def get_object(self, bucket_name: str, key: str) -> tuple[bytes, str]:
        try:
            resp = self._client.get_object(Bucket=bucket_name, Key=key)
            return resp["Body"].read(), resp.get("ContentType", "application/octet-stream")
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            status_code = 404 if code in {"NoSuchKey", "NoSuchBucket"} else 502
            raise StorageOperationError(f"Gagal mengunduh objek ({code}): {exc}", status_code=status_code) from exc

    def delete_object(self, bucket_name: str, key: str) -> None:
        try:
            self._client.delete_object(Bucket=bucket_name, Key=key)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            status_code = 403 if code == "AccessDenied" else 502
            raise StorageOperationError(f"Penghapusan objek ditolak ({code}): {exc}", status_code=status_code) from exc

    def health_check(self) -> dict[str, object]:
        try:
            resp = self._client.list_buckets()
            return {"backend": "minio", "status": "healthy", "buckets_count": len(resp.get("Buckets", []))}
        except ClientError as exc:
            return {"backend": "minio", "status": "degraded", "error": str(exc)}


_memory_singleton = InMemoryStorageBackend()


def get_storage_backend() -> StorageBackend:
    """Factory returning configured storage backend."""
    if settings.storage_backend.lower() == "minio":
        return MinIOStorageBackend()
    return _memory_singleton
