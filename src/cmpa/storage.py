"""Storage abstraction for raw and extracted pipeline artifacts."""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Protocol

from cmpa.config import Settings
from cmpa.manifest import Manifest

_S3_NOT_FOUND_CODES = frozenset({"404", "NoSuchKey", "NotFound"})
_MANIFEST_KEY = "manifest.duckdb"


class Storage(Protocol):
    """Unified storage interface for local filesystem and Cloudflare R2."""

    def exists(self, key: str) -> bool:
        """Return whether an object exists at the given storage key."""
        ...

    def put_bytes(self, key: str, data: bytes) -> None:
        """Persist raw bytes under the given storage key."""
        ...

    def get_bytes(self, key: str) -> bytes:
        """Read raw bytes from the given storage key."""
        ...

    def list(self, prefix: str) -> Iterator[str]:
        """Yield storage keys matching the given prefix."""
        ...


def raw_storage_key(source: str, year: int, sha256: str, ext: str) -> str:
    """Build the immutable content-addressed storage key for a raw artifact."""
    clean_ext = ext.lstrip(".")
    return f"raw/{source}/{year}/{sha256}.{clean_ext}"


def _normalize_storage_key(key: str, *, allow_empty: bool = False) -> str:
    clean_key = key.lstrip("/")
    if not clean_key:
        if allow_empty:
            return ""
        raise ValueError("Storage key must not be empty.")
    parts = [part for part in clean_key.split("/") if part]
    if ".." in parts:
        raise ValueError(f"Storage key must not contain '..': {key}")
    return clean_key


def _is_s3_not_found(exc: Exception) -> bool:
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    error = response.get("Error")
    if isinstance(error, dict) and str(error.get("Code", "")) in _S3_NOT_FOUND_CODES:
        return True
    metadata = response.get("ResponseMetadata")
    return isinstance(metadata, dict) and metadata.get("HTTPStatusCode") == 404


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def _md5_hex(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()  # noqa: S324 - used solely for S3 ETag comparison


def _is_single_part_etag(etag: str | None) -> bool:
    return bool(etag) and "-" not in etag and len(etag) == 32


class LocalStorage:
    """Local filesystem storage rooted at a configured data directory."""

    def __init__(self, base_dir: Path) -> None:
        """Initialize local storage under ``base_dir``."""
        self.base_dir = base_dir.resolve()

    def _normalize_key(self, key: str) -> str:
        return _normalize_storage_key(key)

    def _resolve(self, key: str) -> tuple[str, Path]:
        clean_key = self._normalize_key(key)
        resolved = (self.base_dir / clean_key).resolve()
        if not resolved.is_relative_to(self.base_dir):
            raise ValueError(f"Storage key escapes base directory: {key}")
        return clean_key, resolved

    def exists(self, key: str) -> bool:
        """Return whether a file exists at ``key``."""
        _, path = self._resolve(key)
        return path.is_file()

    def put_bytes(self, key: str, data: bytes) -> None:
        """Atomically write bytes to ``key``, enforcing immutability under ``raw/``."""
        clean_key, path = self._resolve(key)
        if clean_key.startswith("raw/") and path.is_file():
            if path.read_bytes() == data:
                return
            raise FileExistsError(f"Refusing to overwrite immutable raw key: {key}")

        _write_bytes_atomic(path, data)

    def get_bytes(self, key: str) -> bytes:
        """Read and return raw bytes stored under ``key``."""
        _, path = self._resolve(key)
        return path.read_bytes()

    def list(self, prefix: str = "") -> Iterator[str]:
        """Yield sorted POSIX keys under ``self.base_dir`` starting with ``prefix``."""
        if not self.base_dir.exists():
            return

        clean_prefix = _normalize_storage_key(prefix, allow_empty=True)
        if clean_prefix:
            candidate = (self.base_dir / clean_prefix).resolve()
            if not candidate.is_relative_to(self.base_dir):
                raise ValueError(f"Storage prefix escapes base directory: {prefix}")
            search_root = candidate if candidate.is_dir() else candidate.parent
        else:
            search_root = self.base_dir

        if not search_root.exists():
            return

        keys: list[str] = []
        for file_path in search_root.rglob("*"):
            if not file_path.is_file():
                continue
            rel_posix = file_path.relative_to(self.base_dir).as_posix()
            if rel_posix.startswith(clean_prefix):
                keys.append(rel_posix)

        yield from sorted(keys)


class R2Storage:
    """Cloudflare R2 (S3-compatible) storage backend via ``boto3``."""

    def __init__(
        self,
        *,
        account_id: str,
        access_key_id: str,
        secret_access_key: str,
        bucket: str,
        client: Any | None = None,
    ) -> None:
        """Initialize an S3-compatible R2 storage client."""
        if not bucket.strip():
            raise ValueError("R2_BUCKET must not be empty.")

        self.bucket = bucket.strip()
        self.account_id = account_id.strip()

        if client is not None:
            self._client = client
            return

        missing = [
            name
            for name, val in (
                ("R2_ACCOUNT_ID", account_id),
                ("R2_ACCESS_KEY_ID", access_key_id),
                ("R2_SECRET_ACCESS_KEY", secret_access_key),
            )
            if not val.strip()
        ]
        if missing:
            raise ValueError(f"Missing required R2 environment variables: {', '.join(missing)}")

        try:
            import boto3
            from botocore.config import Config
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is required for R2Storage; install with 'uv sync --extra r2'"
            ) from exc

        try:
            boto_config = Config(
                signature_version="s3v4",
                max_pool_connections=20,
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            )
        except TypeError:
            boto_config = Config(signature_version="s3v4", max_pool_connections=20)

        self._client = boto3.client(
            "s3",
            endpoint_url=f"https://{self.account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key_id.strip(),
            aws_secret_access_key=secret_access_key.strip(),
            region_name="auto",
            config=boto_config,
        )

    def exists(self, key: str) -> bool:
        """Return whether an object exists at ``key`` in R2."""
        clean_key = _normalize_storage_key(key)
        try:
            self._client.head_object(Bucket=self.bucket, Key=clean_key)
        except Exception as exc:
            if _is_s3_not_found(exc):
                return False
            raise
        return True

    def get_bytes(self, key: str) -> bytes:
        """Download and return raw bytes stored under ``key``."""
        clean_key = _normalize_storage_key(key)
        try:
            response = self._client.get_object(Bucket=self.bucket, Key=clean_key)
        except Exception as exc:
            if _is_s3_not_found(exc):
                raise FileNotFoundError(key) from exc
            raise
        body = response["Body"]
        return bytes(body.read())

    def put_bytes(self, key: str, data: bytes) -> None:
        """Upload bytes to ``key``, enforcing immutability under ``raw/``."""
        clean_key = _normalize_storage_key(key)
        if clean_key.startswith("raw/"):
            head: dict[str, Any] | None = None
            try:
                head = self._client.head_object(Bucket=self.bucket, Key=clean_key)
            except Exception as exc:
                if not _is_s3_not_found(exc):
                    raise

            if head is not None:
                raw_etag = head.get("ETag")
                etag = raw_etag.strip('"') if isinstance(raw_etag, str) else None
                if _is_single_part_etag(etag) and etag == _md5_hex(data):
                    return
                if self.get_bytes(clean_key) == data:
                    return
                raise FileExistsError(f"Refusing to overwrite immutable raw key: {key}")

        self._client.put_object(Bucket=self.bucket, Key=clean_key, Body=data)

    def list_objects(self, prefix: str = "") -> list[tuple[str, str | None, int]]:
        """List ``(key, etag, size)`` tuples under ``prefix``, sorted by key."""
        clean_prefix = _normalize_storage_key(prefix, allow_empty=True)
        objects: list[tuple[str, str | None, int]] = []
        continuation_token: str | None = None

        while True:
            kwargs: dict[str, Any] = {"Bucket": self.bucket, "Prefix": clean_prefix}
            if continuation_token is not None:
                kwargs["ContinuationToken"] = continuation_token
            response = self._client.list_objects_v2(**kwargs)
            for item in response.get("Contents", []):
                obj_key = str(item["Key"])
                raw_etag = item.get("ETag")
                etag = raw_etag.strip('"') if isinstance(raw_etag, str) else None
                size = int(item.get("Size", 0))
                objects.append((obj_key, etag, size))
            if not response.get("IsTruncated"):
                break
            continuation_token = response.get("NextContinuationToken")
            if not continuation_token:
                break

        objects.sort(key=lambda row: row[0])
        return objects

    def list(self, prefix: str = "") -> Iterator[str]:
        """Yield sorted keys in R2 starting with ``prefix``."""
        for obj_key, _, _ in self.list_objects(prefix):
            yield obj_key

    def pull_file(self, key: str, dest: Path) -> bool:
        """Download ``key`` from R2 to ``dest`` atomically, returning ``False`` if missing."""
        try:
            data = self.get_bytes(key)
        except FileNotFoundError:
            return False
        _write_bytes_atomic(dest, data)
        return True

    def push_file(self, src: Path, key: str) -> None:
        """Upload local file ``src`` to ``key`` in R2."""
        self.put_bytes(key, src.read_bytes())

    def sync_prefix_to_local(
        self,
        prefix: str,
        base_dir: Path,
        *,
        max_workers: int = 16,
    ) -> int:
        """Mirror all objects under ``prefix`` from R2 into ``base_dir``, skipping matches."""
        resolved_base = base_dir.resolve()
        to_download: list[tuple[str, Path]] = []

        for obj_key, etag, size in self.list_objects(prefix):
            if obj_key.endswith("/"):
                continue
            clean_key = _normalize_storage_key(obj_key)
            dest = (resolved_base / clean_key).resolve()
            if not dest.is_relative_to(resolved_base):
                raise ValueError(f"Storage key escapes base directory: {obj_key}")
            if dest.is_file():
                if _is_single_part_etag(etag):
                    if _md5_hex(dest.read_bytes()) == etag:
                        continue
                elif dest.stat().st_size == size:
                    continue
            to_download.append((clean_key, dest))

        if not to_download:
            return 0

        def _download_one(item: tuple[str, Path]) -> None:
            obj_key, dest = item
            data = self.get_bytes(obj_key)
            _write_bytes_atomic(dest, data)

        worker_count = max(1, min(max_workers, len(to_download)))
        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            list(pool.map(_download_one, to_download))

        return len(to_download)


def get_storage(settings: Settings) -> Storage:
    """Instantiate the configured storage backend from application settings."""
    if settings.storage == "local":
        return LocalStorage(settings.data_dir)
    if settings.storage == "r2":
        return R2Storage(
            account_id=settings.r2_account_id,
            access_key_id=settings.r2_access_key_id,
            secret_access_key=settings.r2_secret_access_key,
            bucket=settings.r2_bucket,
        )
    raise ValueError(f"Unsupported storage backend: {settings.storage}")


@contextmanager
def synced_manifest(storage: Storage, data_dir: Path) -> Iterator[Manifest]:
    """Open ``manifest.duckdb``, syncing with R2 before and after when using ``R2Storage``."""
    manifest_path = data_dir / _MANIFEST_KEY
    if isinstance(storage, R2Storage) and storage.pull_file(_MANIFEST_KEY, manifest_path):
        wal_path = data_dir / f"{_MANIFEST_KEY}.wal"
        if wal_path.exists():
            wal_path.unlink()

    try:
        with Manifest(manifest_path) as manifest:
            yield manifest
    finally:
        # Runs on errors, Ctrl-C and SIGTERM too, so an interrupted run keeps its progress.
        if isinstance(storage, R2Storage) and manifest_path.is_file():
            storage.push_file(manifest_path, _MANIFEST_KEY)


def push_manifest(storage: Storage, manifest: Manifest) -> None:
    """Upload a checkpoint of an open manifest to R2; no-op for local storage."""
    if not isinstance(storage, R2Storage):
        return
    manifest.checkpoint()
    storage.push_file(manifest.db_path, _MANIFEST_KEY)
