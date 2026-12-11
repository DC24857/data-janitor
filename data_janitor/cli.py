"""Main CLI entry point for data-janitor."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from .cleaner import clean_data, save_outputs
from .config import CleaningConfig, OutputConfig, ReportConfig
from .detector import analyze_dataframe, load_data
from .reporter import generate_markdown_report, generate_config_template, save_report

app = typer.Typer(
    name="data-janitor",
    help="Clean messy CSV/Excel data with automated quality reports",
    add_completion=False,
    rich_markup_mode="rich",
)
console = Console()


def version_callback(value: bool) -> None:
    if value:
        from . import __version__
        console.print(f"data-janitor version: [bold cyan]{__version__}[/bold cyan]")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", "-v", callback=version_callback, is_eager=True, help="Show version and exit"),
    ] = False,
) -> None:
    """data-janitor: Clean messy data with confidence."""
    pass


@app.command()
def clean(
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
        str,
        typer.Option("--keep-duplicates", help="Duplicate handling: first, last, any, none"),
    ] = "first",
) -> None:
    """Clean a CSV or Excel file and generate quality report."""
    input_path = Path(input_file).resolve()

    if output_dir is None:
        output_dir = input_path.parent
    else:
        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

    stem = input_path.stem

    if config_file:
        config = CleaningConfig.from_yaml(config_file)
        console.print(f"[green]Loaded config from {config_file}[/green]")
    else:
        config = CleaningConfig.default()

    if formats:
        config.output.formats = formats
    if null_strategy:
        config.null_handling.strategy = null_strategy
    if fill_value is not None:
        config.null_handling.fill_value = fill_value
        config.null_handling.strategy = "fill"
    if date_formats:
        config.date_parsing.formats = date_formats + config.date_parsing.formats
    if keep_duplicates:
        config.duplicate_handling.keep = keep_duplicates

    if no_report:
        config.report.enabled = False
    if report_path:
        config.report.output_path = str(report_path)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task_load = progress.add_task("Loading data...", total=None)
        try:
            df = load_data(input_path)
        except Exception as e:
            console.print(f"[red]Error loading file: {e}[/red]")
            raise typer.Exit(1)
        progress.update(task_load, completed=True)

        task_analyze = progress.add_task("Analyzing data quality...", total=None)
        quality_report = analyze_dataframe(df, input_path)
        progress.update(task_analyze, completed=True)

        task_clean = progress.add_task("Cleaning data...", total=None)
        cleaned_df, cleaning_result = clean_data(df, config)
        progress.update(task_clean, completed=True)

        task_save = progress.add_task("Saving outputs...", total=None)
        output_paths = save_outputs(cleaned_df, config.output, output_dir, f"{stem}_clean")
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
            report_file = Path(config.report.output_path) if config.report.output_path else output_dir / f"{stem}_quality_report.md"
            cleaning_result.report_path = save_report(report_content, report_file)
            progress.update(task_report, completed=True)

    _print_summary(quality_report, cleaning_result, output_paths, config.report.enabled)


def _print_summary(
    quality_report,
    cleaning_result,
    output_paths: dict[str, Path],
    report_enabled: bool,
) -> None:
    """Print a summary table to console."""
    table = Table(title="Cleaning Summary", show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Original Rows", f"{quality_report.shape[0]:,}")
    table.add_row("Cleaned Rows", f"{cleaning_result.cleaned_shape[0]:,}")
    table.add_row("Rows Removed", f"{quality_report.shape[0] - cleaning_result.cleaned_shape[0]:,}")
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

    console.print(Panel.fit(
        "[green]✓ Cleaning completed successfully![/green]",
        border_style="green",
    ))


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
    df = load_data(input_path := Path(input_file).resolve())
    report = analyze_dataframe(df, input_path, sample_size=sample)

    console.print(Panel.fit(
        f"[bold]File:[/bold] {input_path.name}\n"
        f"[bold]Shape:[/bold] {report.shape[0]:,} rows × {report.shape[1]} columns\n"
        f"[bold]Memory:[/bold] {report.memory_usage_mb:.2f} MB\n"
        f"[bold]Total Nulls:[/bold] {report.total_nulls:,}\n"
        f"[bold]Duplicates:[/bold] {report.total_duplicates:,}",
        title="Data Inspection",
        border_style="blue",
    ))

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