from __future__ import annotations
from src.core.value_combiner import calculate_indicator_coverage

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from src.core.aggregation import (
    calculate_dimension_scores,
    calculate_overall_index,
)
from src.core.data_quality import summarize_data_quality
from src.core.scoring import score_indicator_values
from src.reporting.export import export_model_outputs


@dataclass
class TrilemmaRunResult:
    scored_df: pd.DataFrame
    dimension_scores_df: pd.DataFrame
    overall_index_df: pd.DataFrame
    data_quality_summary_df: pd.DataFrame
    coverage_df: pd.DataFrame
    exported_files: dict[str, Path] | None = None


def run_trilemma_pipeline(
    values_df: pd.DataFrame,
    indicators: dict[str, dict[str, Any]],
    benchmarks_config: dict[str, Any],
    weights_config: dict[str, Any],
    selected_year: int | None = None,
    selected_countries: list[str] | None = None,
    export_results: bool = False,
    output_dir: str | Path | None = None,
    scenario: str = "base",
) -> TrilemmaRunResult:
    """
    Runs the complete TRILEMMA calculation pipeline.

    Pipeline:
    1. Raw indicator values are normalized and scored.
    2. Indicator scores are aggregated into dimension scores.
    3. Dimension scores are aggregated into the overall index.
    4. Data quality is summarized.
    5. Results are optionally exported to CSV/JSON files.
    """

    scored_df = score_indicator_values(
        values_df=values_df,
        indicators=indicators,
        benchmarks_config=benchmarks_config,
        selected_year=selected_year,
        selected_countries=selected_countries,
    )

    dimension_scores_df = calculate_dimension_scores(scored_df)

    overall_index_df = calculate_overall_index(
        dimension_scores_df=dimension_scores_df,
        weights_config=weights_config,
    )

    if "scenario" in overall_index_df.columns:
        overall_index_df = overall_index_df.copy()
        overall_index_df["scenario"] = scenario

    data_quality_summary_df = summarize_data_quality(
        df=scored_df,
        group_columns=["country", "year"],
    )

    coverage_df = calculate_indicator_coverage(
        values_df=scored_df.rename(columns={"raw_value": "value"}),
        indicators=indicators,
        selected_countries=selected_countries,
        selected_years=[selected_year] if selected_year is not None else None,
    )

    exported_files: dict[str, Path] | None = None

    if export_results:
        if output_dir is None:
            raise ValueError(
                "output_dir must be provided when export_results=True."
            )

        exported_files = export_model_outputs(
            scored_df=scored_df,
            dimension_scores_df=dimension_scores_df,
            overall_index_df=overall_index_df,
            data_quality_summary_df=data_quality_summary_df,
            output_dir=output_dir,
            scenario=scenario,
        )

    return TrilemmaRunResult(
        scored_df=scored_df,
        dimension_scores_df=dimension_scores_df,
        overall_index_df=overall_index_df,
        data_quality_summary_df=data_quality_summary_df,
        coverage_df=coverage_df,
        exported_files=exported_files,
    )


def get_country_result(
    result: TrilemmaRunResult,
    country: str,
    year: int,
) -> pd.Series:
    """
    Returns one country-year result from the overall index table.
    """

    selected_df = result.overall_index_df[
        (result.overall_index_df["country"] == country)
        & (result.overall_index_df["year"] == year)
    ]

    if selected_df.empty:
        available = result.overall_index_df[["country", "year"]].drop_duplicates()

        raise ValueError(
            f"No result found for country='{country}', year={year}. "
            f"Available country-year combinations:\n{available}"
        )

    return selected_df.iloc[0]