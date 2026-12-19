"""Offline end-to-end tests for gastos ingestion and Parquet extraction."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pyarrow.parquet as pq
from tenacity import wait_none

from cmpa.http import HttpClient
from cmpa.manifest import Manifest
from cmpa.parsers.gastos_json import GASTO_LANCAMENTO_SCHEMA
from cmpa.sources.gastos import (
    MANIFEST_SOURCE_SETORES,
    SOURCE_NAME,
    extract_gastos,
    ingest_gastos,
)
from cmpa.storage import LocalStorage

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "gastos"


def test_ingest_gastos_incremental_closed_and_recent_months(tmp_path: Path) -> None:
    """Closed months skip network after initial fetch; recent months recheck and detect updates."""
    setores_bytes = json.dumps(
        {
            "setores": [
                {"id": 23, "nome": "Gab. Ver(a). Aldacir Oliboni", "tipo": "GAB"},
                {"id": 1141, "nome": "Gab. Ver(a). Pedro Ruas", "tipo": "GAB"},
            ]
        }
    ).encode("utf-8")
    lanc_23_nov = (FIXTURES_DIR / "lancamentos_setor23_2026_11.json").read_bytes()
    lanc_empty = json.dumps(
        {"lancamentos": [], "gastos": "0.0", "creditos": "0.0", "economia": "0.0"}
    ).encode("utf-8")

    lanc_23_dec_v1 = (
        lanc_23_nov.decode("utf-8")
        .replace("2026-11-30", "2026-12-10")
        .replace("11/2026", "12/2026")
        .replace("406575", "407001")
        .encode("utf-8")
    )
    lanc_23_dec_v2 = (
        lanc_23_dec_v1.decode("utf-8")
        .replace("-1496.31", "-1550.00")
        .replace("-R$ 1.496,31", "-R$ 1.550,00")
        .encode("utf-8")
    )

    state = {"phase": 1}
    requests_log: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        full_path = f"{request.url.path}?{request.url.query.decode()}"
        requests_log.append(full_path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content=b"")
        if request.url.path == "/v1/lancamentos/setores.json":
            return httpx.Response(
                200,
                content=setores_bytes,
                headers={"content-type": "application/json"},
            )
        if request.url.path == "/v1/lancamentos.json":
            mes = request.url.params.get("mes")
            setor_id = request.url.params.get("setor_id")
            if mes == "12/2026" and setor_id == "23":
                payload = lanc_23_dec_v2 if state["phase"] == 3 else lanc_23_dec_v1
                return httpx.Response(
                    200,
                    content=payload,
                    headers={"content-type": "application/json"},
                )
            if mes == "11/2026" and setor_id == "23":
                return httpx.Response(
                    200,
                    content=lanc_23_nov,
                    headers={"content-type": "application/json"},
                )
            return httpx.Response(
                200,
                content=lanc_empty,
                headers={"content-type": "application/json"},
            )
        return httpx.Response(404)

    storage = LocalStorage(tmp_path / "data")
    with (
        Manifest(tmp_path / "data" / "manifest.duckdb") as manifest,
        HttpClient(
            user_agent="cmpa-test/0.1",
            rate_limit_rps=1000.0,
            http_cache=False,
            transport=httpx.MockTransport(handler),
            retry_wait=wait_none(),
        ) as http_client,
    ):
        # Phase 1: 3 months (2026-10 closed, 2026-11 and 2026-12 recent when recent_months=2)
        summary1 = ingest_gastos(
            http_client,
            storage,
            manifest,
            since=date(2026, 10, 1),
            today=date(2026, 12, 17),
            recent_months=2,
        )
        assert summary1.months_scanned == 3
        assert summary1.sectors_discovered == 6
        assert summary1.downloaded == 9  # 3 setores + 6 lancamentos
        assert summary1.errors == 0
        assert manifest.count_by_source(MANIFEST_SOURCE_SETORES) == 3
        assert manifest.count_by_source(SOURCE_NAME) == 6

        # Phase 2: unchanged run — closed month (10/2026) makes zero HTTP calls
        requests_log.clear()
        summary2 = ingest_gastos(
            http_client,
            storage,
            manifest,
            since=date(2026, 10, 1),
            today=date(2026, 12, 17),
            recent_months=2,
        )
        assert summary2.downloaded == 0
        assert summary2.errors == 0
        assert all("mes=10/2026" not in req for req in requests_log)
        assert any("mes=11/2026" in req for req in requests_log)
        assert any("mes=12/2026" in req for req in requests_log)

        # Phase 3: recent month 12/2026 changes for setor 23 -> 1 new version downloaded
        state["phase"] = 3
        summary3 = ingest_gastos(
            http_client,
            storage,
            manifest,
            since=date(2026, 10, 1),
            today=date(2026, 12, 17),
            recent_months=2,
        )
        assert summary3.downloaded == 1
        assert summary3.errors == 0
        assert manifest.count_by_source(SOURCE_NAME) == 7

        extract_summary = extract_gastos(storage, manifest)
        assert extract_summary.errors == 0
        assert extract_summary.extracted == 7
        assert extract_summary.empty_files == 4  # 3x lanc_empty + nothing else
        assert extract_summary.rows == 6 * 3  # 11/2026 (6) + 12/2026 v1 (6) + 12/2026 v2 (6)

        parquet_keys = list(storage.list("extracted/gastos/gasto_lancamento/"))
        assert len(parquet_keys) == 3
        for key in parquet_keys:
            table = pq.read_table(tmp_path / "data" / key)
            assert table.schema.equals(GASTO_LANCAMENTO_SCHEMA)
            assert any(v == Decimal("13903.32") for v in table.column("valor").to_pylist())
