"""data-janitor: A CLI tool for cleaning messy CSV/Excel data with automated quality reports."""

from .cleaner import clean_data, save_outputs
from .config import CleaningConfig, CleaningResult
from .detector import analyze_dataframe, load_data
from .reporter import generate_markdown_report, save_report

__version__ = "0.2.0"
__author__ = "Data Janitor Team"
__all__ = [
    "CleaningConfig",
    "CleaningResult",
    "__author__",
    "__version__",
    "analyze_dataframe",
    "clean_data",
    "generate_markdown_report",
    "load_data",
    "save_outputs",
    "save_report",
]
