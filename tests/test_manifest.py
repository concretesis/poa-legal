"""Tests for the DuckDB manifest tracking ingestion and extraction."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from cmpa.manifest import Manifest, compute_content_hash, compute_sha256


def test_compute_content_hash_ignores_rails_csrf_in_html() -> None:
    """Normalized HTML hash ignores rotating Rails CSRF tokens while raw SHA-256 differs."""
    html_a = (
        b'<html><head><meta name="csrf-token" content="tokA==" /></head>'
        b'<body><input name="authenticity_token" value="formA" /><p>Hello</p></body></html>'
    )
    html_b = (
        b'<html><head><meta name="csrf-token" content="tokB==" /></head>'
        b'<body><input name="authenticity_token" value="formB" /><p>Hello</p></body></html>'
    )

    assert compute_sha256(html_a) != compute_sha256(html_b)
    assert compute_content_hash(html_a, "text/html; charset=utf-8") == compute_content_hash(
        html_b, "text/html; charset=utf-8"
    )
    assert compute_content_hash(html_a, "application/pdf") != compute_content_hash(
        html_b, "application/pdf"
    )


def test_compute_content_hash_ignores_assiduidade_generated_timestamp() -> None:
    """Normalized HTML hash ignores the volatile '(gerado em ...)' report timestamp."""
    html_a = (
        b"<html><body><div class='titulo_votacao'>"
        b"<a href='#'>Relat\xc3\xb3rio de Comparecimento (gerado em 17/12/2026 15h14min23s)</a>"
        b"</div></body></html>"
    )
    html_b = (
        b"<html><body><div class='titulo_votacao'>"
        b"<a href='#'>Relat\xc3\xb3rio de Comparecimento (gerado em 18/12/2026 09h01min05s)</a>"
        b"</div></body></html>"
    )

    assert compute_sha256(html_a) != compute_sha256(html_b)
    assert compute_content_hash(html_a, "text/html; charset=utf-8") == compute_content_hash(
        html_b, "text/html; charset=utf-8"
    )


def test_manifest_incremental_and_extraction_lifecycle(tmp_path: Path) -> None:
    """Manifest detects unchanged downloads and tracks parser versions and errors."""
    db_path = tmp_path / "manifest.duckdb"
    t0 = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
    t1 = t0 + timedelta(hours=1)

    with Manifest(db_path) as manifest:
        assert manifest.has_successful_url("vereadores", "https://example.org/v") is False

        created = manifest.record_download(
            source="vereadores",
            url="https://example.org/v",
            sha256="sha1",
            content_hash="chash1",
            storage_key="raw/vereadores/2026/sha1.html",
            content_type="text/html",
            size_bytes=100,
            http_status=200,
            downloaded_at=t0,
        )
        assert created is True
        assert manifest.has_successful_url("vereadores", "https://example.org/v") is True

        # Same normalized content_hash (e.g. rotated CSRF token) does not create a new row
        created_again = manifest.record_download(
            source="vereadores",
            url="https://example.org/v",
            sha256="sha2",
            content_hash="chash1",
            storage_key="raw/vereadores/2026/sha2.html",
            content_type="text/html",
            size_bytes=100,
            http_status=200,
            downloaded_at=t1,
        )
        assert created_again is False
        assert manifest.count_by_source("vereadores") == 1
        latest = manifest.get_latest("vereadores", "https://example.org/v")
        assert latest is not None
        assert latest.last_checked_at == t1

        # Pending extraction before marking
        pending = manifest.list_pending_extraction("vereadores", "1.0.0")
        assert len(pending) == 1

        # Mark error keeps it pending
        manifest.mark_extract_error(
            source="vereadores",
            url="https://example.org/v",
            sha256="sha1",
            error="boom",
            extracted_at=t1,
        )
        assert len(manifest.list_pending_extraction("vereadores", "1.0.0")) == 1

        # Mark extracted clears error and completes version 1.0.0
        manifest.mark_extracted(
            source="vereadores",
            url="https://example.org/v",
            sha256="sha1",
            parser_version="1.0.0",
            extracted_at=t1,
        )
        assert manifest.list_pending_extraction("vereadores", "1.0.0") == []
        assert len(manifest.list_pending_extraction("vereadores", "1.1.0")) == 1
        assert len(manifest.list_pending_extraction("vereadores", "1.0.0", reprocess=True)) == 1


def test_list_successful_urls_filters_by_source_and_http_200(tmp_path: Path) -> None:
    """list_successful_urls returns only HTTP 200 URLs for the requested source."""
    db_path = tmp_path / "manifest.duckdb"
    t0 = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)

    with Manifest(db_path) as manifest:
        manifest.record_download(
            source="sessoes_ata",
            url="https://example.org/ok1.pdf",
            sha256="s1",
            content_hash="s1",
            storage_key="raw/sessoes/2026/s1.pdf",
            content_type="application/pdf",
            size_bytes=10,
            http_status=200,
            downloaded_at=t0,
        )
        manifest.record_download(
            source="sessoes_ata",
            url="https://example.org/err.pdf",
            sha256="s2",
            content_hash="s2",
            storage_key="raw/sessoes/2026/s2.pdf",
            content_type="application/pdf",
            size_bytes=10,
            http_status=404,
            downloaded_at=t0,
        )
        manifest.record_download(
            source="vereadores",
            url="https://example.org/other.html",
            sha256="s3",
            content_hash="s3",
            storage_key="raw/vereadores/2026/s3.html",
            content_type="text/html",
            size_bytes=10,
            http_status=200,
            downloaded_at=t0,
        )

        assert manifest.list_successful_urls("sessoes_ata") == {"https://example.org/ok1.pdf"}
        assert manifest.list_successful_urls("vereadores") == {"https://example.org/other.html"}
