"""Offline end-to-end tests for vereadores ingestion and extraction."""

import re
from pathlib import Path

import httpx
import pyarrow.parquet as pq
from tenacity import wait_none

from cmpa.http import HttpClient
from cmpa.manifest import Manifest
from cmpa.parsers.vereadores_html import VEREADOR_SNAPSHOT_SCHEMA
from cmpa.sources.vereadores import LISTING_URL, extract_vereadores, ingest_vereadores
from cmpa.storage import LocalStorage

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "vereadores"


def _build_fixture_routes() -> dict[str, bytes]:
    routes: dict[str, bytes] = {
        "/robots.txt": b"User-agent: *\nAllow: /\n",
        "/vereadores": (FIXTURES_DIR / "listagem.html").read_bytes(),
    }
    for path in FIXTURES_DIR.glob("perfil_*.html"):
        raw = path.read_bytes()
        match = re.search(
            rb'<meta\s+property="og:url"\s+content="https://[^/]+(/[^"]+)"',
            raw,
        )
        if match:
            routes[match.group(1).decode("utf-8")] = raw
    return routes


def test_ingest_twice_is_idempotent_with_cache_and_without_cache(tmp_path: Path) -> None:
    """Second ingest downloads zero new files both with hishel cache and on CSRF-only changes."""
    routes = _build_fixture_routes()
    csrf_counter = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal csrf_counter
        path = request.url.path
        if path in routes:
            body = routes[path]
            if path != "/robots.txt" and csrf_counter > 0:
                body = re.sub(
                    rb'<meta name="csrf-token" content="[^"]+"',
                    f'<meta name="csrf-token" content="rotated-{csrf_counter}"'.encode(),
                    body,
                )
            content_type = "text/plain" if path == "/robots.txt" else "text/html; charset=utf-8"
            return httpx.Response(200, content=body, headers={"Content-Type": content_type})
        # Minimal profile HTML for fixtures not saved individually in Phase 1
        slug = path.rsplit("/", 1)[-1]
        html = (
            "<!doctype html><html><body><article>"
            '<header><h1 class="ui header">Placeholder (PT)</h1></header>'
            '<div data-tab="aba-perfil"><dl class="dados">'
            f"<dt>Nome:</dt><dd>{slug}</dd>"
            "<dt>Partido:</dt><dd>Partido dos Trabalhadores</dd>"
            "</dl></div></article></body></html>"
        ).encode()
        return httpx.Response(
            200,
            content=html,
            headers={"Content-Type": "text/html; charset=utf-8"},
        )

    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")
    transport = httpx.MockTransport(handler)
    cache_path = tmp_path / "data" / ".http_cache.sqlite3"

    with manifest:
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=True,
            cache_path=cache_path,
            transport=transport,
            retry_wait=wait_none(),
        ) as client1:
            first = ingest_vereadores(client1, storage, manifest)

        raw_after_first = list(storage.list("raw/vereadores/"))
        assert first.errors == 0
        assert first.downloaded == 38
        assert first.unchanged == 0
        assert len(raw_after_first) == 38

        # Run 2 with cache enabled
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=True,
            cache_path=cache_path,
            transport=transport,
            retry_wait=wait_none(),
        ) as client2:
            second = ingest_vereadores(client2, storage, manifest)

        raw_after_second = list(storage.list("raw/vereadores/"))
        assert second.errors == 0
        assert second.downloaded == 0
        assert second.unchanged == 38
        assert second.from_cache == 38
        assert raw_after_second == raw_after_first

        # Run 3 bypassing HTTP cache + rotating Rails CSRF token
        csrf_counter = 1
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client3:
            third = ingest_vereadores(client3, storage, manifest)

        raw_after_third = list(storage.list("raw/vereadores/"))
        assert third.errors == 0
        assert third.downloaded == 0
        assert third.unchanged == 38
        assert raw_after_third == raw_after_first

        # Extract once -> produces 38 parquet files with 38 + 37 = 75 rows
        ext1 = extract_vereadores(storage, manifest)
        assert ext1.errors == 0
        assert ext1.extracted == 38
        assert ext1.rows == 75

        parquet_keys = list(storage.list("extracted/vereadores/vereador_snapshot/"))
        assert len(parquet_keys) == 38
        first_table = pq.read_table(tmp_path / "data" / parquet_keys[0])
        assert first_table.schema.equals(VEREADOR_SNAPSHOT_SCHEMA)

        # Second extract without --reprocess does nothing
        ext2 = extract_vereadores(storage, manifest)
        assert ext2.extracted == 0
        assert ext2.rows == 0
        assert manifest.has_successful_url("vereadores", LISTING_URL) is True
