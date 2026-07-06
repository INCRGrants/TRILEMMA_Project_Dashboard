from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from src.data_sources.eurostat_client import (
    build_eurostat_geo_codes,
    build_eurostat_url,
    fetch_eurostat_dataset,
    parse_eurostat_jsonstat_to_dataframe,
)


@dataclass
class EurostatDatasetInspectionResult:
    dataset_code: str
    params: list[tuple[str, str]]
    dimensions_df: pd.DataFrame
    sample_values_df: pd.DataFrame
    dimensions_output_path: Path | None = None
    sample_output_path: Path | None = None


def build_eurostat_inspection_params(
    filters: dict[str, str] | None = None,
    geo_codes: list[str] | None = None,
    time_values: list[str] | None = None,
    language: str = "en",
) -> list[tuple[str, str]]:
    """
    Builds Eurostat API parameters for dataset inspection.

    Unlike normal annual indicator fetching, inspection supports arbitrary
    time values such as:
    2024
    2024-S1
    2024-S2
    """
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

    if time_values:
        for time_value in time_values:
            params.append(("time", str(time_value)))

    return params


def parse_filter_string(filter_string: str | None) -> dict[str, str] | None:
    """
    Parses CLI filter string.

    Example:
    freq=A,unit=KWH

    Output:
    {
        "freq": "A",
        "unit": "KWH"
    }
    """
    if not filter_string:
        return None

    filters: dict[str, str] = {}

    parts = [
        part.strip()
        for part in filter_string.split(",")
        if part.strip()
    ]

    for part in parts:
        if "=" not in part:
            raise ValueError(
                "Invalid filter format. Expected key=value pairs separated by commas."
            )

        key, value = part.split("=", 1)

        key = key.strip()
        value = value.strip()

        if not key or not value:
            raise ValueError(
                "Invalid filter format. Filter key and value must not be empty."
            )

        filters[key] = value

    return filters


def parse_time_values_string(time_values_string: str | None) -> list[str] | None:
    """
    Parses comma-separated Eurostat time values.

    Example:
    2024
    2024-S1,2024-S2
    """
    if not time_values_string:
        return None

    time_values = [
        value.strip()
        for value in time_values_string.split(",")
        if value.strip()
    ]

    if not time_values:
        return None

    return time_values


def extract_eurostat_dimensions(
    payload: dict[str, Any],
    dataset_code: str,
) -> pd.DataFrame:
    """
    Extracts JSON-stat dimensions and category values into a flat dataframe.
    """
    required_keys = {
        "id",
        "size",
        "dimension",
    }

    missing_keys = required_keys - set(payload.keys())

    if missing_keys:
        raise ValueError(
            "Eurostat payload is missing required JSON-stat keys: "
            f"{sorted(missing_keys)}"
        )

    dimension_ids = payload["id"]
    dimension_sizes = payload["size"]
    dimensions = payload["dimension"]

    if len(dimension_ids) != len(dimension_sizes):
        raise ValueError("Eurostat JSON-stat id and size lengths do not match.")

    rows: list[dict[str, Any]] = []

    for dimension_id, dimension_size in zip(dimension_ids, dimension_sizes):
        dimension_metadata = dimensions.get(dimension_id)

        if not dimension_metadata:
            raise ValueError(f"Missing metadata for dimension: {dimension_id}")

        category = dimension_metadata.get("category", {})
        index = category.get("index", {})
        labels = category.get("label", {})

        if isinstance(index, dict):
            code_position_pairs = [
                (str(code), int(position))
                for code, position in index.items()
            ]
        elif isinstance(index, list):
            code_position_pairs = [
                (str(code), position)
                for position, code in enumerate(index)
            ]
        else:
            raise ValueError(
                f"Unsupported category index structure for dimension: {dimension_id}"
            )

        for category_code, position in sorted(
            code_position_pairs,
            key=lambda item: item[1],
        ):
            rows.append(
                {
                    "dataset_code": dataset_code,
                    "dimension_id": dimension_id,
                    "dimension_size": int(dimension_size),
                    "category_code": category_code,
                    "category_label": labels.get(category_code, category_code),
                    "position": int(position),
                }
            )

    return pd.DataFrame(rows)


def inspect_eurostat_dataset(
    dataset_code: str,
    countries_config: dict[str, Any],
    selected_countries: list[str] | None = None,
    filters: dict[str, str] | None = None,
    time_values: list[str] | None = None,
    max_sample_rows: int = 50,
    session: requests.Session | None = None,
) -> EurostatDatasetInspectionResult:
    """
    Fetches one Eurostat dataset slice and extracts dimension metadata.

    This is a diagnostic tool used before creating final indicator mappings.
    """
    geo_codes = build_eurostat_geo_codes(
        countries_config=countries_config,
        selected_countries=selected_countries,
    )

    params = build_eurostat_inspection_params(
        filters=filters,
        geo_codes=geo_codes,
        time_values=time_values,
    )

    payload = fetch_eurostat_dataset(
        dataset_code=dataset_code,
        params=params,
        session=session,
    )

    dimensions_df = extract_eurostat_dimensions(
        payload=payload,
        dataset_code=dataset_code,
    )

    parsed_values_df = parse_eurostat_jsonstat_to_dataframe(payload)

    if parsed_values_df.empty:
        sample_values_df = parsed_values_df
    else:
        sample_values_df = parsed_values_df.head(max_sample_rows).copy()

    return EurostatDatasetInspectionResult(
        dataset_code=dataset_code,
        params=params,
        dimensions_df=dimensions_df,
        sample_values_df=sample_values_df,
    )


def export_eurostat_inspection_result(
    result: EurostatDatasetInspectionResult,
    output_dir: str | Path,
) -> EurostatDatasetInspectionResult:
    """
    Exports inspection dimensions and sample values to CSV files.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    dimensions_output_path = output_dir / f"eurostat_{result.dataset_code}_dimensions.csv"
    sample_output_path = output_dir / f"eurostat_{result.dataset_code}_sample_values.csv"

    if result.dimensions_df.empty:
        raise ValueError("Cannot export empty Eurostat dimensions dataframe.")

    result.dimensions_df.to_csv(
        dimensions_output_path,
        index=False,
        encoding="utf-8-sig",
    )

    result.sample_values_df.to_csv(
        sample_output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return EurostatDatasetInspectionResult(
        dataset_code=result.dataset_code,
        params=result.params,
        dimensions_df=result.dimensions_df,
        sample_values_df=result.sample_values_df,
        dimensions_output_path=dimensions_output_path,
        sample_output_path=sample_output_path,
    )


def format_eurostat_params_for_print(
    params: list[tuple[str, str]],
) -> str:
    """
    Formats repeated Eurostat parameters for readable CLI output.
    """
    return "&".join(f"{key}={value}" for key, value in params)