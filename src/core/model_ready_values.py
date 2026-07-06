from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from src.core.value_combiner import calculate_indicator_coverage
from src.core.value_schema import validate_indicator_values_columns


@dataclass
class ModelReadyIndicatorValuesResult:
    input_path: Path
    output_path: Path
    coverage_output_path: Path | None
    model_ready_df: pd.DataFrame
    excluded_df: pd.DataFrame
    coverage_df: pd.DataFrame


def find_unrecognized_indicator_values(
    values_df: pd.DataFrame,
    indicators: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    """
    Returns rows whose indicator_id is not defined in config/indicators.yaml.

    These can include:
    - RAW intermediate indicators
    - temporary diagnostic indicators
    - incorrect indicator IDs
    """
    validate_indicator_values_columns(values_df)

    expected_indicator_ids = set(indicators.keys())

    unrecognized_df = values_df[
        ~values_df["indicator_id"].isin(expected_indicator_ids)
    ].copy()

    if unrecognized_df.empty:
        return unrecognized_df

    unrecognized_df = unrecognized_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ]
    ).reset_index(drop=True)

    return unrecognized_df


def filter_model_ready_indicator_values(
    values_df: pd.DataFrame,
    indicators: dict[str, dict[str, Any]],
    selected_countries: list[str] | None = None,
    selected_years: list[int] | None = None,
) -> pd.DataFrame:
    """
    Keeps only official model indicators defined in config/indicators.yaml.

    This removes RAW intermediate indicators before scoring.
    """
    validate_indicator_values_columns(values_df)

    if values_df.empty:
        raise ValueError("Cannot prepare model-ready values from empty dataframe.")

    expected_indicator_ids = set(indicators.keys())

    model_ready_df = values_df[
        values_df["indicator_id"].isin(expected_indicator_ids)
    ].copy()

    if selected_countries is not None:
        model_ready_df = model_ready_df[
            model_ready_df["country"].isin(selected_countries)
        ].copy()

    if selected_years is not None:
        selected_years_set = {int(year) for year in selected_years}
        model_ready_df["year"] = model_ready_df["year"].astype(int)
        model_ready_df = model_ready_df[
            model_ready_df["year"].isin(selected_years_set)
        ].copy()

    if model_ready_df.empty:
        raise ValueError(
            "No model-ready indicator values remain after filtering. "
            "Check selected countries, years, or indicator IDs."
        )

    model_ready_df["year"] = model_ready_df["year"].astype(int)
    model_ready_df["value"] = pd.to_numeric(
        model_ready_df["value"],
        errors="raise",
    )

    model_ready_df = model_ready_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ]
    ).reset_index(drop=True)

    return model_ready_df


def export_model_ready_indicator_values(
    model_ready_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """
    Exports model-ready indicator values.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if model_ready_df.empty:
        raise ValueError("Cannot export empty model-ready values dataframe.")

    model_ready_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path


def export_model_ready_coverage_summary(
    coverage_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """
    Exports coverage summary for model-ready values.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if coverage_df.empty:
        raise ValueError("Cannot export empty model-ready coverage summary.")

    coverage_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path


def prepare_model_ready_indicator_values(
    values_path: str | Path,
    indicators: dict[str, dict[str, Any]],
    output_path: str | Path,
    coverage_output_path: str | Path | None = None,
    selected_countries: list[str] | None = None,
    selected_years: list[int] | None = None,
) -> ModelReadyIndicatorValuesResult:
    """
    Loads combined indicator values, removes non-model indicators,
    exports model-ready CSV and coverage summary.
    """
    values_path = Path(values_path)

    if not values_path.exists():
        raise FileNotFoundError(f"Indicator values file not found: {values_path}")

    values_df = pd.read_csv(values_path)

    excluded_df = find_unrecognized_indicator_values(
        values_df=values_df,
        indicators=indicators,
    )

    model_ready_df = filter_model_ready_indicator_values(
        values_df=values_df,
        indicators=indicators,
        selected_countries=selected_countries,
        selected_years=selected_years,
    )

    coverage_df = calculate_indicator_coverage(
        values_df=model_ready_df,
        indicators=indicators,
        selected_countries=selected_countries,
        selected_years=selected_years,
    )

    written_output_path = export_model_ready_indicator_values(
        model_ready_df=model_ready_df,
        output_path=output_path,
    )

    written_coverage_output_path: Path | None = None

    if coverage_output_path is not None:
        written_coverage_output_path = export_model_ready_coverage_summary(
            coverage_df=coverage_df,
            output_path=coverage_output_path,
        )

    return ModelReadyIndicatorValuesResult(
        input_path=values_path,
        output_path=written_output_path,
        coverage_output_path=written_coverage_output_path,
        model_ready_df=model_ready_df,
        excluded_df=excluded_df,
        coverage_df=coverage_df,
    )