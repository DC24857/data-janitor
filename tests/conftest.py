"""Pytest configuration and fixtures."""

from __future__ import annotations

import polars as pl
import pytest


@pytest.fixture
def sample_df() -> pl.DataFrame:
    """Create a sample DataFrame for testing."""
    return pl.DataFrame({
        "id": [1, 2, 3, 4, 5],
        "name": ["Alice", "Bob", "Charlie", "David", "Eve"],
        "age": [25, 30, 35, 40, 45],
        "salary": [50000, 60000, 70000, 80000, 90000],
        "department": ["Eng", "Sales", "Eng", "HR", "Sales"],
        "active": [True, True, False, True, True],
    })


@pytest.fixture
def dirty_df() -> pl.DataFrame:
    """Create a dirty DataFrame with nulls, duplicates, and mixed types."""
    return pl.DataFrame({
        "id": [1, 2, 2, 3, None, 5],
        "name": ["Alice", "Bob", "Bob", "Charlie", "David", "Eve"],
        "email": [
            "alice@test.com",
            "bob@test.com",
            "bob@test.com",
            None,
            "david@test.com",
            "eve@test.com",
        ],
        "age": [25, 30, 30, 35, 40, None],
        "salary": ["50000", "60000", "60000", "70000", "80000", "90000"],
        "hire_date": [
            "2020-01-15",
            "15/03/2021",
            "15/03/2021",
            "2021-07-10",
            "2022-01-01",
            "2022-06-15",
        ],
        "department": ["Eng", "Sales", "Sales", "Eng", "HR", "Sales"],
        "active": [True, True, True, False, True, True],
        "score": [85.5, 92.0, 92.0, 78.5, 88.0, 90.5],
    })


@pytest.fixture
def csv_file(tmp_path, dirty_df):
    """Create a temporary CSV file with dirty data."""
    file_path = tmp_path / "dirty_data.csv"
    dirty_df.write_csv(file_path)
    return file_path


@pytest.fixture
def excel_file(tmp_path, dirty_df):
    """Create a temporary Excel file with dirty data."""
    file_path = tmp_path / "dirty_data.xlsx"
    dirty_df.write_excel(file_path)
    return file_path
