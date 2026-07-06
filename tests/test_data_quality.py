import pandas as pd
import pytest

from src.core.data_quality import (
    add_data_quality_scores,
    classify_data_quality,
    summarize_data_quality,
    validate_indicator_quality_rules,
    validate_quality_statuses,
)


TEST_INDICATORS = {
    "A_observed_api_indicator": {
        "quality_rule": "observed_api",
    },
    "A_calculated_indicator": {
        "quality_rule": "calculated",
    },
    "A_manual_public_indicator": {
        "quality_rule": "observed_or_manual_public",
    },
    "A_observed_or_calculated_indicator": {
        "quality_rule": "observed_or_calculated",
    },
}


def make_quality_values() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "A",
                "indicator_id": "A_observed_api_indicator",
                "quality_status": "observed_api",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "B",
                "indicator_id": "A_calculated_indicator",
                "quality_status": "calculated",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "C",
                "indicator_id": "A_calculated_indicator",
                "quality_status": "interpolated",
            },
            {
                "country": "Estonia",
                "year": 2023,
                "dimension": "A",
                "indicator_id": "A_manual_public_indicator",
                "quality_status": "manual_public",
            },
            {
                "country": "Estonia",
                "year": 2023,
                "dimension": "D",
                "indicator_id": "A_observed_or_calculated_indicator",
                "quality_status": "manual_review_required",
            },
            {
                "country": "Sweden",
                "year": 2023,
                "dimension": "D",
                "indicator_id": "A_calculated_indicator",
                "quality_status": "missing",
            },
        ]
    )


def test_validate_quality_statuses_passes() -> None:
    values_df = make_quality_values()

    validate_quality_statuses(values_df)


def test_validate_quality_statuses_fails_for_invalid_status() -> None:
    values_df = make_quality_values()
    values_df.loc[0, "quality_status"] = "bad_status"

    with pytest.raises(ValueError):
        validate_quality_statuses(values_df)


def test_classify_data_quality() -> None:
    assert classify_data_quality(1.00) == "high"
    assert classify_data_quality(0.85) == "high"
    assert classify_data_quality(0.70) == "medium"
    assert classify_data_quality(0.30) == "low"
    assert classify_data_quality(0.00) == "missing"


def test_add_data_quality_scores() -> None:
    values_df = make_quality_values()

    quality_df = add_data_quality_scores(values_df)

    assert "data_quality_score" in quality_df.columns
    assert "data_quality_class" in quality_df.columns

    first_row = quality_df.iloc[0]

    assert first_row["quality_status"] == "observed_api"
    assert first_row["data_quality_score"] == 1.00
    assert first_row["data_quality_class"] == "high"


def test_validate_indicator_quality_rules_passes() -> None:
    values_df = pd.DataFrame(
        [
            {
                "indicator_id": "A_observed_api_indicator",
                "quality_status": "observed_api",
            },
            {
                "indicator_id": "A_calculated_indicator",
                "quality_status": "estimated_ml",
            },
            {
                "indicator_id": "A_manual_public_indicator",
                "quality_status": "manual_public",
            },
            {
                "indicator_id": "A_observed_or_calculated_indicator",
                "quality_status": "calculated",
            },
        ]
    )

    validate_indicator_quality_rules(
        values_df=values_df,
        indicators=TEST_INDICATORS,
    )


def test_validate_indicator_quality_rules_fails() -> None:
    values_df = pd.DataFrame(
        [
            {
                "indicator_id": "A_observed_api_indicator",
                "quality_status": "estimated_ml",
            }
        ]
    )

    with pytest.raises(ValueError):
        validate_indicator_quality_rules(
            values_df=values_df,
            indicators=TEST_INDICATORS,
        )


def test_summarize_data_quality_without_groups() -> None:
    values_df = make_quality_values()

    summary_df = summarize_data_quality(values_df)

    assert len(summary_df) == 1
    assert summary_df.iloc[0]["row_count"] == 6
    assert summary_df.iloc[0]["high_quality_rows"] == 3
    assert summary_df.iloc[0]["medium_quality_rows"] == 1
    assert summary_df.iloc[0]["low_quality_rows"] == 1
    assert summary_df.iloc[0]["missing_quality_rows"] == 1


def test_summarize_data_quality_by_country() -> None:
    values_df = make_quality_values()

    summary_df = summarize_data_quality(
        df=values_df,
        group_columns=["country"],
    )

    latvia = summary_df[summary_df["country"] == "Latvia"].iloc[0]

    assert latvia["row_count"] == 3
    assert latvia["high_quality_rows"] == 2
    assert latvia["medium_quality_rows"] == 1