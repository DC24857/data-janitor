"""Configuration management for data-janitor."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


class NullHandlingConfig(BaseModel):
    """Configuration for null value handling."""

    strategy: str = Field(
        default="drop",
        description="Strategy for handling nulls: 'drop', 'fill', 'interpolate'",
    )
    fill_value: Any = Field(
        default=None,
        description="Value to fill nulls with when strategy is 'fill'",
    )
    columns: list[str] | None = Field(
        default=None,
        description="Specific columns to apply null handling to (None = all)",
    )
    threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Drop rows where null ratio exceeds this threshold",
    )

    @field_validator("strategy")
    @classmethod
    def validate_strategy(cls, v: str) -> str:
        valid = {"drop", "fill", "interpolate"}
        if v not in valid:
            raise ValueError(f"strategy must be one of {valid}")
        return v


class DateParsingConfig(BaseModel):
    """Configuration for date parsing."""

    enabled: bool = True
    formats: list[str] = Field(
        default_factory=lambda: [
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
        ],
        description="List of date formats to try",
    )
    columns: list[str] | None = Field(
        default=None,
        description="Specific columns to parse as dates (None = auto-detect)",
    )
    dayfirst: bool = Field(
        default=True,
        description="Interpret ambiguous dates as day-first (DD/MM/YYYY)",
    )
    yearfirst: bool = Field(
        default=False,
        description="Interpret ambiguous dates as year-first (YYYY/MM/DD)",
    )
    errors: str = Field(
        default="coerce",
        description="How to handle parsing errors: 'coerce', 'raise', 'ignore'",
    )


class DuplicateHandlingConfig(BaseModel):
    """Configuration for duplicate handling."""

    enabled: bool = True
    subset: list[str] | None = Field(
        default=None,
        description="Columns to consider for duplicate detection (None = all)",
    )
    keep: str = Field(
        default="first",
        description="Which duplicate to keep: 'first', 'last', 'any', 'none'",
    )

    @field_validator("keep")
    @classmethod
    def validate_keep(cls, v: str) -> str:
        if v not in {"first", "last", "any", "none"}:
            raise ValueError("keep must be 'first', 'last', 'any', or 'none'")
        return v


class TypeInferenceConfig(BaseModel):
    """Configuration for type inference and coercion."""

    enabled: bool = True
    numeric_columns: list[str] | None = Field(
        default=None,
        description="Columns to force numeric conversion",
    )
    categorical_columns: list[str] | None = Field(
        default=None,
        description="Columns to convert to categorical",
    )
    boolean_columns: list[str] | None = Field(
        default=None,
        description="Columns to convert to boolean",
    )
    string_columns: list[str] | None = Field(
        default=None,
        description="Columns to force string conversion",
    )


class OutputConfig(BaseModel):
    """Configuration for output formats."""

    formats: list[str] = Field(
        default_factory=lambda: ["parquet", "csv"],
        description="Output formats to generate",
    )
    csv_delimiter: str = Field(
        default=",",
        description="CSV delimiter",
    )
    parquet_compression: str = Field(
        default="snappy",
        description="Parquet compression: 'snappy', 'gzip', 'brotli', 'lz4', 'zstd'",
    )
    include_index: bool = Field(
        default=False,
        description="Include row index in output",
    )


class ReportConfig(BaseModel):
    """Configuration for quality report generation."""

    enabled: bool = True
    output_path: str | None = Field(
        default=None,
        description="Path for markdown report (None = auto-generate)",
    )
    include_samples: bool = Field(
        default=True,
        description="Include sample rows in report",
    )
    sample_size: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Number of sample rows to include",
    )
    include_schema: bool = Field(
        default=True,
        description="Include schema information in report",
    )


class CleaningConfig(BaseModel):
    """Main cleaning configuration."""

    null_handling: NullHandlingConfig = Field(default_factory=NullHandlingConfig)
    date_parsing: DateParsingConfig = Field(default_factory=DateParsingConfig)
    duplicate_handling: DuplicateHandlingConfig = Field(default_factory=DuplicateHandlingConfig)
    type_inference: TypeInferenceConfig = Field(default_factory=TypeInferenceConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    report: ReportConfig = Field(default_factory=ReportConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> CleaningConfig:
        """Load configuration from a YAML file."""
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return cls(**data)

    @classmethod
    def default(cls) -> CleaningConfig:
        """Return default configuration."""
        return cls()

    def to_yaml(self, path: str | Path) -> None:
        """Save configuration to a YAML file."""
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(self.model_dump(), f, default_flow_style=False, sort_keys=False, allow_unicode=True)


@dataclass
class CleaningResult:
    """Result of a cleaning operation."""

    original_shape: tuple[int, int]
    cleaned_shape: tuple[int, int]
    nulls_removed: int
    duplicates_removed: int
    dates_parsed: int
    columns_type_changed: list[str]
    report_path: Path | None = None
    output_paths: dict[str, Path] = field(default_factory=dict)