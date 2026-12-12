"""Markdown report generation."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from .config import CleaningConfig

if TYPE_CHECKING:
    from pathlib import Path

    from .config import CleaningResult, ReportConfig
    from .detector import ColumnProfile, DataQualityReport

BYTES_PER_UNIT = 1024
MAX_MEMORY_UNIT = "TB"


def format_bytes(bytes_val: float) -> str:
    """Format bytes to human readable string."""
    units = ["B", "KB", "MB", "GB"]
    value = bytes_val
    for unit in units:
        if value < BYTES_PER_UNIT:
            return f"{value:.2f} {unit}"
        value /= BYTES_PER_UNIT
    return f"{value:.2f} {MAX_MEMORY_UNIT}"


def format_number(num: int) -> str:
    """Format number with thousand separators."""
    return f"{num:,}"


def _header_section(quality_report: DataQualityReport) -> list[str]:
    """Build the report header."""
    return [
        "# Data Quality Report",
        "",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**Source File:** `{quality_report.file_path.name}`",
        "",
    ]


def _summary_section(
    quality_report: DataQualityReport, cleaning_result: CleaningResult
) -> list[str]:
    """Build the summary table."""
    rows_removed = quality_report.shape[0] - cleaning_result.cleaned_shape[0]
    return [
        "## Summary",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Original Rows | {format_number(quality_report.shape[0])} |",
        f"| Original Columns | {quality_report.shape[1]} |",
        f"| Cleaned Rows | {format_number(cleaning_result.cleaned_shape[0])} |",
        f"| Cleaned Columns | {cleaning_result.cleaned_shape[1]} |",
        f"| Rows Removed | {format_number(rows_removed)} |",
        f"| Null Values Removed | {format_number(cleaning_result.nulls_removed)} |",
        f"| Duplicate Rows Removed | {format_number(cleaning_result.duplicates_removed)} |",
        f"| Date Columns Parsed | {cleaning_result.dates_parsed} |",
        f"| Columns Type Changed | {len(cleaning_result.columns_type_changed)} |",
        f"| Memory Usage | {quality_report.memory_usage_mb:.2f} MB |",
        "",
    ]


def _type_changes_section(cleaning_result: CleaningResult) -> list[str]:
    """Build the list of columns whose type changed."""
    if not cleaning_result.columns_type_changed:
        return []

    lines = ["### Type Changes", ""]
    lines.extend(f"- `{col}`" for col in cleaning_result.columns_type_changed)
    lines.append("")
    return lines


def _inferred_type(profile: ColumnProfile) -> str:
    """Describe the type inferred for a column."""
    if profile.is_date:
        return "Date"
    if profile.is_numeric:
        return "Numeric"
    if profile.is_boolean:
        return "Boolean"
    if profile.is_categorical:
        return "Categorical"
    return "String"


def _schema_section(quality_report: DataQualityReport) -> list[str]:
    """Build the schema table."""
    lines = [
        "## Schema",
        "",
        "| Column | Type | Inferred | Nullable | Unique |",
        "|--------|------|----------|----------|--------|",
    ]
    for profile in quality_report.columns:
        lines.append(
            f"| `{profile.name}` | {profile.dtype} | {_inferred_type(profile)} | "
            f"{'yes' if profile.null_count else 'no'} | {format_number(profile.unique_count)} |"
        )
    lines.append("")
    return lines


def _profile_section(profile: ColumnProfile, config: ReportConfig) -> list[str]:
    """Build the profile of a single column."""
    lines = [
        f"### `{profile.name}`",
        "",
        f"- **Type:** {profile.dtype}",
        f"- **Nulls:** {format_number(profile.null_count)} ({profile.null_percentage:.1f}%)",
        f"- **Unique Values:** {format_number(profile.unique_count)}",
    ]

    if profile.is_numeric:
        lines.append(f"- **Min:** {profile.min_value}")
        lines.append(f"- **Max:** {profile.max_value}")
        if profile.mean_value is not None:
            lines.append(f"- **Mean:** {profile.mean_value:.2f}")
        if profile.std_value is not None:
            lines.append(f"- **Std Dev:** {profile.std_value:.2f}")

    if profile.is_date and profile.date_formats_detected:
        formats = ", ".join(profile.date_formats_detected)
        lines.append(f"- **Detected Date Formats:** {formats}")

    if profile.is_categorical:
        lines.append("- **Type:** Categorical (low cardinality)")

    if profile.is_boolean:
        lines.append("- **Type:** Boolean")

    if config.include_samples and profile.sample_values:
        lines.append("")
        lines.append("**Sample Values:**")
        lines.append("")
        lines.append("| Value |")
        lines.append("|-------|")
        for val in profile.sample_values[: config.sample_size]:
            lines.append(f"| `{val}` |")

    lines.append("")
    return lines


def _column_profiles_section(
    quality_report: DataQualityReport, config: ReportConfig
) -> list[str]:
    """Build the per column profiles."""
    lines = ["## Column Profiles", ""]
    for profile in quality_report.columns:
        lines.extend(_profile_section(profile, config))
    return lines


def _duplicates_section(
    quality_report: DataQualityReport, config: ReportConfig
) -> list[str]:
    """Build the duplicate row sample."""
    duplicates = format_number(quality_report.total_duplicates)
    lines = [
        "## Duplicate Rows (Sample)",
        "",
        f"Found **{duplicates}** rows that are duplicates of another row.",
        "",
    ]
    if quality_report.duplicate_rows:
        header = " | ".join(quality_report.duplicate_rows[0].keys())
        separator = " | ".join(["---"] * len(quality_report.duplicate_rows[0]))
        lines.append(f"| {header} |")
        lines.append(f"| {separator} |")
        for row in quality_report.duplicate_rows[: config.sample_size]:
            values = " | ".join(str(value) for value in row.values())
            lines.append(f"| {values} |")
    lines.append("")
    return lines


def _output_files_section(output_paths: dict[str, Path]) -> list[str]:
    """Build the list of generated output files."""
    lines = ["## Output Files", ""]
    for fmt, path in output_paths.items():
        lines.append(f"- **{fmt.upper()}:** `{path.name}`")
    lines.append("")
    return lines


def _report_location_section(cleaning_result: CleaningResult) -> list[str]:
    """Build the report location section."""
    return [
        "## Report Location",
        "",
        f"Full report saved to: `{cleaning_result.report_path}`",
        "",
    ]


def generate_markdown_report(
    quality_report: DataQualityReport,
    cleaning_result: CleaningResult,
    config: ReportConfig,
    output_paths: dict[str, Path],
) -> str:
    """Generate a markdown quality report."""
    sections: list[list[str]] = [
        _header_section(quality_report),
        _summary_section(quality_report, cleaning_result),
        _type_changes_section(cleaning_result),
    ]

    if config.include_schema:
        sections.append(_schema_section(quality_report))

    sections.append(_column_profiles_section(quality_report, config))

    if quality_report.total_duplicates > 0:
        sections.append(_duplicates_section(quality_report, config))

    if output_paths:
        sections.append(_output_files_section(output_paths))

    if cleaning_result.report_path:
        sections.append(_report_location_section(cleaning_result))

    return "\n".join(line for section in sections for line in section)


def save_report(report_content: str, output_path: Path) -> Path:
    """Save report to file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report_content, encoding="utf-8")
    return output_path


def generate_config_template(output_path: Path) -> Path:
    """Generate a sample configuration YAML file."""
    config = CleaningConfig.default()
    config.to_yaml(output_path)
    return output_path
