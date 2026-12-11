"""Data cleaning operations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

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


def handle_nulls(df: pl.DataFrame, config: NullHandlingConfig) -> tuple[pl.DataFrame, int]:
    """Handle null values according to configuration."""
    nulls_before = int(df.null_count().sum_horizontal().item())

    if config.strategy == "drop":
        if config.columns:
            df = df.drop_nulls(subset=config.columns)
        else:
            # threshold is no longer supported in drop_nulls; filter manually
            # threshold is the max allowed null ratio per row (e.g., 0.5 = 50%)
            max_nulls_per_row = int(df.width * config.threshold)
            null_counts = df.select(pl.sum_horizontal(pl.all().is_null())).to_series()
            mask = null_counts <= max_nulls_per_row
            df = df.filter(mask)
    elif config.strategy == "fill":
        fill_exprs = []
        for col in df.columns:
            if config.columns and col not in config.columns:
                continue
            if config.fill_value is not None:
                fill_exprs.append(pl.col(col).fill_null(config.fill_value))
            else:
                dtype = df[col].dtype
                if dtype in (pl.Int8, pl.Int16, pl.Int32, pl.Int64, pl.Float32, pl.Float64):
                    fill_exprs.append(pl.col(col).fill_null(0))
                elif dtype == pl.Boolean:
                    fill_exprs.append(pl.col(col).fill_null(False))
                elif dtype == pl.String:
                    fill_exprs.append(pl.col(col).fill_null(""))
                else:
                    fill_exprs.append(pl.col(col))
        if fill_exprs:
            df = df.with_columns(fill_exprs)
    elif config.strategy == "interpolate":
        numeric_cols = [
            c for c in df.columns
            if df[c].dtype in (pl.Int8, pl.Int16, pl.Int32, pl.Int64, pl.Float32, pl.Float64)
            and (not config.columns or c in config.columns)
        ]
        if numeric_cols:
            df = df.with_columns([
                pl.col(c).interpolate() for c in numeric_cols
            ])

    nulls_after = int(df.null_count().sum_horizontal().item())
    return df, nulls_before - nulls_after


def parse_dates(df: pl.DataFrame, config: DateParsingConfig) -> tuple[pl.DataFrame, int, list[str]]:
    """Parse date columns according to configuration."""
    if not config.enabled:
        return df, 0, []

    parsed_columns = []
    date_columns = config.columns

    if date_columns is None:
        date_columns = [
            c for c in df.columns
            if df[c].dtype == pl.String
        ]

    for col in date_columns:
        if col not in df.columns:
            continue
        if df[col].dtype != pl.String:
            continue

        # Try each format and find the best one (least nulls after parsing)
        best_fmt = None
        best_nulls = len(df)
        for fmt in config.formats:
            try:
                parsed = df[col].str.strptime(pl.Date, fmt, strict=False)
                nulls = parsed.null_count()
                if nulls < best_nulls:
                    best_nulls = nulls
                    best_fmt = fmt
            except Exception:
                continue

        # Apply the best format if it improves parsing
        if best_fmt is not None:
            parsed = df[col].str.strptime(pl.Date, best_fmt, strict=False)
            # Accept if we can parse at least 50% of non-null values
            non_null_count = len(df) - df[col].null_count()
            if best_nulls <= non_null_count * 0.5 + df[col].null_count():
                df = df.with_columns(parsed.alias(col))
                parsed_columns.append(col)

    return df, len(parsed_columns), parsed_columns


def handle_duplicates(df: pl.DataFrame, config: DuplicateHandlingConfig) -> tuple[pl.DataFrame, int]:
    """Remove duplicate rows according to configuration."""
    if not config.enabled:
        return df, 0

    before = len(df)
    keep = config.keep if config.keep != False else "none"
    # maintain_order=True doesn't work well with keep='last', so use False for 'last'
    maintain_order = keep != "last"
    if config.subset:
        df = df.unique(subset=config.subset, keep=keep, maintain_order=maintain_order)
    else:
        df = df.unique(keep=keep, maintain_order=maintain_order)
    after = len(df)
    return df, before - after


def infer_types(df: pl.DataFrame, config: TypeInferenceConfig) -> tuple[pl.DataFrame, list[str]]:
    """Infer and coerce column types according to configuration."""
    if not config.enabled:
        return df, []

    changed = []
    exprs = []

    for col in df.columns:
        if config.numeric_columns and col in config.numeric_columns:
            try:
                exprs.append(pl.col(col).cast(pl.Float64, strict=False).alias(col))
                changed.append(col)
            except Exception:
                pass
        elif config.boolean_columns and col in config.boolean_columns:
            try:
                exprs.append(pl.col(col).cast(pl.Boolean, strict=False).alias(col))
                changed.append(col)
            except Exception:
                pass
        elif config.categorical_columns and col in config.categorical_columns:
            try:
                exprs.append(pl.col(col).cast(pl.Categorical).alias(col))
                changed.append(col)
            except Exception:
                pass
        elif config.string_columns and col in config.string_columns:
            try:
                exprs.append(pl.col(col).cast(pl.String).alias(col))
                changed.append(col)
            except Exception:
                pass
        else:
            if df[col].dtype == pl.String:
                try:
                    numeric_expr = pl.col(col).cast(pl.Float64, strict=False)
                    numeric_eval = df.select(numeric_expr).to_series()
                    if numeric_eval.null_count() < df[col].null_count() + len(df) * 0.05:
                        exprs.append(numeric_expr.alias(col))
                        changed.append(col)
                        continue
                except Exception:
                    pass

                for fmt in ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"]:
                    try:
                        parsed_expr = pl.col(col).str.strptime(pl.Date, fmt, strict=False)
                        parsed_eval = df.select(parsed_expr).to_series()
                        if parsed_eval.null_count() < df[col].null_count() + len(df) * 0.1:
                            exprs.append(parsed_expr.alias(col))
                            changed.append(col)
                            break
                    except Exception:
                        continue

    if exprs:
        df = df.with_columns(exprs)

    return df, changed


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


def save_outputs(
    df: pl.DataFrame,
    config: OutputConfig,
    base_path: Path,
    stem: str,
) -> dict[str, Path]:
    """Save DataFrame to configured output formats."""
    outputs = {}

    for fmt in config.formats:
        if fmt == "csv":
            path = base_path / f"{stem}.csv"
            df.write_csv(
                path,
                separator=config.csv_delimiter,
                include_header=True,
            )
            outputs["csv"] = path
        elif fmt == "parquet":
            path = base_path / f"{stem}.parquet"
            df.write_parquet(
                path,
                compression=config.parquet_compression,
            )
            outputs["parquet"] = path

    return outputs