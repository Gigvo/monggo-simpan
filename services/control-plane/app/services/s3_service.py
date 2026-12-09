"""S3 Storage Backend abstraction (MinIO EC:4 + In-Memory test backend)."""

import hashlib
import os
import subprocess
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
    """Abstract interface for S3-compatible object and IAM operations."""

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

    def get_object_size(self, bucket_name: str, key: str) -> int | None: ...

    def put_object(
        self,
        bucket_name: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StoredObjectInfo: ...

    def get_object(self, bucket_name: str, key: str) -> tuple[bytes, str]: ...

    def delete_object(self, bucket_name: str, key: str) -> int: ...

    def create_access_key(self, access_key: str, secret_key: str, policy_scope: str) -> None: ...

    def revoke_access_key(self, access_key: str) -> None: ...

    def health_check(self) -> dict[str, object]: ...


class InMemoryStorageBackend:
    """Deterministic in-memory S3 backend enforcing Object Lock WORM and IAM state."""

    def __init__(self) -> None:
        self._buckets: dict[str, dict[str, object]] = {}
        self._objects: dict[str, dict[str, dict[str, object]]] = {}
        self._keys: dict[str, dict[str, object]] = {}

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

    def get_object_size(self, bucket_name: str, key: str) -> int | None:
        meta = self._objects.get(bucket_name, {}).get(key)
        return int(meta["size_bytes"]) if meta else None  # type: ignore[arg-type]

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

    def delete_object(self, bucket_name: str, key: str) -> int:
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
        removed_size = int(meta["size_bytes"])  # type: ignore[arg-type]
        del objs[key]
        return removed_size

    def create_access_key(self, access_key: str, secret_key: str, policy_scope: str) -> None:
        self._keys[access_key] = {"scope": policy_scope, "revoked": False}

    def revoke_access_key(self, access_key: str) -> None:
        if access_key in self._keys:
            self._keys[access_key]["revoked"] = True

    def health_check(self) -> dict[str, object]:
        return {
            "backend": "memory",
            "status": "healthy",
            "buckets_count": len(self._buckets),
        }


class MinIOStorageBackend:
    """Live boto3 S3 client + mc admin service-account bridge for MinIO Distributed EC:4."""

    def __init__(self) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_internal_endpoint,
            aws_access_key_id=settings.minio_root_user,
            aws_secret_access_key=settings.minio_root_password,
            verify=settings.s3_verify_ssl,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def _run_mc(self, args: list[str]) -> None:
        scheme_rest = settings.s3_internal_endpoint.split("://", 1)
        scheme = scheme_rest[0] if len(scheme_rest) == 2 else "http"
        host = scheme_rest[-1].rstrip("/")
        mc_env = {**os.environ, "MC_HOST_skjs3": f"{scheme}://{settings.minio_root_user}:{settings.minio_root_password}@{host}"}
        try:
            subprocess.run(["mc", "--config-dir", "/tmp/.mc", *args], env=mc_env, check=True, capture_output=True, text=True, timeout=15)
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or exc.stdout or str(exc)).strip()
            raise StorageOperationError(f"Gagal sinkronisasi IAM MinIO: {detail}", status_code=502) from exc
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise StorageOperationError(f"Gagal sinkronisasi IAM MinIO: {exc}", status_code=502) from exc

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

    def get_object_size(self, bucket_name: str, key: str) -> int | None:
        try:
            head = self._client.head_object(Bucket=bucket_name, Key=key)
            return int(head.get("ContentLength", 0))
        except ClientError:
            return None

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
            err = exc.response.get("Error", {})
            code = err.get("Code", "")
            msg = err.get("Message", "")
            status_code = 403 if (code == "AccessDenied" or (code == "InvalidRequest" and "WORM" in msg)) else 502
            raise StorageOperationError(f"Gagal mengunggah objek ({code}): {exc}", status_code=status_code) from exc

    def get_object(self, bucket_name: str, key: str) -> tuple[bytes, str]:
        try:
            resp = self._client.get_object(Bucket=bucket_name, Key=key)
            return resp["Body"].read(), resp.get("ContentType", "application/octet-stream")
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            status_code = 404 if code in {"NoSuchKey", "NoSuchBucket"} else 502
            raise StorageOperationError(f"Gagal mengunduh objek ({code}): {exc}", status_code=status_code) from exc

    def delete_object(self, bucket_name: str, key: str) -> int:
        size = 0
        delete_kwargs: dict[str, str] = {"Bucket": bucket_name, "Key": key}
        try:
            head = self._client.head_object(Bucket=bucket_name, Key=key)
            size = int(head.get("ContentLength", 0))
            if head.get("VersionId"):
                delete_kwargs["VersionId"] = head["VersionId"]
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"404", "NoSuchKey", "NotFound"}:
                raise StorageOperationError(f"Objek '{key}' tidak ditemukan.", status_code=404) from exc

        try:
            self._client.delete_object(**delete_kwargs)
            return size
        except ClientError as exc:
            err = exc.response.get("Error", {})
            code = err.get("Code", "")
            msg = err.get("Message", "")
            status_code = 403 if (code == "AccessDenied" or (code == "InvalidRequest" and "WORM" in msg)) else 502
            raise StorageOperationError(f"Penghapusan objek ditolak ({code}): {exc}", status_code=status_code) from exc

    def create_access_key(self, access_key: str, secret_key: str, policy_scope: str) -> None:
        self._run_mc(["admin", "user", "svcacct", "add", "skjs3", settings.minio_root_user, "--access-key", access_key, "--secret-key", secret_key, "--name", policy_scope])

    def revoke_access_key(self, access_key: str) -> None:
        self._run_mc(["admin", "user", "svcacct", "disable", "skjs3", access_key])

    def health_check(self) -> dict[str, object]:
        try:
            resp = self._client.list_buckets()
            return {"backend": "minio", "status": "healthy", "buckets_count": len(resp.get("Buckets", []))}
        except ClientError as exc:
            return {"backend": "minio", "status": "degraded", "error": str(exc)}


_memory_singleton = InMemoryStorageBackend()
_minio_singleton: MinIOStorageBackend | None = None


def get_storage_backend() -> StorageBackend:
    """Factory returning a cached configured storage backend."""
    global _minio_singleton
    if settings.storage_backend.lower() == "minio":
        if _minio_singleton is None:
            _minio_singleton = MinIOStorageBackend()
        return _minio_singleton
    return _memory_singleton
