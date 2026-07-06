from __future__ import annotations

from pathlib import Path

import pandas as pd


REQUIRED_INDICATOR_VALUE_COLUMNS = [
    "country",
    "year",
    "indicator_id",
    "value",
    "unit",
    "source",
    "quality_status",
]


OPTIONAL_INDICATOR_VALUE_COLUMNS = [
    "retrieval_date",
    "source_url",
    "notes",
]


FULL_INDICATOR_VALUE_COLUMNS = (
    REQUIRED_INDICATOR_VALUE_COLUMNS
    + OPTIONAL_INDICATOR_VALUE_COLUMNS
)


def create_empty_indicator_values_template(
    include_optional_columns: bool = True,
) -> pd.DataFrame:
    """
    Creates an empty standardized indicator values template.

    This is not demo data.
    It only defines the required input structure.
    """
    columns = (
        FULL_INDICATOR_VALUE_COLUMNS
        if include_optional_columns
        else REQUIRED_INDICATOR_VALUE_COLUMNS
    )

    return pd.DataFrame(columns=columns)


def validate_indicator_values_columns(
    df: pd.DataFrame,
) -> None:
    """
    Validates that the standardized indicator values table
    contains all required columns.
    """
    missing_columns = set(REQUIRED_INDICATOR_VALUE_COLUMNS) - set(df.columns)

    if missing_columns:
        raise ValueError(
            "Indicator values table is missing required columns: "
            f"{sorted(missing_columns)}"
        )


def validate_indicator_values_not_empty(
    df: pd.DataFrame,
) -> None:
    """
    Used for calculation runs.

    Template files may be empty, but calculation input files
    must contain at least one data row.
    """
    if df.empty:
        raise ValueError(
            "Indicator values table is empty. "
            "The file structure is valid, but there are no indicator values to calculate."
        )


def write_indicator_values_template(
    output_path: str | Path,
    include_optional_columns: bool = True,
) -> Path:
    """
    Writes an empty indicator_values CSV template.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    template_df = create_empty_indicator_values_template(
        include_optional_columns=include_optional_columns,
    )

    template_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path


def read_indicator_values_template_or_file(
    path: str | Path,
) -> pd.DataFrame:
    """
    Reads a standardized indicator values CSV file
    and validates its columns.
    """
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Indicator values file not found: {path}")

    df = pd.read_csv(path)

    validate_indicator_values_columns(df)

    return df