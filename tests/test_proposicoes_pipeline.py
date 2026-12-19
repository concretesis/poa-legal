"""Offline end-to-end tests for proposicoes search parsing, ingestion, and extraction."""

import re
from datetime import date, datetime, tzinfo
from pathlib import Path

import httpx
import pyarrow.parquet as pq
import pytest
from tenacity import wait_none

from cmpa.http import HttpClient
from cmpa.manifest import Manifest, compute_sha256
from cmpa.parsers.processo_html import PROPOSICAO_SCHEMA
from cmpa.sources.proposicoes import (
    SOURCE_NAME,
    extract_proposicoes,
    ingest_proposicoes,
    parse_search_page,
)
from cmpa.storage import LocalStorage

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "proposicoes"


def test_parse_search_page_reads_20_items_and_ignores_sidebar() -> None:
    """XHR search parser extracts 20 main items without mixing in sidebar recommendations."""
    raw = (FIXTURES_DIR / "busca_xhr_pll_2025.js").read_bytes()
    items, next_url, total_results = parse_search_page(raw)

    assert len(items) == 20
    assert total_results == 722
    assert next_url == "https://www.camarapoa.rs.gov.br/projetos?busca=2025&page=2&tipo=PLL"

    assert items[0].processo_id == "132344"
    assert items[0].numero_processo == "02025/17"
    assert items[0].tipo == "PLL"
    assert items[0].numero == 224
    assert items[0].ano == 2017
    assert items[0].ultima_tramitacao == date(2018, 1, 22)
    assert items[0].autor_resumo == "MARCIO BINS ELY"
    assert items[0].situacao == "ARQUIVADO"

    assert items[2].processo_id == "140941"
    assert items[2].numero_processo == "00347/25"
    assert items[2].numero == 124
    assert items[2].ano == 2025

    # Sidebar items (e.g. 141242, 139832, 141633) must NOT appear in main items
    assert all(item.processo_id != "141242" for item in items)


def _make_xhr_page(
    rows: list[tuple[str, str, str, int, int, str, str, str]],
    *,
    next_url: str | None = None,
) -> bytes:
    articles = []
    for pid, num_proc, tipo, num, ano, autor, sit, dt_iso in rows:
        ano_2 = ano % 100
        articles.append(
            f'<article class="item"><div class="content">'
            f'<h2 class="header"><a href="/processos/{pid}">'
            f"PROC. {num_proc} - {tipo} {num:03d}/{ano_2:02d}</a></h2>"
            f'<div class="description"><p>Ementa teste {pid}.</p></div>'
            f'<div class="meta"><div class="ui horizontal relaxed list">'
            f'<span class="item"><span class="header">Autor</span>{autor}</span>'
            f'<span class="item"><span class="header">Situação</span>{sit}</span>'
            f"</div></div>"
            f'<div class="meta"><strong>Últ. Tramitação:</strong>'
            f'<time datetime="{dt_iso}T10:00:00+00:00"></time></div>'
            f"</div></article>"
        )
    pager = (
        f'<a class="next_page item" href="{next_url}">Próxima</a>'
        if next_url
        else '<a class="next_page disabled item" href="#">Próxima</a>'
    )
    html = (
        '<div class="lista"><p id="status-pagina">Exibindo registros <strong>1 - '
        f"{len(rows)}</strong> de <strong>{len(rows)}</strong> no total</p>"
        f'<section class="ui relaxed items">{"".join(articles)}</section>'
        f'<div class="ui pagination secondary small menu">{pager}</div></div>'
    )
    escaped = html.replace("/", "\\/").replace('"', '\\"').replace("'", "\\'")
    return f"$('.view').replaceWith('{escaped}');".encode()


def test_ingest_proposicoes_historical_then_daily_recent_and_updated_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """First ingest collects history; second downloads 0; third fetches only newly updated item."""
    raw_2025 = (FIXTURES_DIR / "processo_141242_2025.html").read_bytes()
    raw_2025_co = (FIXTURES_DIR / "processo_141812_2025_coautoria.html").read_bytes()
    raw_2024 = (FIXTURES_DIR / "processo_140499_2024_lei.html").read_bytes()

    # Construct a 2026 detail page by adjusting 141812
    raw_2026_v1 = (
        raw_2025_co.decode("utf-8")
        .replace("141812", "142900")
        .replace("01216/25", "00895/26")
        .replace("PLL 591/25", "PLL 557/26")
        .replace("11/11/2025", "10/12/2026")
        .replace("21/05/2026", "10/12/2026")
        .encode("utf-8")
    )
    raw_2026_v2 = (
        raw_2026_v1.decode("utf-8")
        .replace("PARA PARECER", "ORDEM DO DIA")
        .replace("10/12/2026</dd>", "16/12/2026</dd>")
        .encode("utf-8")
    )

    state = {"phase": 1}
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(f"{request.url.path}?{request.url.query.decode()}")
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"User-agent: *\nAllow: /\n")
        if request.url.path == "/processos":
            yr = request.url.params.get("ultima_tramitacao")
            if yr == "2026":
                dt_2026 = "2026-12-18" if state["phase"] == 3 else "2026-12-17"
                sit_2026 = "ORDEM DO DIA" if state["phase"] == 3 else "PARA PARECER"
                rows_2026 = [
                    (
                        "142900",
                        "00895/26",
                        "PLL",
                        557,
                        2026,
                        "Ver.ª Grazi Oliveira",
                        sit_2026,
                        dt_2026,
                    ),
                    # 2025 process tramitated in 2026 (within XIX Leg -> must be collected)
                    (
                        "141242",
                        "00647/25",
                        "PLL",
                        277,
                        2025,
                        "Ver. Giovani Culau e Coletivo",
                        "ORDEM DO DIA",
                        "2026-08-19",
                    ),
                    # 2024 process tramitated in 2026 (outside XIX Leg -> must be skipped)
                    (
                        "140499",
                        "00725/24",
                        "PLL",
                        372,
                        2024,
                        "Verª Mariana Pimentel",
                        "ARQUIVADO",
                        "2026-01-20",
                    ),
                ]
                return httpx.Response(
                    200,
                    content=_make_xhr_page(rows_2026),
                    headers={"Content-Type": "text/javascript; charset=utf-8"},
                )
            if yr == "2025":
                rows_2025 = [
                    (
                        "141812",
                        "01216/25",
                        "PLL",
                        591,
                        2025,
                        "Ver.ª Grazi Oliveira e Ver.ª Atena Roveda",
                        "PARA PARECER",
                        "2025-11-20",
                    ),
                ]
                return httpx.Response(
                    200,
                    content=_make_xhr_page(rows_2025),
                    headers={"Content-Type": "text/javascript; charset=utf-8"},
                )
            return httpx.Response(404)

        if request.url.path == "/processos/142900":
            body = raw_2026_v2 if state["phase"] == 3 else raw_2026_v1
            if state["phase"] == 2:
                body = re.sub(
                    rb'<meta name="csrf-token" content="[^"]+"',
                    b'<meta name="csrf-token" content="rotated-csrf-token"',
                    body,
                )
            return httpx.Response(200, content=body, headers={"Content-Type": "text/html"})
        if request.url.path == "/processos/141242":
            return httpx.Response(200, content=raw_2025, headers={"Content-Type": "text/html"})
        if request.url.path == "/processos/141812":
            return httpx.Response(200, content=raw_2025_co, headers={"Content-Type": "text/html"})
        if request.url.path == "/processos/140499":
            return httpx.Response(200, content=raw_2024, headers={"Content-Type": "text/html"})
        return httpx.Response(404)

    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")
    transport = httpx.MockTransport(handler)
    today_ref = date(2026, 12, 17)

    class FrozenDatetime(datetime):
        """Download timestamps follow the reference day, not the real clock."""

        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return datetime(2026, 12, 17, 12, 0, tzinfo=tz)

    monkeypatch.setattr("cmpa.sources.proposicoes.datetime", FrozenDatetime)

    with manifest:
        # Phase 1: Empty manifest -> historical mode (scans 2026 and 2025)
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client1:
            res1 = ingest_proposicoes(client1, storage, manifest, today=today_ref)

        assert res1.mode == "historico"
        assert res1.errors == 0
        assert res1.pages_scanned == 2
        assert res1.processes_discovered == 3
        assert res1.downloaded == 3
        assert res1.skipped_outside_scope == 1
        assert not any("/processos/140499" in p for p in requested_paths)

        # Phase 2: Populated manifest -> daily recent mode, unchanged HTML even with CSRF rotation
        state["phase"] = 2
        requested_paths.clear()
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client2:
            res2 = ingest_proposicoes(client2, storage, manifest, today=today_ref)

        assert res2.mode == "recentes"
        assert res2.errors == 0
        assert res2.pages_scanned == 1
        assert res2.downloaded == 0
        assert res2.unchanged == 2
        # 141242 (2026-08-19 < cutoff 2026-12-03) was skipped without HTTP GET
        assert not any("/processos/141242" in p for p in requested_paths)

        # Phase 3: 142900 has a newer ultima_tramitacao and changed status -> downloads 1 new raw
        state["phase"] = 3
        requested_paths.clear()
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client3:
            res3 = ingest_proposicoes(client3, storage, manifest, today=date(2026, 12, 18))

        assert res3.mode == "recentes"
        assert res3.errors == 0
        assert res3.downloaded == 1
        assert res3.unchanged == 1
        assert len(list(storage.list("raw/proposicoes/"))) == 4


def test_ingest_proposicoes_goes_back_to_a_listing_page_that_failed(tmp_path: Path) -> None:
    """One unavailable listing page must not hide the proposals listed after it."""
    raw = (FIXTURES_DIR / "processo_141242_2025.html").read_bytes()
    failures_left = 3  # every attempt of the first read
    details: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal failures_left
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"User-agent: *\nAllow: /\n")
        if request.url.path == "/processos":
            assert request.url.params.get("ultima_tramitacao") == "2026"
            page = int(request.url.params.get("page", "1"))
            if page == 2 and failures_left > 0:
                failures_left -= 1
                return httpx.Response(500)
            row = (
                f"14290{page}",
                f"0089{page}/26",
                "PLL",
                page,
                2026,
                "Ver. Teste",
                "PARA PARECER",
                "2026-12-10",
            )
            next_url = f"/processos?page={page + 1}&ultima_tramitacao=2026" if page < 3 else None
            return httpx.Response(200, content=_make_xhr_page([row], next_url=next_url))
        details.append(request.url.path.rpartition("/")[2])
        return httpx.Response(200, content=raw, headers={"Content-Type": "text/html"})

    with (
        Manifest(tmp_path / "manifest.duckdb") as manifest,
        HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=httpx.MockTransport(handler),
            retry_wait=wait_none(),
        ) as client,
    ):
        summary = ingest_proposicoes(
            client,
            LocalStorage(tmp_path),
            manifest,
            since=date(2026, 1, 1),
            today=date(2026, 12, 17),
        )

    assert details == ["142901", "142903", "142902"]
    assert summary.pages_scanned == 3
    assert summary.errors == 1


def test_extract_proposicoes_writes_parquet_schema_and_logs_errors(tmp_path: Path) -> None:
    """Extraction creates typed proposicao Parquets, skips extracted, and records parse errors."""
    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")

    good_html = (FIXTURES_DIR / "processo_141242_2025.html").read_bytes()
    bad_html = b"<html><body><h1>Broken page</h1></body></html>"

    with manifest:
        for pid, raw_bytes in (("141242", good_html), ("999999", bad_html)):
            url = f"https://www.camarapoa.rs.gov.br/processos/{pid}"
            sha = compute_sha256(raw_bytes)
            key = f"raw/proposicoes/2025/{sha}.html"
            storage.put_bytes(key, raw_bytes)
            manifest.record_download(
                source=SOURCE_NAME,
                url=url,
                sha256=sha,
                content_hash=sha,
                storage_key=key,
                content_type="text/html; charset=utf-8",
                size_bytes=len(raw_bytes),
                http_status=200,
            )

        ext1 = extract_proposicoes(storage, manifest)
        assert ext1.extracted == 1
        assert ext1.rows == 1
        assert ext1.errors == 1

        keys = list(storage.list("extracted/proposicoes/proposicao/"))
        assert len(keys) == 1
        table = pq.read_table(tmp_path / "data" / keys[0])
        assert table.schema.equals(PROPOSICAO_SCHEMA)

        bad_entry = manifest.get_latest(
            SOURCE_NAME, "https://www.camarapoa.rs.gov.br/processos/999999"
        )
        assert bad_entry is not None
        assert bad_entry.extract_error is not None
        assert bad_entry.extracted_parser_version is None

        ext2 = extract_proposicoes(storage, manifest)
        assert ext2.extracted == 0
        assert ext2.errors == 1
