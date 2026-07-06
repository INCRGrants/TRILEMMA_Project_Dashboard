from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from src.core.value_schema import validate_indicator_values_columns


RAW_ELECTRICITY_PRICE_ID = "RAW_B3a_electricity_price_eur_per_kwh"
RAW_GAS_PRICE_ID = "RAW_B3b_gas_price_eur_per_kwh"

GDP_PER_CAPITA_ID = "D1a_gdp_per_capita"

DERIVED_ELECTRICITY_PRICE_TO_GDP_ID = "B3a_electricity_price_to_gdp_per_capita"
DERIVED_GAS_PRICE_TO_GDP_ID = "B3b_gas_price_to_gdp_per_capita"


def _derive_single_price_to_gdp_indicator(
    values_df: pd.DataFrame,
    raw_price_indicator_id: str,
    derived_indicator_id: str,
    notes: str,
) -> pd.DataFrame:
    """
    Derives one affordability indicator:

    price_to_gdp_per_capita = energy_price_eur_per_kwh / gdp_per_capita_current_usd

    This is a relative pressure proxy. Lower value is better.
    """
    price_df = values_df[
        values_df["indicator_id"] == raw_price_indicator_id
    ].copy()

    gdp_df = values_df[
        values_df["indicator_id"] == GDP_PER_CAPITA_ID
    ].copy()

    if price_df.empty:
        return pd.DataFrame()

    if gdp_df.empty:
        return pd.DataFrame()

    price_df["year"] = price_df["year"].astype(int)
    gdp_df["year"] = gdp_df["year"].astype(int)

    merged_df = price_df.merge(
        gdp_df[
            [
                "country",
                "year",
                "value",
                "source",
                "retrieval_date",
            ]
        ],
        on=[
            "country",
            "year",
        ],
        how="inner",
        suffixes=("_price", "_gdp"),
    )

    if merged_df.empty:
        return pd.DataFrame()

    derived_rows: list[dict] = []

    retrieval_date = date.today().isoformat()

    for _, row in merged_df.iterrows():
        price_value = float(row["value_price"])
        gdp_value = float(row["value_gdp"])

        if gdp_value <= 0:
            continue

        derived_value = price_value / gdp_value

        derived_rows.append(
            {
                "country": row["country"],
                "year": int(row["year"]),
                "indicator_id": derived_indicator_id,
                "value": float(derived_value),
                "unit": "eur_per_kwh_per_current_usd_gdp_per_capita",
                "source": "derived_eurostat_worldbank",
                "quality_status": "calculated",
                "retrieval_date": retrieval_date,
                "source_url": "derived_from_eurostat_price_and_worldbank_gdp_per_capita",
                "notes": notes,
                "source_price_indicator_id": raw_price_indicator_id,
                "source_gdp_indicator_id": GDP_PER_CAPITA_ID,
                "source_price_value": price_value,
                "source_gdp_per_capita_value": gdp_value,
            }
        )

    return pd.DataFrame(derived_rows)


def derive_price_to_gdp_per_capita_indicators(
    values_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Creates official TRILEMMA B3 affordability indicators from:
    - Eurostat household electricity/gas prices
    - World Bank GDP per capita
    """
    validate_indicator_values_columns(values_df)

    if values_df.empty:
        raise ValueError("Cannot derive indicators from empty values dataframe.")

    working_df = values_df.copy()

    working_df["value"] = pd.to_numeric(
        working_df["value"],
        errors="raise",
    )

    electricity_df = _derive_single_price_to_gdp_indicator(
        values_df=working_df,
        raw_price_indicator_id=RAW_ELECTRICITY_PRICE_ID,
        derived_indicator_id=DERIVED_ELECTRICITY_PRICE_TO_GDP_ID,
        notes=(
            "Derived affordability proxy. Household electricity price in EUR/kWh "
            "divided by GDP per capita. Lower value indicates lower affordability pressure."
        ),
    )

    gas_df = _derive_single_price_to_gdp_indicator(
        values_df=working_df,
        raw_price_indicator_id=RAW_GAS_PRICE_ID,
        derived_indicator_id=DERIVED_GAS_PRICE_TO_GDP_ID,
        notes=(
            "Derived affordability proxy. Household natural gas price in EUR/kWh "
            "divided by GDP per capita. Lower value indicates lower affordability pressure."
        ),
    )

    frames = [
        frame
        for frame in [
            electricity_df,
            gas_df,
        ]
        if not frame.empty
    ]

    if not frames:
        return pd.DataFrame()

    derived_df = pd.concat(
        frames,
        ignore_index=True,
    )

    derived_df = derived_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ]
    ).reset_index(drop=True)

    return derived_df


def export_derived_indicator_values(
    derived_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """
    Exports derived indicator values to standardized CSV.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if derived_df.empty:
        raise ValueError("Cannot export empty derived indicator dataframe.")

    derived_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path