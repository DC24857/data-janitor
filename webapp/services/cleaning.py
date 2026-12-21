"""Analysis and cleaning service used by the web API.

The service wraps the ``data_janitor`` core: it loads a file, turns the quality
report into a list of concrete, previewable issues, and runs the cleaning
pipeline with the options chosen in the web interface.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import polars as pl

from data_janitor.cleaner import clean_data, order_date_formats
from data_janitor.config import CleaningConfig
from data_janitor.detector import analyze_dataframe, detect_date_format, load_data
from data_janitor.reporter import generate_markdown_report

NullStrategy = Literal["drop", "fill", "interpolate"]
DuplicateKeep = Literal["first", "last", "any", "none"]
Severity = Literal["error", "warning", "info"]

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
MAX_EXAMPLES = 5
FILL_TEXT_DEFAULT = "Sin dato"


def _plural(count: int, singular: str, plural: str) -> str:
    """Return the word that agrees with a count."""
    return singular if count == 1 else plural


class UnsupportedFileError(ValueError):
    """Raised when an uploaded file has an extension the app cannot read."""

    UNSUPPORTED_FORMAT = (
        "Formato no admitido: {suffix}. Usa un archivo .csv, .xlsx o .xls."
    )
    UNREADABLE_FILE = "No se pudo leer el archivo: {error}"


@dataclass(frozen=True)
class CleanOptions:
    """The cleaning choices a user can make from the web interface."""

    null_strategy: NullStrategy = "drop"
    fill_value: str | None = None
    keep_duplicates: DuplicateKeep = "first"
    dayfirst: bool = True
    trim_whitespace: bool = True
    empty_as_null: bool = True
    extra_date_formats: tuple[str, ...] = ()

    def to_cleaning_config(self) -> CleaningConfig:
        """Build the core cleaning configuration for these options.

        The web app resolves the empty values itself, so the core only has to
        drop or interpolate them. The fill value of the user is applied to the
        text columns by the web layer, which is the only one that can keep the
        type of a numeric column when the value does not fit it.
        """
        config = CleaningConfig.default()
        config.null_handling.strategy = self.null_strategy
        if self.null_strategy == "drop":
            # Drop every row that carries an empty value, not only the ones
            # that are mostly empty: the interface promises a clean file.
            config.null_handling.threshold = 0.0
        config.duplicate_handling.keep = self.keep_duplicates
        config.date_parsing.dayfirst = self.dayfirst
        if self.extra_date_formats:
            config.date_parsing.formats = [*self.extra_date_formats, *config.date_parsing.formats]
        config.output.formats = ["csv", "parquet"]
        config.report.enabled = True
        return config


@dataclass
class CellFlag:
    """A single cell that carries a problem."""

    row: int
    column: str


@dataclass
class Issue:
    """A detected data quality problem."""

    code: str
    severity: Severity
    title: str
    description: str
    count: int
    column: str | None = None
    examples: list[Any] = field(default_factory=list)
    cells: list[CellFlag] = field(default_factory=list)

    @property
    def affected_rows(self) -> int:
        """Return how many distinct rows the issue touches."""
        return len({cell.row for cell in self.cells})


@dataclass
class TablePreview:
    """A JSON friendly preview of a table."""

    columns: list[str]
    rows: list[list[Any]]

    @property
    def row_count(self) -> int:
        """Return the number of previewed rows."""
        return len(self.rows)


@dataclass
class AnalysisResult:
    """Everything the interface needs to show about a dirty file."""

    filename: str
    row_count: int
    column_count: int
    issues: list[Issue]
    preview: TablePreview
    column_types: list[dict[str, str]]
    total_issues: int

    @property
    def flagged_cells(self) -> set[tuple[int, str]]:
        """Return every flagged cell as a ``(row, column)`` pair."""
        return {
            (cell.row, cell.column)
            for issue in self.issues
            for cell in issue.cells
        }


@dataclass
class CleaningOutcome:
    """The result of running the cleaning pipeline on an uploaded file."""

    analysis: AnalysisResult
    cleaned_preview: TablePreview
    summary: dict[str, Any]
    artifacts: dict[str, Path]
    report_markdown: str


def to_jsonable(value: Any) -> Any:  # noqa: PLR0911 - one branch per supported type
    """Convert a cell value into something the JSON encoder accepts."""
    if value is None:
        return None
    if isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        return None if math.isnan(value) else value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, list | tuple):
        return [to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    return str(value)


def _preview_of(df: pl.DataFrame, limit: int) -> TablePreview:
    """Build a preview of the first rows of a DataFrame."""
    head = df.head(limit)
    columns = list(head.columns)
    rows = [[to_jsonable(value) for value in row] for row in head.iter_rows()]
    return TablePreview(columns=columns, rows=rows)


def _string_columns(df: pl.DataFrame) -> list[str]:
    """Return the names of the columns holding strings."""
    return [name for name, dtype in zip(df.columns, df.dtypes, strict=True) if dtype == pl.String]


def _count_nulls(df: pl.DataFrame) -> int:
    """Return how many empty cells a frame holds."""
    if df.width == 0:
        return 0
    return int(df.null_count().sum_horizontal().item())


def _trim_whitespace(df: pl.DataFrame) -> pl.DataFrame:
    """Strip surrounding whitespace from every string column."""
    columns = _string_columns(df)
    if not columns:
        return df
    return df.with_columns([pl.col(name).str.strip_chars() for name in columns])


def _empty_strings_to_null(df: pl.DataFrame) -> pl.DataFrame:
    """Turn blank strings into real nulls so the null strategy can handle them."""
    columns = _string_columns(df)
    if not columns:
        return df
    return df.with_columns(
        [
            pl.when(pl.col(name).str.strip_chars() == "")
            .then(None)
            .otherwise(pl.col(name))
            .alias(name)
            for name in columns
        ]
    )


def _coerce_number(value: str | None, dtype: pl.DataType) -> Any:
    """Return a fill value that fits a numeric column, falling back to zero."""
    if value is not None:
        try:
            coerced = pl.select(pl.lit(value).cast(dtype, strict=True)).to_series()[0]
        except pl.exceptions.PolarsError:
            coerced = None
        if coerced is not None:
            return coerced
    return pl.select(pl.lit(0).cast(dtype, strict=True)).to_series()[0]


def _fill_nulls_for_web(df: pl.DataFrame, fill_value: str | None) -> pl.DataFrame:
    """Replace the empty values of every column with a neutral placeholder.

    Text columns get a readable placeholder so the cell no longer looks empty,
    numbers fall back to zero and dates are left alone: a missing date cannot
    be invented without lying about the data.
    """
    expressions: list[pl.Expr] = []
    for name in df.columns:
        series = df[name]
        if series.null_count() == 0:
            continue
        dtype = series.dtype
        if dtype == pl.String:
            expressions.append(pl.col(name).fill_null(fill_value or FILL_TEXT_DEFAULT))
        elif dtype.is_numeric():
            expressions.append(pl.col(name).fill_null(_coerce_number(fill_value, dtype)))
        elif dtype == pl.Boolean:
            expressions.append(pl.col(name).fill_null(False))
    if not expressions:
        return df
    return df.with_columns(expressions)


def _detect_whitespace_issues(df: pl.DataFrame, max_cells: int) -> list[Issue]:
    """Find cells that carry leading or trailing whitespace."""
    issues: list[Issue] = []
    for name in _string_columns(df):
        series = df[name]
        mask = series.fill_null("") != series.fill_null("").str.strip_chars()
        positions = [index for index, flag in enumerate(mask.to_list()) if flag]
        if not positions:
            continue
        examples = [series[index] for index in positions[:MAX_EXAMPLES]]
        issues.append(
            Issue(
                code="whitespace",
                severity="warning",
                title="Espacios sobrantes",
                description=(
                    f"La columna «{name}» tiene {len(positions)} "
                    f"{_plural(len(positions), 'valor', 'valores')} con espacios al inicio o al final."
                ),
                count=len(positions),
                column=name,
                examples=[to_jsonable(example) for example in examples],
                cells=[CellFlag(row=index, column=name) for index in positions[:max_cells]],
            )
        )
    return issues


def _detect_null_issues(df: pl.DataFrame, max_cells: int) -> list[Issue]:
    """Find empty cells in every column."""
    issues: list[Issue] = []
    for name in df.columns:
        series = df[name]
        positions = [index for index, value in enumerate(series.to_list()) if value is None]
        if not positions:
            continue
        issues.append(
            Issue(
                code="nulls",
                severity="error",
                title="Valores vacíos",
                description=(
                    f"La columna «{name}» tiene {len(positions)} "
                    f"{_plural(len(positions), 'celda vacía', 'celdas vacías')} "
                    f"({len(positions) / max(df.height, 1) * 100:.1f}% de las filas)."
                ),
                count=len(positions),
                column=name,
                cells=[CellFlag(row=index, column=name) for index in positions[:max_cells]],
            )
        )
    return issues


def _detect_empty_string_issues(df: pl.DataFrame, max_cells: int) -> list[Issue]:
    """Find blank strings, which are empty values written as text."""
    issues: list[Issue] = []
    for name in _string_columns(df):
        series = df[name]
        positions = [
            index for index, value in enumerate(series.to_list()) if isinstance(value, str) and not value.strip()
        ]
        if not positions:
            continue
        issues.append(
            Issue(
                code="empty_strings",
                severity="error",
                title="Cadenas vacías",
                description=(
                    f"La columna «{name}» tiene {len(positions)} "
                    f"{_plural(len(positions), 'valor', 'valores')} que son texto vacío "
                    "y no valores nulos reales."
                ),
                count=len(positions),
                column=name,
                cells=[CellFlag(row=index, column=name) for index in positions[:max_cells]],
            )
        )
    return issues


def _detect_duplicate_issues(df: pl.DataFrame, max_cells: int) -> list[Issue]:
    """Find rows that repeat another row exactly.

    Polars flags every member of a duplicate group, but only the extra copies
    disappear when cleaning, so the count reports the copies that will be
    removed while the cells point at the whole group.
    """
    if df.height == 0:
        return []
    mask = df.is_duplicated()
    positions = [index for index, flag in enumerate(mask.to_list()) if flag]
    if not positions:
        return []
    removed = df.height - df.unique(maintain_order=True).height
    return [
        Issue(
            code="duplicates",
            severity="error",
            title="Filas duplicadas",
            description=(
                f"{removed} {_plural(removed, 'fila es', 'filas son')} una copia exacta de otra "
                "fila y se eliminan al limpiar."
            ),
            count=removed,
            examples=[to_jsonable(df.row(index, named=True)) for index in positions[:MAX_EXAMPLES]],
            cells=[
                CellFlag(row=index, column=name)
                for index in positions[: max_cells // max(df.width, 1) or 1]
                for name in df.columns
            ],
        )
    ]


def _parses_with(value: Any, fmt: str) -> bool:
    """Return True when a value can be read with a date format."""
    try:
        datetime.strptime(str(value), fmt)
    except (ValueError, TypeError):
        return False
    return True


def _format_mask(series: pl.Series, fmt: str) -> pl.Series:
    """Return a mask of the values of a column that read with a date format.

    Polars parses the whole column at once, which is far faster than calling
    :func:`datetime.strptime` once per value. The Python path stays as a
    fallback for the formats Polars does not understand.
    """
    try:
        return series.str.to_datetime(fmt, strict=False).is_not_null()
    except (pl.exceptions.PolarsError, ValueError, TypeError):
        return pl.Series(series.name, [_parses_with(value, fmt) for value in series.to_list()])


def _detect_date_issues(df: pl.DataFrame, max_cells: int) -> list[Issue]:
    """Find date columns that mix several date formats.

    The dominant format is the one that reads the most values, breaking ties
    with the day first preference of the cleaning engine. Only the values that
    are dates written in another known format are reported: a value that is not
    a date at all is a type problem, not a formatting inconsistency.
    """
    issues: list[Issue] = []
    for name in _string_columns(df):
        series = df[name]
        formats = detect_date_format(series)
        if len(formats) < 2:
            continue

        ranked = order_date_formats(formats)
        masks = {fmt: _format_mask(series, fmt) for fmt in ranked}
        counts = {fmt: int(mask.sum()) for fmt, mask in masks.items()}
        best = max(counts.values())
        if best == 0:
            continue
        dominant = next(fmt for fmt in ranked if counts[fmt] == best)

        values = series.to_list()
        inconsistent_positions = []
        for index, value in enumerate(values):
            if value is None or masks[dominant][index]:
                continue
            # Only flag values that are dates in another known format.
            if any(masks[fmt][index] for fmt in ranked):
                inconsistent_positions.append(index)
        if not inconsistent_positions:
            continue

        examples = []
        for index in inconsistent_positions[:MAX_EXAMPLES]:
            value = values[index]
            for fmt in ranked:
                if fmt != dominant and _parses_with(value, fmt):
                    examples.append(f"{value} ({fmt})")
                    break

        issues.append(
            Issue(
                code="mixed_dates",
                severity="warning",
                title="Fechas con formatos mezclados",
                description=(
                    f"La columna «{name}» usa {dominant} como formato principal, pero "
                    f"{len(inconsistent_positions)} "
                    f"{_plural(len(inconsistent_positions), 'fecha usa', 'fechas usan')} "
                    "otro formato."
                ),
                count=len(inconsistent_positions),
                column=name,
                examples=examples,
                cells=[
                    CellFlag(row=index, column=name)
                    for index in inconsistent_positions[:max_cells]
                ],
            )
        )
    return issues


def _detect_type_issues(df: pl.DataFrame, max_cells: int) -> list[Issue]:
    """Find the values that do not fit the type that their column suggests.

    A column that holds mostly numbers but a few odd values is the classic
    dirty export: the numbers are numbers and the stragglers are typos, unit
    symbols or text that slipped in. The cleaning engine refuses to cast such
    a column because it would lose data, so the mismatch is reported here
    instead.
    """
    issues: list[Issue] = []
    for name in _string_columns(df):
        series = df[name]
        values = series.to_list()
        present = [index for index, value in enumerate(values) if value is not None]
        if len(present) < 3:
            continue

        numeric = series.cast(pl.Float64, strict=False).is_not_null().to_list()
        bad = [index for index in present if not numeric[index]]
        if not bad:
            continue
        # A column that is mostly text is not a numeric column with typos.
        if len(bad) > len(present) / 2:
            continue

        issues.append(
            Issue(
                code="type_mismatch",
                severity="warning",
                title="Valores que no encajan en el tipo inferido",
                description=(
                    f"La columna «{name}» parece numérica ({len(present) - len(bad)} de "
                    f"{len(present)} valores), pero {len(bad)} "
                    f"{_plural(len(bad), 'valor no numérico', 'valores no numéricos')}."
                ),
                count=len(bad),
                column=name,
                examples=[to_jsonable(values[index]) for index in bad[:MAX_EXAMPLES]],
                cells=[CellFlag(row=index, column=name) for index in bad[:max_cells]],
            )
        )
    return issues


def _sort_issues(issues: list[Issue]) -> list[Issue]:
    """Order issues by severity and then by how many rows they touch."""
    return sorted(
        issues,
        key=lambda issue: (
            SEVERITY_ORDER.get(issue.severity, 3),
            -issue.count,
            issue.column or "",
        ),
    )


def analyze_frame(
    df: pl.DataFrame, filename: str, max_cells: int, preview_rows: int
) -> AnalysisResult:
    """Turn a raw DataFrame into an analysis the interface can render."""
    issues: list[Issue] = []
    issues.extend(_detect_null_issues(df, max_cells))
    issues.extend(_detect_empty_string_issues(df, max_cells))
    issues.extend(_detect_whitespace_issues(df, max_cells))
    issues.extend(_detect_duplicate_issues(df, max_cells))
    issues.extend(_detect_date_issues(df, max_cells))
    issues.extend(_detect_type_issues(df, max_cells))

    quality_report = analyze_dataframe(df, Path(filename), sample_size=5)
    column_types = [
        {
            "name": profile.name,
            "dtype": profile.dtype,
            "nulls": profile.null_count,
            "null_percentage": round(profile.null_percentage, 2),
            "unique": profile.unique_count,
        }
        for profile in quality_report.columns
    ]

    return AnalysisResult(
        filename=filename,
        row_count=df.height,
        column_count=df.width,
        issues=_sort_issues(issues),
        preview=_preview_of(df, preview_rows),
        column_types=column_types,
        total_issues=sum(issue.count for issue in issues),
    )


def load_uploaded_frame(path: Path) -> pl.DataFrame:
    """Load an uploaded file, raising :class:`UnsupportedFileError` when needed."""
    suffix = path.suffix.lower()
    if suffix not in (".csv", ".xlsx", ".xls"):
        raise UnsupportedFileError(
            UnsupportedFileError.UNSUPPORTED_FORMAT.format(suffix=suffix or "desconocido")
        )
    try:
        return load_data(path)
    except UnsupportedFileError:
        raise
    except Exception as err:  # a malformed file must not crash the request
        raise UnsupportedFileError(
            UnsupportedFileError.UNREADABLE_FILE.format(error=err)
        ) from err


def clean_frame(
    df: pl.DataFrame,
    filename: str,
    options: CleanOptions,
    artifact_dir: Path,
    *,
    max_cells: int,
    preview_rows: int,
) -> CleaningOutcome:
    """Run the cleaning pipeline and persist every downloadable artifact."""
    analysis = analyze_frame(df, filename, max_cells=max_cells, preview_rows=preview_rows)

    working = df
    if options.trim_whitespace:
        working = _trim_whitespace(working)
    if options.empty_as_null:
        working = _empty_strings_to_null(working)

    nulls_before = _count_nulls(working)
    if options.null_strategy == "fill":
        working = _fill_nulls_for_web(working, options.fill_value)

    config = options.to_cleaning_config()
    cleaned, cleaning_result = clean_data(working, config)
    nulls_remaining = _count_nulls(cleaned)

    quality_report = analyze_dataframe(df, Path(filename), sample_size=5)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(filename).stem or "data"

    artifacts: dict[str, Path] = {}
    csv_path = artifact_dir / f"{stem}_clean.csv"
    cleaned.write_csv(csv_path)
    artifacts["csv"] = csv_path

    parquet_path = artifact_dir / f"{stem}_clean.parquet"
    cleaned.write_parquet(parquet_path)
    artifacts["parquet"] = parquet_path

    report_markdown = generate_markdown_report(quality_report, cleaning_result, config.report, artifacts)
    report_path = artifact_dir / f"{stem}_quality_report.md"
    report_path.write_text(report_markdown, encoding="utf-8")
    artifacts["report"] = report_path

    rows_removed = analysis.row_count - cleaned.height
    whitespace_fixed = (
        sum(issue.count for issue in analysis.issues if issue.code == "whitespace")
        if options.trim_whitespace
        else 0
    )
    nulls_removed = max(nulls_before - nulls_remaining, 0)
    issues_resolved = nulls_removed + cleaning_result.duplicates_removed
    summary = {
        "rows_before": analysis.row_count,
        "rows_after": cleaned.height,
        "columns": cleaned.width,
        "rows_removed": rows_removed,
        "nulls_removed": nulls_removed,
        "nulls_remaining": nulls_remaining,
        "duplicates_removed": cleaning_result.duplicates_removed,
        "whitespace_fixed": whitespace_fixed,
        "dates_parsed": cleaning_result.dates_parsed,
        "columns_type_changed": list(cleaning_result.columns_type_changed),
        "issues_found": analysis.total_issues,
        "issues_resolved": issues_resolved + whitespace_fixed,
    }

    return CleaningOutcome(
        analysis=analysis,
        cleaned_preview=_preview_of(cleaned, preview_rows),
        summary=summary,
        artifacts=artifacts,
        report_markdown=report_markdown,
    )
