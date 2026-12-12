"""Main CLI entry point for data-janitor."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from . import __version__
from .cleaner import clean_data, save_outputs
from .config import CleaningConfig
from .detector import analyze_dataframe, load_data
from .reporter import generate_config_template, generate_markdown_report, save_report

if TYPE_CHECKING:
    from .config import CleaningResult
    from .detector import DataQualityReport

app = typer.Typer(
    name="data-janitor",
    help="Clean messy CSV/Excel data with automated quality reports",
    add_completion=False,
    rich_markup_mode="rich",
)
console = Console()

NULL_STRATEGIES = ("drop", "fill", "interpolate")
DUPLICATE_KEEP = ("first", "last", "any", "none")
OUTPUT_FORMATS = ("csv", "parquet")


@dataclass
class CliOptions:
    """Command line overrides applied on top of the configuration file."""

    formats: list[str] | None = None
    null_strategy: str | None = None
    fill_value: str | None = None
    date_formats: list[str] | None = None
    keep_duplicates: str | None = None
    no_report: bool = False
    report_path: Path | None = None


def version_callback(value: bool) -> None:
    """Print the version and exit."""
    if value:
        console.print(f"data-janitor version: [bold cyan]{__version__}[/bold cyan]")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-v",
            callback=version_callback,
            is_eager=True,
            help="Show version and exit",
        ),
    ] = False,
) -> None:
    """data-janitor: Clean messy data with confidence."""
    pass


def _validate_choice(value: str | None, allowed: tuple[str, ...], label: str) -> None:
    """Reject an unsupported command line value."""
    if value is not None and value not in allowed:
        choices = ", ".join(allowed)
        message = f"Invalid {label}: '{value}'. Choose from: {choices}"
        raise typer.BadParameter(message)


def _apply_overrides(config: CleaningConfig, options: CliOptions) -> None:
    """Apply the command line overrides to the configuration."""
    _validate_choice(options.null_strategy, NULL_STRATEGIES, "null strategy")
    _validate_choice(options.keep_duplicates, DUPLICATE_KEEP, "duplicate handling")

    if options.formats:
        for fmt in options.formats:
            _validate_choice(fmt, OUTPUT_FORMATS, "output format")
        config.output.formats = list(options.formats)
    if options.null_strategy:
        config.null_handling.strategy = options.null_strategy
    if options.fill_value is not None:
        config.null_handling.fill_value = options.fill_value
        config.null_handling.strategy = "fill"
    if options.date_formats:
        config.date_parsing.formats = list(options.date_formats) + config.date_parsing.formats
    if options.keep_duplicates:
        config.duplicate_handling.keep = options.keep_duplicates
    if options.no_report:
        config.report.enabled = False
    if options.report_path:
        config.report.output_path = str(options.report_path)


def _resolve_output_dir(input_path: Path, output_dir: Path | None) -> Path:
    """Return the directory the cleaned files are written to."""
    if output_dir is None:
        return input_path.parent
    resolved = Path(output_dir).resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _run_pipeline(
    input_path: Path, output_dir: Path, config: CleaningConfig
) -> tuple[DataQualityReport, CleaningResult]:
    """Load, analyse, clean and save a file."""
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task_load = progress.add_task("Loading data...", total=None)
        try:
            df = load_data(input_path)
        except Exception as err:
            console.print(f"[red]Error loading file: {err}[/red]")
            raise typer.Exit(1) from err
        progress.update(task_load, completed=True)

        task_analyze = progress.add_task("Analyzing data quality...", total=None)
        quality_report = analyze_dataframe(df, input_path)
        progress.update(task_analyze, completed=True)

        task_clean = progress.add_task("Cleaning data...", total=None)
        try:
            cleaned_df, cleaning_result = clean_data(df, config)
        except ValueError as err:
            console.print(f"[red]Error cleaning data: {err}[/red]")
            raise typer.Exit(1) from err
        progress.update(task_clean, completed=True)

        task_save = progress.add_task("Saving outputs...", total=None)
        output_paths = save_outputs(
            cleaned_df, config.output, output_dir, f"{input_path.stem}_clean"
        )
        cleaning_result.output_paths = output_paths
        progress.update(task_save, completed=True)

        if config.report.enabled:
            task_report = progress.add_task("Generating report...", total=None)
            report_content = generate_markdown_report(
                quality_report,
                cleaning_result,
                config.report,
                output_paths,
            )
            report_file = _resolve_report_path(config, output_dir, input_path.stem)
            cleaning_result.report_path = save_report(report_content, report_file)
            progress.update(task_report, completed=True)

    return quality_report, cleaning_result


def _resolve_report_path(config: CleaningConfig, output_dir: Path, stem: str) -> Path:
    """Return the path the quality report is written to."""
    if config.report.output_path:
        return Path(config.report.output_path)
    return output_dir / f"{stem}_quality_report.md"


@app.command()
def clean(  # noqa: PLR0913, PLR0917 - the options are the public CLI surface
    input_file: Annotated[
        Path,
        typer.Argument(help="Input CSV or Excel file to clean", exists=True, readable=True),
    ],
    output_dir: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Output directory (default: same as input)"),
    ] = None,
    config_file: Annotated[
        Path | None,
        typer.Option("--config", "-c", help="YAML configuration file", exists=True, readable=True),
    ] = None,
    formats: Annotated[
        list[str] | None,
        typer.Option("--format", "-f", help="Output formats (parquet, csv)"),
    ] = None,
    no_report: Annotated[
        bool,
        typer.Option("--no-report", help="Skip generating quality report"),
    ] = False,
    report_path: Annotated[
        Path | None,
        typer.Option("--report", "-r", help="Custom report output path"),
    ] = None,
    null_strategy: Annotated[
        str | None,
        typer.Option("--null-strategy", help="Null handling: drop, fill, interpolate"),
    ] = None,
    fill_value: Annotated[
        str | None,
        typer.Option("--fill-value", help="Value to fill nulls with (when using fill strategy)"),
    ] = None,
    date_formats: Annotated[
        list[str] | None,
        typer.Option("--date-format", help="Additional date formats to try"),
    ] = None,
    keep_duplicates: Annotated[
        str | None,
        typer.Option("--keep-duplicates", help="Duplicate handling: first, last, any, none"),
    ] = None,
) -> None:
    """Clean a CSV or Excel file and generate quality report."""
    input_path = Path(input_file).resolve()
    target_dir = _resolve_output_dir(input_path, output_dir)

    if config_file:
        config = CleaningConfig.from_yaml(config_file)
        console.print(f"[green]Loaded config from {config_file}[/green]")
    else:
        config = CleaningConfig.default()

    _apply_overrides(
        config,
        CliOptions(
            formats=formats,
            null_strategy=null_strategy,
            fill_value=fill_value,
            date_formats=date_formats,
            keep_duplicates=keep_duplicates,
            no_report=no_report,
            report_path=report_path,
        ),
    )

    quality_report, cleaning_result = _run_pipeline(input_path, target_dir, config)
    _print_summary(
        quality_report, cleaning_result, cleaning_result.output_paths, config.report.enabled
    )


def _print_summary(
    quality_report: DataQualityReport,
    cleaning_result: CleaningResult,
    output_paths: dict[str, Path],
    report_enabled: bool,
) -> None:
    """Print a summary table to console."""
    table = Table(title="Cleaning Summary", show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Original Rows", f"{quality_report.shape[0]:,}")
    table.add_row("Cleaned Rows", f"{cleaning_result.cleaned_shape[0]:,}")
    rows_removed = quality_report.shape[0] - cleaning_result.cleaned_shape[0]
    table.add_row("Rows Removed", f"{rows_removed:,}")
    table.add_row("Nulls Removed", f"{cleaning_result.nulls_removed:,}")
    table.add_row("Duplicates Removed", f"{cleaning_result.duplicates_removed:,}")
    table.add_row("Dates Parsed", str(cleaning_result.dates_parsed))
    table.add_row("Columns Type Changed", str(len(cleaning_result.columns_type_changed)))

    console.print(table)

    if output_paths:
        console.print("\n[bold]Output Files:[/bold]")
        for fmt, path in output_paths.items():
            console.print(f"  [cyan]{fmt.upper()}:[/cyan] {path}")

    if report_enabled and cleaning_result.report_path:
        console.print(f"\n[bold]Quality Report:[/bold] {cleaning_result.report_path}")

    console.print(
        Panel.fit(
            "[green]Cleaning completed successfully![/green]",
            border_style="green",
        )
    )


@app.command()
def init_config(
    output: Annotated[
        Path,
        typer.Argument(help="Output path for config template"),
    ] = Path("data-janitor-config.yaml"),
) -> None:
    """Generate a sample configuration file."""
    generate_config_template(output)
    console.print(f"[green]Configuration template saved to {output}[/green]")
    console.print("\nEdit this file to customize cleaning behavior, then use with:")
    console.print(f"  [cyan]data-janitor clean your_file.csv --config {output}[/cyan]")


@app.command()
def inspect(
    input_file: Annotated[
        Path,
        typer.Argument(help="Input CSV or Excel file to inspect", exists=True, readable=True),
    ],
    sample: Annotated[
        int,
        typer.Option("--sample", "-s", help="Number of sample rows to show"),
    ] = 5,
) -> None:
    """Inspect a data file without cleaning."""
    input_path = Path(input_file).resolve()
    try:
        df = load_data(input_path)
    except Exception as err:
        console.print(f"[red]Error loading file: {err}[/red]")
        raise typer.Exit(1) from err

    report = analyze_dataframe(df, input_path, sample_size=sample)

    console.print(
        Panel.fit(
            f"[bold]File:[/bold] {input_path.name}\n"
            f"[bold]Shape:[/bold] {report.shape[0]:,} rows x {report.shape[1]} columns\n"
            f"[bold]Memory:[/bold] {report.memory_usage_mb:.2f} MB\n"
            f"[bold]Total Nulls:[/bold] {report.total_nulls:,}\n"
            f"[bold]Duplicates:[/bold] {report.total_duplicates:,}",
            title="Data Inspection",
            border_style="blue",
        )
    )

    table = Table(title="Column Profiles", show_header=True, header_style="bold magenta")
    table.add_column("Column", style="cyan")
    table.add_column("Type", style="yellow")
    table.add_column("Nulls", justify="right")
    table.add_column("Null %", justify="right")
    table.add_column("Unique", justify="right")
    table.add_column("Inferred", style="green")

    for col in report.columns:
        inferred = []
        if col.is_numeric:
            inferred.append("numeric")
        if col.is_date:
            inferred.append("date")
        if col.is_boolean:
            inferred.append("bool")
        if col.is_categorical:
            inferred.append("categorical")

        table.add_row(
            col.name,
            col.dtype,
            f"{col.null_count:,}",
            f"{col.null_percentage:.1f}%",
            f"{col.unique_count:,}",
            ", ".join(inferred) if inferred else "string",
        )

    console.print(table)

    if report.total_duplicates > 0:
        console.print(f"\n[yellow]Found {report.total_duplicates:,} duplicate rows[/yellow]")


if __name__ == "__main__":
    app()
