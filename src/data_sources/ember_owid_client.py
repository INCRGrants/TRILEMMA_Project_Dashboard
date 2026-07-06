from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import requests


OWID_ENERGY_DATA_URL = (
    "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"
)

OWID_ENERGY_CODEBOOK_URL = (
    "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-codebook.csv"
)

OWID_REQUEST_TIMEOUT_SECONDS = 120

EMBER_OWID_COUNTRIES = {
    "Latvia": "Latvia",
    "Estonia": "Estonia",
    "Lithuania": "Lithuania",
    "Sweden": "Sweden",
}

GENERATION_SOURCE_COLUMN_CANDIDATES = [
    "coal_electricity",
    "gas_electricity",
    "oil_electricity",
    "nuclear_electricity",
    "hydro_electricity",
    "solar_electricity",
    "wind_electricity",
    "biofuel_electricity",
    "other_renewable_electricity",
    "other_renewables_electricity",
]

CO2_PER_CAPITA_COLUMN_CANDIDATES = [
    "co2_per_capita",
    "carbon_dioxide_emissions_per_capita",
]

@dataclass
class EmberOwidFetchResult:
    raw_df: pd.DataFrame
    values_df: pd.DataFrame
    generation_columns: list[str]


def fetch_owid_energy_data(
    session: requests.Session | None = None,
) -> pd.DataFrame:
    active_session = session or requests.Session()

    response = active_session.get(
        OWID_ENERGY_DATA_URL,
        timeout=OWID_REQUEST_TIMEOUT_SECONDS,
        headers={
            "User-Agent": "TRILEMMA-Research-Prototype/1.0",
            "Accept": "text/csv,*/*",
        },
    )
    response.raise_for_status()

    from io import StringIO

    return pd.read_csv(StringIO(response.text))


def parse_country_list(
    selected_countries: list[str] | None,
) -> list[str]:
    if selected_countries is None:
        return list(EMBER_OWID_COUNTRIES.keys())

    unsupported = [
        country
        for country in selected_countries
        if country not in EMBER_OWID_COUNTRIES
    ]

    if unsupported:
        raise ValueError(
            f"Unsupported Ember/OWID countries: {unsupported}. "
            f"Supported countries: {sorted(EMBER_OWID_COUNTRIES)}"
        )

    return selected_countries


def require_columns(
    df: pd.DataFrame,
    required_columns: list[str],
    context: str,
) -> None:
    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"{context}: missing required columns {missing_columns}. "
            f"Available columns include: {df.columns.tolist()[:80]}"
        )


def numeric_value(value: Any) -> float | None:
    parsed = pd.to_numeric(value, errors="coerce")

    if pd.isna(parsed):
        return None

    return float(parsed)


def calculate_generation_diversity(
    row: pd.Series,
    generation_columns: list[str],
) -> float | None:
    """
    Calculates electricity generation diversity as:

        diversity = 1 - HHI

    where HHI = sum(source_share^2).

    Higher value = more diversified electricity generation mix.
    Range approximately 0..1.
    """
    values: list[float] = []

    for column in generation_columns:
        value = numeric_value(row.get(column))

        if value is None:
            continue

        if value <= 0:
            continue

        values.append(value)

    total_generation = sum(values)

    if total_generation <= 0:
        return None

    shares = [
        value / total_generation
        for value in values
    ]

    hhi = sum(share * share for share in shares)
    diversity = 1.0 - hhi

    if math.isnan(diversity):
        return None

    return float(diversity)


def calculate_generation_to_demand_ratio(
    row: pd.Series,
) -> float | None:
    generation = numeric_value(row.get("electricity_generation"))
    demand = numeric_value(row.get("electricity_demand"))

    if generation is None or demand is None:
        return None

    if demand <= 0:
        return None

    return float((generation / demand) * 100.0)


def calculate_low_carbon_share(
    row: pd.Series,
) -> float | None:
    direct_share = numeric_value(row.get("low_carbon_share_elec"))

    if direct_share is not None:
        return direct_share

    low_carbon_generation = numeric_value(row.get("low_carbon_electricity"))
    total_generation = numeric_value(row.get("electricity_generation"))

    if low_carbon_generation is None or total_generation is None:
        return None

    if total_generation <= 0:
        return None

    return float((low_carbon_generation / total_generation) * 100.0)


def calculate_carbon_intensity(
    row: pd.Series,
) -> float | None:
    return numeric_value(row.get("carbon_intensity_elec"))

def calculate_co2_per_capita(
    row: pd.Series,
) -> float | None:
    """
    Reads CO2 emissions per capita from OWID energy data.

    Preferred column:
    - co2_per_capita

    Unit in OWID energy data is typically tonnes per person.
    """
    for column in CO2_PER_CAPITA_COLUMN_CANDIDATES:
        if column not in row.index:
            continue

        value = numeric_value(row.get(column))

        if value is not None:
            return value

    return None

def make_standardized_row(
    country: str,
    year: int,
    indicator_id: str,
    value: float | None,
    unit: str,
    notes: str,
    raw_row: pd.Series,
) -> dict[str, Any] | None:
    if value is None:
        return None

    return {
        "country": country,
        "year": int(year),
        "indicator_id": indicator_id,
        "value": float(value),
        "unit": unit,
        "source": "ember_owid",
        "quality_status": "calculated",
        "retrieval_date": date.today().isoformat(),
        "source_url": OWID_ENERGY_DATA_URL,
        "notes": notes,
        "raw_owid_country": raw_row.get("country"),
        "raw_iso_code": raw_row.get("iso_code"),
        "raw_electricity_generation_twh": raw_row.get("electricity_generation"),
        "raw_electricity_demand_twh": raw_row.get("electricity_demand"),
        "raw_low_carbon_share_elec_pct": raw_row.get("low_carbon_share_elec"),
        "raw_carbon_intensity_gco2e_kwh": raw_row.get("carbon_intensity_elec"),
        "raw_co2_per_capita_tonnes": raw_row.get("co2_per_capita"),
    }


def fetch_ember_owid_trilemma_values(
    start_year: int,
    end_year: int,
    selected_countries: list[str] | None = None,
) -> pd.DataFrame:
    """
    Fetches Ember-based electricity indicators via OWID energy data.

    Produced indicators:
    - A1c_electricity_generation_diversity
    - A2a_domestic_generation_to_consumption
    - C2b_low_carbon_electricity_generation
    - C3a_co2_intensity
    - C3b_co2_per_capita
    """
    if start_year > end_year:
        raise ValueError("start_year cannot be greater than end_year.")

    countries = parse_country_list(selected_countries)

    with requests.Session() as session:
        raw_df = fetch_owid_energy_data(session=session)

    require_columns(
        df=raw_df,
        required_columns=[
            "country",
            "year",
        ],
        context="OWID energy data",
    )

    available_generation_columns = [
        column
        for column in GENERATION_SOURCE_COLUMN_CANDIDATES
        if column in raw_df.columns
    ]

    if not available_generation_columns:
        raise ValueError(
            "Could not find any generation source columns for diversity calculation."
        )

    filtered_df = raw_df[
        raw_df["country"].isin([EMBER_OWID_COUNTRIES[country] for country in countries])
    ].copy()

    filtered_df["year"] = pd.to_numeric(
        filtered_df["year"],
        errors="coerce",
    )

    filtered_df = filtered_df.dropna(subset=["year"]).copy()
    filtered_df["year"] = filtered_df["year"].astype(int)

    filtered_df = filtered_df[
        (filtered_df["year"] >= start_year)
        & (filtered_df["year"] <= end_year)
    ].copy()

    rows: list[dict[str, Any]] = []

    reverse_country_map = {
        owid_country: trilemma_country
        for trilemma_country, owid_country in EMBER_OWID_COUNTRIES.items()
    }

    for _, row in filtered_df.iterrows():
        owid_country = str(row["country"])
        country = reverse_country_map.get(owid_country)

        if country is None:
            continue

        year = int(row["year"])

        diversity_value = calculate_generation_diversity(
            row=row,
            generation_columns=available_generation_columns,
        )

        generation_to_demand_value = calculate_generation_to_demand_ratio(row)
        low_carbon_share_value = calculate_low_carbon_share(row)
        carbon_intensity_value = calculate_carbon_intensity(row)
        co2_per_capita_value = calculate_co2_per_capita(row)

        candidate_rows = [
            make_standardized_row(
                country=country,
                year=year,
                indicator_id="A1c_electricity_generation_diversity",
                value=diversity_value,
                unit="index_0_1",
                notes=(
                    "Calculated from OWID/Ember electricity generation by source "
                    "as 1 minus Herfindahl-Hirschman Index of generation shares."
                ),
                raw_row=row,
            ),
            make_standardized_row(
                country=country,
                year=year,
                indicator_id="A2a_domestic_generation_to_consumption",
                value=generation_to_demand_value,
                unit="percent",
                notes=(
                    "Calculated as electricity_generation / electricity_demand * 100 "
                    "from OWID/Ember yearly electricity data."
                ),
                raw_row=row,
            ),
            make_standardized_row(
                country=country,
                year=year,
                indicator_id="C2b_low_carbon_electricity_generation",
                value=low_carbon_share_value,
                unit="percent",
                notes=(
                    "Low-carbon electricity generation share from OWID/Ember. "
                    "If direct share is unavailable, calculated from low_carbon_electricity "
                    "and electricity_generation."
                ),
                raw_row=row,
            ),
            make_standardized_row(
                country=country,
                year=year,
                indicator_id="C3a_co2_intensity",
                value=carbon_intensity_value,
                unit="gCO2e_per_kWh",
                notes=(
                    "Lifecycle carbon intensity of electricity generation from OWID/Ember."
                ),
                raw_row=row,
            ),
            make_standardized_row(
                country=country,
                year=year,
                indicator_id="C3b_co2_per_capita",
                value=co2_per_capita_value,
                unit="tonnes_per_capita",
                notes=(
                    "CO2 emissions per capita from OWID energy data."
                ),
                raw_row=row,
            ),
        ]

        for candidate_row in candidate_rows:
            if candidate_row is not None:
                rows.append(candidate_row)

    values_df = pd.DataFrame(rows)

    if values_df.empty:
        raise ValueError(
            "No Ember/OWID TRILEMMA values were produced. "
            "Check country names, years, and available OWID columns."
        )

    values_df = values_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ],
        kind="mergesort",
    ).reset_index(drop=True)

    return values_df


def export_ember_owid_trilemma_values(
    values_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if values_df.empty:
        raise ValueError("Cannot export empty Ember/OWID values dataframe.")

    values_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path