# data-janitor

[![Python Version](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Tests](https://img.shields.io/badge/tests-pytest-green)](https://pytest.org/)

A powerful CLI tool for cleaning messy CSV/Excel data with automated quality reports. Built with **Polars** for blazing-fast data processing and **Typer** for a delightful command-line experience.

## Web landing page

The repository also includes a Flask landing page for a business consulting and accounting office. Start it locally with:

```bash
pip install -r requirements.txt
python app.py
```

By default, the contact form logs submissions in simulation mode. To deliver messages over SMTP, set `MAIL_SERVER`, `MAIL_PORT`, `MAIL_RECIPIENT`, and `MAIL_SENDER`; optionally set `MAIL_USERNAME` and `MAIL_PASSWORD`. Set a persistent, private `SECRET_KEY` before deploying. The built-in Flask development server is intended for local use, not production.

## Features

- 🔍 **Auto-detection** of null values, inconsistent date formats, and duplicates
- 📊 **Markdown quality reports** with column profiles, statistics, and samples
- ⚙️ **Configurable cleaning rules** via YAML configuration files
- 🚀 **High performance** with Polars (multi-threaded, lazy evaluation)
- 📁 **Multiple output formats**: Parquet (recommended) and CSV
- 🎯 **Type inference** and coercion for numeric, date, boolean, and categorical columns
- 🧪 **Comprehensive test suite** with pytest

## Installation

```bash
# From PyPI (when published)
pip install data-janitor

# From source
git clone https://github.com/yourusername/data-janitor.git
cd data-janitor
pip install -e .

# With development dependencies
pip install -e ".[dev]"
```

## Quick Start

```bash
# Clean a CSV file with defaults
data-janitor clean messy_data.csv

# Clean with custom output directory
data-janitor clean messy_data.csv --output ./cleaned/

# Generate a configuration template
data-janitor init-config my_config.yaml

# Clean using a configuration file
data-janitor clean messy_data.csv --config my_config.yaml

# Inspect a file without cleaning
data-janitor inspect messy_data.csv
```

## Commands

### `clean` - Clean a data file

```bash
data-janitor clean INPUT_FILE [OPTIONS]
```

**Arguments:**
- `INPUT_FILE` - Path to CSV or Excel file (.csv, .xlsx, .xls)

**Options:**
| Option | Short | Description |
|--------|-------|-------------|
| `--output` | `-o` | Output directory (default: same as input) |
| `--config` | `-c` | YAML configuration file |
| `--format` | `-f` | Output formats: `parquet`, `csv` (can specify multiple) |
| `--no-report` | | Skip generating quality report |
| `--report` | `-r` | Custom report output path |
| `--null-strategy` | | Null handling: `drop`, `fill`, `interpolate` |
| `--fill-value` | | Value to fill nulls with (requires `--null-strategy fill`) |
| `--date-format` | | Additional date formats to try (can specify multiple) |
| `--keep-duplicates` | | Duplicate handling: `first`, `last`, `false` |

### `init-config` - Generate configuration template

```bash
data-janitor init-config [OUTPUT_PATH]
```

Creates a `data-janitor-config.yaml` file with all available options documented.

### `inspect` - Inspect a data file

```bash
data-janitor inspect INPUT_FILE [OPTIONS]
```

Analyzes and displays column profiles, null counts, duplicates, and inferred types without cleaning.

**Options:**
- `--sample`, `-s` - Number of sample rows to show (default: 5)

## Configuration

data-janitor uses a YAML configuration file for fine-grained control over cleaning behavior.

### Example Configuration

```yaml
# data-janitor-config.yaml
null_handling:
  strategy: "drop"           # drop, fill, interpolate
  fill_value: null           # used when strategy is 'fill'
  columns: null              # specific columns (null = all)
  threshold: 0.5             # drop rows with >50% nulls

date_parsing:
  enabled: true
  formats:
    - "%Y-%m-%d"
    - "%d/%m/%Y"
    - "%m/%d/%Y"
    - "%Y-%m-%d %H:%M:%S"
  columns: null              # auto-detect string columns
  dayfirst: true
  yearfirst: false
  errors: "coerce"

duplicate_handling:
  enabled: true
  subset: null               # columns to check (null = all)
  keep: "first"              # first, last, false

type_inference:
  enabled: true
  numeric_columns: null      # force numeric
  categorical_columns: null  # force categorical
  boolean_columns: null      # force boolean
  string_columns: null       # force string

output:
  formats:
    - "parquet"
    - "csv"
  csv_delimiter: ","
  csv_encoding: "utf-8"
  parquet_compression: "snappy"
  include_index: false

report:
  enabled: true
  output_path: null          # auto-generate
  include_samples: true
  sample_size: 5
  include_schema: true
```

### Using Configuration

```bash
# Generate template
data-janitor init-config config.yaml

# Edit config.yaml to customize

# Use with clean command
data-janitor clean data.csv --config config.yaml
```

## Output Files

After cleaning, data-janitor produces:

| File | Description |
|------|-------------|
| `{name}_clean.parquet` | Cleaned data in Parquet format (compressed, typed) |
| `{name}_clean.csv` | Cleaned data in CSV format |
| `{name}_quality_report.md` | Detailed Markdown quality report |

## Quality Report

The Markdown report includes:

- **Summary statistics**: Row/column counts, nulls removed, duplicates removed
- **Column profiles**: Data types, null percentages, unique counts, min/max/mean/std for numeric columns
- **Detected date formats** for each column
- **Sample values** for each column
- **Duplicate row samples** (if any found)
- **Output file locations**

## Examples

### Basic CSV Cleaning

```bash
data-janitor clean sales_data.csv
```

### Clean Excel with Custom Config

```bash
data-janitor clean sales_data.xlsx \
  --config cleaning_config.yaml \
  --output ./processed/ \
  --format parquet csv
```

### Handle Nulls with Fill Strategy

```bash
data-janitor clean data.csv \
  --null-strategy fill \
  --fill-value "UNKNOWN" \
  --output ./cleaned/
```

### Custom Date Formats

```bash
data-janitor clean data.csv \
  --date-format "%d.%m.%Y" \
  --date-format "%Y%m%d" \
  --output ./cleaned/
```

### Keep Last Duplicate

```bash
data-janitor clean data.csv \
  --keep-duplicates last \
  --output ./cleaned/
```

### Inspect Before Cleaning

```bash
data-janitor inspect messy_data.csv --sample 10
```

## Programmatic Usage

```python
from data_janitor import clean_data, load_data
from data_janitor.config import CleaningConfig

# Load data
df = load_data("data.csv")

# Configure cleaning
config = CleaningConfig.default()
config.null_handling.strategy = "fill"
config.null_handling.fill_value = 0

# Clean
cleaned_df, result = clean_data(df, config)

# Access results
print(f"Removed {result.nulls_removed} nulls")
print(f"Removed {result.duplicates_removed} duplicates")
print(f"Parsed {result.dates_parsed} date columns")

# Save
cleaned_df.write_parquet("cleaned.parquet")
```

## Project Structure

```
data-janitor/
├── data_janitor/
│   ├── __init__.py
│   ├── cli.py          # Typer CLI commands
│   ├── config.py       # Pydantic configuration models
│   ├── detector.py     # Data quality analysis
│   ├── cleaner.py      # Cleaning operations
│   └── reporter.py     # Markdown report generation
├── tests/
│   ├── conftest.py
│   ├── test_config.py
│   ├── test_detector.py
│   ├── test_cleaner.py
│   ├── test_reporter.py
│   └── test_cli.py
├── examples/
│   └── dirty_data.csv
├── data-janitor-config.yaml
├── pyproject.toml
└── README.md
```

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run tests with coverage
pytest --cov=data_janitor --cov-report=html

# Lint
ruff check .
ruff format .

# Type check
mypy data_janitor
```

## Requirements

- Python 3.10+
- Polars 1.10+
- Typer 0.12+
- PyYAML 6.0+
- Rich 13.7+
- OpenPyXL 3.1+ (for Excel support)

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests and linting
5. Submit a pull request

## Changelog

### 0.1.0 (2024-12-10)
- Initial release
- CSV/Excel input support
- Null detection and handling (drop, fill, interpolate)
- Date format auto-detection and parsing
- Duplicate detection and removal
- Type inference and coercion
- Markdown quality reports
- YAML configuration
- Parquet and CSV output
- Comprehensive test suite