"""Command-line interface for the CMPA data pipeline."""

import json
import signal
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from cmpa.config import get_settings
from cmpa.http import HttpClient
from cmpa.logging import configure_logging, get_logger
from cmpa.manifest import Manifest
from cmpa.pipeline import (
    DEFAULT_DBT_RESULTS_PATH,
    DEFAULT_EXPORT_SUBDIR,
    DEFAULT_MARTS_SCHEMA,
    DEFAULT_TRANSFORM_DIR,
    DEFAULT_WAREHOUSE_SUBPATH,
    MANIFEST_KEY,
    RUN_SUMMARY_FILENAME,
    build_summary,
    export_collections,
    export_marts,
    format_summary_markdown,
    record_collection,
    run_pipeline,
    summary_has_blocking_errors,
)
from cmpa.sources.efetividade import extract_efetividade, ingest_efetividade
from cmpa.sources.gastos import extract_gastos, ingest_gastos
from cmpa.sources.proposicoes import extract_proposicoes, ingest_proposicoes
from cmpa.sources.sessoes import extract_sessoes, ingest_sessoes
from cmpa.sources.vereadores import extract_vereadores, ingest_vereadores
from cmpa.sources.votacoes import VOTACOES_DESDE, extract_votacoes, ingest_votacoes
from cmpa.storage import R2Storage, get_storage, synced_manifest

app = typer.Typer(
    name="cmpa",
    help="Pipeline de dados abertos da Câmara Municipal de Porto Alegre (CMPA).",
    no_args_is_help=True,
)
logger = get_logger(__name__)


class SourceName(StrEnum):
    """Supported data sources for ingestion and extraction."""

    VEREADORES = "vereadores"
    SESSOES = "sessoes"
    PROPOSICOES = "proposicoes"
    GASTOS = "gastos"
    VOTACOES = "votacoes"
    EFETIVIDADE = "efetividade"
    ALL = "all"


class SummaryFormat(StrEnum):
    """Supported output formats for ``cmpa summary``."""

    MARKDOWN = "markdown"
    JSON = "json"


def _parse_iso_date(value: str | None, *, flag: str) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise typer.BadParameter(
            f"Data invalida para {flag}: {value!r}. Use o formato YYYY-MM-DD."
        ) from exc


def _raise_on_sigterm() -> None:
    """Turn SIGTERM (CI cancel/timeout) into KeyboardInterrupt so cleanup blocks run."""

    def _handler(signum: int, frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _handler)


@app.command()
def ingest(
    source: Annotated[
        SourceName,
        typer.Option("--source", help="Fonte de dados a coletar."),
    ],
    since: Annotated[
        str | None,
        typer.Option("--since", help="Data inicial no formato YYYY-MM-DD."),
    ] = None,
    full: Annotated[
        bool,
        typer.Option("--full", help="Ignorar coleta incremental e baixar tudo."),
    ] = False,
) -> None:
    """Baixa e armazena os arquivos brutos das fontes da CMPA."""
    settings = get_settings()
    configure_logging(settings.log_level)
    since_date = _parse_iso_date(since, flag="--since")

    storage = get_storage(settings)
    with (
        synced_manifest(storage, settings.data_dir) as manifest,
        HttpClient.from_settings(settings, bypass_cache=full) as http_client,
    ):
        if source in (SourceName.VEREADORES, SourceName.ALL):
            summary = ingest_vereadores(http_client, storage, manifest, full=full)
            record_collection(manifest, "vereadores", summary)
        if source in (SourceName.SESSOES, SourceName.ALL):
            summary = ingest_sessoes(http_client, storage, manifest, since=since_date, full=full)
            record_collection(manifest, "sessoes", summary)
        if source in (SourceName.PROPOSICOES, SourceName.ALL):
            summary = ingest_proposicoes(
                http_client, storage, manifest, since=since_date, full=full
            )
            record_collection(manifest, "proposicoes", summary)
        if source in (SourceName.GASTOS, SourceName.ALL):
            summary = ingest_gastos(http_client, storage, manifest, since=since_date, full=full)
            record_collection(manifest, "gastos", summary)
        if source in (SourceName.VOTACOES, SourceName.ALL):
            summary = ingest_votacoes(
                http_client, storage, manifest, since=since_date or VOTACOES_DESDE, full=full
            )
            record_collection(manifest, "votacoes", summary)
        if source in (SourceName.EFETIVIDADE, SourceName.ALL):
            summary = ingest_efetividade(http_client, storage, manifest)
            record_collection(manifest, "efetividade", summary)


@app.command()
def extract(
    source: Annotated[
        SourceName,
        typer.Option("--source", help="Fonte de dados a extrair."),
    ],
    reprocess: Annotated[
        bool,
        typer.Option("--reprocess", help="Reprocessar brutos ja extraidos."),
    ] = False,
    input_dir: Annotated[
        Path | None,
        typer.Option("--input", help="Diretorio alternativo de entrada (ex.: fixtures)."),
    ] = None,
    output_dir: Annotated[
        Path | None,
        typer.Option("--output", help="Diretorio alternativo de saida para Parquet."),
    ] = None,
) -> None:
    """Extrai dados estruturados em Parquet a partir dos arquivos brutos."""
    settings = get_settings()
    configure_logging(settings.log_level)

    storage = get_storage(settings)
    manifest_ctx = (
        Manifest(settings.data_dir / "manifest.duckdb")
        if input_dir is not None
        else synced_manifest(storage, settings.data_dir)
    )
    with manifest_ctx as manifest:
        if source in (SourceName.VEREADORES, SourceName.ALL):
            extract_vereadores(
                storage,
                manifest,
                reprocess=reprocess,
                input_dir=input_dir,
                output_dir=output_dir,
            )
        if source in (SourceName.SESSOES, SourceName.ALL):
            extract_sessoes(
                storage,
                manifest,
                reprocess=reprocess,
                input_dir=input_dir,
                output_dir=output_dir,
            )
        if source in (SourceName.PROPOSICOES, SourceName.ALL):
            extract_proposicoes(
                storage,
                manifest,
                reprocess=reprocess,
                input_dir=input_dir,
                output_dir=output_dir,
            )
        if source in (SourceName.GASTOS, SourceName.ALL):
            extract_gastos(
                storage,
                manifest,
                reprocess=reprocess,
                input_dir=input_dir,
                output_dir=output_dir,
            )
        if source in (SourceName.VOTACOES, SourceName.ALL):
            extract_votacoes(storage, manifest, reprocess=reprocess)
        if source in (SourceName.EFETIVIDADE, SourceName.ALL):
            extract_efetividade(storage, manifest, reprocess=reprocess)


@app.command()
def run(
    full: Annotated[
        bool,
        typer.Option("--full", help="Executar coleta e extracao completas em todas as fontes."),
    ] = False,
    weekly: Annotated[
        bool,
        typer.Option("--weekly", help="Coletar todas as fontes, so com o que mudou."),
    ] = False,
    run_date: Annotated[
        str | None,
        typer.Option("--date", help="Data de referencia YYYY-MM-DD para regras de frequencia."),
    ] = None,
) -> None:
    """Executa ingestao e extracao respeitando a frequencia por fonte."""
    settings = get_settings()
    configure_logging(settings.log_level)
    parsed_date = _parse_iso_date(run_date, flag="--date")
    _raise_on_sigterm()
    run_pipeline(settings, full=full, weekly=weekly, run_date=parsed_date)


@app.command()
def pull() -> None:
    """Baixa do R2 o manifesto e os dados ja extraidos, sem acessar a CMPA."""
    settings = get_settings()
    configure_logging(settings.log_level)
    storage = get_storage(settings)
    if not isinstance(storage, R2Storage):
        typer.echo("cmpa pull exige CMPA_STORAGE=r2.", err=True)
        raise typer.Exit(code=1)

    downloaded = storage.sync_prefix_to_local("extracted/", settings.data_dir)
    if next((settings.data_dir / "extracted").rglob("*.parquet"), None) is None:
        typer.echo("Nenhum Parquet extraido no R2: rode a coleta antes de publicar.", err=True)
        raise typer.Exit(code=1)
    if not storage.pull_file(MANIFEST_KEY, settings.data_dir / MANIFEST_KEY):
        typer.echo("Manifesto ausente no R2: rode a coleta antes de publicar.", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Arquivos baixados do R2: {downloaded}")


@app.command()
def export(
    warehouse: Annotated[
        Path | None,
        typer.Option(
            "--warehouse",
            help="Caminho para o banco DuckDB (padrao: data/warehouse/cmpa.duckdb).",
        ),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            help="Diretorio de saida para os Parquet (padrao: data/export).",
        ),
    ] = None,
    schema: Annotated[
        str,
        typer.Option("--schema", help="Schema DuckDB dos marts a exportar."),
    ] = DEFAULT_MARTS_SCHEMA,
    manifest: Annotated[
        Path | None,
        typer.Option("--manifest", help="Caminho do manifesto (padrao: data/manifest.duckdb)."),
    ] = None,
) -> None:
    """Exporta para Parquet os marts e a data da ultima coleta de cada fonte."""
    settings = get_settings()
    configure_logging(settings.log_level)
    warehouse_path = warehouse or (settings.data_dir / DEFAULT_WAREHOUSE_SUBPATH)
    output_dir = output or (settings.data_dir / DEFAULT_EXPORT_SUBDIR)

    try:
        result = export_marts(warehouse_path, output_dir, schema=schema)
        export_collections(manifest or settings.data_dir / MANIFEST_KEY, output_dir)
    except (FileNotFoundError, ValueError) as exc:
        logger.error("export_failed", error=str(exc))
        typer.echo(f"Erro ao exportar marts: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Exportadas {len(result.tables)} tabelas de '{result.schema}' para {result.output_dir}"
    )


@app.command()
def summary(
    summary_path: Annotated[
        Path | None,
        typer.Option("--summary-path", help="Caminho do run_summary.json."),
    ] = None,
    warehouse: Annotated[
        Path | None,
        typer.Option("--warehouse", help="Caminho para o banco DuckDB."),
    ] = None,
    dbt_results: Annotated[
        Path | None,
        typer.Option("--dbt-results", help="Caminho para transform/target/run_results.json."),
    ] = None,
    output_format: Annotated[
        SummaryFormat,
        typer.Option("--format", help="Formato de saida do resumo."),
    ] = SummaryFormat.MARKDOWN,
    check: Annotated[
        bool,
        typer.Option("--check", help="Retornar codigo 1 se houver erro de extracao ou falha dbt."),
    ] = False,
) -> None:
    """Consolida e imprime o resumo da execucao para o GitHub Actions."""
    settings = get_settings()
    configure_logging(settings.log_level)

    resolved_summary = summary_path or (settings.data_dir / RUN_SUMMARY_FILENAME)
    resolved_warehouse = warehouse or (settings.data_dir / DEFAULT_WAREHOUSE_SUBPATH)
    resolved_dbt_results = dbt_results or DEFAULT_DBT_RESULTS_PATH

    if dbt_results is not None:
        candidate_dir = dbt_results.parent.parent
        transform_dir = candidate_dir if candidate_dir.is_dir() else DEFAULT_TRANSFORM_DIR
    else:
        transform_dir = DEFAULT_TRANSFORM_DIR

    payload = build_summary(
        resolved_summary,
        warehouse_path=resolved_warehouse,
        dbt_results_path=resolved_dbt_results,
        transform_dir=transform_dir,
    )

    if output_format == SummaryFormat.JSON:
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        typer.echo(format_summary_markdown(payload), nl=False)

    if check and summary_has_blocking_errors(payload):
        raise typer.Exit(code=1)
