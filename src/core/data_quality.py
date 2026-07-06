from __future__ import annotations

from typing import Any

import pandas as pd


VALID_QUALITY_STATUSES = {
    "observed_api",
    "observed_file",
    "manual_public",
    "calculated",
    "interpolated",
    "estimated_ml",
    "manual_review_required",
    "missing",
}


QUALITY_STATUS_SCORES = {
    "observed_api": 1.00,
    "observed_file": 0.95,
    "manual_public": 0.90,
    "calculated": 0.85,
    "interpolated": 0.70,
    "estimated_ml": 0.60,
    "manual_review_required": 0.30,
    "missing": 0.00,
}


QUALITY_RULE_ALLOWED_STATUSES = {
    "observed_api": {
        "observed_api",
    },
    "observed_or_calculated": {
        "observed_api",
        "observed_file",
        "manual_public",
        "calculated",
    },
    "observed_or_manual_public": {
        "observed_api",
        "observed_file",
        "manual_public",
    },
    "calculated": {
        "observed_api",
        "observed_file",
        "manual_public",
        "calculated",
        "interpolated",
        "estimated_ml",
    },
    "any_non_missing": {
        "observed_api",
        "observed_file",
        "manual_public",
        "calculated",
        "interpolated",
        "estimated_ml",
        "manual_review_required",
    },
}


def validate_quality_statuses(
    df: pd.DataFrame,
    quality_column: str = "quality_status",
) -> None:
    """
    Checks whether all quality statuses in a dataframe are allowed.
    """
    if quality_column not in df.columns:
        raise ValueError(f"Missing quality column: {quality_column}")

    invalid_statuses = set(df[quality_column].dropna().unique()) - VALID_QUALITY_STATUSES

    if invalid_statuses:
        raise ValueError(
            "Invalid data quality statuses found: "
            f"{sorted(invalid_statuses)}"
        )


def add_data_quality_scores(
    df: pd.DataFrame,
    quality_column: str = "quality_status",
) -> pd.DataFrame:
    """
    Adds numeric data quality score and quality class.

    data_quality_score:
    1.00 = strongest observed source
    0.00 = missing

    data_quality_class:
    high / medium / low / missing
    """
    validate_quality_statuses(df, quality_column=quality_column)

    output_df = df.copy()

    output_df["data_quality_score"] = output_df[quality_column].map(
        QUALITY_STATUS_SCORES
    )

    output_df["data_quality_class"] = output_df["data_quality_score"].apply(
        classify_data_quality
    )

    return output_df


def classify_data_quality(score: float) -> str:
    """
    Converts numeric quality score into an interpretive class.
    """
    score = float(score)

    if score >= 0.85:
        return "high"

    if score >= 0.60:
        return "medium"

    if score > 0.00:
        return "low"

    return "missing"


def validate_indicator_quality_rules(
    values_df: pd.DataFrame,
    indicators: dict[str, dict[str, Any]],
) -> None:
    """
    Checks whether each indicator value row follows the quality_rule
    defined in indicators.yaml.
    """
    required_columns = {"indicator_id", "quality_status"}
    missing_columns = required_columns - set(values_df.columns)

    if missing_columns:
        raise ValueError(
            "Values dataframe is missing required columns for quality rule validation: "
            f"{sorted(missing_columns)}"
        )

    validate_quality_statuses(values_df)

    unknown_indicators = set(values_df["indicator_id"]) - set(indicators.keys())

    if unknown_indicators:
        raise ValueError(
            "Values dataframe contains indicators not defined in indicators.yaml: "
            f"{sorted(unknown_indicators)}"
        )

    invalid_rows = []

    for row_index, row in values_df.iterrows():
        indicator_id = row["indicator_id"]
        quality_status = row["quality_status"]

        quality_rule = indicators[indicator_id].get("quality_rule")

        if quality_rule not in QUALITY_RULE_ALLOWED_STATUSES:
            raise ValueError(
                f"Indicator '{indicator_id}' has unsupported quality_rule: "
                f"{quality_rule}"
            )

        allowed_statuses = QUALITY_RULE_ALLOWED_STATUSES[quality_rule]

        if quality_status not in allowed_statuses:
            invalid_rows.append(
                {
                    "row_index": row_index,
                    "indicator_id": indicator_id,
                    "quality_rule": quality_rule,
                    "quality_status": quality_status,
                    "allowed_statuses": sorted(allowed_statuses),
                }
            )

    if invalid_rows:
        raise ValueError(
            "Some indicator rows violate quality rules:\n"
            f"{pd.DataFrame(invalid_rows)}"
        )


def summarize_data_quality(
    df: pd.DataFrame,
    group_columns: list[str] | None = None,
    quality_column: str = "quality_status",
) -> pd.DataFrame:
    """
    Summarizes data quality by selected group columns.

    Example group columns:
    - ["country"]
    - ["country", "year"]
    - ["country", "year", "dimension"]
    """
    quality_df = add_data_quality_scores(
        df=df,
        quality_column=quality_column,
    )

    if group_columns is None:
        group_columns = []

    if group_columns:
        missing_group_columns = set(group_columns) - set(quality_df.columns)

        if missing_group_columns:
            raise ValueError(
                "Missing group columns for data quality summary: "
                f"{sorted(missing_group_columns)}"
            )

        grouped = quality_df.groupby(group_columns, as_index=False)
    else:
        quality_df["_all"] = "all"
        grouped = quality_df.groupby(["_all"], as_index=False)

    summary_df = grouped.agg(
        row_count=(quality_column, "count"),
        average_data_quality_score=("data_quality_score", "mean"),
        high_quality_rows=("data_quality_class", lambda x: int((x == "high").sum())),
        medium_quality_rows=("data_quality_class", lambda x: int((x == "medium").sum())),
        low_quality_rows=("data_quality_class", lambda x: int((x == "low").sum())),
        missing_quality_rows=("data_quality_class", lambda x: int((x == "missing").sum())),
        manual_review_rows=(quality_column, lambda x: int((x == "manual_review_required").sum())),
    )

    if "_all" in summary_df.columns:
        summary_df = summary_df.drop(columns=["_all"])

    return summary_df