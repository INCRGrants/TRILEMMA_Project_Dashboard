from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from src.core.value_schema import validate_indicator_values_columns


def select_latest_available_values(
    values_df: pd.DataFrame,
    snapshot_year: int,
    selected_countries: list[str] | None = None,
    selected_indicators: list[str] | None = None,
    max_data_lag_years: int | None = None,
) -> pd.DataFrame:
    """
    Selects the latest available value for each country and indicator
    up to the requested snapshot year.

    Important:
    - input year = real data year
    - output year = snapshot/analysis year
    - output data_year = original real data year
    """
    validate_indicator_values_columns(values_df)

    if values_df.empty:
        raise ValueError("Cannot create latest snapshot from empty values dataframe.")

    if snapshot_year <= 0:
        raise ValueError("snapshot_year must be a positive integer.")

    working_df = values_df.copy()

    working_df["year"] = working_df["year"].astype(int)
    working_df["value"] = pd.to_numeric(
        working_df["value"],
        errors="raise",
    )

    working_df = working_df[working_df["year"] <= snapshot_year]

    if selected_countries is not None:
        working_df = working_df[working_df["country"].isin(selected_countries)]

    if selected_indicators is not None:
        working_df = working_df[working_df["indicator_id"].isin(selected_indicators)]

    if working_df.empty:
        raise ValueError(
            "No indicator values available for the requested snapshot selection."
        )

    if "retrieval_date" not in working_df.columns:
        working_df["retrieval_date"] = pd.NA

    working_df = working_df.sort_values(
        by=[
            "country",
            "indicator_id",
            "year",
            "retrieval_date",
        ],
        ascending=[
            True,
            True,
            False,
            False,
        ],
        na_position="last",
    )

    latest_df = working_df.drop_duplicates(
        subset=[
            "country",
            "indicator_id",
        ],
        keep="first",
    ).copy()

    latest_df["data_year"] = latest_df["year"].astype(int)
    latest_df["analysis_year"] = int(snapshot_year)
    latest_df["data_lag_years"] = latest_df["analysis_year"] - latest_df["data_year"]
    latest_df["selection_mode"] = "latest_available"

    if max_data_lag_years is not None:
        if max_data_lag_years < 0:
            raise ValueError("max_data_lag_years cannot be negative.")

        latest_df = latest_df[
            latest_df["data_lag_years"] <= max_data_lag_years
        ].copy()

    if latest_df.empty:
        raise ValueError(
            "No indicator values remain after applying max_data_lag_years filter."
        )

    latest_df["year"] = int(snapshot_year)

    latest_df = latest_df.sort_values(
        by=[
            "country",
            "indicator_id",
        ]
    ).reset_index(drop=True)

    return latest_df


def calculate_latest_snapshot_summary(
    latest_df: pd.DataFrame,
    indicators: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    """
    Calculates summary for latest available snapshot.

    Shows:
    - available indicators
    - completeness
    - latest/oldest actual data year
    - average and max data lag
    """
    if latest_df.empty:
        raise ValueError("Cannot summarize empty latest snapshot dataframe.")

    expected_indicator_ids = set(indicators.keys())

    indicator_to_dimension = {
        indicator_id: metadata["dimension"]
        for indicator_id, metadata in indicators.items()
    }

    required_columns = {
        "country",
        "analysis_year",
        "data_year",
        "data_lag_years",
        "indicator_id",
    }

    missing_columns = required_columns - set(latest_df.columns)

    if missing_columns:
        raise ValueError(
            "Latest snapshot dataframe is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    summary_rows: list[dict[str, Any]] = []

    grouped = latest_df.groupby(
        [
            "country",
            "analysis_year",
        ],
        dropna=False,
    )

    for (country, analysis_year), group_df in grouped:
        available_indicator_ids = set(group_df["indicator_id"].dropna().unique())
        recognized_available_ids = available_indicator_ids & expected_indicator_ids
        missing_indicator_ids = expected_indicator_ids - recognized_available_ids

        available_dimensions = sorted(
            {
                indicator_to_dimension[indicator_id]
                for indicator_id in recognized_available_ids
            }
        )

        expected_count = len(expected_indicator_ids)
        available_count = len(recognized_available_ids)
        missing_count = len(missing_indicator_ids)

        completeness_pct = (
            available_count / expected_count * 100
            if expected_count > 0
            else 0.0
        )

        summary_rows.append(
            {
                "country": country,
                "analysis_year": int(analysis_year),
                "expected_indicator_count": expected_count,
                "available_indicator_count": available_count,
                "missing_indicator_count": missing_count,
                "completeness_pct": round(completeness_pct, 2),
                "oldest_data_year": int(group_df["data_year"].min()),
                "latest_data_year": int(group_df["data_year"].max()),
                "average_data_lag_years": round(
                    float(group_df["data_lag_years"].mean()),
                    2,
                ),
                "max_data_lag_years": int(group_df["data_lag_years"].max()),
                "available_dimensions": ";".join(available_dimensions),
                "missing_indicators": ";".join(sorted(missing_indicator_ids)),
            }
        )

    return pd.DataFrame(summary_rows).sort_values(
        by=[
            "country",
            "analysis_year",
        ]
    ).reset_index(drop=True)


def export_latest_available_values(
    latest_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """
    Exports latest available indicator values snapshot.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if latest_df.empty:
        raise ValueError("Cannot export empty latest available values dataframe.")

    latest_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path


def export_latest_snapshot_summary(
    summary_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """
    Exports latest snapshot summary.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if summary_df.empty:
        raise ValueError("Cannot export empty latest snapshot summary.")

    summary_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path