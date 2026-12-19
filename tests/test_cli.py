"""Tests for the CMPA command-line interface."""

import re
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from typer.testing import CliRunner

from cmpa.cli import app
from cmpa.config import Settings
from cmpa.manifest import Manifest
from cmpa.storage import LocalStorage, R2Storage

runner = CliRunner()
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
SESSOES_FIXTURES_DIR = Path(__file__).parent / "fixtures" / "sessoes"
PROPOSICOES_FIXTURES_DIR = Path(__file__).parent / "fixtures" / "proposicoes"
GASTOS_FIXTURES_DIR = Path(__file__).parent / "fixtures" / "gastos"


def plain(output: str) -> str:
    """Strip ANSI styles that Typer/Rich forces when running on GitHub Actions."""
    return ANSI_ESCAPE.sub("", output)


def test_cli_help() -> None:
    """Root --help displays available commands."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "ingest" in plain(result.stdout)
    assert "extract" in plain(result.stdout)
    assert "run" in plain(result.stdout)
    assert "export" in plain(result.stdout)
    assert "summary" in plain(result.stdout)


def test_ingest_help() -> None:
    """Ingest --help displays expected options."""
    result = runner.invoke(app, ["ingest", "--help"])
    assert result.exit_code == 0
    assert "--source" in plain(result.stdout)
    assert "--since" in plain(result.stdout)
    assert "--full" in plain(result.stdout)


def test_extract_help() -> None:
    """Extract --help displays expected options."""
    result = runner.invoke(app, ["extract", "--help"])
    assert result.exit_code == 0
    assert "--source" in plain(result.stdout)
    assert "--reprocess" in plain(result.stdout)
    assert "--input" in plain(result.stdout)
    assert "--output" in plain(result.stdout)


def test_run_help() -> None:
    """Run --help displays expected options."""
    result = runner.invoke(app, ["run", "--help"])
    assert result.exit_code == 0
    assert "--full" in plain(result.stdout)
    assert "--date" in plain(result.stdout)


def test_export_and_summary_help() -> None:
    """Export and summary --help display expected options."""
    export_res = runner.invoke(app, ["export", "--help"])
    assert export_res.exit_code == 0
    assert "--warehouse" in plain(export_res.stdout)
    assert "--output" in plain(export_res.stdout)
    assert "--schema" in plain(export_res.stdout)

    summary_res = runner.invoke(app, ["summary", "--help"])
    assert summary_res.exit_code == 0
    assert "--summary-path" in plain(summary_res.stdout)
    assert "--dbt-results" in plain(summary_res.stdout)
    assert "--format" in plain(summary_res.stdout)
    assert "--check" in plain(summary_res.stdout)


def test_extract_sessoes_offline_fixtures(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """cmpa extract --source sessoes runs offline against fixture PDFs."""
    monkeypatch.setenv("CMPA_DATA_DIR", str(tmp_path / "data"))
    from cmpa.config import get_settings

    get_settings.cache_clear()
    out_dir = tmp_path / "out"
    result = runner.invoke(
        app,
        [
            "extract",
            "--source",
            "sessoes",
            "--input",
            str(SESSOES_FIXTURES_DIR),
            "--output",
            str(out_dir),
        ],
    )
    get_settings.cache_clear()

    assert result.exit_code == 0
    sessao_files = list((out_dir / "sessao").glob("*.parquet"))
    presenca_files = list((out_dir / "presenca_bruta").glob("*.parquet"))
    assert len(sessao_files) == 5
    assert len(presenca_files) == 3
    total_presencas = sum(pq.read_table(path).num_rows for path in presenca_files)
    assert total_presencas == 36 + 33 + 35


def test_extract_proposicoes_offline_fixtures(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """cmpa extract --source proposicoes runs offline against fixture HTMLs."""
    monkeypatch.setenv("CMPA_DATA_DIR", str(tmp_path / "data"))
    from cmpa.config import get_settings

    get_settings.cache_clear()
    out_dir = tmp_path / "out"
    result = runner.invoke(
        app,
        [
            "extract",
            "--source",
            "proposicoes",
            "--input",
            str(PROPOSICOES_FIXTURES_DIR),
            "--output",
            str(out_dir),
        ],
    )
    get_settings.cache_clear()

    assert result.exit_code == 0
    prop_files = list((out_dir / "proposicao").glob("*.parquet"))
    assert len(prop_files) == 6
    total_rows = sum(pq.read_table(path).num_rows for path in prop_files)
    assert total_rows == 6


def test_extract_gastos_offline_fixtures(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """cmpa extract --source gastos runs offline against fixture JSONs."""
    monkeypatch.setenv("CMPA_DATA_DIR", str(tmp_path / "data"))
    from cmpa.config import get_settings

    get_settings.cache_clear()
    out_dir = tmp_path / "out"
    result = runner.invoke(
        app,
        [
            "extract",
            "--source",
            "gastos",
            "--input",
            str(GASTOS_FIXTURES_DIR),
            "--output",
            str(out_dir),
        ],
    )
    get_settings.cache_clear()

    assert result.exit_code == 0
    gasto_files = list((out_dir / "gasto_lancamento").glob("*.parquet"))
    assert len(gasto_files) == 3
    total_rows = sum(pq.read_table(path).num_rows for path in gasto_files)
    assert total_rows == 6 + 4 + 9


def test_cli_export_and_summary(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """cmpa export writes marts parquet and cmpa summary checks status codes."""
    import json

    import duckdb

    data_dir = tmp_path / "data"
    wh_path = data_dir / "warehouse" / "cmpa.duckdb"
    wh_path.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(wh_path))
    conn.execute("CREATE SCHEMA main_marts")
    conn.execute("CREATE TABLE main_marts.dim_vereador AS SELECT 1 AS vereador_sk, 'Ana' AS nome")
    conn.close()

    with Manifest(data_dir / "manifest.duckdb") as manifest:
        manifest.record_collection("vereadores")

    results_path = tmp_path / "transform" / "target" / "run_results.json"
    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(
        json.dumps({"results": [{"unique_id": "test.cmpa.ok", "status": "pass"}]}),
        encoding="utf-8",
    )

    summary_path = data_dir / "run_summary.json"
    summary_path.write_text(
        json.dumps(
            {"started_at": "2026-12-17T09:17:00+00:00", "downloaded": 2, "extract_errors": 0}
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("CMPA_DATA_DIR", str(data_dir))
    from cmpa.config import get_settings

    get_settings.cache_clear()
    try:
        export_res = runner.invoke(app, ["export"])
        assert export_res.exit_code == 0
        assert (data_dir / "export" / "dim_vereador.parquet").is_file()
        assert (data_dir / "export" / "coleta.parquet").is_file()

        md_res = runner.invoke(
            app,
            ["summary", "--dbt-results", str(results_path), "--check"],
        )
        assert md_res.exit_code == 0
        assert "Resumo da execução do pipeline" in md_res.stdout

        json_res = runner.invoke(
            app,
            ["summary", "--dbt-results", str(results_path), "--format", "json"],
        )
        assert json_res.exit_code == 0
        assert json.loads(json_res.stdout)["dbt_status"] == "pass"

        summary_path.write_text(
            json.dumps({"extract_errors": 1}),
            encoding="utf-8",
        )
        fail_res = runner.invoke(
            app,
            ["summary", "--dbt-results", str(results_path), "--check"],
        )
        assert fail_res.exit_code == 1
    finally:
        get_settings.cache_clear()


class _StubR2(R2Storage):
    """R2 storage stub that writes the given extracted files on sync."""

    def __init__(self, files: list[str]) -> None:
        self.files = files

    def sync_prefix_to_local(self, prefix: str, base_dir: Path, *, max_workers: int = 16) -> int:
        assert prefix == "extracted/"
        for key in self.files:
            dest = base_dir / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"pq")
        return len(self.files)

    def pull_file(self, key: str, dest: Path) -> bool:
        assert key == "manifest.duckdb"
        if not self.files:
            return False
        dest.write_bytes(b"manifest")
        return True


def test_pull_downloads_extracted_files_without_collecting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pull mirrors extracted/ from R2 so marts can be published without reaching CMPA."""
    monkeypatch.setattr("cmpa.cli.get_settings", lambda: Settings(CMPA_DATA_DIR=tmp_path))
    monkeypatch.setattr(
        "cmpa.cli.get_storage",
        lambda _settings: _StubR2(["extracted/votacoes/voto/part-a.parquet"]),
    )
    result = runner.invoke(app, ["pull"])
    assert result.exit_code == 0
    assert (tmp_path / "extracted/votacoes/voto/part-a.parquet").is_file()
    assert (tmp_path / "manifest.duckdb").is_file()


def test_pull_fails_when_r2_has_no_extracted_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An empty bucket must stop the publish before dbt runs on missing files."""
    monkeypatch.setattr("cmpa.cli.get_settings", lambda: Settings(CMPA_DATA_DIR=tmp_path))
    monkeypatch.setattr("cmpa.cli.get_storage", lambda _settings: _StubR2([]))
    assert runner.invoke(app, ["pull"]).exit_code == 1


def test_pull_requires_r2_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Pull makes no sense with local storage and says so."""
    monkeypatch.setattr("cmpa.cli.get_settings", lambda: Settings(CMPA_DATA_DIR=tmp_path))
    monkeypatch.setattr("cmpa.cli.get_storage", lambda _settings: LocalStorage(tmp_path))
    assert runner.invoke(app, ["pull"]).exit_code == 1
