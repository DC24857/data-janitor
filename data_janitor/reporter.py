"""Markdown report generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .config import CleaningConfig, CleaningResult, ReportConfig
from .detector import ColumnProfile, DataQualityReport


def format_bytes(bytes_val: float) -> str:
    """Format bytes to human readable string."""
    for unit in ["B", "KB", "MB", "GB"]:
        if bytes_val < 1024:
            return f"{bytes_val:.2f} {unit}"
        bytes_val /= 1024
    return f"{bytes_val:.2f} TB"


def format_number(num: int) -> str:
    """Format number with thousand separators."""
    return f"{num:,}"


def generate_markdown_report(
    quality_report: DataQualityReport,
    cleaning_result: CleaningResult,
    config: ReportConfig,
    output_paths: dict[str, Path],
) -> str:
    """Generate a markdown quality report."""
    lines = []

    lines.append("# Data Quality Report")
    lines.append("")
    lines.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"**Source File:** `{quality_report.file_path.name}`")
    lines.append("")

    lines.append("## Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| Original Rows | {format_number(quality_report.shape[0])} |")
    lines.append(f"| Original Columns | {quality_report.shape[1]} |")
    lines.append(f"| Cleaned Rows | {format_number(cleaning_result.cleaned_shape[0])} |")
    lines.append(f"| Cleaned Columns | {cleaning_result.cleaned_shape[1]} |")
    lines.append(f"| Rows Removed | {format_number(quality_report.shape[0] - cleaning_result.cleaned_shape[0])} |")
    lines.append(f"| Null Values Removed | {format_number(cleaning_result.nulls_removed)} |")
    lines.append(f"| Duplicate Rows Removed | {format_number(cleaning_result.duplicates_removed)} |")
    lines.append(f"| Date Columns Parsed | {cleaning_result.dates_parsed} |")
    lines.append(f"| Columns Type Changed | {len(cleaning_result.columns_type_changed)} |")
    lines.append(f"| Memory Usage | {quality_report.memory_usage_mb:.2f} MB |")
    lines.append("")

    if cleaning_result.columns_type_changed:
        lines.append("### Type Changes")
        lines.append("")
        for col in cleaning_result.columns_type_changed:
            lines.append(f"- `{col}`")
        lines.append("")

    lines.append("## Column Profiles")
    lines.append("")

    for profile in quality_report.columns:
        lines.append(f"### `{profile.name}`")
        lines.append("")
        lines.append(f"- **Type:** {profile.dtype}")
        lines.append(f"- **Nulls:** {format_number(profile.null_count)} ({profile.null_percentage:.1f}%)")
        lines.append(f"- **Unique Values:** {format_number(profile.unique_count)}")

        if profile.is_numeric:
            lines.append(f"- **Min:** {profile.min_value}")
            lines.append(f"- **Max:** {profile.max_value}")
            if profile.mean_value is not None:
                lines.append(f"- **Mean:** {profile.mean_value:.2f}")
            if profile.std_value is not None:
                lines.append(f"- **Std Dev:** {profile.std_value:.2f}")

        if profile.is_date and profile.date_formats_detected:
            lines.append(f"- **Detected Date Formats:** {', '.join(profile.date_formats_detected)}")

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
            for val in profile.sample_values[:config.sample_size]:
                lines.append(f"| `{val}` |")

        lines.append("")

    if quality_report.total_duplicates > 0:
        lines.append("## Duplicate Rows (Sample)")
        lines.append("")
        lines.append(f"Found **{format_number(quality_report.total_duplicates)}** duplicate rows.")
        lines.append("")
        if quality_report.duplicate_rows:
            lines.append("| " + " | ".join(quality_report.duplicate_rows[0].keys()) + " |")
            lines.append("| " + " | ".join(["---"] * len(quality_report.duplicate_rows[0])) + " |")
            for row in quality_report.duplicate_rows[:config.sample_size]:
                lines.append("| " + " | ".join(str(v) for v in row.values()) + " |")
        lines.append("")

    if output_paths:
        lines.append("## Output Files")
        lines.append("")
        for fmt, path in output_paths.items():
            lines.append(f"- **{fmt.upper()}:** `{path.name}`")
        lines.append("")

    if cleaning_result.report_path:
        lines.append(f"## Report Location")
        lines.append("")
        lines.append(f"Full report saved to: `{cleaning_result.report_path}`")
        lines.append("")

    return "\n".join(lines)


def save_report(report_content: str, output_path: Path) -> Path:
    """Save report to file."""
    output_path.write_text(report_content, encoding="utf-8")
    return output_path


def generate_config_template(output_path: Path) -> Path:
    """Generate a sample configuration YAML file."""
    from .config import CleaningConfig

    config = CleaningConfig.default()
    config.to_yaml(output_path)
    return output_path