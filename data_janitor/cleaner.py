"""Data cleaning operations."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import polars as pl

from .config import (
    CleaningConfig,
    CleaningResult,
    DateParsingConfig,
    DuplicateHandlingConfig,
    NullHandlingConfig,
    OutputConfig,
    TypeInferenceConfig,
)

if TYPE_CHECKING:
    from pathlib import Path

DATE_PARSE_MIN_RATIO = 0.5
IDENTIFIER_PATTERN = r"^-?0\d+$"
INTEGER_PATTERN = r"^-?\d+$"
DATE_PARSE_ERROR = "Could not parse every value in column '{}' as a date"

NUMERIC_DTYPES = (
    pl.Int8,
    pl.Int16,
    pl.Int32,
    pl.Int64,
    pl.UInt8,
    pl.UInt16,
    pl.UInt32,
    pl.UInt64,
    pl.Float32,
    pl.Float64,
)

FORMAT_TOKEN_NAMES = {"Y": "year", "y": "year", "m": "month", "d": "day"}


def _format_signature(fmt: str) -> tuple[str, ...]:
    """Return the order of the year, month and day tokens in a strptime format."""
    order: list[str] = []
    index = 0
    while index < len(fmt) - 1:
        if fmt[index] == "%":
            name = FORMAT_TOKEN_NAMES.get(fmt[index + 1])
            if name is not None and name not in order:
                order.append(name)
            index += 2
        else:
            index += 1
    return tuple(order)


def order_date_formats(
    formats: list[str], dayfirst: bool = True, yearfirst: bool = False
) -> list[str]:
    """Order date formats so ambiguous values follow the dayfirst/yearfirst preference."""
    unique_formats = list(dict.fromkeys(formats))

    def rank(fmt: str) -> int:
        signature = _format_signature(fmt)
        if not signature:
            return 3
        head = signature[0]
        if yearfirst and head == "year":
            return 0
        if dayfirst and head == "day":
            return 1
        if not dayfirst and head == "month":
            return 1
        if head == "year":
            return 2
        return 3

    return sorted(unique_formats, key=rank)


def _parse_column_as_date(series: pl.Series, formats: list[str]) -> pl.Series | None:
    """Parse a string series as dates, trying every format for every value."""
    candidates: list[pl.Series] = []
    for fmt in formats:
        try:
            candidates.append(series.str.strptime(pl.Date, fmt, strict=False))
        except Exception:  # noqa: BLE001 - an unsupported format must not break the run
            continue

    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    return pl.select(pl.coalesce(candidates)).to_series()


def parse_dates(
    df: pl.DataFrame, config: DateParsingConfig
) -> tuple[pl.DataFrame, int, list[str]]:
    """Parse date columns according to the configuration."""
    if not config.enabled:
        return df, 0, []

    parsed_columns: list[str] = []
    explicit = config.columns is not None
    candidate_columns = config.columns or [c for c in df.columns if df[c].dtype == pl.String]
    ordered_formats = order_date_formats(config.formats, config.dayfirst, config.yearfirst)

    for col in candidate_columns:
        if col not in df.columns or df[col].dtype != pl.String:
            continue

        parsed = _parse_column_as_date(df[col], ordered_formats)
        if parsed is None:
            continue

        non_null_count = df[col].len() - df[col].null_count()
        if non_null_count == 0:
            continue

        parsed_count = non_null_count - (parsed.null_count() - df[col].null_count())
        qualifies = parsed_count >= non_null_count * DATE_PARSE_MIN_RATIO

        if not qualifies and not explicit:
            continue

        if parsed_count < non_null_count:
            if config.errors == "ignore":
                continue
            if config.errors == "raise":
                raise ValueError(DATE_PARSE_ERROR.format(col))

        df = df.with_columns(parsed.alias(col))
        parsed_columns.append(col)

    return df, len(parsed_columns), parsed_columns


def _coerce_fill_value(value: Any, dtype: pl.DataType) -> Any | None:
    """Return *value* cast to *dtype*, or None when it does not fit that type."""
    try:
        coerced = pl.select(pl.lit(value).cast(dtype, strict=True)).to_series()[0]
    except Exception:  # noqa: BLE001 - an incompatible value must not change the column type
        return None
    return coerced


def _drop_null_rows(df: pl.DataFrame, config: NullHandlingConfig) -> pl.DataFrame:
    """Drop rows that contain too many null values."""
    if config.columns:
        return df.drop_nulls(subset=config.columns)

    if df.width == 0:
        return df

    # The threshold is the maximum allowed null ratio per row (0.5 = 50%).
    max_nulls_per_row = int(df.width * config.threshold)
    null_counts = df.select(pl.sum_horizontal(pl.all().is_null())).to_series()
    return df.filter(null_counts <= max_nulls_per_row)


def _fill_nulls(df: pl.DataFrame, config: NullHandlingConfig) -> pl.DataFrame:
    """Fill null values without changing the dtype of the affected columns."""
    expressions: list[pl.Expr] = []

    for col in df.columns:
        if config.columns and col not in config.columns:
            continue

        dtype = df[col].dtype
        if config.fill_value is not None:
            value = _coerce_fill_value(config.fill_value, dtype)
            if value is None:
                continue
            expressions.append(pl.col(col).fill_null(value))
        elif dtype in NUMERIC_DTYPES:
            expressions.append(pl.col(col).fill_null(0))
        elif dtype == pl.Boolean:
            expressions.append(pl.col(col).fill_null(False))
        elif dtype == pl.String:
            expressions.append(pl.col(col).fill_null(""))
        else:
            expressions.append(pl.col(col))

    if not expressions:
        return df
    return df.with_columns(expressions)


def _interpolate_nulls(df: pl.DataFrame, config: NullHandlingConfig) -> pl.DataFrame:
    """Interpolate null values in numeric columns."""
    expressions: list[pl.Expr] = []

    for col in df.columns:
        if config.columns and col not in config.columns:
            continue
        if df[col].dtype in NUMERIC_DTYPES:
            expressions.append(pl.col(col).interpolate().alias(col))

    if not expressions:
        return df
    return df.with_columns(expressions)


def handle_nulls(df: pl.DataFrame, config: NullHandlingConfig) -> tuple[pl.DataFrame, int]:
    """Handle null values according to the configuration."""
    nulls_before = int(df.null_count().sum_horizontal().item())

    if config.strategy == "drop":
        df = _drop_null_rows(df, config)
    elif config.strategy == "fill":
        df = _fill_nulls(df, config)
    elif config.strategy == "interpolate":
        df = _interpolate_nulls(df, config)

    nulls_after = int(df.null_count().sum_horizontal().item())
    return df, nulls_before - nulls_after


def handle_duplicates(
    df: pl.DataFrame, config: DuplicateHandlingConfig
) -> tuple[pl.DataFrame, int]:
    """Remove duplicate rows according to the configuration."""
    if not config.enabled:
        return df, 0

    rows_before = df.height
    if config.subset:
        df = df.unique(subset=config.subset, keep=config.keep, maintain_order=True)
    else:
        df = df.unique(keep=config.keep, maintain_order=True)

    return df, rows_before - df.height


def _detect_numeric_dtype(series: pl.Series) -> pl.DataType | None:
    """Return the numeric dtype a string series can be cast to safely, if any."""
    non_null = series.drop_nulls()
    if non_null.len() == 0:
        return None

    if non_null.str.contains(IDENTIFIER_PATTERN).any():
        return None

    as_int = non_null.cast(pl.Int64, strict=False)
    if as_int.null_count() == 0:
        return pl.Int64

    as_float = non_null.cast(pl.Float64, strict=False)
    if as_float.null_count() != 0:
        return None

    integer_like = non_null.str.contains(INTEGER_PATTERN)
    if integer_like.any() and (integer_like & as_int.is_null()).any():
        return None

    return pl.Float64


def _infer_column_target(
    df: pl.DataFrame, col: str, config: TypeInferenceConfig
) -> pl.Expr | None:
    """Return the expression that casts *col* to its target type, if any."""
    if config.numeric_columns and col in config.numeric_columns:
        return pl.col(col).cast(pl.Float64, strict=False).alias(col)
    if config.boolean_columns and col in config.boolean_columns:
        return pl.col(col).cast(pl.Boolean, strict=False).alias(col)
    if config.categorical_columns and col in config.categorical_columns:
        return pl.col(col).cast(pl.Categorical).alias(col)
    if config.string_columns and col in config.string_columns:
        return pl.col(col).cast(pl.String).alias(col)

    if df[col].dtype == pl.String:
        numeric_dtype = _detect_numeric_dtype(df[col])
        if numeric_dtype is not None:
            return pl.col(col).cast(numeric_dtype, strict=False).alias(col)

    return None


def infer_types(
    df: pl.DataFrame, config: TypeInferenceConfig
) -> tuple[pl.DataFrame, list[str]]:
    """Infer and coerce column types according to the configuration."""
    if not config.enabled:
        return df, []

    changed: list[str] = []
    for col in df.columns:
        target = _infer_column_target(df, col, config)
        if target is None:
            continue
        df = df.with_columns(target)
        changed.append(col)

    return df, changed


def _write_csv(df: pl.DataFrame, path: Path, delimiter: str, encoding: str) -> None:
    """Write a DataFrame to CSV using the requested character encoding."""
    normalized = encoding.lower().replace("_", "-")
    if normalized in ("utf-8", "utf8"):
        df.write_csv(path, separator=delimiter, include_header=True)
        return
    text = df.write_csv(separator=delimiter, include_header=True)
    path.write_bytes(text.encode(encoding))


def save_outputs(
    df: pl.DataFrame, config: OutputConfig, base_path: Path, stem: str
) -> dict[str, Path]:
    """Save the cleaned DataFrame in every configured output format."""
    outputs: dict[str, Path] = {}
    if config.include_index:
        index_name = "index" if "index" not in df.columns else "row_index"
        frame = df.with_row_index(index_name)
    else:
        frame = df

    for fmt in config.formats:
        if fmt == "csv":
            path = base_path / f"{stem}.csv"
            _write_csv(frame, path, config.csv_delimiter, config.csv_encoding)
            outputs["csv"] = path
        elif fmt == "parquet":
            path = base_path / f"{stem}.parquet"
            frame.write_parquet(path, compression=config.parquet_compression)
            outputs["parquet"] = path

    return outputs


def clean_data(df: pl.DataFrame, config: CleaningConfig) -> tuple[pl.DataFrame, CleaningResult]:
    """Apply all cleaning operations to a DataFrame."""
    original_shape = df.shape

    df, nulls_removed = handle_nulls(df, config.null_handling)
    df, dates_parsed, _ = parse_dates(df, config.date_parsing)
    df, duplicates_removed = handle_duplicates(df, config.duplicate_handling)
    df, columns_changed = infer_types(df, config.type_inference)

    cleaned_shape = df.shape

    result = CleaningResult(
        original_shape=original_shape,
        cleaned_shape=cleaned_shape,
        nulls_removed=nulls_removed,
        duplicates_removed=duplicates_removed,
        dates_parsed=dates_parsed,
        columns_type_changed=columns_changed,
    )

    return df, result
