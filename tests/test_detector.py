"""Tests for detector module."""

from __future__ import annotations

from pathlib import Path

import polars as pl
import pytest

from data_janitor.detector import (
    ColumnProfile,
    DataQualityReport,
    analyze_dataframe,
    detect_date_format,
    load_data,
    profile_column,
)


class TestDetectDateFormat:
    def test_iso_format(self):
        series = pl.Series("dates", ["2020-01-15", "2021-03-20", "2022-07-10"])
        formats = detect_date_format(series)
        assert "%Y-%m-%d" in formats

    def test_european_format(self):
        series = pl.Series("dates", ["15/01/2020", "20/03/2021", "10/07/2022"])
        formats = detect_date_format(series)
        assert "%d/%m/%Y" in formats

    def test_us_format(self):
        series = pl.Series("dates", ["01/15/2020", "03/20/2021", "07/10/2022"])
        formats = detect_date_format(series)
        assert "%m/%d/%Y" in formats

    def test_mixed_formats(self):
        series = pl.Series("dates", ["2020-01-15", "15/03/2021", "07/10/2022"])
        formats = detect_date_format(series)
        assert len(formats) >= 2

    def test_non_dates(self):
        series = pl.Series("text", ["hello", "world", "test"])
        formats = detect_date_format(series)
        assert len(formats) == 0

    def test_with_nulls(self):
        series = pl.Series("dates", ["2020-01-15", None, "2021-03-20"])
        formats = detect_date_format(series)
        assert "%Y-%m-%d" in formats


class TestProfileColumn:
    def test_numeric_column(self):
        series = pl.Series("age", [25, 30, 35, 40, 45])
        profile = profile_column(series)
        assert profile.name == "age"
        assert profile.null_count == 0
        assert profile.null_percentage == 0.0
        assert profile.unique_count == 5
        assert profile.is_numeric is True
        assert profile.min_value == 25
        assert profile.max_value == 45

    def test_string_column(self):
        series = pl.Series("name", ["Alice", "Bob", "Charlie"])
        profile = profile_column(series)
        assert profile.is_numeric is False
        assert profile.unique_count == 3

    def test_column_with_nulls(self):
        series = pl.Series("score", [85.0, None, 92.0, None, 78.0])
        profile = profile_column(series)
        assert profile.null_count == 2
        assert profile.null_percentage == 40.0

    def test_boolean_column(self):
        series = pl.Series("active", [True, False, True])
        profile = profile_column(series)
        assert profile.is_boolean is True

    def test_date_string_column(self):
        series = pl.Series("date", ["2020-01-15", "2021-03-20", "2022-07-10"])
        profile = profile_column(series)
        assert profile.is_date is True
        assert "%Y-%m-%d" in profile.date_formats_detected

    def test_categorical_column(self):
        # Need > 20 rows and < 5% unique ratio
        # 25 rows, 1 unique = 4% ratio
        series = pl.Series("dept", ["Eng"] * 25)
        profile = profile_column(series)
        assert profile.is_categorical is True


class TestAnalyzeDataFrame:
    def test_basic_analysis(self):
        df = pl.DataFrame({
            "id": [1, 2, 3, 4, 5],
            "name": ["A", "B", "C", "D", "E"],
            "value": [10, 20, 30, 40, 50],
        })
        report = analyze_dataframe(df, Path("test.csv"))
        assert report.shape == (5, 3)
        assert len(report.columns) == 3
        assert report.total_nulls == 0
        assert report.total_duplicates == 0

    def test_with_nulls(self):
        df = pl.DataFrame({
            "id": [1, 2, 3, None, 5],
            "name": ["A", "B", None, "D", "E"],
            "value": [10, 20, 30, 40, 50],
        })
        report = analyze_dataframe(df, Path("test.csv"))
        assert report.total_nulls == 2

    def test_with_duplicates(self):
        df = pl.DataFrame({
            "id": [1, 2, 2, 3, 4],
            "name": ["A", "B", "B", "C", "D"],
            "value": [10, 20, 20, 30, 40],
        })
        report = analyze_dataframe(df, Path("test.csv"))
        # is_duplicated marks all duplicate rows (not just extras)
        assert report.total_duplicates == 2

    def test_duplicate_rows_sample(self):
        df = pl.DataFrame({
            "id": [1, 2, 2, 2, 3],
            "name": ["A", "B", "B", "B", "C"],
        })
        report = analyze_dataframe(df, Path("test.csv"))
        # is_duplicated marks all 3 duplicate rows
        assert report.total_duplicates == 3
        assert len(report.duplicate_rows) == 3


class TestLoadData:
    def test_load_csv(self, tmp_path: Path):
        csv_file = tmp_path / "test.csv"
        df = pl.DataFrame({"a": [1, 2], "b": [3, 4]})
        df.write_csv(csv_file)

        loaded = load_data(csv_file)
        assert loaded.shape == (2, 2)
        assert list(loaded.columns) == ["a", "b"]

    def test_load_excel(self, tmp_path: Path):
        xlsx_file = tmp_path / "test.xlsx"
        df = pl.DataFrame({"a": [1, 2], "b": [3, 4]})
        df.write_excel(xlsx_file)

        loaded = load_data(xlsx_file)
        assert loaded.shape == (2, 2)

    def test_unsupported_format(self, tmp_path: Path):
        txt_file = tmp_path / "test.txt"
        txt_file.write_text("hello")

        with pytest.raises(ValueError, match="Unsupported file format"):
            load_data(txt_file)