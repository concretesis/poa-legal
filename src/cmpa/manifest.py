"""DuckDB manifest tracking downloaded and extracted raw artifacts."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType

import duckdb

_CSRF_META_RE = re.compile(
    r'<meta\s+[^>]*name=["\']csrf-token["\'][^>]*>',
    re.IGNORECASE,
)
_AUTHENTICITY_TOKEN_RE = re.compile(
    r'<input\s+[^>]*name=["\']authenticity_token["\'][^>]*>',
    re.IGNORECASE,
)
_REPORT_GENERATED_AT_RE = re.compile(
    r"\(gerado em \d{2}/\d{2}/\d{4} \d{2}h\d{2}min\d{2}s\)",
    re.IGNORECASE,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(value: datetime | None) -> datetime:
    if value is None:
        return _utc_now()
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _parse_semver(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for segment in version.strip().split("."):
        digits = "".join(ch for ch in segment if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def compute_sha256(data: bytes) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def compute_content_hash(data: bytes, content_type: str | None = None) -> str:
    """Compute a normalized content hash, stripping volatile Rails CSRF tokens from HTML."""
    if content_type and "html" in content_type.lower():
        text = data.decode("utf-8", errors="replace")
        normalized = _CSRF_META_RE.sub("", text)
        normalized = _AUTHENTICITY_TOKEN_RE.sub("", normalized)
        normalized = _REPORT_GENERATED_AT_RE.sub("", normalized)
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return compute_sha256(data)


@dataclass(frozen=True, slots=True)
class ManifestEntry:
    """Single tracked raw artifact row in the DuckDB manifest."""

    source: str
    url: str
    sha256: str
    content_hash: str
    storage_key: str
    content_type: str | None
    bytes: int
    downloaded_at: datetime
    last_checked_at: datetime
    http_status: int
    extracted_parser_version: str | None
    extracted_at: datetime | None
    extract_error: str | None


class Manifest:
    """Persistent DuckDB manifest for incremental ingestion and parser tracking."""

    def __init__(self, db_path: Path) -> None:
        """Open or initialize the manifest DuckDB database at ``db_path``."""
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = duckdb.connect(str(self.db_path))
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS manifest (
                source VARCHAR NOT NULL,
                url VARCHAR NOT NULL,
                sha256 VARCHAR NOT NULL,
                content_hash VARCHAR NOT NULL,
                storage_key VARCHAR NOT NULL,
                content_type VARCHAR,
                bytes BIGINT NOT NULL,
                downloaded_at TIMESTAMPTZ NOT NULL,
                last_checked_at TIMESTAMPTZ NOT NULL,
                http_status INTEGER NOT NULL,
                extracted_parser_version VARCHAR,
                extracted_at TIMESTAMPTZ,
                extract_error VARCHAR,
                PRIMARY KEY (source, url, sha256)
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS collections (
                source VARCHAR PRIMARY KEY,
                collected_at TIMESTAMPTZ NOT NULL
            )
            """
        )

    def __enter__(self) -> Manifest:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def checkpoint(self) -> None:
        """Flush the write-ahead log so the database file alone holds every record."""
        self._conn.execute("CHECKPOINT")

    def close(self) -> None:
        """Close the underlying DuckDB connection."""
        self._conn.close()

    def _row_to_entry(self, row: tuple[object, ...]) -> ManifestEntry:
        return ManifestEntry(
            source=str(row[0]),
            url=str(row[1]),
            sha256=str(row[2]),
            content_hash=str(row[3]),
            storage_key=str(row[4]),
            content_type=str(row[5]) if row[5] is not None else None,
            bytes=int(row[6]),  # type: ignore[arg-type]
            downloaded_at=row[7],  # type: ignore[arg-type]
            last_checked_at=row[8],  # type: ignore[arg-type]
            http_status=int(row[9]),  # type: ignore[arg-type]
            extracted_parser_version=str(row[10]) if row[10] is not None else None,
            extracted_at=row[11],  # type: ignore[arg-type]
            extract_error=str(row[12]) if row[12] is not None else None,
        )

    def has_successful_url(self, source: str, url: str) -> bool:
        """Return whether ``url`` has at least one HTTP 200 entry for ``source``."""
        row = self._conn.execute(
            """
            SELECT 1
            FROM manifest
            WHERE source = ? AND url = ? AND http_status = 200
            LIMIT 1
            """,
            [source, url],
        ).fetchone()
        return row is not None

    def list_successful_urls(self, source: str) -> set[str]:
        """Return all distinct URLs with HTTP 200 recorded for ``source``."""
        rows = self._conn.execute(
            """
            SELECT DISTINCT url
            FROM manifest
            WHERE source = ? AND http_status = 200
            """,
            [source],
        ).fetchall()
        return {str(row[0]) for row in rows}

    def get_latest(self, source: str, url: str) -> ManifestEntry | None:
        """Return the most recent HTTP 200 manifest entry for ``(source, url)``."""
        row = self._conn.execute(
            """
            SELECT
                source, url, sha256, content_hash, storage_key, content_type,
                bytes, downloaded_at, last_checked_at, http_status,
                extracted_parser_version, extracted_at, extract_error
            FROM manifest
            WHERE source = ? AND url = ? AND http_status = 200
            ORDER BY downloaded_at DESC
            LIMIT 1
            """,
            [source, url],
        ).fetchone()
        return self._row_to_entry(row) if row is not None else None

    def record_download(
        self,
        *,
        source: str,
        url: str,
        sha256: str,
        content_hash: str,
        storage_key: str,
        content_type: str | None,
        size_bytes: int,
        http_status: int,
        downloaded_at: datetime | None = None,
    ) -> bool:
        """Record a fetched artifact and return ``True`` when content is new."""
        ts = _ensure_utc(downloaded_at)
        latest = self.get_latest(source, url)
        if (
            latest is not None
            and http_status == 200
            and (latest.sha256 == sha256 or latest.content_hash == content_hash)
        ):
            self.record_check(source, url, latest.sha256, checked_at=ts)
            return False

        self._conn.execute(
            """
            INSERT INTO manifest (
                source, url, sha256, content_hash, storage_key, content_type,
                bytes, downloaded_at, last_checked_at, http_status,
                extracted_parser_version, extracted_at, extract_error
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL)
            ON CONFLICT (source, url, sha256) DO UPDATE SET
                last_checked_at = EXCLUDED.last_checked_at
            """,
            [
                source,
                url,
                sha256,
                content_hash,
                storage_key,
                content_type,
                size_bytes,
                ts,
                ts,
                http_status,
            ],
        )
        return True

    def record_check(
        self,
        source: str,
        url: str,
        sha256: str,
        checked_at: datetime | None = None,
    ) -> None:
        """Update ``last_checked_at`` for an unchanged artifact."""
        ts = _ensure_utc(checked_at)
        self._conn.execute(
            """
            UPDATE manifest
            SET last_checked_at = ?
            WHERE source = ? AND url = ? AND sha256 = ?
            """,
            [ts, source, url, sha256],
        )

    def list_pending_extraction(
        self,
        source: str,
        parser_version: str,
        *,
        reprocess: bool = False,
    ) -> list[ManifestEntry]:
        """Return HTTP 200 manifest rows pending extraction for ``parser_version``."""
        rows = self._conn.execute(
            """
            SELECT
                source, url, sha256, content_hash, storage_key, content_type,
                bytes, downloaded_at, last_checked_at, http_status,
                extracted_parser_version, extracted_at, extract_error
            FROM manifest
            WHERE source = ? AND http_status = 200
            ORDER BY downloaded_at ASC
            """,
            [source],
        ).fetchall()
        entries = [self._row_to_entry(row) for row in rows]
        if reprocess:
            return entries

        target_version = _parse_semver(parser_version)
        return [
            entry
            for entry in entries
            if entry.extracted_parser_version is None
            or _parse_semver(entry.extracted_parser_version) < target_version
        ]

    def mark_extracted(
        self,
        *,
        source: str,
        url: str,
        sha256: str,
        parser_version: str,
        extracted_at: datetime | None = None,
    ) -> None:
        """Mark an artifact as successfully extracted by ``parser_version``."""
        ts = _ensure_utc(extracted_at)
        self._conn.execute(
            """
            UPDATE manifest
            SET extracted_parser_version = ?,
                extracted_at = ?,
                extract_error = NULL
            WHERE source = ? AND url = ? AND sha256 = ?
            """,
            [parser_version, ts, source, url, sha256],
        )

    def mark_extract_error(
        self,
        *,
        source: str,
        url: str,
        sha256: str,
        error: str,
        extracted_at: datetime | None = None,
    ) -> None:
        """Record an extraction error without advancing ``extracted_parser_version``."""
        ts = _ensure_utc(extracted_at)
        self._conn.execute(
            """
            UPDATE manifest
            SET extract_error = ?,
                extracted_at = ?
            WHERE source = ? AND url = ? AND sha256 = ?
            """,
            [error, ts, source, url, sha256],
        )

    def count_by_source(self, source: str) -> int:
        """Return total manifest rows for ``source``."""
        row = self._conn.execute(
            "SELECT COUNT(*) FROM manifest WHERE source = ?",
            [source],
        ).fetchone()
        return int(row[0]) if row is not None else 0

    def record_collection(self, source: str, collected_at: datetime | None = None) -> None:
        """Record that ``source`` answered a collection, even with nothing new."""
        self._conn.execute(
            """
            INSERT INTO collections VALUES (?, ?)
            ON CONFLICT (source) DO UPDATE SET collected_at = EXCLUDED.collected_at
            """,
            [source, _ensure_utc(collected_at)],
        )

    def last_collections(self) -> dict[str, datetime]:
        """Return the latest collection time per source, merging ``sessoes_ata`` and the like."""
        rows = self._conn.execute(
            """
            SELECT split_part(source, '_', 1) AS fonte, max(ts)
            FROM (
                SELECT source, last_checked_at AS ts FROM manifest
                UNION ALL
                SELECT source, collected_at FROM collections
            )
            GROUP BY fonte
            ORDER BY fonte
            """
        ).fetchall()
        return {str(source): _ensure_utc(ts) for source, ts in rows}
