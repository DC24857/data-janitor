"""Tests for configuration module."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import yaml

from data_janitor.config import CleaningConfig, CleaningResult, NullHandlingConfig

if TYPE_CHECKING:
    from pathlib import Path


class TestNullHandlingConfig:
    def test_default_values(self):
        config = NullHandlingConfig()
        assert config.strategy == "drop"
        assert config.fill_value is None
        assert config.columns is None
        assert config.threshold == 0.5

    def test_custom_values(self):
        config = NullHandlingConfig(
            strategy="fill", fill_value=0, columns=["age"], threshold=0.3
        )
        assert config.strategy == "fill"
        assert config.fill_value == 0
        assert config.columns == ["age"]
        assert config.threshold == 0.3

    def test_invalid_strategy(self):
        with pytest.raises(ValueError, match="strategy"):
            NullHandlingConfig(strategy="invalid")

    def test_threshold_bounds(self):
        with pytest.raises(ValueError, match="threshold"):
            NullHandlingConfig(threshold=1.5)
        with pytest.raises(ValueError, match="threshold"):
            NullHandlingConfig(threshold=-0.1)


class TestCleaningConfig:
    def test_default_config(self):
        config = CleaningConfig.default()
        assert config.null_handling.strategy == "drop"
        assert config.date_parsing.enabled is True
        assert config.duplicate_handling.enabled is True
        assert config.output.formats == ["parquet", "csv"]

    def test_from_yaml(self, tmp_path: Path):
        yaml_content = {
            "null_handling": {"strategy": "fill", "fill_value": "N/A"},
            "date_parsing": {"enabled": False},
            "output": {"formats": ["csv"]},
        }
        config_file = tmp_path / "test_config.yaml"
        with config_file.open("w", encoding="utf-8") as handle:
            yaml.dump(yaml_content, handle)

        config = CleaningConfig.from_yaml(config_file)
        assert config.null_handling.strategy == "fill"
        assert config.null_handling.fill_value == "N/A"
        assert config.date_parsing.enabled is False
        assert config.output.formats == ["csv"]

    def test_to_yaml(self, tmp_path: Path):
        config = CleaningConfig.default()
        output_file = tmp_path / "output_config.yaml"
        config.to_yaml(output_file)

        with output_file.open(encoding="utf-8") as handle:
            loaded = yaml.safe_load(handle)

        assert loaded["null_handling"]["strategy"] == "drop"
        assert loaded["output"]["formats"] == ["parquet", "csv"]


class TestCleaningResult:
    def test_creation(self):
        result = CleaningResult(
            original_shape=(100, 10),
            cleaned_shape=(90, 10),
            nulls_removed=5,
            duplicates_removed=3,
            dates_parsed=2,
            columns_type_changed=["age", "salary"],
        )
        assert result.original_shape == (100, 10)
        assert result.cleaned_shape == (90, 10)
        assert result.nulls_removed == 5
        assert result.duplicates_removed == 3
        assert result.dates_parsed == 2
        assert result.columns_type_changed == ["age", "salary"]
