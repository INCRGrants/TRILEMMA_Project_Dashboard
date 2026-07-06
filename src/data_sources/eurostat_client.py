from __future__ import annotations

from datetime import date
from itertools import product
from pathlib import Path
from typing import Any

import pandas as pd
import requests


EUROSTAT_BASE_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"


EUROSTAT_TRILEMMA_INDICATORS = {
    "A1b_import_dependence": {
        "dataset_code": "nrg_ind_id",
        "unit": "percent",
        "filters": {
            "freq": "A",
            "unit": "PC",
            "siec": "TOTAL",
        },
        "value_column": "value",
        "transform": None,
        "time_frequency": "annual",
        "aggregate": None,
        "notes": "Energy imports dependency, total energy products, percentage. Eurostat dataset nrg_ind_id.",
    },
    "C1a_final_energy_intensity": {
        "dataset_code": "sdg_07_30",
        "unit": "kgoe_per_1000_eur",
        "filters": {
            "freq": "A",
            "unit": "EUR_KGOE",
        },
        "value_column": "value",
        "transform": "energy_productivity_to_intensity_kgoe_per_1000_eur",
        "time_frequency": "annual",
        "aggregate": None,
        "notes": (
            "Derived from Eurostat energy productivity dataset sdg_07_30. "
            "Raw value is EUR per kilogram of oil equivalent; transformed to "
            "kilograms of oil equivalent per 1000 EUR."
        ),
    },
    "RAW_B3a_electricity_price_eur_per_kwh": {
        "dataset_code": "nrg_pc_204",
        "unit": "eur_per_kwh",
        "filters": {
            "freq": "S",
            "siec": "E7000",
            "nrg_cons": "KWH2500-4999",
            "unit": "KWH",
            "tax": "I_TAX",
            "currency": "EUR",
        },
        "value_column": "value",
        "transform": None,
        "time_frequency": "semester",
        "aggregate": "annual_mean",
        "notes": (
            "Household electricity price, consumption band 2500-4999 kWh, "
            "all taxes and levies included, EUR per kWh. "
            "Annual value is calculated as the mean of S1 and S2 Eurostat observations."
        ),
    },
    "RAW_B3b_gas_price_eur_per_kwh": {
        "dataset_code": "nrg_pc_202",
        "unit": "eur_per_kwh",
        "filters": {
            "freq": "S",
            "siec": "G3000",
            "nrg_cons": "GJ20-199",
            "unit": "KWH",
            "tax": "I_TAX",
            "currency": "EUR",
        },
        "value_column": "value",
        "transform": None,
        "time_frequency": "semester",
        "aggregate": "annual_mean",
        "notes": (
            "Household natural gas price, consumption band 20-199 GJ, "
            "all taxes and levies included, EUR per kWh. "
            "Annual value is calculated as the mean of S1 and S2 Eurostat observations."
        ),
    },
}


def build_eurostat_url(dataset_code: str) -> str:
    """
    Builds Eurostat Statistics API URL for one dataset.
    """
    if not dataset_code:
        raise ValueError("dataset_code must not be empty.")

    return f"{EUROSTAT_BASE_URL}/{dataset_code}"


def build_eurostat_params(
    filters: dict[str, str] | None = None,
    geo_codes: list[str] | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    time_values: list[str] | None = None,
    language: str = "en",
) -> list[tuple[str, str]]:
    """
    Builds Eurostat API query parameters.

    Supports both:
    - annual year range: start_year/end_year
    - explicit time values: 2024-S1, 2024-S2

    Important:
    Eurostat requires repeated filter parameters for multiple values:
    geo=LV&geo=LT&geo=EE
    not:
    geo=LV,LT,EE
    """
    if time_values is not None and (start_year is not None or end_year is not None):
        raise ValueError(
            "Use either time_values or start_year/end_year, not both."
        )

    params: list[tuple[str, str]] = [
        ("format", "json"),
        ("lang", language),
    ]

    if filters:
        for key, value in filters.items():
            params.append((key, value))

    if geo_codes:
        for geo_code in geo_codes:
            params.append(("geo", geo_code))

    if time_values is not None:
        for time_value in time_values:
            params.append(("time", str(time_value)))

        return params

    if start_year is not None or end_year is not None:
        if start_year is None or end_year is None:
            raise ValueError("Both start_year and end_year must be provided.")

        if start_year > end_year:
            raise ValueError("start_year cannot be greater than end_year.")

        for year in range(start_year, end_year + 1):
            params.append(("time", str(year)))

    return params


def build_eurostat_geo_map(
    countries_config: dict[str, Any],
) -> dict[str, str]:
    """
    Maps Eurostat geo code to project country name.

    Example:
    LV -> Latvia
    """
    countries = countries_config["countries"]

    return {
        metadata["eurostat_code"]: country_name
        for country_name, metadata in countries.items()
        if metadata.get("eurostat_code")
    }


def build_eurostat_geo_codes(
    countries_config: dict[str, Any],
    selected_countries: list[str] | None = None,
) -> list[str]:
    """
    Builds Eurostat geo code list.

    Example:
    ["LV", "LT", "EE", "SE"]
    """
    countries = countries_config["countries"]

    if selected_countries is None:
        selected_countries = list(countries.keys())

    geo_codes: list[str] = []

    for country_name in selected_countries:
        if country_name not in countries:
            raise ValueError(f"Country is not defined in countries.yaml: {country_name}")

        eurostat_code = countries[country_name].get("eurostat_code")

        if not eurostat_code:
            raise ValueError(
                f"Country '{country_name}' does not have eurostat_code in countries.yaml."
            )

        geo_codes.append(eurostat_code)

    return geo_codes

def build_eurostat_time_values(
    start_year: int,
    end_year: int,
    time_frequency: str = "annual",
) -> list[str]:
    """
    Builds Eurostat time values.

    annual:
    2020, 2021, 2022

    semester:
    2020-S1, 2020-S2, 2021-S1, 2021-S2
    """
    if start_year > end_year:
        raise ValueError("start_year cannot be greater than end_year.")

    if time_frequency == "annual":
        return [
            str(year)
            for year in range(start_year, end_year + 1)
        ]

    if time_frequency == "semester":
        time_values: list[str] = []

        for year in range(start_year, end_year + 1):
            time_values.append(f"{year}-S1")
            time_values.append(f"{year}-S2")

        return time_values

    raise ValueError(f"Unsupported Eurostat time frequency: {time_frequency}")


def parse_eurostat_time_to_year(
    time_value: str | int,
) -> int:
    """
    Converts Eurostat time value to year.

    Examples:
    2024 -> 2024
    2024-S1 -> 2024
    2024-S2 -> 2024
    """
    time_text = str(time_value)

    if len(time_text) < 4:
        raise ValueError(f"Invalid Eurostat time value: {time_value}")

    return int(time_text[:4])

def apply_eurostat_value_transform(
    value: float,
    transform: str | None = None,
) -> float:
    """
    Applies value transformation for Eurostat indicators.

    Example:
    Eurostat sdg_07_30 gives energy productivity:
    EUR per kilogram of oil equivalent.

    TRILEMMA C1a uses energy intensity:
    kilograms of oil equivalent per 1000 EUR.

    Transformation:
    intensity = 1000 / productivity
    """
    numeric_value = float(value)

    if transform is None:
        return numeric_value

    if transform == "energy_productivity_to_intensity_kgoe_per_1000_eur":
        if numeric_value <= 0:
            raise ValueError(
                "Energy productivity value must be positive for intensity transform."
            )

        return 1000.0 / numeric_value

    raise ValueError(f"Unsupported Eurostat value transform: {transform}")

def fetch_eurostat_dataset(
    dataset_code: str,
    params: list[tuple[str, str]],
    session: requests.Session | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    """
    Fetches one Eurostat dataset as JSON-stat.

    Eurostat Statistics API response is JSON-stat 2.0.
    """
    active_session = session or requests.Session()

    url = build_eurostat_url(dataset_code)

    response = active_session.get(
        url,
        params=params,
        timeout=timeout,
    )

    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        response_text = getattr(response, "text", "")
        response_url = getattr(response, "url", build_eurostat_url(dataset_code))

        raise requests.HTTPError(
            f"Eurostat API request failed. "
            f"Dataset: {dataset_code}. "
            f"URL: {response_url}. "
            f"Response text: {response_text[:500]}"
        ) from exc

    payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError("Unexpected Eurostat API response. Expected JSON object.")

    if "id" not in payload or "size" not in payload or "dimension" not in payload:
        raise ValueError(
            "Unexpected Eurostat JSON-stat structure. "
            "Expected keys: id, size, dimension."
        )

    return payload


def _category_index_to_label_map(
    category: dict[str, Any],
) -> dict[int, str]:
    """
    Converts JSON-stat category index to position -> category code mapping.
    """
    index = category.get("index")

    if index is None:
        return {}

    if isinstance(index, dict):
        return {
            int(position): str(label)
            for label, position in index.items()
        }

    if isinstance(index, list):
        return {
            position: str(label)
            for position, label in enumerate(index)
        }

    raise ValueError("Unsupported Eurostat category index structure.")


def _flat_index_to_coordinates(
    flat_index: int,
    sizes: list[int],
) -> list[int]:
    """
    Converts JSON-stat flat value index to multidimensional coordinates.

    JSON-stat values are flattened according to dataset dimension sizes.
    """
    coordinates = [0] * len(sizes)
    remaining = flat_index

    for i in range(len(sizes) - 1, -1, -1):
        size = sizes[i]

        if size <= 0:
            raise ValueError("JSON-stat dimension size must be positive.")

        coordinates[i] = remaining % size
        remaining = remaining // size

    return coordinates


def parse_eurostat_jsonstat_to_dataframe(
    payload: dict[str, Any],
) -> pd.DataFrame:
    """
    Converts Eurostat JSON-stat 2.0 payload to tabular dataframe.

    Output columns:
    all JSON-stat dimensions + value
    """
    dimension_ids = payload["id"]
    dimension_sizes = payload["size"]
    dimensions = payload["dimension"]

    if len(dimension_ids) != len(dimension_sizes):
        raise ValueError("Eurostat JSON-stat id and size lengths do not match.")

    dimension_position_maps: dict[str, dict[int, str]] = {}

    for dimension_id in dimension_ids:
        dimension_metadata = dimensions.get(dimension_id)

        if not dimension_metadata:
            raise ValueError(f"Missing metadata for Eurostat dimension: {dimension_id}")

        category = dimension_metadata.get("category", {})
        dimension_position_maps[dimension_id] = _category_index_to_label_map(category)

    values = payload.get("value", {})

    if values is None:
        return pd.DataFrame(columns=dimension_ids + ["value"])

    rows: list[dict[str, Any]] = []

    if isinstance(values, list):
        iterable_values = enumerate(values)
    elif isinstance(values, dict):
        iterable_values = ((int(index), value) for index, value in values.items())
    else:
        raise ValueError("Unsupported Eurostat value structure.")

    for flat_index, raw_value in iterable_values:
        if raw_value is None:
            continue

        coordinates = _flat_index_to_coordinates(
            flat_index=flat_index,
            sizes=dimension_sizes,
        )

        row: dict[str, Any] = {}

        for dimension_id, coordinate in zip(dimension_ids, coordinates):
            code_map = dimension_position_maps[dimension_id]
            row[dimension_id] = code_map.get(coordinate)

        row["value"] = float(raw_value)

        rows.append(row)

    return pd.DataFrame(rows)

def aggregate_standardized_values_to_annual_mean(
    values_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Aggregates standardized semester values to annual mean.

    Example:
    2024-S1 and 2024-S2 -> 2024 annual mean.
    """
    if values_df.empty:
        return values_df.copy()

    required_columns = {
        "country",
        "year",
        "indicator_id",
        "value",
        "unit",
        "source",
        "quality_status",
        "retrieval_date",
        "source_url",
        "notes",
    }

    missing_columns = required_columns - set(values_df.columns)

    if missing_columns:
        raise ValueError(
            "Cannot aggregate standardized values. Missing columns: "
            f"{sorted(missing_columns)}"
        )

    group_columns = [
        "country",
        "year",
        "indicator_id",
        "unit",
        "source",
        "quality_status",
        "retrieval_date",
        "source_url",
        "notes",
    ]

    aggregated_df = (
        values_df.groupby(
            group_columns,
            dropna=False,
            as_index=False,
        )
        .agg(
            value=("value", "mean"),
            source_observation_count=("value", "size"),
        )
    )

    aggregated_df["source_period"] = "annual_mean"

    aggregated_df = aggregated_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ]
    ).reset_index(drop=True)

    return aggregated_df

def standardize_eurostat_indicator_values(
    raw_df: pd.DataFrame,
    countries_config: dict[str, Any],
    indicator_id: str,
    unit: str,
    source_url: str,
    notes: str,
    transform: str | None = None,
) -> pd.DataFrame:
    """
    Converts parsed Eurostat dataframe to TRILEMMA standardized format.
    """
    required_columns = {
        "geo",
        "time",
        "value",
    }

    missing_columns = required_columns - set(raw_df.columns)

    if missing_columns:
        raise ValueError(
            "Parsed Eurostat dataframe is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    geo_to_country = build_eurostat_geo_map(countries_config)

    retrieval_date = date.today().isoformat()

    standardized_rows: list[dict[str, Any]] = []

    for _, row in raw_df.iterrows():
        geo_code = row["geo"]

        if geo_code not in geo_to_country:
            continue

        transformed_value = apply_eurostat_value_transform(
            value=float(row["value"]),
            transform=transform,
        )

        source_period = str(row["time"])

        standardized_rows.append(
            {
                "country": geo_to_country[geo_code],
                "year": parse_eurostat_time_to_year(source_period),
                "indicator_id": indicator_id,
                "value": float(transformed_value),
                "unit": unit,
                "source": "eurostat",
                "quality_status": "observed_api",
                "retrieval_date": retrieval_date,
                "source_url": source_url,
                "notes": notes,
                "source_period": source_period,
            }
        )

    return pd.DataFrame(standardized_rows)



def fetch_eurostat_trilemma_values(
    countries_config: dict[str, Any],
    start_year: int,
    end_year: int,
    selected_countries: list[str] | None = None,
    selected_indicators: list[str] | None = None,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    """
    Fetches mapped Eurostat indicators and returns standardized TRILEMMA values.
    """
    if start_year > end_year:
        raise ValueError("start_year cannot be greater than end_year.")

    geo_codes = build_eurostat_geo_codes(
        countries_config=countries_config,
        selected_countries=selected_countries,
    )

    indicator_mapping = EUROSTAT_TRILEMMA_INDICATORS

    if selected_indicators is not None:
        unknown_indicators = set(selected_indicators) - set(indicator_mapping.keys())

        if unknown_indicators:
            raise ValueError(
                "Unknown Eurostat TRILEMMA indicators requested: "
                f"{sorted(unknown_indicators)}"
            )

        indicator_mapping = {
            indicator_id: metadata
            for indicator_id, metadata in indicator_mapping.items()
            if indicator_id in selected_indicators
        }

    standardized_frames: list[pd.DataFrame] = []

    for indicator_id, metadata in indicator_mapping.items():
        dataset_code = metadata["dataset_code"]

        time_values = build_eurostat_time_values(
            start_year=start_year,
            end_year=end_year,
            time_frequency=metadata.get("time_frequency", "annual"),
        )

        params = build_eurostat_params(
            filters=metadata.get("filters", {}),
            geo_codes=geo_codes,
            time_values=time_values,
        )

        payload = fetch_eurostat_dataset(
            dataset_code=dataset_code,
            params=params,
            session=session,
        )

        parsed_df = parse_eurostat_jsonstat_to_dataframe(payload)

        source_url = (
            f"{build_eurostat_url(dataset_code)}"
            f"?format=json&lang=en"
        )

        standardized_df = standardize_eurostat_indicator_values(
            raw_df=parsed_df,
            countries_config=countries_config,
            indicator_id=indicator_id,
            unit=metadata["unit"],
            source_url=source_url,
            notes=metadata["notes"],
            transform=metadata.get("transform"),
        )

        if metadata.get("aggregate") == "annual_mean":
            standardized_df = aggregate_standardized_values_to_annual_mean(
                values_df=standardized_df,
            )

        standardized_frames.append(standardized_df)

    if not standardized_frames:
        return pd.DataFrame()

    combined_df = pd.concat(
        standardized_frames,
        ignore_index=True,
    )

    if combined_df.empty:
        return combined_df

    combined_df = combined_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ]
    ).reset_index(drop=True)

    return combined_df


def export_eurostat_trilemma_values(
    values_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """
    Exports standardized Eurostat TRILEMMA values to CSV.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if values_df.empty:
        raise ValueError("Cannot export empty Eurostat values dataframe.")

    values_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path