from pathlib import Path

import pandas as pd
import pytest

from src.core.latest_selector import (
    calculate_latest_snapshot_summary,
    export_latest_available_values,
    export_latest_snapshot_summary,
    select_latest_available_values,
)


TEST_INDICATORS = {
    "D1a_gdp_per_capita": {
        "dimension": "D",
    },
    "D1b_gdp_growth": {
        "dimension": "D",
    },
    "A1b_import_dependence": {
        "dimension": "A",
    },
}


def make_values_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2022,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 22000.0,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-01-01",
                "source_url": "old",
                "notes": "Old.",
            },
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 26000.0,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "new",
                "notes": "New.",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "D1b_gdp_growth",
                "value": 1.8,
                "unit": "percent",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "growth",
                "notes": "Growth.",
            },
            {
                "country": "Estonia",
                "year": 2024,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 31000.0,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "estonia",
                "notes": "Estonia.",
            },
        ]
    )


def test_select_latest_available_values() -> None:
    latest_df = select_latest_available_values(
        values_df=make_values_df(),
        snapshot_year=2025,
    )

    latvia_gdp = latest_df[
        (latest_df["country"] == "Latvia")
        & (latest_df["indicator_id"] == "D1a_gdp_per_capita")
    ].iloc[0]

    assert latvia_gdp["year"] == 2025
    assert latvia_gdp["analysis_year"] == 2025
    assert latvia_gdp["data_year"] == 2024
    assert latvia_gdp["data_lag_years"] == 1
    assert latvia_gdp["value"] == 26000.0
    assert latvia_gdp["selection_mode"] == "latest_available"


def test_select_latest_available_values_respects_snapshot_year() -> None:
    latest_df = select_latest_available_values(
        values_df=make_values_df(),
        snapshot_year=2023,
    )

    latvia_gdp = latest_df[
        (latest_df["country"] == "Latvia")
        & (latest_df["indicator_id"] == "D1a_gdp_per_capita")
    ].iloc[0]

    assert latvia_gdp["year"] == 2023
    assert latvia_gdp["data_year"] == 2022
    assert latvia_gdp["data_lag_years"] == 1
    assert latvia_gdp["value"] == 22000.0


def test_select_latest_available_values_filters_countries() -> None:
    latest_df = select_latest_available_values(
        values_df=make_values_df(),
        snapshot_year=2025,
        selected_countries=["Estonia"],
    )

    assert set(latest_df["country"]) == {"Estonia"}


def test_select_latest_available_values_filters_indicators() -> None:
    latest_df = select_latest_available_values(
        values_df=make_values_df(),
        snapshot_year=2025,
        selected_indicators=["D1b_gdp_growth"],
    )

    assert set(latest_df["indicator_id"]) == {"D1b_gdp_growth"}


def test_select_latest_available_values_respects_max_data_lag() -> None:
    latest_df = select_latest_available_values(
        values_df=make_values_df(),
        snapshot_year=2025,
        max_data_lag_years=1,
    )

    assert set(latest_df["data_lag_years"]) == {1}


def test_select_latest_available_values_fails_for_empty_dataframe() -> None:
    empty_df = pd.DataFrame(
        columns=[
            "country",
            "year",
            "indicator_id",
            "value",
            "unit",
            "source",
            "quality_status",
        ]
    )

    with pytest.raises(ValueError):
        select_latest_available_values(
            values_df=empty_df,
            snapshot_year=2025,
        )


def test_calculate_latest_snapshot_summary() -> None:
    latest_df = select_latest_available_values(
        values_df=make_values_df(),
        snapshot_year=2025,
    )

    summary_df = calculate_latest_snapshot_summary(
        latest_df=latest_df,
        indicators=TEST_INDICATORS,
    )

    latvia_row = summary_df[
        summary_df["country"] == "Latvia"
    ].iloc[0]

    assert latvia_row["analysis_year"] == 2025
    assert latvia_row["expected_indicator_count"] == 3
    assert latvia_row["available_indicator_count"] == 2
    assert latvia_row["missing_indicator_count"] == 1
    assert latvia_row["completeness_pct"] == 66.67
    assert latvia_row["oldest_data_year"] == 2023
    assert latvia_row["latest_data_year"] == 2024
    assert latvia_row["max_data_lag_years"] == 2
    assert latvia_row["available_dimensions"] == "D"


def test_export_latest_available_values(tmp_path: Path) -> None:
    latest_df = select_latest_available_values(
        values_df=make_values_df(),
        snapshot_year=2025,
    )

    output_path = tmp_path / "indicator_values_latest.csv"

    written_path = export_latest_available_values(
        latest_df=latest_df,
        output_path=output_path,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert "analysis_year" in loaded_df.columns
    assert "data_year" in loaded_df.columns
    assert "data_lag_years" in loaded_df.columns


def test_export_latest_snapshot_summary(tmp_path: Path) -> None:
    latest_df = select_latest_available_values(
        values_df=make_values_df(),
        snapshot_year=2025,
    )

    summary_df = calculate_latest_snapshot_summary(
        latest_df=latest_df,
        indicators=TEST_INDICATORS,
    )

    output_path = tmp_path / "latest_snapshot_summary.csv"

    written_path = export_latest_snapshot_summary(
        summary_df=summary_df,
        output_path=output_path,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert "average_data_lag_years" in loaded_df.columns
    assert "max_data_lag_years" in loaded_df.columns