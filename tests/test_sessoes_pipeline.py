"""Offline tests for plenary sessions listing, incremental ingestion, and extraction."""

from datetime import date
from pathlib import Path

import httpx
import pyarrow.parquet as pq
import pytest
from tenacity import wait_none

from cmpa.http import HttpClient
from cmpa.manifest import Manifest
from cmpa.parsers.anais_pdf import FALA_PARTIDO_SCHEMA
from cmpa.parsers.assiduidade_html import ASSIDUIDADE_PORTAL_SCHEMA
from cmpa.parsers.ata_pdf import PRESENCA_BRUTA_SCHEMA, SESSAO_SCHEMA
from cmpa.sources.sessoes import (
    MANIFEST_SOURCE_ANAIS,
    MANIFEST_SOURCE_ASSIDUIDADE,
    MANIFEST_SOURCE_ATA,
    extract_sessoes,
    ingest_sessoes,
    parse_detail_documents,
    parse_listing_page,
)
from cmpa.storage import LocalStorage

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "sessoes"


def test_parse_listing_page_and_two_dd_edge_case() -> None:
    """Listing parser reads 5 items from page 1 and handles sessions with only 2 <dd> tags."""
    raw = (FIXTURES_DIR / "listagem_page1.html").read_bytes()
    items, next_url = parse_listing_page(raw)

    assert len(items) == 5
    assert items[0].sessao_id == "84823"
    assert items[0].titulo_sessao == "52ª Sessão Extraordinária"
    assert items[0].legislatura_texto == "XIX Legislatura"
    assert items[0].data == date(2026, 12, 16)
    assert next_url == "https://www.camarapoa.rs.gov.br/sessoes_plenarias?page=2"

    # Minimal <dd> layout observed in Sessão de Instalação (84406)
    html_2dd = b"""
    <div class="lista">
      <section class="ui relaxed divided items">
        <article class="item">
          <div class="content">
            <div class="description">
              <dl>
                <dd>XIX Legislatura</dd>
                <dd>Quarta-feira, 01/01/2025 15:00 / 15:15</dd>
              </dl>
            </div>
            <div class="extra">
              <a class="ui button" href="/sessoes_plenarias/84406">Documentos</a>
            </div>
          </div>
        </article>
      </section>
      <div class="ui pagination secondary small menu">
        <a class="next_page disabled item" href="#">Proxima</a>
      </div>
    </div>
    """
    edge_items, edge_next = parse_listing_page(html_2dd)
    assert len(edge_items) == 1
    assert edge_items[0].sessao_id == "84406"
    assert edge_items[0].legislatura_texto == "XIX Legislatura"
    assert edge_items[0].data == date(2025, 1, 1)
    assert edge_next is None


def test_parse_detail_documents_handles_atas_and_empty_section() -> None:
    """Detail parser extracts Atas, Pronunciamentos, and Anais, and handles empty Ata."""
    raw_2021 = (FIXTURES_DIR / "detalhe_83461_2021.html").read_bytes()
    docs_2021 = parse_detail_documents(raw_2021, sessao_id="83461")
    assert docs_2021.atas == [
        "https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/83461/1636123007.pdf"
    ]
    assert docs_2021.pronunciamentos == [
        "https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/83461/1622038938.pdf"
    ]
    assert docs_2021.anais == [
        "https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/83461/1625257156.pdf"
    ]

    raw_2026 = (FIXTURES_DIR / "detalhe_84705_2026.html").read_bytes()
    docs_2026 = parse_detail_documents(raw_2026, sessao_id="84705")
    assert docs_2026.atas == [
        "https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84705/1796744411.pdf"
    ]

    empty_ata_html = b"""
    <div data-tab="aba-docs">
      <h2 class="ui header">Atas</h2>
      <p class="lista-vazia">Nenhum documento disponivel.</p>
      <h2 class="ui header">Registros de Pronunciamentos</h2>
      <ul class="no-bullet list">
        <li><a href="/draco/sessoes_plenarias/84823/1797466655.pdf">Pronunciamentos</a></li>
      </ul>
    </div>
    """
    docs_empty = parse_detail_documents(empty_ata_html, sessao_id="84823")
    assert docs_empty.atas == []
    assert docs_empty.pronunciamentos == [
        "https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84823/1797466655.pdf"
    ]


def _make_listing_html(
    items: list[tuple[str, str, str, str, str]],
    *,
    next_page: int | None = None,
) -> bytes:
    articles = []
    for sid, title, sl, leg, dt_str in items:
        articles.append(
            f'<article class="item"><div class="content"><div class="description"><dl>'
            f"<dd>{title}</dd><dd>{sl}</dd><dd>{leg}</dd><dd>{dt_str}</dd>"
            f'</dl></div><div class="extra">'
            f'<a class="ui button" href="/sessoes_plenarias/{sid}">Documentos</a>'
            f"</div></div></article>"
        )
    if next_page is not None:
        pager = f'<a class="next_page item" href="/sessoes_plenarias?page={next_page}">Next</a>'
    else:
        pager = '<a class="next_page disabled item" href="#">Next</a>'
    html = (
        '<html><body><div class="lista"><section class="ui relaxed divided items">'
        + "".join(articles)
        + f'</section><div class="ui pagination">{pager}</div></div></body></html>'
    )
    return html.encode("utf-8")


def _make_detail_html(
    sid: str,
    pdf_url: str | None,
    *,
    anais_url: str | None = None,
) -> bytes:
    if pdf_url is None:
        ata_block = '<p class="lista-vazia">Vazio</p>'
    else:
        ata_block = f'<ul class="no-bullet list"><li><a href="{pdf_url}">Ata</a></li></ul>'
    if anais_url is None:
        anais_block = '<p class="lista-vazia">Vazio</p>'
    else:
        anais_block = f'<ul class="no-bullet list"><li><a href="{anais_url}">Anais</a></li></ul>'
    html = (
        '<html><body><div class="ui bottom attached tab segment" data-tab="aba-docs">'
        f'<h2 class="ui header">Atas</h2>{ata_block}'
        f'<h2 class="ui header">Anais</h2>{anais_block}'
        "</div></body></html>"
    )
    return html.encode("utf-8")


def test_ingest_sessoes_filters_current_legislature_and_skips_manifest_pdfs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ingest stops at XVIII Legislatura and skips PDFs already present in manifest."""
    monkeypatch.setattr("cmpa.sources.sessoes.SESSOES_DESDE", date(2025, 1, 1))
    ata_2026 = (FIXTURES_DIR / "ata_84705_2026.pdf").read_bytes()
    anais_2026 = (FIXTURES_DIR / "anais_84705_2026.pdf").read_bytes()
    assid_84705 = (FIXTURES_DIR / "assiduidade_84705_2026.html").read_bytes()
    assid_empty = (FIXTURES_DIR / "assiduidade_84667_2026.html").read_bytes()
    ata_2025 = (FIXTURES_DIR / "ata_84421_2025.pdf").read_bytes()
    anais_2024 = (FIXTURES_DIR / "anais_84398_2024.pdf").read_bytes()
    ata_2024 = (FIXTURES_DIR / "ata_84398_2024.pdf").read_bytes()

    page1_html = _make_listing_html(
        [
            (
                "84705",
                "37ª Sessão Ordinária",
                "2ª Sessão Legislativa Ordinária",
                "XIX Legislatura",
                "Segunda-feira, 15/06/2026 14:00",
            ),
            (
                "84421",
                "1ª Sessão Ordinária",
                "1ª Sessão Legislativa Ordinária",
                "XIX Legislatura",
                "Segunda-feira, 03/02/2025 14:00",
            ),
        ],
        next_page=2,
    )
    # Page 2 mixes XIX (no ata yet) and XVIII (boundary -> must stop and ignore 84398)
    page2_html = _make_listing_html(
        [
            (
                "84823",
                "52ª Sessão Extraordinária",
                "2ª Sessão Legislativa Ordinária",
                "XIX Legislatura",
                "Quarta-feira, 16/12/2026 18:49",
            ),
            (
                "84398",
                "36ª Sessão Extraordinária",
                "4ª Sessão Legislativa Ordinária",
                "XVIII Legislatura",
                "Quarta-feira, 18/12/2024 15:14",
            ),
        ],
        next_page=3,
    )

    requested_paths: list[str] = []
    include_new_session = False

    def handler(request: httpx.Request) -> httpx.Response:
        full_path = str(request.url.raw_path, "ascii")
        requested_paths.append(full_path)
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200,
                content=b"User-agent: *\nAllow: /\n",
                headers={"Content-Type": "text/plain"},
            )
        if request.url.path == "/sessoes_plenarias":
            page = request.url.params.get("page")
            if page is None or page == "1":
                if include_new_session:
                    updated_p1 = _make_listing_html(
                        [
                            (
                                "84706",
                                "38ª Sessão Ordinária",
                                "2ª Sessão Legislativa Ordinária",
                                "XIX Legislatura",
                                "Quarta-feira, 17/06/2026 14:00",
                            ),
                            (
                                "84705",
                                "37ª Sessão Ordinária",
                                "2ª Sessão Legislativa Ordinária",
                                "XIX Legislatura",
                                "Segunda-feira, 15/06/2026 14:00",
                            ),
                            (
                                "84421",
                                "1ª Sessão Ordinária",
                                "1ª Sessão Legislativa Ordinária",
                                "XIX Legislatura",
                                "Segunda-feira, 03/02/2025 14:00",
                            ),
                        ],
                        next_page=2,
                    )
                    return httpx.Response(
                        200,
                        content=updated_p1,
                        headers={"Content-Type": "text/html"},
                    )
                return httpx.Response(
                    200,
                    content=page1_html,
                    headers={"Content-Type": "text/html"},
                )
            if page == "2":
                return httpx.Response(
                    200,
                    content=page2_html,
                    headers={"Content-Type": "text/html"},
                )
            raise AssertionError(f"Should not request page={page} after hitting XVIII Legislatura")

        if request.url.path == "/sessoes_plenarias/84705":
            return httpx.Response(
                200,
                content=_make_detail_html(
                    "84705",
                    "/draco/sessoes_plenarias/84705/100.pdf",
                    anais_url="/draco/sessoes_plenarias/84705/101.pdf",
                ),
                headers={"Content-Type": "text/html"},
            )
        if request.url.path == "/sessoes_plenarias/84421":
            return httpx.Response(
                200,
                content=_make_detail_html(
                    "84421",
                    "/draco/sessoes_plenarias/84421/200.pdf",
                    anais_url="/draco/sessoes_plenarias/84421/201.pdf",
                ),
                headers={"Content-Type": "text/html"},
            )
        if request.url.path == "/sessoes_plenarias/84823":
            return httpx.Response(
                200,
                content=_make_detail_html("84823", None),
                headers={"Content-Type": "text/html"},
            )
        if request.url.path == "/sessoes_plenarias/84706":
            return httpx.Response(
                200,
                content=_make_detail_html(
                    "84706",
                    "/draco/sessoes_plenarias/84706/300.pdf",
                    anais_url="/draco/sessoes_plenarias/84706/301.pdf",
                ),
                headers={"Content-Type": "text/html"},
            )
        if request.url.path == "/draco/sessoes_plenarias/84705/100.pdf":
            return httpx.Response(
                200, content=ata_2026, headers={"Content-Type": "application/pdf"}
            )
        if request.url.path == "/draco/sessoes_plenarias/84705/101.pdf":
            return httpx.Response(
                200, content=anais_2026, headers={"Content-Type": "application/pdf"}
            )
        if request.url.path == "/draco/sessoes_plenarias/84421/200.pdf":
            return httpx.Response(
                200, content=ata_2025, headers={"Content-Type": "application/pdf"}
            )
        if request.url.path == "/draco/sessoes_plenarias/84421/201.pdf":
            return httpx.Response(
                200, content=anais_2024, headers={"Content-Type": "application/pdf"}
            )
        if request.url.path == "/draco/sessoes_plenarias/84706/300.pdf":
            return httpx.Response(
                200, content=ata_2024, headers={"Content-Type": "application/pdf"}
            )
        if request.url.path == "/draco/sessoes_plenarias/84706/301.pdf":
            return httpx.Response(
                200, content=anais_2024, headers={"Content-Type": "application/pdf"}
            )
        if request.url.path == "/assiduidades":
            sid = request.url.params.get("sessao_plenaria_id")
            if sid == "84705":
                return httpx.Response(
                    200, content=assid_84705, headers={"Content-Type": "text/html; charset=utf-8"}
                )
            if sid in ("84823", "84706"):
                return httpx.Response(
                    200, content=assid_empty, headers={"Content-Type": "text/html; charset=utf-8"}
                )
        return httpx.Response(404)

    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")
    transport = httpx.MockTransport(handler)

    with manifest:
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client1:
            first = ingest_sessoes(client1, storage, manifest, today=date(2026, 12, 17))

        assert first.errors == 0
        assert first.pages_scanned == 2
        assert first.sessions_discovered == 3
        assert first.downloaded == 6
        assert first.anais_downloaded == 2
        assert first.assiduidade_downloaded == 2
        assert first.missing_ata == 1
        assert first.missing_anais == 1
        assert manifest.count_by_source(MANIFEST_SOURCE_ATA) == 2
        assert manifest.count_by_source(MANIFEST_SOURCE_ANAIS) == 2
        assert manifest.count_by_source(MANIFEST_SOURCE_ASSIDUIDADE) == 2
        assert not any("84398" in p for p in requested_paths)

        # Second run: must NOT request detail pages or PDFs already in manifest
        # (84823 is within 14 days so its assiduidade URL is rechecked with unchanged content_hash)
        requested_paths.clear()
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client2:
            second = ingest_sessoes(client2, storage, manifest, today=date(2026, 12, 17))

        assert second.errors == 0
        assert second.downloaded == 0
        assert second.anais_downloaded == 0
        assert second.assiduidade_downloaded == 0
        assert second.unchanged == 3
        assert second.missing_ata == 1
        assert second.missing_anais == 1
        assert not any(p.endswith(".pdf") for p in requested_paths)
        assert "/sessoes_plenarias/84705" not in requested_paths
        assert "/sessoes_plenarias/84421" not in requested_paths

        # Third run with a newly published session: downloads ONLY the new PDFs and new assiduidade
        include_new_session = True
        requested_paths.clear()
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client3:
            third = ingest_sessoes(client3, storage, manifest, today=date(2026, 12, 17))

        assert third.downloaded == 3
        assert third.anais_downloaded == 1
        assert third.assiduidade_downloaded == 1
        assert third.unchanged == 3
        pdf_requests = [p for p in requested_paths if p.endswith(".pdf")]
        assert pdf_requests == [
            "/draco/sessoes_plenarias/84706/300.pdf",
            "/draco/sessoes_plenarias/84706/301.pdf",
        ]


def test_ingest_sessoes_respects_since_filter(tmp_path: Path) -> None:
    """since parameter stops pagination once items older than cutoff are reached."""
    ata_2026 = (FIXTURES_DIR / "ata_84705_2026.pdf").read_bytes()
    assid_84705 = (FIXTURES_DIR / "assiduidade_84705_2026.html").read_bytes()
    page1_html = _make_listing_html(
        [
            (
                "84705",
                "37ª Sessão Ordinária",
                "2ª Sessão Legislativa Ordinária",
                "XIX Legislatura",
                "Segunda-feira, 15/06/2026 14:00",
            ),
            (
                "84421",
                "1ª Sessão Ordinária",
                "1ª Sessão Legislativa Ordinária",
                "XIX Legislatura",
                "Segunda-feira, 03/02/2025 14:00",
            ),
        ],
        next_page=2,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"User-agent: *\nAllow: /\n")
        if request.url.path == "/sessoes_plenarias":
            assert request.url.params.get("page") is None
            return httpx.Response(200, content=page1_html)
        if request.url.path == "/sessoes_plenarias/84705":
            return httpx.Response(
                200,
                content=_make_detail_html("84705", "/draco/sessoes_plenarias/84705/100.pdf"),
            )
        if request.url.path == "/draco/sessoes_plenarias/84705/100.pdf":
            return httpx.Response(200, content=ata_2026)
        if (
            request.url.path == "/assiduidades"
            and request.url.params.get("sessao_plenaria_id") == "84705"
        ):
            return httpx.Response(
                200,
                content=assid_84705,
                headers={"Content-Type": "text/html; charset=utf-8"},
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")
    with (
        manifest,
        HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=httpx.MockTransport(handler),
            retry_wait=wait_none(),
        ) as client,
    ):
        summary = ingest_sessoes(
            client,
            storage,
            manifest,
            since=date(2026, 1, 1),
            today=date(2026, 12, 17),
        )

    assert summary.pages_scanned == 1
    assert summary.sessions_discovered == 1
    assert summary.downloaded == 2
    assert summary.assiduidade_downloaded == 1


def test_ingest_sessoes_stops_at_2026_by_default(tmp_path: Path) -> None:
    """Sessions before 2026 are out of scope unless ``since`` asks for them."""

    def solene(sid: str, when: str) -> tuple[str, str, str, str, str]:
        return (sid, "1ª Sessão Solene", "1ª Sessão Legislativa Ordinária", "XIX Legislatura", when)

    listing = _make_listing_html(
        [
            solene("84602", "Quinta-feira, 01/01/2026 14:00"),
            solene("84601", "Quarta-feira, 31/12/2025 14:00"),
        ],
        next_page=2,
    )
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"User-agent: *\nAllow: /\n")
        requested.append(request.url.raw_path.decode())
        if request.url.path == "/sessoes_plenarias":
            return httpx.Response(200, content=listing)
        return httpx.Response(200, content=_make_detail_html("84602", None))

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
        ingest_sessoes(client, LocalStorage(tmp_path), manifest, today=date(2026, 12, 17))

    assert requested == ["/sessoes_plenarias", "/sessoes_plenarias/84602"]


def test_ingest_sessoes_goes_back_to_a_listing_page_that_failed(tmp_path: Path) -> None:
    """One unavailable listing page must not hide the sessions listed after it."""

    def solene(sid: str, legislatura: str, when: str) -> tuple[str, str, str, str, str]:
        return (sid, "1ª Sessão Solene", "1ª Sessão Legislativa Ordinária", legislatura, when)

    pages = {
        "1": _make_listing_html(
            [solene("84003", "XIX Legislatura", "Segunda-feira, 01/06/2026 14:00")], next_page=2
        ),
        "2": _make_listing_html(
            [solene("84002", "XIX Legislatura", "Segunda-feira, 04/05/2026 14:00")], next_page=3
        ),
        "3": _make_listing_html(
            [
                solene("84001", "XIX Legislatura", "Segunda-feira, 06/04/2026 14:00"),
                solene("83001", "XVIII Legislatura", "Segunda-feira, 02/12/2024 14:00"),
            ],
            next_page=4,
        ),
    }
    failures_left = 3  # every attempt of the first read
    details: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal failures_left
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"User-agent: *\nAllow: /\n")
        if request.url.path == "/sessoes_plenarias":
            page = request.url.params.get("page", "1")
            if page == "2" and failures_left > 0:
                failures_left -= 1
                raise httpx.ReadTimeout("The read operation timed out", request=request)
            return httpx.Response(200, content=pages[page])
        sid = request.url.path.rpartition("/")[2]
        details.append(sid)
        return httpx.Response(200, content=_make_detail_html(sid, None))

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
        summary = ingest_sessoes(client, LocalStorage(tmp_path), manifest, today=date(2026, 12, 17))

    assert details == ["84003", "84001", "84002"]
    assert summary.pages_scanned == 3
    assert summary.errors == 1


def test_extract_sessoes_writes_parquet_schemas_and_records_errors(tmp_path: Path) -> None:
    """Extraction creates typed sessao/presenca_bruta Parquets and logs parse failures."""
    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")

    good_pdf = (FIXTURES_DIR / "ata_84398_2024.pdf").read_bytes()
    good_2026 = (FIXTURES_DIR / "ata_84705_2026.pdf").read_bytes()
    bad_pdf = b"not a real pdf"

    with manifest:
        for sid, raw_bytes in (("84398", good_pdf), ("84705", good_2026), ("99999", bad_pdf)):
            url = f"https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/{sid}/1.pdf"
            from cmpa.manifest import compute_sha256

            sha = compute_sha256(raw_bytes)
            key = f"raw/sessoes/2024/{sha}.pdf"
            storage.put_bytes(key, raw_bytes)
            manifest.record_download(
                source=MANIFEST_SOURCE_ATA,
                url=url,
                sha256=sha,
                content_hash=sha,
                storage_key=key,
                content_type="application/pdf",
                size_bytes=len(raw_bytes),
                http_status=200,
            )

        ext1 = extract_sessoes(storage, manifest)
        assert ext1.extracted == 2
        assert ext1.sessao_rows == 2
        assert ext1.presenca_rows == 33
        assert ext1.errors == 1

        sessao_keys = list(storage.list("extracted/sessoes/sessao/"))
        presenca_keys = list(storage.list("extracted/sessoes/presenca_bruta/"))
        assert len(sessao_keys) == 2
        assert len(presenca_keys) == 1

        s_table = pq.read_table(tmp_path / "data" / sessao_keys[0])
        p_table = pq.read_table(tmp_path / "data" / presenca_keys[0])
        assert s_table.schema.equals(SESSAO_SCHEMA)
        assert p_table.schema.equals(PRESENCA_BRUTA_SCHEMA)

        # Failed PDF keeps extract_error and remains pending on next run
        bad_entry = manifest.get_latest(
            MANIFEST_SOURCE_ATA,
            "https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/99999/1.pdf",
        )
        assert bad_entry is not None
        assert bad_entry.extract_error is not None
        assert bad_entry.extracted_parser_version is None

        ext2 = extract_sessoes(storage, manifest)
        assert ext2.extracted == 0
        assert ext2.errors == 1


def test_ingest_sessoes_fetches_anais_later_when_only_ata_was_available(tmp_path: Path) -> None:
    """Sessions with only ata ingested must still check detail page until anais is published."""
    ata_2026 = (FIXTURES_DIR / "ata_84705_2026.pdf").read_bytes()
    anais_2026 = (FIXTURES_DIR / "anais_84705_2026.pdf").read_bytes()
    assid_84705 = (FIXTURES_DIR / "assiduidade_84705_2026.html").read_bytes()
    publish_anais = False

    page1 = _make_listing_html(
        [
            (
                "84705",
                "37ª Sessão Ordinária",
                "2ª Sessão Legislativa Ordinária",
                "XIX Legislatura",
                "Segunda-feira, 15/06/2026 14:00",
            )
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"User-agent: *\nAllow: /\n")
        if request.url.path == "/sessoes_plenarias":
            return httpx.Response(200, content=page1)
        if request.url.path == "/sessoes_plenarias/84705":
            anais_url = "/draco/sessoes_plenarias/84705/101.pdf" if publish_anais else None
            return httpx.Response(
                200,
                content=_make_detail_html(
                    "84705",
                    "/draco/sessoes_plenarias/84705/100.pdf",
                    anais_url=anais_url,
                ),
            )
        if request.url.path == "/draco/sessoes_plenarias/84705/100.pdf":
            return httpx.Response(200, content=ata_2026)
        if request.url.path == "/draco/sessoes_plenarias/84705/101.pdf":
            return httpx.Response(200, content=anais_2026)
        if request.url.path == "/assiduidades":
            return httpx.Response(
                200, content=assid_84705, headers={"Content-Type": "text/html; charset=utf-8"}
            )
        return httpx.Response(404)

    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")
    transport = httpx.MockTransport(handler)

    with manifest:
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client1:
            first = ingest_sessoes(client1, storage, manifest, today=date(2026, 12, 17))
        assert first.downloaded == 2
        assert first.anais_downloaded == 0
        assert first.assiduidade_downloaded == 1
        assert first.missing_anais == 1

        publish_anais = True
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client2:
            second = ingest_sessoes(client2, storage, manifest, today=date(2026, 12, 17))
        assert second.downloaded == 1
        assert second.anais_downloaded == 1
        assert second.assiduidade_downloaded == 0
        assert second.missing_anais == 0
        assert second.unchanged == 1


def test_extract_sessoes_writes_fala_partido_parquet_and_handles_decl_and_errors(
    tmp_path: Path,
) -> None:
    """Extraction writes fala_partido Parquets, skips empty declaratoria, and logs errors."""
    from cmpa.manifest import compute_sha256

    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")

    good_anais = (FIXTURES_DIR / "anais_84705_2026.pdf").read_bytes()
    decl_anais = (FIXTURES_DIR / "anais_84176_2024.pdf").read_bytes()
    bad_anais = b"not a real anais pdf"

    with manifest:
        for sid, raw_bytes in (("84705", good_anais), ("84176", decl_anais), ("99998", bad_anais)):
            url = f"https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/{sid}/anais.pdf"
            sha = compute_sha256(raw_bytes)
            key = f"raw/sessoes/2026/{sha}.pdf"
            storage.put_bytes(key, raw_bytes)
            manifest.record_download(
                source=MANIFEST_SOURCE_ANAIS,
                url=url,
                sha256=sha,
                content_hash=sha,
                storage_key=key,
                content_type="application/pdf",
                size_bytes=len(raw_bytes),
                http_status=200,
            )

        summary = extract_sessoes(storage, manifest)
        assert summary.extracted == 2
        assert summary.fala_rows == 177
        assert summary.errors == 1

        fala_keys = list(storage.list("extracted/sessoes/fala_partido/"))
        assert len(fala_keys) == 1
        fala_table = pq.read_table(tmp_path / "data" / fala_keys[0])
        assert fala_table.schema.equals(FALA_PARTIDO_SCHEMA)
        assert fala_table.num_rows == 177

        decl_entry = manifest.get_latest(
            MANIFEST_SOURCE_ANAIS,
            "https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/84176/anais.pdf",
        )
        assert decl_entry is not None
        assert decl_entry.extracted_parser_version is not None
        assert decl_entry.extract_error is None

        bad_entry = manifest.get_latest(
            MANIFEST_SOURCE_ANAIS,
            "https://www.camarapoa.rs.gov.br/draco/sessoes_plenarias/99998/anais.pdf",
        )
        assert bad_entry is not None
        assert bad_entry.extract_error is not None
        assert bad_entry.extracted_parser_version is None


def test_ingest_assiduidade_skips_solene_and_rechecks_recent_without_duplicate_raw(
    tmp_path: Path,
) -> None:
    """Skip solene/especial, recheck 14d sessions, and ignore report timestamp drift."""
    html_84818 = (FIXTURES_DIR / "assiduidade_84818_2026.html").read_bytes()
    html_84818_recheck = html_84818.replace(b"15h20min31s", b"18h05min00s")
    recheck_turn = False

    page1 = _make_listing_html(
        [
            (
                "84818",
                "82ª Sessão Ordinária",
                "2ª Sessão Legislativa Ordinária",
                "XIX Legislatura",
                "Segunda-feira, 14/12/2026 14:00",
            ),
            (
                "84814",
                "44ª Sessão Solene",
                "2ª Sessão Legislativa Ordinária",
                "XIX Legislatura",
                "Segunda-feira, 14/12/2026 19:00",
            ),
        ]
    )

    assid_requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"User-agent: *\nAllow: /\n")
        if request.url.path == "/sessoes_plenarias":
            return httpx.Response(200, content=page1)
        if request.url.path == "/sessoes_plenarias/84818":
            return httpx.Response(200, content=_make_detail_html("84818", None))
        if request.url.path == "/sessoes_plenarias/84814":
            return httpx.Response(200, content=_make_detail_html("84814", None))
        if request.url.path == "/assiduidades":
            sid = request.url.params.get("sessao_plenaria_id") or ""
            assid_requests.append(sid)
            payload = html_84818_recheck if recheck_turn else html_84818
            return httpx.Response(
                200, content=payload, headers={"Content-Type": "text/html; charset=utf-8"}
            )
        return httpx.Response(404)

    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")
    transport = httpx.MockTransport(handler)

    with manifest:
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client1:
            first = ingest_sessoes(client1, storage, manifest, today=date(2026, 12, 17))
        assert first.assiduidade_downloaded == 1
        assert assid_requests == ["84818"]  # 84814 Solene was skipped
        assert len(list(storage.list("raw/sessoes/2026/"))) == 1

        recheck_turn = True
        assid_requests.clear()
        with HttpClient(
            user_agent="cmpa-test",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=transport,
            retry_wait=wait_none(),
        ) as client2:
            second = ingest_sessoes(client2, storage, manifest, today=date(2026, 12, 17))
        assert second.assiduidade_downloaded == 0
        assert second.unchanged == 1
        assert assid_requests == ["84818"]  # rechecked within 14d
        # Volatile '(gerado em ...)' difference must NOT create a second raw file or manifest row
        assert manifest.count_by_source(MANIFEST_SOURCE_ASSIDUIDADE) == 1
        assert len(list(storage.list("raw/sessoes/2026/"))) == 1


def test_extract_sessoes_writes_assiduidade_portal_parquet_and_supports_input_dir(
    tmp_path: Path,
) -> None:
    """Extraction writes assiduidade_portal Parquet, skips empty tbody, and supports --input."""
    from cmpa.manifest import compute_content_hash, compute_sha256

    storage = LocalStorage(tmp_path / "data")
    manifest = Manifest(tmp_path / "data" / "manifest.duckdb")

    html_84818 = (FIXTURES_DIR / "assiduidade_84818_2026.html").read_bytes()
    html_empty = (FIXTURES_DIR / "assiduidade_84667_2026.html").read_bytes()
    bad_html = b"<html><body>sem tabela</body></html>"

    with manifest:
        for sid, raw_bytes in (("84818", html_84818), ("84667", html_empty), ("99997", bad_html)):
            url = f"https://votacoes.camarapoa.rs.gov.br/assiduidades?sessao_plenaria_id={sid}"
            sha = compute_sha256(raw_bytes)
            chash = compute_content_hash(raw_bytes, "text/html")
            key = f"raw/sessoes/2026/{sha}.html"
            storage.put_bytes(key, raw_bytes)
            manifest.record_download(
                source=MANIFEST_SOURCE_ASSIDUIDADE,
                url=url,
                sha256=sha,
                content_hash=chash,
                storage_key=key,
                content_type="text/html; charset=utf-8",
                size_bytes=len(raw_bytes),
                http_status=200,
            )

        summary = extract_sessoes(storage, manifest)
        assert summary.extracted == 2
        assert summary.assiduidade_rows == 37
        assert summary.errors == 1

        assid_keys = list(storage.list("extracted/sessoes/assiduidade_portal/"))
        assert len(assid_keys) == 1
        table = pq.read_table(tmp_path / "data" / assid_keys[0])
        assert table.schema.equals(ASSIDUIDADE_PORTAL_SCHEMA)
        assert table.num_rows == 37

        # Also verify input_dir extraction mode
        in_dir = tmp_path / "input"
        out_dir = tmp_path / "output"
        in_dir.mkdir()
        (in_dir / "assiduidade_84818_2026.html").write_bytes(html_84818)
        ext_in = extract_sessoes(storage, manifest, input_dir=in_dir, output_dir=out_dir)
        assert ext_in.extracted == 1
        assert ext_in.assiduidade_rows == 37
        assert len(list((out_dir / "assiduidade_portal").glob("*.parquet"))) == 1
