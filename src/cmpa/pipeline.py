"""Pipeline orchestration, DuckDB mart export, and run summary helpers."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from cmpa.config import Settings
from cmpa.http import HttpClient
from cmpa.logging import get_logger
from cmpa.manifest import Manifest
from cmpa.sources.efetividade import extract_efetividade, ingest_efetividade
from cmpa.sources.gastos import extract_gastos, ingest_gastos
from cmpa.sources.proposicoes import (
    CURRENT_LEGISLATURA_START as PROPOSICOES_LEGISLATURA_START,
)
from cmpa.sources.proposicoes import extract_proposicoes, ingest_proposicoes
from cmpa.sources.sessoes import extract_sessoes, ingest_sessoes
from cmpa.sources.vereadores import extract_vereadores, ingest_vereadores
from cmpa.sources.votacoes import extract_votacoes, ingest_votacoes
from cmpa.storage import (
    R2Storage,
    Storage,
    _write_bytes_atomic,
    get_storage,
    push_manifest,
    synced_manifest,
)

BRASILIA_TZ = ZoneInfo("America/Sao_Paulo")
RUN_SUMMARY_FILENAME = "run_summary.json"
DEFAULT_WAREHOUSE_SUBPATH = Path("warehouse/cmpa.duckdb")
DEFAULT_EXPORT_SUBDIR = Path("export")
DEFAULT_DBT_RESULTS_PATH = Path("transform/target/run_results.json")
DEFAULT_TRANSFORM_DIR = Path("transform")
DEFAULT_MARTS_SCHEMA = "main_marts"
MANIFEST_KEY = "manifest.duckdb"

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class SourceScheduleDecision:
    """Scheduling decision for a single pipeline source."""

    source: str
    run_ingest: bool
    reason: str
    proposicoes_since: date | None = None


@dataclass(frozen=True, slots=True)
class ExportedTable:
    """Metadata for a single exported Parquet table."""

    table: str
    path: Path
    rows: int
    bytes: int


@dataclass(slots=True)
class ExportSummary:
    """Summary of a DuckDB mart export run."""

    warehouse_path: Path
    output_dir: Path
    schema: str
    tables: list[ExportedTable] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class DbtRunStatus:
    """Parsed execution status from dbt ``run_results.json``."""

    status: str
    tests_passed: int = 0
    tests_warned: int = 0
    tests_failed: int = 0
    models_succeeded: int = 0
    models_failed: int = 0
    warned_nodes: list[str] = field(default_factory=list)
    failed_nodes: list[str] = field(default_factory=list)


def today_brasilia() -> date:
    """Return the current calendar date in Brasilia timezone."""
    return datetime.now(BRASILIA_TZ).date()


def decide_schedule(
    run_date: date,
    manifest: Manifest,
    *,
    full: bool = False,
    weekly: bool = False,
) -> dict[str, SourceScheduleDecision]:
    """Decide which sources run ingestion on ``run_date`` per ORQUESTRACAO.md."""
    if full:
        return {
            "vereadores": SourceScheduleDecision("vereadores", True, "full"),
            "sessoes": SourceScheduleDecision("sessoes", True, "full"),
            "proposicoes": SourceScheduleDecision("proposicoes", True, "full"),
            "gastos": SourceScheduleDecision("gastos", True, "full"),
            "votacoes": SourceScheduleDecision("votacoes", True, "full"),
            "efetividade": SourceScheduleDecision("efetividade", True, "full"),
        }

    if weekly:
        last = manifest.last_collections().get("proposicoes")
        # The recent mode only looks back 14 days: after a missed week, sweep the legislature.
        missed = last is not None and (run_date - last.astimezone(BRASILIA_TZ).date()).days >= 14
        return {
            source: SourceScheduleDecision(
                source,
                True,
                "weekly",
                proposicoes_since=(
                    PROPOSICOES_LEGISLATURA_START if missed and source == "proposicoes" else None
                ),
            )
            for source in (
                "vereadores",
                "sessoes",
                "proposicoes",
                "gastos",
                "votacoes",
                "efetividade",
            )
        }

    is_monday = run_date.weekday() == 0
    decisions: dict[str, SourceScheduleDecision] = {}

    if manifest.count_by_source("vereadores") == 0:
        decisions["vereadores"] = SourceScheduleDecision("vereadores", True, "bootstrap_empty")
    elif is_monday:
        decisions["vereadores"] = SourceScheduleDecision("vereadores", True, "weekly_monday")
    else:
        decisions["vereadores"] = SourceScheduleDecision("vereadores", False, "skipped_schedule")

    decisions["sessoes"] = SourceScheduleDecision("sessoes", True, "daily")

    if manifest.count_by_source("proposicoes") == 0:
        decisions["proposicoes"] = SourceScheduleDecision(
            "proposicoes",
            True,
            "bootstrap_empty",
            proposicoes_since=None,
        )
    elif is_monday:
        decisions["proposicoes"] = SourceScheduleDecision(
            "proposicoes",
            True,
            "weekly_monday",
            proposicoes_since=PROPOSICOES_LEGISLATURA_START,
        )
    else:
        decisions["proposicoes"] = SourceScheduleDecision(
            "proposicoes",
            True,
            "daily_recent",
            proposicoes_since=None,
        )

    if manifest.count_by_source("gastos") == 0:
        decisions["gastos"] = SourceScheduleDecision("gastos", True, "bootstrap_empty")
    elif run_date.day == 10:
        decisions["gastos"] = SourceScheduleDecision("gastos", True, "monthly_day_10")
    else:
        decisions["gastos"] = SourceScheduleDecision("gastos", False, "skipped_schedule")

    # Listing is newest-first and stops at the cutoff, so a daily pass is cheap.
    decisions["votacoes"] = SourceScheduleDecision("votacoes", True, "daily")

    if manifest.count_by_source("efetividade") == 0:
        decisions["efetividade"] = SourceScheduleDecision("efetividade", True, "bootstrap_empty")
    elif is_monday:
        decisions["efetividade"] = SourceScheduleDecision("efetividade", True, "weekly_monday")
    else:
        decisions["efetividade"] = SourceScheduleDecision("efetividade", False, "skipped_schedule")
    return decisions


def record_collection(manifest: Manifest, source: str, ingest_summary: Any) -> None:
    """Record the collection of ``source`` unless the site gave no answer at all."""
    if ingest_summary.downloaded or ingest_summary.unchanged:
        manifest.record_collection(source)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    encoded = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    _write_bytes_atomic(path, encoded)


def run_pipeline(
    settings: Settings,
    *,
    full: bool = False,
    weekly: bool = False,
    run_date: date | None = None,
    storage: Storage | None = None,
    http_client: HttpClient | None = None,
) -> dict[str, Any]:
    """Execute scheduled ingestion and extraction across all sources and persist run summary."""
    started_at = datetime.now(UTC)
    effective_date = run_date or today_brasilia()
    active_storage = storage or get_storage(settings)

    per_source: dict[str, dict[str, Any]] = {}
    total_downloaded = 0
    total_unchanged = 0
    total_ingest_errors = 0
    total_extracted = 0
    total_extract_errors = 0

    with ExitStack() as stack:
        manifest = stack.enter_context(synced_manifest(active_storage, settings.data_dir))
        if http_client is None:
            active_http = stack.enter_context(HttpClient.from_settings(settings, bypass_cache=full))
        else:
            active_http = http_client

        schedule = decide_schedule(effective_date, manifest, full=full, weekly=weekly)
        logger.info(
            "pipeline_schedule_decided",
            run_date=effective_date.isoformat(),
            full=full,
            schedule={
                name: {"run_ingest": dec.run_ingest, "reason": dec.reason}
                for name, dec in schedule.items()
            },
        )

        runners: list[tuple[str, Callable[[SourceScheduleDecision], Any], Callable[[], Any]]] = [
            (
                "vereadores",
                lambda _dec: ingest_vereadores(active_http, active_storage, manifest, full=full),
                lambda: extract_vereadores(active_storage, manifest, reprocess=full),
            ),
            (
                "sessoes",
                lambda _dec: ingest_sessoes(
                    active_http,
                    active_storage,
                    manifest,
                    full=full,
                    today=effective_date,
                ),
                lambda: extract_sessoes(active_storage, manifest, reprocess=full),
            ),
            (
                "proposicoes",
                lambda dec: ingest_proposicoes(
                    active_http,
                    active_storage,
                    manifest,
                    since=dec.proposicoes_since,
                    full=full,
                    today=effective_date,
                ),
                lambda: extract_proposicoes(active_storage, manifest, reprocess=full),
            ),
            (
                "gastos",
                lambda _dec: ingest_gastos(
                    active_http,
                    active_storage,
                    manifest,
                    full=full,
                    today=effective_date,
                ),
                lambda: extract_gastos(active_storage, manifest, reprocess=full),
            ),
            (
                "votacoes",
                lambda _dec: ingest_votacoes(
                    active_http,
                    active_storage,
                    manifest,
                    full=full,
                    today=effective_date,
                ),
                lambda: extract_votacoes(active_storage, manifest, reprocess=full),
            ),
            (
                "efetividade",
                lambda _dec: ingest_efetividade(active_http, active_storage, manifest),
                lambda: extract_efetividade(active_storage, manifest, reprocess=full),
            ),
        ]

        for source_name, run_ingest_fn, run_extract_fn in runners:
            decision = schedule[source_name]
            downloaded = 0
            unchanged = 0
            ingest_errors = 0

            if decision.run_ingest:
                ingest_summary = run_ingest_fn(decision)
                downloaded = int(ingest_summary.downloaded)
                unchanged = int(ingest_summary.unchanged)
                ingest_errors = int(ingest_summary.errors)
                record_collection(manifest, source_name, ingest_summary)

            extract_summary = run_extract_fn()
            extracted = int(extract_summary.extracted)
            extract_errors = int(extract_summary.errors)
            # Checkpoint per source: a job killed later keeps what is already done.
            push_manifest(active_storage, manifest)

            total_downloaded += downloaded
            total_unchanged += unchanged
            total_ingest_errors += ingest_errors
            total_extracted += extracted
            total_extract_errors += extract_errors

            per_source[source_name] = {
                "ran_ingest": decision.run_ingest,
                "reason": decision.reason,
                "downloaded": downloaded,
                "unchanged": unchanged,
                "ingest_errors": ingest_errors,
                "extracted": extracted,
                "extract_errors": extract_errors,
            }

    if isinstance(active_storage, R2Storage):
        synced_count = active_storage.sync_prefix_to_local("extracted/", settings.data_dir)
        logger.info("r2_extracted_synced", files_downloaded=synced_count)

    finished_at = datetime.now(UTC)
    summary: dict[str, Any] = {
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "run_date": effective_date.isoformat(),
        "full": full,
        "downloaded": total_downloaded,
        "unchanged": total_unchanged,
        "ingest_errors": total_ingest_errors,
        "extracted": total_extracted,
        "extract_errors": total_extract_errors,
        "unresolved_names": None,
        "dbt_status": "pending",
        "sources": per_source,
    }
    _write_json_atomic(settings.data_dir / RUN_SUMMARY_FILENAME, summary)
    logger.info(
        "pipeline_run_completed",
        run_date=effective_date.isoformat(),
        downloaded=total_downloaded,
        unchanged=total_unchanged,
        ingest_errors=total_ingest_errors,
        extracted=total_extracted,
        extract_errors=total_extract_errors,
    )
    return summary


def _quote_ident(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def export_marts(
    warehouse_path: Path,
    output_dir: Path,
    *,
    schema: str = DEFAULT_MARTS_SCHEMA,
) -> ExportSummary:
    """Export all base tables in DuckDB ``schema`` to ZSTD-compressed Parquet files."""
    if not warehouse_path.is_file():
        raise FileNotFoundError(f"DuckDB warehouse not found: {warehouse_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    summary = ExportSummary(warehouse_path=warehouse_path, output_dir=output_dir, schema=schema)

    conn = duckdb.connect(str(warehouse_path), read_only=True)
    try:
        table_rows = conn.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = ? AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """,
            [schema],
        ).fetchall()
        table_names = [str(row[0]) for row in table_rows]
        if not table_names:
            raise ValueError(f"No base tables found in schema '{schema}' of {warehouse_path}")

        quoted_schema = _quote_ident(schema)
        for table_name in table_names:
            quoted_table = _quote_ident(table_name)
            dest_path = output_dir / f"{table_name}.parquet"
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".tmp-{table_name}-", suffix=".parquet", dir=output_dir
            )
            os.close(fd)
            tmp_path = Path(tmp_name)
            try:
                conn.execute(
                    f"COPY (SELECT * FROM {quoted_schema}.{quoted_table}) "
                    f"TO {_quote_literal(str(tmp_path))} (FORMAT PARQUET, COMPRESSION ZSTD)"
                )
                os.replace(tmp_path, dest_path)
            except BaseException:
                if tmp_path.exists():
                    tmp_path.unlink()
                raise

            count_row = conn.execute(
                f"SELECT COUNT(*) FROM {quoted_schema}.{quoted_table}"
            ).fetchone()
            row_count = int(count_row[0]) if count_row is not None else 0
            summary.tables.append(
                ExportedTable(
                    table=table_name,
                    path=dest_path,
                    rows=row_count,
                    bytes=dest_path.stat().st_size,
                )
            )
    finally:
        conn.close()

    exported_names = set(table_names)
    for existing_file in output_dir.glob("*.parquet"):
        if existing_file.stem not in exported_names:
            existing_file.unlink()

    logger.info(
        "export_completed",
        warehouse=str(warehouse_path),
        output_dir=str(output_dir),
        schema=schema,
        tables=len(summary.tables),
        total_rows=sum(item.rows for item in summary.tables),
    )
    return summary


def export_collections(manifest_path: Path, output_dir: Path) -> Path:
    """Export the last collection day of each source to ``coleta.parquet`` for the site."""
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    with Manifest(manifest_path) as manifest:
        collections = manifest.last_collections()

    table = pa.table(
        {
            "fonte": pa.array(list(collections), pa.string()),
            "data_coleta": pa.array(
                [ts.astimezone(BRASILIA_TZ).date() for ts in collections.values()], pa.date32()
            ),
        }
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    dest = output_dir / "coleta.parquet"
    pq.write_table(table, dest, compression="zstd")
    return dest


def parse_dbt_run_results(results_path: Path) -> DbtRunStatus:
    """Parse dbt ``target/run_results.json`` into overall status and test counts."""
    if not results_path.is_file():
        return DbtRunStatus(status="not_run")

    payload = json.loads(results_path.read_text(encoding="utf-8"))
    results = payload.get("results", [])

    tests_passed = 0
    tests_warned = 0
    tests_failed = 0
    models_succeeded = 0
    models_failed = 0
    warned_nodes: list[str] = []
    failed_nodes: list[str] = []

    for entry in results:
        unique_id = str(entry.get("unique_id", ""))
        node_status = str(entry.get("status", "")).lower()
        is_test = unique_id.startswith("test.")

        if node_status == "warn":
            if is_test:
                tests_warned += 1
            warned_nodes.append(unique_id)
        elif node_status in {"fail", "error"}:
            if is_test:
                tests_failed += 1
            else:
                models_failed += 1
            failed_nodes.append(unique_id)
        elif node_status in {"pass", "success"}:
            if is_test:
                tests_passed += 1
            else:
                models_succeeded += 1

    if failed_nodes:
        overall = "fail"
    elif warned_nodes:
        overall = "pass_with_warnings"
    else:
        overall = "pass"

    return DbtRunStatus(
        status=overall,
        tests_passed=tests_passed,
        tests_warned=tests_warned,
        tests_failed=tests_failed,
        models_succeeded=models_succeeded,
        models_failed=models_failed,
        warned_nodes=warned_nodes,
        failed_nodes=failed_nodes,
    )


def count_unresolved_names(
    warehouse_path: Path,
    *,
    transform_dir: Path | None = None,
) -> int | None:
    """Count rows in ``main_intermediate.int_nomes_nao_resolvidos`` if available."""
    if not warehouse_path.is_file():
        return None

    search_dir = transform_dir if transform_dir is not None else DEFAULT_TRANSFORM_DIR
    conn = duckdb.connect(str(warehouse_path), read_only=True)
    try:
        if search_dir.is_dir():
            conn.execute(f"SET file_search_path = {_quote_literal(str(search_dir.resolve()))}")
        exists_row = conn.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'main_intermediate'
              AND table_name = 'int_nomes_nao_resolvidos'
            LIMIT 1
            """
        ).fetchone()
        if exists_row is None:
            return None
        row = conn.execute(
            "SELECT COUNT(*) FROM main_intermediate.int_nomes_nao_resolvidos"
        ).fetchone()
        return int(row[0]) if row is not None else None
    except duckdb.Error as exc:
        logger.warning("unresolved_names_query_failed", error=str(exc))
        return None
    finally:
        conn.close()


def build_summary(
    summary_path: Path,
    *,
    warehouse_path: Path,
    dbt_results_path: Path,
    transform_dir: Path | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Load ``run_summary.json`` and enrich it with dbt test status and unresolved names."""
    if summary_path.is_file():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    else:
        summary = {
            "started_at": None,
            "finished_at": None,
            "run_date": None,
            "full": False,
            "downloaded": 0,
            "unchanged": 0,
            "ingest_errors": 0,
            "extracted": 0,
            "extract_errors": 0,
            "sources": {},
        }

    dbt_info = parse_dbt_run_results(dbt_results_path)
    unresolved_names = count_unresolved_names(warehouse_path, transform_dir=transform_dir)

    summary["unresolved_names"] = unresolved_names
    summary["dbt_status"] = dbt_info.status
    summary["dbt_tests"] = {
        "passed": dbt_info.tests_passed,
        "warned": dbt_info.tests_warned,
        "failed": dbt_info.tests_failed,
        "warned_nodes": dbt_info.warned_nodes,
        "failed_nodes": dbt_info.failed_nodes,
    }

    if persist:
        _write_json_atomic(summary_path, summary)

    return summary


def summary_has_blocking_errors(summary: dict[str, Any]) -> bool:
    """Return whether extraction errors or dbt failures should fail the pipeline."""
    extract_errors = int(summary.get("extract_errors") or 0)
    dbt_status = str(summary.get("dbt_status") or "")
    return extract_errors > 0 or dbt_status == "fail"


def format_summary_markdown(summary: dict[str, Any]) -> str:
    """Render a pipeline run summary dictionary as GitHub-flavored Markdown."""
    dbt_tests = summary.get("dbt_tests") or {}
    unresolved = summary.get("unresolved_names")
    unresolved_str = str(unresolved) if unresolved is not None else "n/d"

    lines = [
        "## Resumo da execução do pipeline",
        "",
        "| Métrica | Valor |",
        "|---|---|",
        f"| Início (UTC) | `{summary.get('started_at') or 'n/d'}` |",
        f"| Data de referência (BRT) | `{summary.get('run_date') or 'n/d'}` |",
        f"| Modo completo (`--full`) | `{bool(summary.get('full', False))}` |",
        f"| Baixados | {int(summary.get('downloaded') or 0)} |",
        f"| Inalterados | {int(summary.get('unchanged') or 0)} |",
        f"| Erros de coleta | {int(summary.get('ingest_errors') or 0)} |",
        f"| Extraídos | {int(summary.get('extracted') or 0)} |",
        f"| Erros de extração | {int(summary.get('extract_errors') or 0)} |",
        f"| Nomes não resolvidos | {unresolved_str} |",
        f"| Status dbt | `{summary.get('dbt_status') or 'n/d'}` |",
        (
            f"| Testes dbt (pass / warn / fail) | "
            f"{int(dbt_tests.get('passed') or 0)} / "
            f"{int(dbt_tests.get('warned') or 0)} / "
            f"{int(dbt_tests.get('failed') or 0)} |"
        ),
    ]

    sources = summary.get("sources") or {}
    if isinstance(sources, dict) and sources:
        lines.extend(
            [
                "",
                "### Por fonte",
                "",
                "| Fonte | Coleta | Motivo | Baixados | Inalterados | Extraídos | Erros |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for name, item in sources.items():
            ran = "sim" if item.get("ran_ingest") else "não"
            total_err = int(item.get("ingest_errors") or 0) + int(item.get("extract_errors") or 0)
            lines.append(
                f"| `{name}` | {ran} | `{item.get('reason', '')}` | "
                f"{int(item.get('downloaded') or 0)} | "
                f"{int(item.get('unchanged') or 0)} | "
                f"{int(item.get('extracted') or 0)} | "
                f"{total_err} |"
            )

    failed_nodes = dbt_tests.get("failed_nodes") or []
    if failed_nodes:
        lines.extend(["", "### Falhas no dbt", ""])
        lines.extend(f"- `{node}`" for node in failed_nodes)

    warned_nodes = dbt_tests.get("warned_nodes") or []
    if warned_nodes:
        lines.extend(["", "### Avisos no dbt", ""])
        lines.extend(f"- `{node}`" for node in warned_nodes)

    return "\n".join(lines) + "\n"
