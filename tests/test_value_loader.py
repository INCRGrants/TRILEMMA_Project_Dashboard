from pathlib import Path

import pandas as pd
import pytest

from src.core.value_loader import (
    create_indicator_values_template_csv,
    load_indicator_values_csv,
)


def test_load_indicator_values_csv(tmp_path: Path) -> None:
    values_path = tmp_path / "indicator_values.csv"

    values_df = pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "A_test",
                "value": 70,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            }
        ]
    )

    values_df.to_csv(values_path, index=False)

    loaded_df = load_indicator_values_csv(values_path)

    assert len(loaded_df) == 1
    assert loaded_df.iloc[0]["country"] == "Latvia"
    assert loaded_df.iloc[0]["year"] == 2023
    assert loaded_df.iloc[0]["value"] == 70


def test_load_indicator_values_csv_fails_when_file_missing(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.csv"

    with pytest.raises(FileNotFoundError):
        load_indicator_values_csv(missing_path)


def test_load_indicator_values_csv_fails_when_required_column_missing(
    tmp_path: Path,
) -> None:
    values_path = tmp_path / "bad_indicator_values.csv"

    values_df = pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "A_test",
                "value": 70,
                "unit": "index",
                "source": "test",
            }
        ]
    )

    values_df.to_csv(values_path, index=False)

    with pytest.raises(ValueError):
        load_indicator_values_csv(values_path)


def test_create_indicator_values_template_csv(tmp_path: Path) -> None:
    output_path = tmp_path / "indicator_values_template.csv"

    written_path = create_indicator_values_template_csv(
        output_path=output_path,
        include_optional_columns=True,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert "country" in loaded_df.columns
    assert "year" in loaded_df.columns
    assert "indicator_id" in loaded_df.columns
    assert "value" in loaded_df.columns
    assert "unit" in loaded_df.columns
    assert "source" in loaded_df.columns
    assert "quality_status" in loaded_df.columns
    assert "retrieval_date" in loaded_df.columns
    assert "source_url" in loaded_df.columns
    assert "notes" in loaded_df.columns