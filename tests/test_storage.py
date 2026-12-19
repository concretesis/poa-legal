"""Tests for local and R2 storage, immutable raw rules, and manifest sync."""

from __future__ import annotations

import hashlib
import io
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from cmpa.config import Settings
from cmpa.storage import (
    LocalStorage,
    R2Storage,
    get_storage,
    push_manifest,
    raw_storage_key,
    synced_manifest,
)


class FakeClientError(Exception):
    """Minimal S3 ClientError stand-in carrying botocore-like ``response`` dict."""

    def __init__(self, code: str, status_code: int) -> None:
        super().__init__(f"{code} ({status_code})")
        self.response = {
            "Error": {"Code": code},
            "ResponseMetadata": {"HTTPStatusCode": status_code},
        }


class FakeS3Client:
    """In-memory S3-compatible client simulating Cloudflare R2 responses."""

    def __init__(self, *, multipart_keys: set[str] | None = None) -> None:
        self.objects: dict[str, bytes] = {}
        self.multipart_keys = multipart_keys or set()
        self.get_calls: list[str] = []
        self.put_calls: list[str] = []

    def _etag_for(self, key: str, data: bytes) -> str:
        if key in self.multipart_keys:
            return '"deadbeef-2"'
        return f'"{hashlib.md5(data).hexdigest()}"'  # noqa: S324

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        if Key not in self.objects:
            raise FakeClientError("404", 404)
        data = self.objects[Key]
        return {"ETag": self._etag_for(Key, data), "ContentLength": len(data)}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        self.get_calls.append(Key)
        if Key not in self.objects:
            raise FakeClientError("NoSuchKey", 404)
        data = self.objects[Key]
        return {"Body": io.BytesIO(data), "ETag": self._etag_for(Key, data)}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> dict[str, Any]:
        self.put_calls.append(Key)
        self.objects[Key] = Body
        return {"ETag": self._etag_for(Key, Body)}

    def list_objects_v2(
        self,
        *,
        Bucket: str,
        Prefix: str = "",
        ContinuationToken: str | None = None,
    ) -> dict[str, Any]:
        matching = sorted(key for key in self.objects if key.startswith(Prefix))
        page_size = 2
        offset = int(ContinuationToken) if ContinuationToken is not None else 0
        chunk = matching[offset : offset + page_size]
        next_offset = offset + page_size
        is_truncated = next_offset < len(matching)
        return {
            "Contents": [
                {
                    "Key": key,
                    "ETag": self._etag_for(key, self.objects[key]),
                    "Size": len(self.objects[key]),
                }
                for key in chunk
            ],
            "IsTruncated": is_truncated,
            **({"NextContinuationToken": str(next_offset)} if is_truncated else {}),
        }


def _make_r2(client: FakeS3Client | None = None) -> R2Storage:
    return R2Storage(
        account_id="acct-123",
        access_key_id="ak-123",
        secret_access_key="sk-123",
        bucket="cmpa-dados",
        client=client or FakeS3Client(),
    )


def test_raw_storage_key_format() -> None:
    """raw_storage_key builds expected hierarchical key."""
    assert (
        raw_storage_key("vereadores", 2026, "abc123", ".html") == "raw/vereadores/2026/abc123.html"
    )
    assert raw_storage_key("sessoes", 2024, "def456", "pdf") == "raw/sessoes/2024/def456.pdf"


def test_local_storage_crud_and_list(tmp_path: Path) -> None:
    """LocalStorage supports put_bytes, exists, get_bytes, and sorted prefix listing."""
    storage = LocalStorage(tmp_path)
    assert list(storage.list("raw/")) == []

    storage.put_bytes("raw/vereadores/2026/b.html", b"beta")
    storage.put_bytes("raw/vereadores/2026/a.html", b"alpha")
    storage.put_bytes("extracted/vereadores/part-1.parquet", b"parquet")

    assert storage.exists("raw/vereadores/2026/a.html") is True
    assert storage.exists("raw/vereadores/2026/missing.html") is False
    assert storage.get_bytes("raw/vereadores/2026/a.html") == b"alpha"
    assert list(storage.list("raw/")) == [
        "raw/vereadores/2026/a.html",
        "raw/vereadores/2026/b.html",
    ]
    assert list(storage.list("nonexistent/")) == []


def test_local_storage_raw_immutability(tmp_path: Path) -> None:
    """Writing identical raw bytes is idempotent; overwriting with different bytes raises."""
    storage = LocalStorage(tmp_path)
    key = "raw/vereadores/2026/deadbeef.html"

    storage.put_bytes(key, b"original-bytes")
    storage.put_bytes(key, b"original-bytes")  # idempotent

    with pytest.raises(FileExistsError):
        storage.put_bytes(key, b"modified-bytes")

    assert storage.get_bytes(key) == b"original-bytes"


def test_local_storage_blocks_path_traversal(tmp_path: Path) -> None:
    """Keys escaping base_dir are rejected."""
    storage = LocalStorage(tmp_path)

    with pytest.raises(ValueError):
        storage.put_bytes("../outside.txt", b"nope")

    with pytest.raises(ValueError):
        list(storage.list("../outside"))


def test_get_storage_selection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """get_storage builds LocalStorage or validates and builds R2Storage with boto3."""
    local_settings = Settings(_env_file=None, CMPA_STORAGE="local", CMPA_DATA_DIR=str(tmp_path))
    assert isinstance(get_storage(local_settings), LocalStorage)

    incomplete_r2 = Settings(_env_file=None, CMPA_STORAGE="r2")
    with pytest.raises(ValueError, match="R2_ACCOUNT_ID"):
        get_storage(incomplete_r2)

    captured: dict[str, Any] = {}

    class FakeConfig:
        def __init__(self, **kwargs: Any) -> None:
            captured["config_kwargs"] = kwargs

    def fake_boto3_client(service_name: str, **kwargs: Any) -> str:
        captured["service_name"] = service_name
        captured["client_kwargs"] = kwargs
        return "fake-client"

    fake_boto3 = types.SimpleNamespace(client=fake_boto3_client)
    fake_botocore = types.ModuleType("botocore")
    fake_botocore_config = types.SimpleNamespace(Config=FakeConfig)
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setitem(sys.modules, "botocore", fake_botocore)
    monkeypatch.setitem(sys.modules, "botocore.config", fake_botocore_config)

    r2_settings = Settings(
        _env_file=None,
        CMPA_STORAGE="r2",
        R2_ACCOUNT_ID="acct-xyz",
        R2_ACCESS_KEY_ID="key-id",
        R2_SECRET_ACCESS_KEY="secret-key",
        R2_BUCKET="my-bucket",
    )
    storage = get_storage(r2_settings)
    assert isinstance(storage, R2Storage)
    assert storage.bucket == "my-bucket"
    assert captured["service_name"] == "s3"
    assert captured["client_kwargs"]["endpoint_url"] == "https://acct-xyz.r2.cloudflarestorage.com"
    assert captured["client_kwargs"]["region_name"] == "auto"
    assert captured["client_kwargs"]["aws_access_key_id"] == "key-id"
    assert captured["client_kwargs"]["aws_secret_access_key"] == "secret-key"
    assert captured["config_kwargs"]["signature_version"] == "s3v4"
    assert captured["config_kwargs"]["request_checksum_calculation"] == "when_required"


def test_r2_storage_crud_pagination_and_immutability() -> None:
    """R2Storage handles CRUD, paginated listing, missing keys, and raw immutability."""
    raw_multipart_key = "raw/sessoes/2025/multi.pdf"
    client = FakeS3Client(multipart_keys={raw_multipart_key})
    storage = _make_r2(client)

    assert storage.exists("raw/vereadores/2026/a.html") is False
    with pytest.raises(FileNotFoundError):
        storage.get_bytes("raw/vereadores/2026/a.html")

    storage.put_bytes("raw/vereadores/2026/b.html", b"beta")
    storage.put_bytes("raw/vereadores/2026/a.html", b"alpha")
    storage.put_bytes("raw/vereadores/2026/c.html", b"gamma")
    storage.put_bytes("extracted/vereadores/part-1.parquet", b"pq1")

    assert storage.exists("raw/vereadores/2026/a.html") is True
    assert storage.get_bytes("raw/vereadores/2026/a.html") == b"alpha"
    # Multi-page list_objects_v2 (page size = 2 in FakeS3Client)
    assert list(storage.list("raw/")) == [
        "raw/vereadores/2026/a.html",
        "raw/vereadores/2026/b.html",
        "raw/vereadores/2026/c.html",
    ]

    # Fast-path ETag idempotency avoids get_object
    gets_before = len(client.get_calls)
    storage.put_bytes("raw/vereadores/2026/a.html", b"alpha")
    assert len(client.get_calls) == gets_before

    # Multipart ETag falls back to get_bytes comparison
    storage.put_bytes(raw_multipart_key, b"pdf-bytes")
    storage.put_bytes(raw_multipart_key, b"pdf-bytes")
    assert raw_multipart_key in client.get_calls

    with pytest.raises(FileExistsError):
        storage.put_bytes("raw/vereadores/2026/a.html", b"tampered")

    # Non-raw keys (e.g. manifest.duckdb or extracted) can be overwritten
    storage.put_bytes("extracted/vereadores/part-1.parquet", b"pq2")
    assert storage.get_bytes("extracted/vereadores/part-1.parquet") == b"pq2"

    # Non-404 errors propagate
    def broken_head(**kwargs: Any) -> dict[str, Any]:
        raise FakeClientError("AccessDenied", 403)

    client.head_object = broken_head  # type: ignore[method-assign]
    with pytest.raises(FakeClientError):
        storage.exists("raw/vereadores/2026/a.html")


def test_r2_storage_sync_and_manifest_lifecycle(tmp_path: Path) -> None:
    """R2Storage pulls/pushes files, syncs prefixes skipping matching MD5, and syncs manifest."""
    client = FakeS3Client()
    storage = _make_r2(client)

    storage.put_bytes("extracted/vereadores/part-1.parquet", b"one")
    storage.put_bytes("extracted/sessoes/part-2.parquet", b"two")
    storage.put_bytes("extracted/dir-marker/", b"")

    downloaded = storage.sync_prefix_to_local("extracted/", tmp_path)
    assert downloaded == 2
    assert (tmp_path / "extracted/vereadores/part-1.parquet").read_bytes() == b"one"
    assert (tmp_path / "extracted/sessoes/part-2.parquet").read_bytes() == b"two"

    # Second sync skips identical files
    gets_before = len(client.get_calls)
    assert storage.sync_prefix_to_local("extracted/", tmp_path) == 0
    assert len(client.get_calls) == gets_before

    # pull_file returns False when absent
    assert storage.pull_file("missing.bin", tmp_path / "missing.bin") is False

    # synced_manifest creates manifest locally on first run and pushes to R2 on exit
    data_dir = tmp_path / "run_data"
    with synced_manifest(storage, data_dir) as manifest:
        manifest.record_download(
            source="vereadores",
            url="https://example.org/v",
            sha256="abc",
            content_hash="abc",
            storage_key="raw/vereadores/2026/abc.html",
            content_type="text/html",
            size_bytes=5,
            http_status=200,
        )

    assert storage.exists("manifest.duckdb") is True

    # New workspace pulls existing manifest from R2
    fresh_dir = tmp_path / "fresh_data"
    with synced_manifest(storage, fresh_dir) as manifest2:
        assert manifest2.count_by_source("vereadores") == 1


def _record(manifest: object, url: str) -> None:
    manifest.record_download(  # type: ignore[attr-defined]
        source="vereadores",
        url=url,
        sha256=url[-3:],
        content_hash=url[-3:],
        storage_key=f"raw/vereadores/2026/{url[-3:]}.html",
        content_type="text/html",
        size_bytes=5,
        http_status=200,
    )


def test_synced_manifest_pushes_even_when_block_raises(tmp_path: Path) -> None:
    """An interrupted run (error, Ctrl-C, timeout) still uploads what it recorded."""
    storage = _make_r2(FakeS3Client())

    with pytest.raises(KeyboardInterrupt), synced_manifest(storage, tmp_path / "run") as manifest:
        _record(manifest, "https://example.org/aaa")
        raise KeyboardInterrupt

    with synced_manifest(storage, tmp_path / "fresh") as fresh:
        assert fresh.count_by_source("vereadores") == 1


def test_push_manifest_uploads_checkpoint_mid_run(tmp_path: Path) -> None:
    """push_manifest makes progress visible in R2 before the run finishes."""
    storage = _make_r2(FakeS3Client())

    with synced_manifest(storage, tmp_path / "run") as manifest:
        _record(manifest, "https://example.org/bbb")
        push_manifest(storage, manifest)

        checkpoint_dir = tmp_path / "checkpoint"
        assert storage.pull_file("manifest.duckdb", checkpoint_dir / "manifest.duckdb")
        from cmpa.manifest import Manifest

        with Manifest(checkpoint_dir / "manifest.duckdb") as snapshot:
            assert snapshot.count_by_source("vereadores") == 1


def test_push_manifest_is_noop_for_local_storage(tmp_path: Path) -> None:
    """Local runs keep the manifest on disk only."""
    storage = LocalStorage(tmp_path)
    with synced_manifest(storage, tmp_path) as manifest:
        _record(manifest, "https://example.org/ccc")
        push_manifest(storage, manifest)
    assert storage.exists("manifest.duckdb")  # the local file itself, written by DuckDB
