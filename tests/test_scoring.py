import pandas as pd
import pytest

from src.core.scoring import (
    prepare_indicator_values,
    score_indicator_values,
    validate_indicator_values_schema,
)


TEST_BENCHMARKS = {
    "benchmarks": {
        "baltics_sweden": {
            "name": "Baltics + Sweden",
            "countries": [
                "Latvia",
                "Lithuania",
                "Estonia",
                "Sweden",
            ],
        }
    }
}


TEST_INDICATORS = {
    "A_test_benefit": {
        "dimension": "A",
        "group": "Test group",
        "name": "Benefit test indicator",
        "description": "Test benefit indicator.",
        "weight": 50,
        "direction": "benefit",
        "normalization": "minmax",
        "benchmark": "baltics_sweden",
        "source": "test",
        "unit": "index",
        "quality_rule": "observed_api",
    },
    "A_test_cost": {
        "dimension": "A",
        "group": "Test group",
        "name": "Cost test indicator",
        "description": "Test cost indicator.",
        "weight": 50,
        "direction": "cost",
        "normalization": "minmax",
        "benchmark": "baltics_sweden",
        "source": "test",
        "unit": "index",
        "quality_rule": "observed_api",
    },
    "B_test_band": {
        "dimension": "B",
        "group": "Test group",
        "name": "Band test indicator",
        "description": "Test band indicator.",
        "weight": 100,
        "direction": "band",
        "normalization": "band",
        "benchmark": "baltics_sweden",
        "source": "test",
        "unit": "ratio",
        "quality_rule": "calculated",
        "hard_min": 0,
        "optimal_min": 8,
        "optimal_max": 11,
        "hard_max": 25,
    },
}


def make_test_values() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "A_test_benefit",
                "value": 75,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Lithuania",
                "year": 2023,
                "indicator_id": "A_test_benefit",
                "value": 50,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Estonia",
                "year": 2023,
                "indicator_id": "A_test_benefit",
                "value": 100,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Sweden",
                "year": 2023,
                "indicator_id": "A_test_benefit",
                "value": 100,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "A_test_cost",
                "value": 75,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Lithuania",
                "year": 2023,
                "indicator_id": "A_test_cost",
                "value": 50,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Estonia",
                "year": 2023,
                "indicator_id": "A_test_cost",
                "value": 100,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Sweden",
                "year": 2023,
                "indicator_id": "A_test_cost",
                "value": 50,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "B_test_band",
                "value": 10,
                "unit": "ratio",
                "source": "test",
                "quality_status": "calculated",
            },
        ]
    )


def test_validate_indicator_values_schema_passes() -> None:
    values_df = make_test_values()

    validate_indicator_values_schema(values_df)


def test_validate_indicator_values_schema_fails_when_column_missing() -> None:
    values_df = make_test_values().drop(columns=["quality_status"])

    with pytest.raises(ValueError):
        validate_indicator_values_schema(values_df)


def test_prepare_indicator_values_converts_types() -> None:
    values_df = make_test_values()
    values_df["year"] = values_df["year"].astype(str)

    prepared_df = prepare_indicator_values(values_df)

    assert prepared_df["year"].dtype == "int32" or prepared_df["year"].dtype == "int64"
    assert prepared_df["value"].dtype == "int64" or prepared_df["value"].dtype == "float64"


def test_score_indicator_values_for_selected_country() -> None:
    values_df = make_test_values()

    scored_df = score_indicator_values(
        values_df=values_df,
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS,
        selected_year=2023,
        selected_countries=["Latvia"],
    )

    assert len(scored_df) == 3
    assert set(scored_df["country"]) == {"Latvia"}


def test_score_benefit_indicator() -> None:
    values_df = make_test_values()

    scored_df = score_indicator_values(
        values_df=values_df,
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS,
        selected_year=2023,
        selected_countries=["Latvia"],
    )

    row = scored_df[scored_df["indicator_id"] == "A_test_benefit"].iloc[0]

    assert row["score_0_100"] == 50.0
    assert row["weighted_indicator_score"] == 25.0


def test_score_cost_indicator() -> None:
    values_df = make_test_values()

    scored_df = score_indicator_values(
        values_df=values_df,
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS,
        selected_year=2023,
        selected_countries=["Latvia"],
    )

    row = scored_df[scored_df["indicator_id"] == "A_test_cost"].iloc[0]

    assert row["score_0_100"] == 50.0
    assert row["weighted_indicator_score"] == 25.0


def test_score_band_indicator() -> None:
    values_df = make_test_values()

    scored_df = score_indicator_values(
        values_df=values_df,
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS,
        selected_year=2023,
        selected_countries=["Latvia"],
    )

    row = scored_df[scored_df["indicator_id"] == "B_test_band"].iloc[0]

    assert row["score_0_100"] == 100.0
    assert row["weighted_indicator_score"] == 100.0


def test_unknown_indicator_raises_error() -> None:
    values_df = make_test_values()
    values_df.loc[0, "indicator_id"] = "unknown_indicator"

    with pytest.raises(ValueError):
        score_indicator_values(
            values_df=values_df,
            indicators=TEST_INDICATORS,
            benchmarks_config=TEST_BENCHMARKS,
            selected_year=2023,
        )


def test_unknown_benchmark_raises_error() -> None:
    values_df = make_test_values()

    indicators = TEST_INDICATORS.copy()
    indicators["A_test_benefit"] = indicators["A_test_benefit"].copy()
    indicators["A_test_benefit"]["benchmark"] = "unknown_benchmark"

    with pytest.raises(ValueError):
        score_indicator_values(
            values_df=values_df,
            indicators=indicators,
            benchmarks_config=TEST_BENCHMARKS,
            selected_year=2023,
        )

def test_scoring_adds_data_quality_fields() -> None:
    values_df = make_test_values()

    scored_df = score_indicator_values(
        values_df=values_df,
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS,
        selected_year=2023,
        selected_countries=["Latvia"],
    )

    assert "data_quality_score" in scored_df.columns
    assert "data_quality_class" in scored_df.columns

    benefit_row = scored_df[
        scored_df["indicator_id"] == "A_test_benefit"
    ].iloc[0]

    assert benefit_row["quality_status"] == "observed_api"
    assert benefit_row["data_quality_score"] == 1.0
    assert benefit_row["data_quality_class"] == "high"


def test_scoring_fails_when_quality_rule_is_violated() -> None:
    values_df = make_test_values()

    values_df.loc[
        values_df["indicator_id"] == "A_test_benefit",
        "quality_status",
    ] = "estimated_ml"

    with pytest.raises(ValueError):
        score_indicator_values(
            values_df=values_df,
            indicators=TEST_INDICATORS,
            benchmarks_config=TEST_BENCHMARKS,
            selected_year=2023,
        )