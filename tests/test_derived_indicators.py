from pathlib import Path

import pandas as pd
import pytest

from src.core.derived_indicators import (
    DERIVED_ELECTRICITY_PRICE_TO_GDP_ID,
    DERIVED_GAS_PRICE_TO_GDP_ID,
    GDP_PER_CAPITA_ID,
    RAW_ELECTRICITY_PRICE_ID,
    RAW_GAS_PRICE_ID,
    derive_price_to_gdp_per_capita_indicators,
    export_derived_indicator_values,
)


def make_values_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": RAW_ELECTRICITY_PRICE_ID,
                "value": 0.25,
                "unit": "eur_per_kwh",
                "source": "eurostat",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://ec.europa.eu/eurostat/test",
                "notes": "Raw electricity price.",
            },
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": RAW_GAS_PRICE_ID,
                "value": 0.10,
                "unit": "eur_per_kwh",
                "source": "eurostat",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://ec.europa.eu/eurostat/test",
                "notes": "Raw gas price.",
            },
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": GDP_PER_CAPITA_ID,
                "value": 25000.0,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://api.worldbank.org/v2/test",
                "notes": "GDP per capita.",
            },
        ]
    )


def test_derive_price_to_gdp_per_capita_indicators() -> None:
    derived_df = derive_price_to_gdp_per_capita_indicators(
        values_df=make_values_df(),
    )

    assert len(derived_df) == 2

    assert set(derived_df["indicator_id"]) == {
        DERIVED_ELECTRICITY_PRICE_TO_GDP_ID,
        DERIVED_GAS_PRICE_TO_GDP_ID,
    }

    electricity_row = derived_df[
        derived_df["indicator_id"] == DERIVED_ELECTRICITY_PRICE_TO_GDP_ID
    ].iloc[0]

    gas_row = derived_df[
        derived_df["indicator_id"] == DERIVED_GAS_PRICE_TO_GDP_ID
    ].iloc[0]

    assert electricity_row["value"] == 0.25 / 25000.0
    assert gas_row["value"] == 0.10 / 25000.0
    assert electricity_row["quality_status"] == "calculated"
    assert gas_row["quality_status"] == "calculated"


def test_derive_price_to_gdp_per_capita_indicators_returns_empty_without_gdp() -> None:
    values_df = make_values_df()
    values_df = values_df[values_df["indicator_id"] != GDP_PER_CAPITA_ID]

    derived_df = derive_price_to_gdp_per_capita_indicators(
        values_df=values_df,
    )

    assert derived_df.empty


def test_derive_price_to_gdp_per_capita_indicators_fails_for_empty_dataframe() -> None:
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
        derive_price_to_gdp_per_capita_indicators(
            values_df=empty_df,
        )


def test_export_derived_indicator_values(tmp_path: Path) -> None:
    derived_df = derive_price_to_gdp_per_capita_indicators(
        values_df=make_values_df(),
    )

    output_path = tmp_path / "indicator_values_derived.csv"

    written_path = export_derived_indicator_values(
        derived_df=derived_df,
        output_path=output_path,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert len(loaded_df) == 2
    assert set(loaded_df["indicator_id"]) == {
        DERIVED_ELECTRICITY_PRICE_TO_GDP_ID,
        DERIVED_GAS_PRICE_TO_GDP_ID,
    }