"""Tests for pipeline orchestration, scheduling, mart export, and run summary."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import duckdb
import pyarrow.parquet as pq
import pytest

from cmpa.config import Settings
from cmpa.manifest import Manifest
from cmpa.pipeline import (
    PROPOSICOES_LEGISLATURA_START,
    build_summary,
    count_unresolved_names,
    decide_schedule,
    export_collections,
    export_marts,
    format_summary_markdown,
    parse_dbt_run_results,
    record_collection,
    run_pipeline,
    summary_has_blocking_errors,
)
from cmpa.storage import LocalStorage, R2Storage


def _seed_manifest_sources(manifest: Manifest, sources: list[str]) -> None:
    for source in sources:
        manifest.record_download(
            source=source,
            url=f"https://example.org/{source}/1",
            sha256=f"sha-{source}",
            content_hash=f"sha-{source}",
            storage_key=f"raw/{source}/2026/sha.html",
            content_type="text/html",
            size_bytes=10,
            http_status=200,
        )


def test_decide_schedule_rules(tmp_path: Path) -> None:
    """decide_schedule enforces daily, Monday-weekly, day-10 monthly, bootstrap, and full."""
    with Manifest(tmp_path / "manifest.duckdb") as manifest:
        # Empty manifest bootstraps all sources even on a Wednesday
        wednesday = date(2026, 12, 16)
        boot = decide_schedule(wednesday, manifest, full=False)
        assert all(boot[s].run_ingest for s in ("vereadores", "sessoes", "proposicoes", "gastos"))
        assert boot["vereadores"].reason == "bootstrap_empty"
        assert boot["gastos"].reason == "bootstrap_empty"

        _seed_manifest_sources(manifest, ["vereadores", "proposicoes", "gastos"])

        # Ordinary Tuesday: only sessoes (daily) and proposicoes (daily_recent) run ingest
        tuesday = date(2026, 12, 15)
        tue_sched = decide_schedule(tuesday, manifest, full=False)
        assert tue_sched["sessoes"].run_ingest is True
        assert tue_sched["proposicoes"].run_ingest is True
        assert tue_sched["proposicoes"].proposicoes_since is None
        assert tue_sched["vereadores"].run_ingest is False
        assert tue_sched["gastos"].run_ingest is False

        # Monday: vereadores runs + proposicoes sweeps full legislature
        monday = date(2026, 12, 14)
        mon_sched = decide_schedule(monday, manifest, full=False)
        assert mon_sched["vereadores"].run_ingest is True
        assert mon_sched["vereadores"].reason == "weekly_monday"
        assert mon_sched["proposicoes"].run_ingest is True
        assert mon_sched["proposicoes"].proposicoes_since == PROPOSICOES_LEGISLATURA_START
        assert mon_sched["gastos"].run_ingest is False

        # Day 10 (Thursday): gastos runs
        day10 = date(2026, 12, 10)
        d10_sched = decide_schedule(day10, manifest, full=False)
        assert d10_sched["gastos"].run_ingest is True
        assert d10_sched["gastos"].reason == "monthly_day_10"
        assert d10_sched["vereadores"].run_ingest is False

        # Full overrides all
        full_sched = decide_schedule(tuesday, manifest, full=True)
        assert all(
            full_sched[s].run_ingest for s in ("vereadores", "sessoes", "proposicoes", "gastos")
        )
        assert all(full_sched[s].reason == "full" for s in full_sched)


def test_run_pipeline_respects_schedule_and_writes_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """run_pipeline invokes only scheduled ingestors, extracts all, and writes run_summary.json."""
    data_dir = tmp_path / "data"
    with Manifest(data_dir / "manifest.duckdb") as manifest:
        _seed_manifest_sources(manifest, ["vereadores", "proposicoes", "gastos"])

    called: list[str] = []

    def make_ingest(name: str, downloaded: int, unchanged: int, errors: int = 0) -> Any:
        def _fn(*args: Any, **kwargs: Any) -> SimpleNamespace:
            called.append(f"ingest:{name}")
            return SimpleNamespace(downloaded=downloaded, unchanged=unchanged, errors=errors)

        return _fn

    def make_extract(name: str, extracted: int, errors: int = 0) -> Any:
        def _fn(*args: Any, **kwargs: Any) -> SimpleNamespace:
            called.append(f"extract:{name}")
            return SimpleNamespace(extracted=extracted, errors=errors)

        return _fn

    monkeypatch.setattr("cmpa.pipeline.ingest_vereadores", make_ingest("vereadores", 0, 0))
    monkeypatch.setattr("cmpa.pipeline.ingest_sessoes", make_ingest("sessoes", 2, 5))
    monkeypatch.setattr("cmpa.pipeline.ingest_proposicoes", make_ingest("proposicoes", 3, 10))
    monkeypatch.setattr("cmpa.pipeline.ingest_gastos", make_ingest("gastos", 0, 0))
    monkeypatch.setattr("cmpa.pipeline.extract_vereadores", make_extract("vereadores", 0))
    monkeypatch.setattr("cmpa.pipeline.extract_sessoes", make_extract("sessoes", 2))
    monkeypatch.setattr(
        "cmpa.pipeline.extract_proposicoes", make_extract("proposicoes", 3, errors=1)
    )
    monkeypatch.setattr("cmpa.pipeline.extract_gastos", make_extract("gastos", 0))
    monkeypatch.setattr("cmpa.pipeline.ingest_votacoes", make_ingest("votacoes", 0, 0))
    monkeypatch.setattr("cmpa.pipeline.extract_votacoes", make_extract("votacoes", 0))
    monkeypatch.setattr("cmpa.pipeline.ingest_efetividade", make_ingest("efetividade", 0, 0))
    monkeypatch.setattr("cmpa.pipeline.extract_efetividade", make_extract("efetividade", 0))

    settings = Settings(_env_file=None, CMPA_STORAGE="local", CMPA_DATA_DIR=str(data_dir))
    summary = run_pipeline(
        settings,
        full=False,
        run_date=date(2026, 12, 16),  # Wednesday: skip vereadores & gastos ingest
        storage=LocalStorage(data_dir),
    )

    assert "ingest:vereadores" not in called
    assert "ingest:gastos" not in called
    assert "ingest:sessoes" in called
    assert "ingest:proposicoes" in called
    assert all(f"extract:{s}" in called for s in ("vereadores", "sessoes", "proposicoes", "gastos"))

    assert summary["downloaded"] == 5
    assert summary["unchanged"] == 15
    assert summary["extracted"] == 5
    assert summary["extract_errors"] == 1
    assert summary["sources"]["vereadores"]["ran_ingest"] is False
    assert summary["sources"]["gastos"]["ran_ingest"] is False

    written = json.loads((data_dir / "run_summary.json").read_text(encoding="utf-8"))
    assert written["downloaded"] == 5
    assert written["extract_errors"] == 1


def test_run_pipeline_syncs_r2_extracted_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """run_pipeline pulls/pushes manifest and syncs extracted/ when storage is R2Storage."""
    from tests.test_storage import FakeS3Client

    client = FakeS3Client()
    r2 = R2Storage(
        account_id="acct",
        access_key_id="ak",
        secret_access_key="sk",
        bucket="cmpa-dados",
        client=client,
    )
    r2.put_bytes("extracted/vereadores/vereador_snapshot/part-1.parquet", b"pq")

    monkeypatch.setattr(
        "cmpa.pipeline.ingest_vereadores",
        lambda *a, **kw: SimpleNamespace(downloaded=1, unchanged=0, errors=0),
    )
    monkeypatch.setattr(
        "cmpa.pipeline.ingest_sessoes",
        lambda *a, **kw: SimpleNamespace(downloaded=0, unchanged=0, errors=0),
    )
    monkeypatch.setattr(
        "cmpa.pipeline.ingest_proposicoes",
        lambda *a, **kw: SimpleNamespace(downloaded=0, unchanged=0, errors=0),
    )
    monkeypatch.setattr(
        "cmpa.pipeline.ingest_gastos",
        lambda *a, **kw: SimpleNamespace(downloaded=0, unchanged=0, errors=0),
    )
    monkeypatch.setattr(
        "cmpa.pipeline.ingest_votacoes",
        lambda *a, **kw: SimpleNamespace(downloaded=0, unchanged=0, errors=0),
    )
    monkeypatch.setattr(
        "cmpa.pipeline.ingest_efetividade",
        lambda *a, **kw: SimpleNamespace(downloaded=0, unchanged=0, errors=0),
    )
    for fn_name in (
        "extract_vereadores",
        "extract_sessoes",
        "extract_proposicoes",
        "extract_gastos",
        "extract_votacoes",
        "extract_efetividade",
    ):
        monkeypatch.setattr(
            f"cmpa.pipeline.{fn_name}",
            lambda *a, **kw: SimpleNamespace(extracted=0, errors=0),
        )

    data_dir = tmp_path / "data"
    settings = Settings(_env_file=None, CMPA_DATA_DIR=str(data_dir))
    run_pipeline(settings, full=False, run_date=date(2026, 12, 16), storage=r2)

    assert r2.exists("manifest.duckdb") is True
    assert (
        data_dir / "extracted/vereadores/vereador_snapshot/part-1.parquet"
    ).read_bytes() == b"pq"


def test_export_marts_writes_parquet_and_cleans_stale(tmp_path: Path) -> None:
    """export_marts exports all base tables in schema and removes stale Parquet files."""
    wh_path = tmp_path / "warehouse" / "cmpa.duckdb"
    wh_path.parent.mkdir(parents=True, exist_ok=True)
    out_dir = tmp_path / "export"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "stale_table.parquet").write_bytes(b"old")

    conn = duckdb.connect(str(wh_path))
    conn.execute("CREATE SCHEMA main_marts")
    conn.execute("CREATE TABLE main_marts.dim_partido AS SELECT 1 AS id, 'PT' AS sigla")
    conn.execute("CREATE TABLE main_marts.fct_gasto AS SELECT 10 AS id, 42.5 AS valor")
    conn.execute("CREATE VIEW main_marts.v_ignored AS SELECT * FROM main_marts.dim_partido")
    conn.close()

    summary = export_marts(wh_path, out_dir)
    assert [t.table for t in summary.tables] == ["dim_partido", "fct_gasto"]
    assert not (out_dir / "stale_table.parquet").exists()
    assert not (out_dir / "v_ignored.parquet").exists()

    tbl = pq.read_table(out_dir / "dim_partido.parquet")
    assert tbl.num_rows == 1
    assert tbl.column("sigla").to_pylist() == ["PT"]


def test_export_marts_errors(tmp_path: Path) -> None:
    """export_marts raises clear errors on missing warehouse or empty schema."""
    with pytest.raises(FileNotFoundError):
        export_marts(tmp_path / "missing.duckdb", tmp_path / "out")

    wh_path = tmp_path / "empty.duckdb"
    duckdb.connect(str(wh_path)).close()
    with pytest.raises(ValueError, match="No base tables"):
        export_marts(wh_path, tmp_path / "out")


def test_parse_dbt_run_results_and_build_summary(tmp_path: Path) -> None:
    """build_summary enriches run_summary.json with dbt status and unresolved_names."""
    results_path = tmp_path / "transform" / "target" / "run_results.json"
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(
        json.dumps(
            {
                "results": [
                    {"unique_id": "model.cmpa.dim_vereador", "status": "success"},
                    {"unique_id": "test.cmpa.unique_dim_vereador_sk", "status": "pass"},
                    {
                        "unique_id": "test.cmpa.assert_int_nomes_nao_resolvidos_vazio",
                        "status": "warn",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    parsed = parse_dbt_run_results(results_path)
    assert parsed.status == "pass_with_warnings"
    assert parsed.tests_passed == 1
    assert parsed.tests_warned == 1
    assert parsed.tests_failed == 0

    # Create warehouse with a view referencing a relative path from transform/
    extracted_dir = tmp_path / "data" / "extracted"
    extracted_dir.mkdir(parents=True, exist_ok=True)
    nomes_pq = (extracted_dir / "nomes.parquet").as_posix()
    duckdb.connect().execute(f"COPY (SELECT 'Fulano' AS nome) TO '{nomes_pq}' (FORMAT PARQUET)")

    wh_path = tmp_path / "data" / "warehouse" / "cmpa.duckdb"
    wh_path.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(wh_path))
    transform_dir = (tmp_path / "transform").resolve()
    conn.execute(f"SET file_search_path = '{transform_dir.as_posix()}'")
    conn.execute("CREATE SCHEMA main_intermediate")
    conn.execute(
        "CREATE VIEW main_intermediate.int_nomes_nao_resolvidos AS "
        "SELECT * FROM read_parquet('../data/extracted/nomes.parquet')"
    )
    conn.close()

    assert count_unresolved_names(wh_path, transform_dir=tmp_path / "transform") == 1

    summary_path = tmp_path / "data" / "run_summary.json"
    summary_path.write_text(
        json.dumps(
            {"started_at": "2026-12-17T09:17:00+00:00", "downloaded": 4, "extract_errors": 0}
        ),
        encoding="utf-8",
    )
    enriched = build_summary(
        summary_path,
        warehouse_path=wh_path,
        dbt_results_path=results_path,
        transform_dir=tmp_path / "transform",
    )
    assert enriched["unresolved_names"] == 1
    assert enriched["dbt_status"] == "pass_with_warnings"
    assert summary_has_blocking_errors(enriched) is False

    md = format_summary_markdown(enriched)
    assert "pass_with_warnings" in md
    assert "assert_int_nomes_nao_resolvidos_vazio" in md

    assert summary_has_blocking_errors({"extract_errors": 1, "dbt_status": "pass"}) is True
    assert summary_has_blocking_errors({"extract_errors": 0, "dbt_status": "fail"}) is True


def test_run_pipeline_uploads_manifest_checkpoint_after_each_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A job killed mid-run keeps the sources it already finished in R2."""
    from tests.test_storage import FakeS3Client

    r2 = R2Storage(
        account_id="acct",
        access_key_id="ak",
        secret_access_key="sk",
        bucket="cmpa-dados",
        client=FakeS3Client(),
    )

    def ingest_recording(*args: Any, **kwargs: Any) -> SimpleNamespace:
        manifest = args[2]
        manifest.record_download(
            source="vereadores",
            url="https://example.org/vereadores",
            sha256="abc",
            content_hash="abc",
            storage_key="raw/vereadores/2026/abc.html",
            content_type="text/html",
            size_bytes=5,
            http_status=200,
        )
        return SimpleNamespace(downloaded=1, unchanged=0, errors=0)

    seen_in_r2: list[int] = []

    def ingest_checking_r2(*args: Any, **kwargs: Any) -> SimpleNamespace:
        snapshot = tmp_path / "snapshot" / "manifest.duckdb"
        assert r2.pull_file("manifest.duckdb", snapshot)
        with Manifest(snapshot) as remote:
            seen_in_r2.append(remote.count_by_source("vereadores"))
        return SimpleNamespace(downloaded=0, unchanged=0, errors=0)

    monkeypatch.setattr("cmpa.pipeline.ingest_vereadores", ingest_recording)
    monkeypatch.setattr("cmpa.pipeline.ingest_sessoes", ingest_checking_r2)
    for fn_name in (
        "ingest_proposicoes",
        "ingest_gastos",
        "ingest_votacoes",
        "ingest_efetividade",
    ):
        monkeypatch.setattr(
            f"cmpa.pipeline.{fn_name}",
            lambda *a, **kw: SimpleNamespace(downloaded=0, unchanged=0, errors=0),
        )
    for fn_name in (
        "extract_vereadores",
        "extract_sessoes",
        "extract_proposicoes",
        "extract_gastos",
    ):
        monkeypatch.setattr(
            f"cmpa.pipeline.{fn_name}",
            lambda *a, **kw: SimpleNamespace(extracted=0, errors=0),
        )

    settings = Settings(_env_file=None, CMPA_DATA_DIR=str(tmp_path / "data"))
    run_pipeline(settings, full=False, run_date=date(2026, 12, 16), storage=r2)

    assert seen_in_r2 == [1]


def test_record_collection_only_when_the_source_answered(tmp_path: Path) -> None:
    """A collection that found nothing new still counts; one that got no answer does not."""
    with Manifest(tmp_path / "manifest.duckdb") as manifest:
        record_collection(manifest, "sessoes", SimpleNamespace(downloaded=0, unchanged=7, errors=0))
        record_collection(manifest, "gastos", SimpleNamespace(downloaded=0, unchanged=0, errors=1))
        assert list(manifest.last_collections()) == ["sessoes"]


def test_last_collections_merges_manifest_sources_and_records(tmp_path: Path) -> None:
    """Sub-sources share one name and the most recent evidence of collection wins."""
    old = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    new = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    with Manifest(tmp_path / "manifest.duckdb") as manifest:
        _seed_manifest_sources(manifest, ["sessoes_ata", "sessoes_anais", "gastos"])
        for source in ("sessoes_ata", "sessoes_anais", "gastos"):
            manifest.record_check(
                source, f"https://example.org/{source}/1", f"sha-{source}", checked_at=old
            )
        manifest.record_collection("sessoes", new)
        assert manifest.last_collections() == {"gastos": old, "sessoes": new}


def test_export_collections_uses_brasilia_dates(tmp_path: Path) -> None:
    """The exported day is the one in Porto Alegre, not in UTC."""
    with Manifest(tmp_path / "manifest.duckdb") as manifest:
        manifest.record_collection("votacoes", datetime(2026, 12, 20, 1, 30, tzinfo=UTC))
    export_collections(tmp_path / "manifest.duckdb", tmp_path / "out")
    rows = pq.read_table(tmp_path / "out" / "coleta.parquet").to_pylist()
    assert [(r["fonte"], r["data_coleta"]) for r in rows] == [("votacoes", date(2026, 12, 19))]


def test_export_collections_requires_manifest(tmp_path: Path) -> None:
    """Without a manifest the site would have no collection date, so fail clearly."""
    with pytest.raises(FileNotFoundError):
        export_collections(tmp_path / "manifest.duckdb", tmp_path / "out")
    assert not (tmp_path / "manifest.duckdb").exists()


def test_weekly_schedule_covers_every_source(tmp_path: Path) -> None:
    """A weekly run collects all sources whatever the weekday or day of the month."""
    thursday = date(2026, 12, 17)
    with Manifest(tmp_path / "manifest.duckdb") as manifest:
        _seed_manifest_sources(manifest, ["vereadores", "proposicoes", "gastos"])
        manifest.record_collection("proposicoes", datetime(2026, 12, 10, 12, tzinfo=UTC))
        sched = decide_schedule(thursday, manifest, weekly=True)
    assert all(dec.run_ingest for dec in sched.values())
    assert {dec.reason for dec in sched.values()} == {"weekly"}


def test_weekly_schedule_sweeps_proposicoes_after_a_missed_week(tmp_path: Path) -> None:
    """A gap longer than the recent window would lose updates, so sweep the legislature."""
    last = datetime(2026, 12, 1, 12, tzinfo=UTC)
    with Manifest(tmp_path / "manifest.duckdb") as manifest:
        manifest.record_collection("proposicoes", last)
        on_time = decide_schedule((last + timedelta(days=7)).date(), manifest, weekly=True)
        late = decide_schedule((last + timedelta(days=15)).date(), manifest, weekly=True)
    assert on_time["proposicoes"].proposicoes_since is None
    assert late["proposicoes"].proposicoes_since == date(2025, 1, 1)
