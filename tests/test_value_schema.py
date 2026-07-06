from pathlib import Path

import pandas as pd
import pytest

from src.core.value_schema import (
    FULL_INDICATOR_VALUE_COLUMNS,
    REQUIRED_INDICATOR_VALUE_COLUMNS,
    create_empty_indicator_values_template,
    read_indicator_values_template_or_file,
    validate_indicator_values_columns,
    validate_indicator_values_not_empty,
    write_indicator_values_template,
)


def test_create_empty_indicator_values_template_with_optional_columns() -> None:
    template_df = create_empty_indicator_values_template(
        include_optional_columns=True,
    )

    assert list(template_df.columns) == FULL_INDICATOR_VALUE_COLUMNS
    assert template_df.empty


def test_create_empty_indicator_values_template_without_optional_columns() -> None:
    template_df = create_empty_indicator_values_template(
        include_optional_columns=False,
    )

    assert list(template_df.columns) == REQUIRED_INDICATOR_VALUE_COLUMNS
    assert template_df.empty


def test_validate_indicator_values_columns_passes() -> None:
    df = pd.DataFrame(
        columns=FULL_INDICATOR_VALUE_COLUMNS,
    )

    validate_indicator_values_columns(df)


def test_validate_indicator_values_columns_fails() -> None:
    df = pd.DataFrame(
        columns=[
            "country",
            "year",
            "indicator_id",
        ]
    )

    with pytest.raises(ValueError):
        validate_indicator_values_columns(df)


def test_validate_indicator_values_not_empty_fails_for_empty_dataframe() -> None:
    df = pd.DataFrame(
        columns=FULL_INDICATOR_VALUE_COLUMNS,
    )

    with pytest.raises(ValueError):
        validate_indicator_values_not_empty(df)


def test_write_indicator_values_template(tmp_path: Path) -> None:
    output_path = tmp_path / "indicator_values_template.csv"

    written_path = write_indicator_values_template(
        output_path=output_path,
        include_optional_columns=True,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert list(loaded_df.columns) == FULL_INDICATOR_VALUE_COLUMNS
    assert loaded_df.empty


def test_read_indicator_values_template_or_file(tmp_path: Path) -> None:
    output_path = tmp_path / "indicator_values_template.csv"

    write_indicator_values_template(
        output_path=output_path,
        include_optional_columns=True,
    )

    loaded_df = read_indicator_values_template_or_file(output_path)

    assert list(loaded_df.columns) == FULL_INDICATOR_VALUE_COLUMNS