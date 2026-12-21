"""Pydantic models exchanged with the browser."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

NullStrategy = Literal["drop", "fill", "interpolate"]
DuplicateKeep = Literal["first", "last", "any", "none"]
Severity = Literal["error", "warning", "info"]
Plan = Literal["lifetime", "monthly"]
Format = Literal["csv", "parquet", "report", "bundle"]


class CellModel(BaseModel):
    """A single cell that carries a problem."""

    row: int
    column: str


class IssueModel(BaseModel):
    """A detected data quality problem."""

    code: str
    severity: Severity
    title: str
    description: str
    count: int
    column: str | None = None
    examples: list[Any] = Field(default_factory=list)
    rows_affected: int = 0
    cells: list[CellModel] = Field(default_factory=list)


class TablePreviewModel(BaseModel):
    """A preview of the first rows of a table."""

    columns: list[str]
    rows: list[list[Any]]


class ColumnTypeModel(BaseModel):
    """The inferred type of one column."""

    name: str
    dtype: str
    nulls: int
    null_percentage: float
    unique: int


class AnalysisModel(BaseModel):
    """The result of analysing an uploaded file."""

    filename: str
    row_count: int
    column_count: int
    total_issues: int
    issues: list[IssueModel]
    preview: TablePreviewModel
    column_types: list[ColumnTypeModel]


class CleanOptionsModel(BaseModel):
    """The cleaning choices a user can make."""

    null_strategy: NullStrategy = "fill"
    fill_value: str | None = None
    keep_duplicates: DuplicateKeep = "first"
    dayfirst: bool = True
    trim_whitespace: bool = True
    empty_as_null: bool = True
    extra_date_formats: list[str] = Field(default_factory=list)

    @field_validator("extra_date_formats")
    @classmethod
    def _limit_formats(cls, value: list[str]) -> list[str]:
        """Keep the list of extra date formats small."""
        return value[:10]


class CleanRequestModel(BaseModel):
    """The body of a clean request."""

    options: CleanOptionsModel = Field(default_factory=CleanOptionsModel)


class DownloadsModel(BaseModel):
    """What the visitor is allowed to download right now."""

    available: bool
    downloads_used: int
    downloads_limit: int | None
    downloads_remaining: int | None
    formats: list[str]
    blocked_reason: str | None = None


class CleanResponseModel(BaseModel):
    """The result of cleaning an uploaded file."""

    job_id: str
    summary: dict[str, Any]
    issues: list[IssueModel]
    preview: TablePreviewModel
    downloads: DownloadsModel


class JobResponseModel(BaseModel):
    """A job with its analysis."""

    job_id: str
    filename: str
    analysis: AnalysisModel
    cleaned: bool
    summary: dict[str, Any] = Field(default_factory=dict)


class EntitlementModel(BaseModel):
    """The plan and the usage of the current visitor."""

    plan: str
    status: str
    is_paid: bool
    email: str | None = None
    downloads_used: int
    downloads_limit: int | None
    downloads_remaining: int | None
    formats: list[str]
    expires_at: str | None = None


class CheckoutRequestModel(BaseModel):
    """The body of a checkout request."""

    email: str = Field(min_length=3, max_length=254)
    plan: Plan = "lifetime"

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        """Reject anything that does not look like an email address."""
        cleaned = value.strip().lower()
        local, _, domain = cleaned.partition("@")
        if not local or not domain or "." not in domain or " " in cleaned:
            raise ValueError("Introduce un correo electrónico válido.")
        return cleaned


class CheckoutResponseModel(BaseModel):
    """Where to send the visitor to pay."""

    url: str
    session_id: str
    provider: str


class ClaimRequestModel(BaseModel):
    """The body of a request that links a purchase to this browser."""

    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        """Reject anything that does not look like an email address."""
        cleaned = value.strip().lower()
        local, _, domain = cleaned.partition("@")
        if not local or not domain or "." not in domain or " " in cleaned:
            raise ValueError("Introduce un correo electrónico válido.")
        return cleaned


class MessageResponseModel(BaseModel):
    """A simple message for the interface."""

    message: str
    plan: str | None = None
