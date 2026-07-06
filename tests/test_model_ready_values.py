from pathlib import Path

import pandas as pd
import pytest

from src.core.model_ready_values import (
    export_model_ready_indicator_values,
    filter_model_ready_indicator_values,
    find_unrecognized_indicator_values,
    prepare_model_ready_indicator_values,
)


TEST_INDICATORS = {
    "A1b_import_dependence": {
        "dimension": "A",
    },
    "B3a_electricity_price_to_gdp_per_capita": {
        "dimension": "B",
    },
    "D1a_gdp_per_capita": {
        "dimension": "D",
    },
}


def make_values_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": "A1b_import_dependence",
                "value": 55.0,
                "unit": "percent",
                "source": "eurostat",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://ec.europa.eu/eurostat/test",
                "notes": "Recognized A indicator.",
            },
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": "RAW_B3a_electricity_price_eur_per_kwh",
                "value": 0.25,
                "unit": "eur_per_kwh",
                "source": "eurostat",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://ec.europa.eu/eurostat/test",
                "notes": "Raw intermediate indicator.",
            },
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": "B3a_electricity_price_to_gdp_per_capita",
                "value": 0.00001,
                "unit": "eur_per_kwh_per_current_usd_gdp_per_capita",
                "source": "derived_eurostat_worldbank",
                "quality_status": "calculated",
                "retrieval_date": "2026-06-23",
                "source_url": "derived",
                "notes": "Recognized derived B indicator.",
            },
            {
                "country": "Estonia",
                "year": 2024,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 30000.0,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://api.worldbank.org/v2/test",
                "notes": "Recognized D indicator.",
            },
        ]
    )


def test_find_unrecognized_indicator_values() -> None:
    unrecognized_df = find_unrecognized_indicator_values(
        values_df=make_values_df(),
        indicators=TEST_INDICATORS,
    )

    assert len(unrecognized_df) == 1
    assert unrecognized_df.iloc[0]["indicator_id"] == "RAW_B3a_electricity_price_eur_per_kwh"


def test_filter_model_ready_indicator_values() -> None:
    model_ready_df = filter_model_ready_indicator_values(
        values_df=make_values_df(),
        indicators=TEST_INDICATORS,
    )

    assert len(model_ready_df) == 3
    assert "RAW_B3a_electricity_price_eur_per_kwh" not in set(
        model_ready_df["indicator_id"]
    )


def test_filter_model_ready_indicator_values_by_country_and_year() -> None:
    model_ready_df = filter_model_ready_indicator_values(
        values_df=make_values_df(),
        indicators=TEST_INDICATORS,
        selected_countries=["Latvia"],
        selected_years=[2024],
    )

    assert set(model_ready_df["country"]) == {"Latvia"}
    assert set(model_ready_df["year"]) == {2024}
    assert len(model_ready_df) == 2


def test_filter_model_ready_indicator_values_fails_for_empty_dataframe() -> None:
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
        filter_model_ready_indicator_values(
            values_df=empty_df,
            indicators=TEST_INDICATORS,
        )


def test_export_model_ready_indicator_values(tmp_path: Path) -> None:
    model_ready_df = filter_model_ready_indicator_values(
        values_df=make_values_df(),
        indicators=TEST_INDICATORS,
    )

    output_path = tmp_path / "indicator_values_model_ready.csv"

    written_path = export_model_ready_indicator_values(
        model_ready_df=model_ready_df,
        output_path=output_path,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert len(loaded_df) == 3


def test_prepare_model_ready_indicator_values(tmp_path: Path) -> None:
    values_path = tmp_path / "indicator_values.csv"
    output_path = tmp_path / "indicator_values_model_ready.csv"
    coverage_output_path = tmp_path / "model_ready_coverage_summary.csv"

    make_values_df().to_csv(values_path, index=False)

    result = prepare_model_ready_indicator_values(
        values_path=values_path,
        indicators=TEST_INDICATORS,
        output_path=output_path,
        coverage_output_path=coverage_output_path,
    )

    assert result.output_path.exists()
    assert result.coverage_output_path is not None
    assert result.coverage_output_path.exists()
    assert len(result.model_ready_df) == 3
    assert len(result.excluded_df) == 1
    assert not result.coverage_df.empty