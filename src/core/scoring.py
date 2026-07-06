from __future__ import annotations

from typing import Any

import pandas as pd

from src.core.data_quality import (
    add_data_quality_scores,
    validate_indicator_quality_rules,
)
from src.core.normalization import normalize_value


REQUIRED_VALUE_COLUMNS = {
    "country",
    "year",
    "indicator_id",
    "value",
    "unit",
    "source",
    "quality_status",
}


def validate_indicator_values_schema(values_df: pd.DataFrame) -> None:
    """
    Validates the standardized indicator value table.

    Required structure:
    country | year | indicator_id | value | unit | source | quality_status
    """
    missing_columns = REQUIRED_VALUE_COLUMNS - set(values_df.columns)

    if missing_columns:
        raise ValueError(
            "Indicator values dataframe is missing required columns: "
            f"{sorted(missing_columns)}"
        )


def prepare_indicator_values(values_df: pd.DataFrame) -> pd.DataFrame:
    """
    Cleans basic data types before scoring.
    """
    validate_indicator_values_schema(values_df)

    prepared_df = values_df.copy()

    prepared_df["year"] = pd.to_numeric(
        prepared_df["year"],
        errors="coerce",
    ).astype("Int64")

    prepared_df["value"] = pd.to_numeric(
        prepared_df["value"],
        errors="coerce",
    )

    invalid_rows = prepared_df[
        prepared_df["year"].isna() | prepared_df["value"].isna()
    ]

    if not invalid_rows.empty:
        raise ValueError(
            "Some indicator rows have invalid year or value:\n"
            f"{invalid_rows[['country', 'year', 'indicator_id', 'value']]}"
        )

    prepared_df["year"] = prepared_df["year"].astype(int)

    return prepared_df


def get_benchmark_countries(
    benchmarks_config: dict[str, Any],
    benchmark_name: str,
) -> list[str] | None:
    """
    Returns countries included in a benchmark group.

    If benchmark has no explicit countries, returns None.
    This allows future policy-target benchmarks.
    """
    benchmarks = benchmarks_config.get("benchmarks", {})

    if benchmark_name not in benchmarks:
        raise ValueError(f"Benchmark '{benchmark_name}' is not defined.")

    countries = benchmarks[benchmark_name].get("countries", [])

    if not countries:
        return None

    return list(countries)


def score_indicator_values(
    values_df: pd.DataFrame,
    indicators: dict[str, dict[str, Any]],
    benchmarks_config: dict[str, Any],
    selected_year: int | None = None,
    selected_countries: list[str] | None = None,
) -> pd.DataFrame:
    """
    Converts raw indicator values into normalized 0-100 scores
    and weighted indicator scores.

    This function also validates and attaches data quality metadata.

    Output includes:
    - score_0_100
    - weighted_indicator_score
    - data_quality_score
    - data_quality_class
    """
    prepared_df = prepare_indicator_values(values_df)

    if selected_year is not None:
        prepared_df = prepared_df[prepared_df["year"] == selected_year].copy()

    if prepared_df.empty:
        raise ValueError("No indicator values available for selected filters.")

    unknown_indicators = set(prepared_df["indicator_id"]) - set(indicators.keys())

    if unknown_indicators:
        raise ValueError(
            "Indicator values contain indicators not defined in indicators.yaml: "
            f"{sorted(unknown_indicators)}"
        )

    validate_indicator_quality_rules(
        values_df=prepared_df,
        indicators=indicators,
    )

    prepared_df = add_data_quality_scores(prepared_df)

    calculation_df = prepared_df.copy()

    if selected_countries is not None:
        output_df = prepared_df[
            prepared_df["country"].isin(selected_countries)
        ].copy()
    else:
        output_df = prepared_df.copy()

    if output_df.empty:
        raise ValueError("No indicator values available for selected countries.")

    scored_rows: list[dict[str, Any]] = []

    for _, row in output_df.iterrows():
        indicator_id = row["indicator_id"]
        metadata = indicators[indicator_id]

        dimension = metadata["dimension"]
        indicator_weight = float(metadata["weight"])
        direction = metadata["direction"]
        normalization = metadata["normalization"]
        benchmark_name = metadata["benchmark"]

        benchmark_countries = get_benchmark_countries(
            benchmarks_config=benchmarks_config,
            benchmark_name=benchmark_name,
        )

        indicator_benchmark_df = calculation_df[
            calculation_df["indicator_id"] == indicator_id
        ].copy()

        if benchmark_countries is not None:
            indicator_benchmark_df = indicator_benchmark_df[
                indicator_benchmark_df["country"].isin(benchmark_countries)
            ].copy()

        if indicator_benchmark_df.empty:
            raise ValueError(
                f"No benchmark values found for indicator '{indicator_id}' "
                f"and benchmark '{benchmark_name}'."
            )

        best_value: float | None = None
        worst_value: float | None = None

        if normalization == "minmax":
            if direction == "benefit":
                best_value = float(indicator_benchmark_df["value"].max())
                worst_value = float(indicator_benchmark_df["value"].min())

            elif direction == "cost":
                best_value = float(indicator_benchmark_df["value"].min())
                worst_value = float(indicator_benchmark_df["value"].max())

            else:
                raise ValueError(
                    f"Minmax normalization supports only benefit/cost direction. "
                    f"Indicator: {indicator_id}, direction: {direction}"
                )

        raw_value = float(row["value"])

        score_0_100 = normalize_value(
            value=raw_value,
            direction=direction,
            normalization=normalization,
            best=best_value,
            worst=worst_value,
            target=metadata.get("target"),
            tolerance=metadata.get("tolerance"),
            hard_min=metadata.get("hard_min"),
            optimal_min=metadata.get("optimal_min"),
            optimal_max=metadata.get("optimal_max"),
            hard_max=metadata.get("hard_max"),
        )

        weighted_indicator_score = score_0_100 * indicator_weight / 100.0

        scored_rows.append(
            {
                "country": row["country"],
                "year": int(row["year"]),
                "indicator_id": indicator_id,
                "indicator_name": metadata["name"],
                "indicator_group": metadata["group"],
                "dimension": dimension,
                "raw_value": raw_value,
                "unit": row["unit"],
                "source": row["source"],
                "quality_status": row["quality_status"],
                "data_quality_score": float(row["data_quality_score"]),
                "data_quality_class": row["data_quality_class"],
                "direction": direction,
                "normalization": normalization,
                "benchmark": benchmark_name,
                "benchmark_best": best_value,
                "benchmark_worst": worst_value,
                "indicator_weight": indicator_weight,
                "score_0_100": score_0_100,
                "weighted_indicator_score": weighted_indicator_score,
            }
        )

    scored_df = pd.DataFrame(scored_rows)

    scored_df = scored_df.sort_values(
        by=["country", "year", "dimension", "indicator_id"]
    ).reset_index(drop=True)

    return scored_df