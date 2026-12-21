"""Tests for CLI module."""

from __future__ import annotations

from typing import TYPE_CHECKING

import polars as pl
from typer.testing import CliRunner

from data_janitor.cli import app

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


class TestCLI:
    def test_version(self):
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "data-janitor version:" in result.stdout

    def test_clean_command_help(self):
        result = runner.invoke(app, ["clean", "--help"])
        assert result.exit_code == 0
        assert "Clean a CSV or Excel file" in result.stdout

    def test_init_config_command_help(self):
        result = runner.invoke(app, ["init-config", "--help"])
        assert result.exit_code == 0
        assert "Generate a sample configuration file" in result.stdout

    def test_inspect_command_help(self):
        result = runner.invoke(app, ["inspect", "--help"])
        assert result.exit_code == 0
        assert "Inspect a data file" in result.stdout

    def test_clean_csv_basic(self, tmp_path: Path):
        csv_file = tmp_path / "test.csv"
        df = pl.DataFrame({
            "id": [1, 2, 3, 2],
            "name": ["A", "B", "C", "B"],
            "value": [10, 20, 30, 20],
        })
        df.write_csv(csv_file)

        result = runner.invoke(app, ["clean", str(csv_file), "--output", str(tmp_path)])
        assert result.exit_code == 0
        assert "Cleaning completed successfully" in result.stdout

        # Check outputs exist
        assert (tmp_path / "test_clean.csv").exists()
        assert (tmp_path / "test_clean.parquet").exists()
        assert (tmp_path / "test_quality_report.md").exists()

    def test_clean_with_config(self, tmp_path: Path):
        csv_file = tmp_path / "test.csv"
        df = pl.DataFrame({
            "id": [1, 2, None, 4],
            "name": ["A", "B", "C", "D"],
        })
        df.write_csv(csv_file)

        config_file = tmp_path / "config.yaml"
        config_content = """
null_handling:
  strategy: "fill"
  fill_value: 0
date_parsing:
  enabled: false
output:
  formats: ["csv"]
"""
        config_file.write_text(config_content)

        result = runner.invoke(
            app,
            ["clean", str(csv_file), "--config", str(config_file), "--output", str(tmp_path)],
        )
        assert result.exit_code == 0

        # Check only CSV was created
        assert (tmp_path / "test_clean.csv").exists()
        assert not (tmp_path / "test_clean.parquet").exists()

    def test_clean_with_null_strategy(self, tmp_path: Path):
        csv_file = tmp_path / "test.csv"
        df = pl.DataFrame({
            "id": [1, None, 3],
            "value": [10, 20, 30],
        })
        df.write_csv(csv_file)

        result = runner.invoke(
            app,
            [
                "clean",
                str(csv_file),
                "--null-strategy",
                "fill",
                "--fill-value",
                "-1",
                "--output",
                str(tmp_path),
            ],
        )
        assert result.exit_code == 0

    def test_init_config(self, tmp_path: Path):
        config_file = tmp_path / "my_config.yaml"
        result = runner.invoke(app, ["init-config", str(config_file)])
        assert result.exit_code == 0
        assert config_file.exists()

        content = config_file.read_text()
        assert "null_handling:" in content
        assert "date_parsing:" in content

    def test_inspect_command(self, tmp_path: Path):
        csv_file = tmp_path / "test.csv"
        df = pl.DataFrame({
            "id": [1, 2, 3, None, 5],
            "name": ["A", "B", "C", "D", "E"],
            "date": ["2020-01-01", "2020-01-02", "2020-01-03", "2020-01-04", "2020-01-05"],
        })
        df.write_csv(csv_file)

        result = runner.invoke(app, ["inspect", str(csv_file)])
        assert result.exit_code == 0
        assert "Data Inspection" in result.stdout
        assert "id" in result.stdout
        assert "name" in result.stdout
        assert "date" in result.stdout
        assert "Nulls" in result.stdout

    def test_clean_nonexistent_file(self):
        result = runner.invoke(app, ["clean", "nonexistent.csv"])
        assert result.exit_code != 0

    def test_clean_excel(self, tmp_path: Path):
        xlsx_file = tmp_path / "test.xlsx"
        df = pl.DataFrame({
            "id": [1, 2, 3],
            "value": [10, 20, 30],
        })
        df.write_excel(xlsx_file)

        result = runner.invoke(app, ["clean", str(xlsx_file), "--output", str(tmp_path)])
        assert result.exit_code == 0
        assert (tmp_path / "test_clean.csv").exists()
