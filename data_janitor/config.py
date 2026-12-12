"""Configuration models for data-janitor."""

from __future__ import annotations

import codecs
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

INVALID_STRATEGY_MESSAGE = "strategy must be one of 'drop', 'fill' or 'interpolate'"
INVALID_ERRORS_MESSAGE = "errors must be one of 'coerce', 'raise' or 'ignore'"
INVALID_FORMATS_MESSAGE = "formats may only contain 'csv' and 'parquet'"
INVALID_ENCODING_MESSAGE = "csv_encoding must be a known character encoding"

ParquetCompression = Literal["lz4", "uncompressed", "snappy", "gzip", "brotli", "zstd"]
DuplicateKeep = Literal["first", "last", "any", "none"]
NullStrategy = Literal["drop", "fill", "interpolate"]
DateErrorMode = Literal["coerce", "raise", "ignore"]


class NullHandlingConfig(BaseModel):
    """Configuration for handling null values."""

    model_config = ConfigDict(validate_assignment=True)

    strategy: NullStrategy = Field(default="drop", description="How to handle null values")
    fill_value: str | int | float | bool | None = Field(
        default=None, description="Value used when strategy is 'fill'"
    )
    columns: list[str] | None = Field(default=None, description="Columns to process (None = all)")
    threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Max null ratio for drop strategy",
    )

    @field_validator("strategy")
    @classmethod
    def validate_strategy(cls, value: str) -> str:
        """Reject unknown null handling strategies."""
        if value not in ("drop", "fill", "interpolate"):
            raise ValueError(INVALID_STRATEGY_MESSAGE)
        return value


class DateParsingConfig(BaseModel):
    """Configuration for date parsing."""

    model_config = ConfigDict(validate_assignment=True)

    enabled: bool = Field(default=True, description="Enable date parsing")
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
        description="Date formats to try, in preference order",
    )
    columns: list[str] | None = Field(default=None, description="Columns to parse (None = all)")
    dayfirst: bool = Field(default=True, description="Prefer day-first for ambiguous dates")
    yearfirst: bool = Field(default=False, description="Prefer year-first for ambiguous dates")
    errors: DateErrorMode = Field(
        default="coerce", description="How to handle unparseable values: coerce, raise or ignore"
    )

    @field_validator("errors")
    @classmethod
    def validate_errors(cls, value: str) -> str:
        """Reject unknown date error modes."""
        if value not in ("coerce", "raise", "ignore"):
            raise ValueError(INVALID_ERRORS_MESSAGE)
        return value


class DuplicateHandlingConfig(BaseModel):
    """Configuration for duplicate handling."""

    model_config = ConfigDict(validate_assignment=True)

    enabled: bool = Field(default=True, description="Enable duplicate removal")
    subset: list[str] | None = Field(
        default=None, description="Columns defining a duplicate (None = all columns)"
    )
    keep: DuplicateKeep = Field(
        default="first", description="Which duplicate to keep: first, last, any or none"
    )


class TypeInferenceConfig(BaseModel):
    """Configuration for type inference."""

    model_config = ConfigDict(validate_assignment=True)

    enabled: bool = Field(default=True, description="Enable type inference")
    numeric_columns: list[str] | None = Field(
        default=None, description="Force numeric columns"
    )
    categorical_columns: list[str] | None = Field(
        default=None, description="Force categorical columns"
    )
    boolean_columns: list[str] | None = Field(
        default=None, description="Force boolean columns"
    )
    string_columns: list[str] | None = Field(default=None, description="Force string columns")


class OutputConfig(BaseModel):
    """Configuration for output files."""

    model_config = ConfigDict(validate_assignment=True)

    formats: list[str] = Field(
        default_factory=lambda: ["parquet", "csv"], description="Output formats"
    )
    csv_delimiter: str = Field(default=",", description="CSV delimiter")
    csv_encoding: str = Field(default="utf-8", description="Character encoding for CSV output")
    parquet_compression: ParquetCompression = Field(default="snappy", description="Parquet codec")
    include_index: bool = Field(default=False, description="Include the row index in the output")

    @field_validator("formats")
    @classmethod
    def validate_formats(cls, value: list[str]) -> list[str]:
        """Reject unknown output formats."""
        if any(fmt not in ("csv", "parquet") for fmt in value):
            raise ValueError(INVALID_FORMATS_MESSAGE)
        return value

    @field_validator("csv_encoding")
    @classmethod
    def validate_csv_encoding(cls, value: str) -> str:
        """Reject encodings Python does not know about."""
        try:
            codecs.lookup(value)
        except LookupError as exc:
            raise ValueError(INVALID_ENCODING_MESSAGE) from exc
        return value


class ReportConfig(BaseModel):
    """Configuration for the quality report."""

    model_config = ConfigDict(validate_assignment=True)

    enabled: bool = Field(default=True, description="Generate a quality report")
    output_path: str | None = Field(default=None, description="Where to write the report")
    include_samples: bool = Field(default=True, description="Include sample values per column")
    sample_size: int = Field(
        default=5, ge=1, le=100, description="Number of sample values per column"
    )
    include_schema: bool = Field(default=True, description="Include a schema table in the report")


class CleaningConfig(BaseModel):
    """Full cleaning configuration."""

    model_config = ConfigDict(validate_assignment=True)

    null_handling: NullHandlingConfig = Field(default_factory=NullHandlingConfig)
    date_parsing: DateParsingConfig = Field(default_factory=DateParsingConfig)
    duplicate_handling: DuplicateHandlingConfig = Field(default_factory=DuplicateHandlingConfig)
    type_inference: TypeInferenceConfig = Field(default_factory=TypeInferenceConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    report: ReportConfig = Field(default_factory=ReportConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> CleaningConfig:
        """Load a configuration from a YAML file."""
        config_path = Path(path)
        with config_path.open(encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        return cls(**data)

    def to_yaml(self, path: str | Path) -> None:
        """Write the configuration to a YAML file."""
        config_path = Path(path)
        with config_path.open("w", encoding="utf-8") as handle:
            yaml.dump(self.model_dump(), handle, sort_keys=False, default_flow_style=False)

    @classmethod
    def default(cls) -> CleaningConfig:
        """Return the default configuration."""
        return cls()


@dataclass
class CleaningResult:
    """Result of a cleaning operation."""

    original_shape: tuple[int, int] = (0, 0)
    cleaned_shape: tuple[int, int] = (0, 0)
    nulls_removed: int = 0
    duplicates_removed: int = 0
    dates_parsed: int = 0
    columns_type_changed: list[str] = field(default_factory=list)
    report_path: Path | None = None
    output_paths: dict[str, Path] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """Return the result as a plain dictionary."""
        return {
            "original_shape": self.original_shape,
            "cleaned_shape": self.cleaned_shape,
            "nulls_removed": self.nulls_removed,
            "duplicates_removed": self.duplicates_removed,
            "dates_parsed": self.dates_parsed,
            "columns_type_changed": list(self.columns_type_changed),
            "output_paths": {key: str(value) for key, value in self.output_paths.items()},
            "report_path": str(self.report_path) if self.report_path else None,
        }
