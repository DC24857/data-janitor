"""Tests for reporter module."""

from __future__ import annotations

from pathlib import Path

import pytest

from data_janitor.config import CleaningConfig, CleaningResult, ReportConfig
from data_janitor.detector import ColumnProfile, DataQualityReport
from data_janitor.reporter import generate_markdown_report, generate_config_template, save_report


class TestGenerateMarkdownReport:
    def test_basic_report(self, tmp_path: Path):
        quality_report = DataQualityReport(
            file_path=Path("test.csv"),
            shape=(100, 5),
            columns=[
                ColumnProfile(
                    name="id",
                    dtype="Int64",
                    null_count=0,
                    null_percentage=0.0,
                    unique_count=100,
                    is_numeric=True,
                    min_value=1,
                    max_value=100,
                    mean_value=50.5,
                    std_value=29.0,
                ),
                ColumnProfile(
                    name="name",
                    dtype="String",
                    null_count=2,
                    null_percentage=2.0,
                    unique_count=98,
                    sample_values=["Alice", "Bob", "Charlie"],
                ),
            ],
            total_nulls=2,
            total_duplicates=1,
            duplicate_rows=[{"id": 1, "name": "Alice"}],
            memory_usage_mb=0.5,
        )

        cleaning_result = CleaningResult(
            original_shape=(100, 5),
            cleaned_shape=(97, 5),
            nulls_removed=2,
            duplicates_removed=1,
            dates_parsed=0,
            columns_type_changed=[],
            output_paths={"csv": Path("out.csv"), "parquet": Path("out.parquet")},
        )

        config = ReportConfig()
        report = generate_markdown_report(quality_report, cleaning_result, config, {})

        assert "# Data Quality Report" in report
        assert "test.csv" in report
        assert "100" in report
        assert "97" in report
        assert "id" in report
        assert "name" in report
        assert "2.0%" in report
        assert "Alice" in report

    def test_report_with_samples(self, tmp_path: Path):
        quality_report = DataQualityReport(
            file_path=Path("test.csv"),
            shape=(10, 2),
            columns=[
                ColumnProfile(
                    name="value",
                    dtype="String",
                    null_count=0,
                    null_percentage=0.0,
                    unique_count=10,
                    sample_values=["alpha", "beta", "gamma", "delta", "epsilon"],
                ),
            ],
            total_nulls=0,
            total_duplicates=0,
            memory_usage_mb=0.1,
        )

        cleaning_result = CleaningResult(
            original_shape=(10, 2),
            cleaned_shape=(10, 2),
            nulls_removed=0,
            duplicates_removed=0,
            dates_parsed=0,
            columns_type_changed=[],
        )

        config = ReportConfig(include_samples=True, sample_size=3)
        report = generate_markdown_report(quality_report, cleaning_result, config, {})

        assert "Sample Values" in report
        assert "alpha" in report
        assert "beta" in report
        assert "gamma" in report
        assert "delta" not in report  # only 3 samples

    def test_report_without_samples(self):
        quality_report = DataQualityReport(
            file_path=Path("test.csv"),
            shape=(10, 1),
            columns=[
                ColumnProfile(
                    name="value",
                    dtype="String",
                    null_count=0,
                    null_percentage=0.0,
                    unique_count=10,
                    sample_values=["a", "b"],
                ),
            ],
            total_nulls=0,
            total_duplicates=0,
            memory_usage_mb=0.1,
        )

        cleaning_result = CleaningResult(
            original_shape=(10, 1),
            cleaned_shape=(10, 1),
            nulls_removed=0,
            duplicates_removed=0,
            dates_parsed=0,
            columns_type_changed=[],
        )

        config = ReportConfig(include_samples=False)
        report = generate_markdown_report(quality_report, cleaning_result, config, {})

        assert "Sample Values" not in report


class TestSaveReport:
    def test_save_report(self, tmp_path: Path):
        content = "# Test Report\n\nContent here."
        path = tmp_path / "report.md"
        saved = save_report(content, path)

        assert saved == path
        assert path.read_text() == content


class TestGenerateConfigTemplate:
    def test_generate_config(self, tmp_path: Path):
        path = tmp_path / "config.yaml"
        generate_config_template(path)

        assert path.exists()
        content = path.read_text()
        assert "null_handling:" in content
        assert "date_parsing:" in content
        assert "duplicate_handling:" in content
        assert "type_inference:" in content
        assert "output:" in content
        assert "report:" in content