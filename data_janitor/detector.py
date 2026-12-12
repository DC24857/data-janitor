"""Data quality detection and analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import polars as pl

CATEGORICAL_MAX_UNIQUE_RATIO = 0.05
CATEGORICAL_MIN_ROWS = 20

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


@dataclass
class ColumnProfile:
    """Profile of a single column."""

    name: str
    dtype: str
    null_count: int
    null_percentage: float
    unique_count: int
    sample_values: list[Any] = field(default_factory=list)
    inferred_type: str | None = None
    date_formats_detected: list[str] = field(default_factory=list)
    is_numeric: bool = False
    is_date: bool = False
    is_boolean: bool = False
    is_categorical: bool = False
    min_value: Any = None
    max_value: Any = None
    mean_value: float | None = None
    std_value: float | None = None


@dataclass
class DataQualityReport:
    """Complete data quality report."""

    file_path: Path
    shape: tuple[int, int]
    columns: list[ColumnProfile] = field(default_factory=list)
    total_nulls: int = 0
    total_duplicates: int = 0
    duplicate_rows: list[dict[str, Any]] = field(default_factory=list)
    memory_usage_mb: float = 0.0


DATE_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%Y%m%d",
    "%d.%m.%Y",
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%d/%m/%Y %H:%M",
]


def detect_date_format(series: pl.Series, sample_size: int = 100) -> list[str]:
    """Detect possible date formats in a string column.

    A format is reported when at least one sampled value parses with it, so
    columns that mix several date styles still report every candidate format.
    """
    detected: list[str] = []
    non_null = series.drop_nulls()

    if len(non_null) == 0:
        return detected

    sample = non_null.head(min(sample_size, len(non_null))).to_list()

    for fmt in DATE_FORMATS:
        parsed_count = 0
        for val in sample:
            if val is None:
                continue
            try:
                datetime.strptime(str(val), fmt)
            except ValueError:
                continue
            parsed_count += 1
        if parsed_count > 0:
            detected.append(fmt)

    return detected


def profile_column(series: pl.Series, sample_size: int = 5) -> ColumnProfile:
    """Create a profile for a single column."""
    name = series.name
    dtype = str(series.dtype)
    null_count = series.null_count()
    total_count = len(series)
    null_percentage = (null_count / total_count * 100) if total_count > 0 else 0.0
    unique_count = series.n_unique()
    unique_ratio = unique_count / total_count if total_count > 0 else 0.0

    sample_values = series.drop_nulls().head(sample_size).to_list()

    profile = ColumnProfile(
        name=name,
        dtype=dtype,
        null_count=null_count,
        null_percentage=null_percentage,
        unique_count=unique_count,
        sample_values=sample_values,
    )

    if series.dtype in NUMERIC_DTYPES:
        profile.is_numeric = True
        profile.min_value = series.min()
        profile.max_value = series.max()
        mean = series.mean()
        profile.mean_value = float(mean) if mean is not None else None
        std = series.std()
        profile.std_value = float(std) if std is not None else None

    elif series.dtype == pl.Boolean:
        profile.is_boolean = True

    elif series.dtype == pl.String:
        date_formats = detect_date_format(series)
        if date_formats:
            profile.is_date = True
            profile.date_formats_detected = date_formats

    elif series.dtype in (pl.Date, pl.Datetime, pl.Time):
        profile.is_date = True

    if (
        total_count > CATEGORICAL_MIN_ROWS
        and unique_ratio < CATEGORICAL_MAX_UNIQUE_RATIO
        and not profile.is_numeric
        and not profile.is_date
    ):
        profile.is_categorical = True

    return profile


def analyze_dataframe(df: pl.DataFrame, file_path: Path, sample_size: int = 5) -> DataQualityReport:
    """Analyze a DataFrame and generate a quality report."""
    report = DataQualityReport(
        file_path=file_path,
        shape=df.shape,
        memory_usage_mb=df.estimated_size() / (1024 * 1024),
    )

    for col_name in df.columns:
        profile = profile_column(df[col_name], sample_size)
        report.columns.append(profile)
        report.total_nulls += profile.null_count

    duplicate_mask = df.is_duplicated()
    report.total_duplicates = int(duplicate_mask.sum())
    if report.total_duplicates > 0:
        dup_df = df.filter(duplicate_mask).head(10)
        report.duplicate_rows = dup_df.to_dicts()

    return report


def load_data(file_path: str | Path) -> pl.DataFrame:
    """Load data from CSV or Excel file."""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        return pl.read_csv(path, try_parse_dates=False, infer_schema_length=10000)
    if suffix in (".xlsx", ".xls"):
        return pl.read_excel(path, infer_schema_length=10000)
    msg = f"Unsupported file format: {suffix}. Supported: .csv, .xlsx, .xls"
    raise ValueError(msg)
