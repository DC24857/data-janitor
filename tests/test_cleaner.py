"""Tests for cleaner module."""

from __future__ import annotations

import polars as pl
import pytest

from data_janitor.cleaner import (
    clean_data,
    handle_duplicates,
    handle_nulls,
    infer_types,
    parse_dates,
)
from data_janitor.config import (
    CleaningConfig,
    DateParsingConfig,
    DuplicateHandlingConfig,
    NullHandlingConfig,
    TypeInferenceConfig,
)


class TestHandleNulls:
    def test_drop_nulls_default(self):
        df = pl.DataFrame({
            "a": [1, None, 3, None, 5],
            "b": [10, 20, None, 40, 50],
        })
        config = NullHandlingConfig(strategy="drop")
        result, removed = handle_nulls(df, config)
        # With threshold=0.5 and 2 columns, max_nulls_per_row = 1
        # Rows with <=1 null are kept (all 5 rows have <=1 null)
        assert removed == 0
        assert len(result) == 5

    def test_drop_nulls_with_threshold(self):
        df = pl.DataFrame({
            "a": [1, None, 3],
            "b": [None, None, 30],
            "c": [100, 200, 300],
        })
        config = NullHandlingConfig(strategy="drop", threshold=0.5)
        result, removed = handle_nulls(df, config)
        # threshold=0.5 with 3 columns -> max_nulls_per_row = 1
        # Row 0: 1 null (kept), Row 1: 2 nulls (dropped), Row 2: 0 nulls (kept)
        assert len(result) == 2  # rows 0 and 2

    def test_fill_nulls_with_value(self):
        df = pl.DataFrame({
            "a": [1, None, 3],
            "b": ["x", None, "z"],
        })
        config = NullHandlingConfig(strategy="fill", fill_value=0)
        result, removed = handle_nulls(df, config)
        # fill strategy returns number of nulls filled
        assert removed == 2
        assert result["a"][1] == 0
        assert result["b"][1] == "0"

    def test_fill_nulls_specific_columns(self):
        df = pl.DataFrame({
            "a": [1, None, 3],
            "b": [10, None, 30],
        })
        config = NullHandlingConfig(strategy="fill", fill_value=-1, columns=["a"])
        result, removed = handle_nulls(df, config)
        assert result["a"][1] == -1
        assert result["b"][1] is None

    def test_interpolate_numeric(self):
        df = pl.DataFrame({
            "a": [1.0, None, 3.0, None, 5.0],
        })
        config = NullHandlingConfig(strategy="interpolate")
        result, removed = handle_nulls(df, config)
        assert result["a"][1] == 2.0
        assert result["a"][3] == 4.0


class TestParseDates:
    def test_parse_iso_dates(self):
        df = pl.DataFrame({
            "date": ["2020-01-15", "2021-03-20", "2022-07-10"],
        })
        config = DateParsingConfig(formats=["%Y-%m-%d"])
        result, count, parsed = parse_dates(df, config)
        assert count == 1
        assert "date" in parsed
        assert result["date"].dtype == pl.Date

    def test_parse_european_dates(self):
        df = pl.DataFrame({
            "date": ["15/01/2020", "20/03/2021", "10/07/2022"],
        })
        config = DateParsingConfig(formats=["%d/%m/%Y"])
        result, count, parsed = parse_dates(df, config)
        assert count == 1
        assert result["date"].dtype == pl.Date

    def test_parse_mixed_formats(self):
        df = pl.DataFrame({
            "date1": ["2020-01-15", "2021-03-20"],
            "date2": ["15/01/2020", "20/03/2021"],
        })
        config = DateParsingConfig(formats=["%Y-%m-%d", "%d/%m/%Y"])
        result, count, parsed = parse_dates(df, config)
        assert count == 2

    def test_skip_non_string_columns(self):
        df = pl.DataFrame({
            "date": ["2020-01-15", "2021-03-20"],
            "value": [1, 2],
        })
        config = DateParsingConfig(formats=["%Y-%m-%d"])
        result, count, parsed = parse_dates(df, config)
        assert count == 1
        assert "date" in parsed
        assert "value" not in parsed

    def test_disabled(self):
        df = pl.DataFrame({"date": ["2020-01-15"]})
        config = DateParsingConfig(enabled=False)
        result, count, parsed = parse_dates(df, config)
        assert count == 0
        assert result["date"].dtype == pl.String


class TestHandleDuplicates:
    def test_remove_duplicates_all_columns(self):
        df = pl.DataFrame({
            "a": [1, 2, 2, 3],
            "b": [10, 20, 20, 30],
        })
        config = DuplicateHandlingConfig()
        result, removed = handle_duplicates(df, config)
        assert removed == 1
        assert len(result) == 3

    def test_remove_duplicates_subset(self):
        df = pl.DataFrame({
            "id": [1, 2, 2, 3],
            "value": [10, 20, 30, 40],
        })
        config = DuplicateHandlingConfig(subset=["id"])
        result, removed = handle_duplicates(df, config)
        assert removed == 1
        assert len(result) == 3

    def test_keep_last(self):
        df = pl.DataFrame({
            "a": [1, 2, 2, 3],
            "b": [10, 20, 99, 30],
        })
        config = DuplicateHandlingConfig(keep="last")
        result, removed = handle_duplicates(df, config)
        # With maintain_order=False for 'last', the last occurrence (a=2, b=99) is kept
        # The result order may vary, so check that 99 is in the result
        assert 99 in result["b"].to_list()

    def test_drop_all_duplicates(self):
        df = pl.DataFrame({
            "a": [1, 2, 2, 3],
            "b": [10, 20, 20, 30],
        })
        config = DuplicateHandlingConfig(keep="none")
        result, removed = handle_duplicates(df, config)
        assert removed == 2
        assert len(result) == 2

    def test_disabled(self):
        df = pl.DataFrame({"a": [1, 1, 2]})
        config = DuplicateHandlingConfig(enabled=False)
        result, removed = handle_duplicates(df, config)
        assert removed == 0
        assert len(result) == 3


class TestInferTypes:
    def test_force_numeric(self):
        df = pl.DataFrame({
            "price": ["10.5", "20.0", "30.5"],
        })
        config = TypeInferenceConfig(numeric_columns=["price"])
        result, changed = infer_types(df, config)
        assert "price" in changed
        assert result["price"].dtype == pl.Float64

    def test_force_categorical(self):
        df = pl.DataFrame({
            "dept": ["Eng", "Sales", "Eng"],
        })
        config = TypeInferenceConfig(categorical_columns=["dept"])
        result, changed = infer_types(df, config)
        assert "dept" in changed
        assert result["dept"].dtype == pl.Categorical

    def test_auto_detect_numeric(self):
        df = pl.DataFrame({
            "value": ["10", "20", "30"],
            "text": ["a", "b", "c"],
        })
        config = TypeInferenceConfig()
        result, changed = infer_types(df, config)
        assert "value" in changed
        assert "text" not in changed

    def test_disabled(self):
        df = pl.DataFrame({"a": ["1", "2"]})
        config = TypeInferenceConfig(enabled=False)
        result, changed = infer_types(df, config)
        assert changed == []


class TestCleanData:
    def test_full_cleaning_pipeline(self):
        df = pl.DataFrame({
            "id": [1, 2, 2, 3, None],
            "name": ["A", "B", "B", "C", "D"],
            "date": ["2020-01-15", "15/03/2021", "15/03/2021", "2021-07-10", "2022-01-01"],
            "value": ["100", "200", "200", "300", "400"],
        })
        config = CleaningConfig.default()
        result_df, result = clean_data(df, config)

        assert result.cleaned_shape[0] <= df.shape[0]
        assert result.nulls_removed >= 0
        assert result.duplicates_removed >= 0
        assert "value" in result.columns_type_changed