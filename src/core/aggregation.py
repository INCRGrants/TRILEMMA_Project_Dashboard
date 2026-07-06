from __future__ import annotations

from typing import Any

import pandas as pd


REQUIRED_SCORED_COLUMNS = {
    "country",
    "year",
    "dimension",
    "indicator_id",
    "indicator_weight",
    "score_0_100",
    "weighted_indicator_score",
}


def validate_scored_values_schema(scored_df: pd.DataFrame) -> None:
    """
    Validates scored indicator table before aggregation.
    """
    missing_columns = REQUIRED_SCORED_COLUMNS - set(scored_df.columns)

    if missing_columns:
        raise ValueError(
            "Scored dataframe is missing required columns: "
            f"{sorted(missing_columns)}"
        )


def calculate_dimension_scores(scored_df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregates indicator scores into dimension-level scores.

    Formula:
    dimension_score_0_100 =
        sum(weighted_indicator_score) / sum(indicator_weight) * 100
    """
    validate_scored_values_schema(scored_df)

    if scored_df.empty:
        raise ValueError("Cannot calculate dimension scores from empty dataframe.")

    grouped_df = (
        scored_df
        .groupby(["country", "year", "dimension"], as_index=False)
        .agg(
            weighted_score_sum=("weighted_indicator_score", "sum"),
            indicator_weight_sum=("indicator_weight", "sum"),
            indicator_count=("indicator_id", "count"),
            average_indicator_score=("score_0_100", "mean"),
        )
    )

    grouped_df["dimension_score_0_100"] = (
        grouped_df["weighted_score_sum"]
        / grouped_df["indicator_weight_sum"]
        * 100.0
    )

    grouped_df = grouped_df.sort_values(
        by=["country", "year", "dimension"]
    ).reset_index(drop=True)

    return grouped_df


def calculate_overall_index(
    dimension_scores_df: pd.DataFrame,
    weights_config: dict[str, Any],
) -> pd.DataFrame:
    """
    Aggregates A/B/C/D dimension scores into the overall TRILEMMA index.

    Formula:
    overall_score =
        A_score * A_weight / 100
      + B_score * B_weight / 100
      + C_score * C_weight / 100
      + D_score * D_weight / 100
    """
    if dimension_scores_df.empty:
        raise ValueError("Cannot calculate overall index from empty dataframe.")

    if "dimension_weights" not in weights_config:
        raise ValueError("weights_config must contain 'dimension_weights'.")

    dimension_weights = weights_config["dimension_weights"]

    required_dimensions = {"A", "B", "C", "D"}
    missing_weights = required_dimensions - set(dimension_weights.keys())

    if missing_weights:
        raise ValueError(
            f"Missing dimension weights for: {sorted(missing_weights)}"
        )

    pivot_df = (
        dimension_scores_df
        .pivot_table(
            index=["country", "year"],
            columns="dimension",
            values="dimension_score_0_100",
            aggfunc="first",
        )
        .reset_index()
    )

    for dimension in ["A", "B", "C", "D"]:
        if dimension not in pivot_df.columns:
            pivot_df[dimension] = pd.NA

    missing_dimension_rows = pivot_df[
        pivot_df[["A", "B", "C", "D"]].isna().any(axis=1)
    ]

    if not missing_dimension_rows.empty:
        raise ValueError(
            "Some country-year combinations are missing A/B/C/D dimension scores:\n"
            f"{missing_dimension_rows[['country', 'year', 'A', 'B', 'C', 'D']]}"
        )

    for dimension in ["A", "B", "C", "D"]:
        weight = float(dimension_weights[dimension])
        pivot_df[f"{dimension}_contribution"] = (
            pivot_df[dimension].astype(float) * weight / 100.0
        )

    pivot_df["overall_score"] = (
        pivot_df["A_contribution"]
        + pivot_df["B_contribution"]
        + pivot_df["C_contribution"]
        + pivot_df["D_contribution"]
    )

    pivot_df["grade"] = pivot_df["overall_score"].apply(assign_grade)

    pivot_df = pivot_df.sort_values(
        by=["year", "overall_score"],
        ascending=[True, False],
    ).reset_index(drop=True)

    pivot_df["rank"] = (
        pivot_df
        .groupby("year")["overall_score"]
        .rank(method="dense", ascending=False)
        .astype(int)
    )

    pivot_df["scenario"] = "base"

    ordered_columns = [
        "country",
        "year",
        "A",
        "B",
        "C",
        "D",
        "A_contribution",
        "B_contribution",
        "C_contribution",
        "D_contribution",
        "overall_score",
        "grade",
        "rank",
        "scenario",
    ]

    return pivot_df[ordered_columns]


def assign_grade(score: float) -> str:
    """
    Simple score band classification.
    """
    score = float(score)

    if score >= 85:
        return "A"
    if score >= 75:
        return "B"
    if score >= 65:
        return "C"
    if score >= 50:
        return "D"

    return "E"