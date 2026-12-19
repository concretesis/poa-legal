"""Offline end-to-end tests for roll-call vote ingestion and extraction. Fictitious data only."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pyarrow.parquet as pq
from tenacity import wait_none

from cmpa.http import HttpClient
from cmpa.manifest import Manifest
from cmpa.sources.votacoes import SOURCE_NAME, extract_votacoes, ingest_votacoes
from cmpa.storage import LocalStorage


def _row(votacao_id: int, data: str, titulo: str) -> str:
    return (
        f'<tr class="votacao"><td>{data}</td><td>{titulo}</td><td>10</td><td>5</td>'
        f'<td>0</td><td>Aprovado</td><td><a href="/votacoes/{votacao_id}">Ver</a></td></tr>'
    )


def _page(rows: list[str], *, has_next: bool) -> bytes:
    nav = (
        '<a class="next_page item" rel="next" href="/votacoes?filtro=nominais&amp;page=9">P</a>'
        if has_next
        else '<a class="next_page disabled item" href="#">P</a>'
    )
    return f"<html><body>{nav}<table><tbody>{''.join(rows)}</tbody></table></body></html>".encode()


def _csv(titulo: str, data: str, processo_id: int, votos: list[tuple[str, str, str]]) -> bytes:
    header = (
        f"﻿Vereador,Partido,Projeto: {titulo} - Data de votação: {data} - "
        f"Autoria: Verª Ana Exemplo - Resultado: Aprovado - Horário de início: 10:00:00 "
        f"- Horário de término: 10:02:00 - "
        f"Link para projeto: http://camarapoa.rs.gov.br/processos/{processo_id}"
    )
    lines = [header] + [",".join(v) for v in votos]
    return ("\n".join(lines) + "\n").encode()


PAGE_1 = _page(
    [
        _row(901, "10/12/2026", "PLL 001/26 - PROC. 0001/26"),
        _row(902, "10/12/2026", "Verificação de Quorum"),
        _row(903, "05/11/2026", "PLE 002/26 - PROC. 0002/26 - EMENDA 01"),
    ],
    has_next=True,
)
PAGE_2 = _page(
    [
        _row(904, "03/08/2026", "PLL 003/26 - PROC. 0003/26"),
        _row(905, "30/07/2026", "PLL 004/26 - PROC. 0004/26"),  # before the cutoff
    ],
    has_next=True,
)
CSVS = {
    "901": _csv(
        "PLL 001/26 - PROC. 0001/26",
        "10/12/2026",
        900001,
        [("Ana Exemplo", "PX", "Sim"), ("Bruno Ficticio", "PY", "Não")],
    ),
    "903": _csv(
        "PLE 002/26 - PROC. 0002/26 - EMENDA 01",
        "05/11/2026",
        900002,
        [("Ana Exemplo", "PX", "Não"), ("Bruno Ficticio", "PY", "Não votou")],
    ),
}


def _client(requests_log: list[str], *, page_1_failures: int = 0) -> HttpClient:
    failures_left = page_1_failures

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal failures_left
        requests_log.append(f"{request.url.path}?{request.url.query.decode()}")
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"")
        if request.url.path == "/votacoes":
            page = request.url.params.get("page")
            if page == "1" and failures_left > 0:
                failures_left -= 1
                return httpx.Response(500)
            if page == "1":
                return httpx.Response(200, content=PAGE_1, headers={"content-type": "text/html"})
            if page == "2":
                return httpx.Response(200, content=PAGE_2, headers={"content-type": "text/html"})
            raise AssertionError(f"pagination should stop before page {page}")
        if request.url.path == "/votacoes/por_votacao.csv":
            vid = request.url.params.get("votacao_id")
            if vid in CSVS:
                return httpx.Response(200, content=CSVS[vid], headers={"content-type": "text/csv"})
            if vid == "904":
                return httpx.Response(500, content=b"<!DOCTYPE html><html>500</html>")
        return httpx.Response(404)

    return HttpClient(
        user_agent="cmpa-test/0.1",
        rate_limit_rps=1000.0,
        http_cache=False,
        transport=httpx.MockTransport(handler),
        retry_wait=wait_none(),
    )


def test_ingest_votacoes_stops_at_cutoff_and_is_incremental(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)
    requests_log: list[str] = []

    with Manifest(tmp_path / "manifest.duckdb") as manifest, _client(requests_log) as http:
        summary = ingest_votacoes(
            http, storage, manifest, since=date(2026, 8, 1), today=date(2026, 12, 18)
        )

        assert summary.pages_scanned == 2
        assert summary.votacoes_discovered == 4  # 901, 902, 903, 904 (905 is before the cutoff)
        assert summary.skipped_sem_csv == 1  # 902 is a quorum check
        assert summary.downloaded == 2  # 901 and 903 (904 fails)
        assert summary.errors == 1
        csv_requests = [r for r in requests_log if "por_votacao.csv" in r]
        assert not any("votacao_id=902" in r or "votacao_id=905" in r for r in csv_requests)

        # Second run: old votes (> 14 days) are not fetched again; recent ones are rechecked.
        requests_log.clear()
        second = ingest_votacoes(
            http, storage, manifest, since=date(2026, 8, 1), today=date(2026, 12, 18)
        )
        csv_requests = [r for r in requests_log if "por_votacao.csv" in r]
        assert not any("votacao_id=903" in r for r in csv_requests)
        assert any("votacao_id=901" in r for r in csv_requests)
        assert second.downloaded == 0


def test_ingest_votacoes_goes_back_to_a_listing_page_that_failed(tmp_path: Path) -> None:
    requests_log: list[str] = []
    with (
        Manifest(tmp_path / "manifest.duckdb") as manifest,
        _client(requests_log, page_1_failures=3) as http,  # 3 = every attempt of the first read
    ):
        summary = ingest_votacoes(
            http,
            LocalStorage(tmp_path),
            manifest,
            since=date(2026, 8, 1),
            today=date(2026, 12, 18),
        )

    assert summary.pages_scanned == 2
    assert summary.votacoes_discovered == 4
    assert summary.downloaded == 2


def test_extract_votacoes_writes_vote_and_ballot_tables(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)

    with Manifest(tmp_path / "manifest.duckdb") as manifest, _client([]) as http:
        ingest_votacoes(http, storage, manifest, since=date(2026, 8, 1), today=date(2026, 12, 18))
        summary = extract_votacoes(storage, manifest)

        assert summary.extracted == 2
        assert summary.errors == 0
        assert manifest.list_pending_extraction(SOURCE_NAME, "1.0.0") == []

    votacoes = pq.read_table(tmp_path / "extracted/votacoes/votacao").to_pylist()
    votos = pq.read_table(tmp_path / "extracted/votacoes/voto").to_pylist()

    assert sorted(v["votacao_id"] for v in votacoes) == [901, 903]
    emenda = next(v for v in votacoes if v["votacao_id"] == 903)
    assert emenda["emenda"] == "EMENDA 01"
    assert emenda["processo_id"] == "900002"
    assert emenda["_source_url"].endswith("votacao_id=903")
    assert len(votos) == 4
    assert {v["voto"] for v in votos} == {"sim", "nao", "nao_votou"}
