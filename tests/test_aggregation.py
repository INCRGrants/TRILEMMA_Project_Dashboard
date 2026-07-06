import pandas as pd
import pytest

from src.core.aggregation import (
    assign_grade,
    calculate_dimension_scores,
    calculate_overall_index,
    validate_scored_values_schema,
)


TEST_WEIGHTS_CONFIG = {
    "dimension_weights": {
        "A": 30,
        "B": 30,
        "C": 30,
        "D": 10,
    },
    "dimension_names": {
        "A": "Energy Security",
        "B": "Energy Equity",
        "C": "Environmental Sustainability",
        "D": "Country Context",
    },
}


def make_scored_values() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "A",
                "indicator_id": "A_1",
                "indicator_weight": 50,
                "score_0_100": 50,
                "weighted_indicator_score": 25,
            },
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "A",
                "indicator_id": "A_2",
                "indicator_weight": 50,
                "score_0_100": 70,
                "weighted_indicator_score": 35,
            },
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "B",
                "indicator_id": "B_1",
                "indicator_weight": 100,
                "score_0_100": 80,
                "weighted_indicator_score": 80,
            },
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "C",
                "indicator_id": "C_1",
                "indicator_weight": 100,
                "score_0_100": 70,
                "weighted_indicator_score": 70,
            },
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "D",
                "indicator_id": "D_1",
                "indicator_weight": 100,
                "score_0_100": 90,
                "weighted_indicator_score": 90,
            },
            {
                "country": "Estonia",
                "year": 2023,
                "dimension": "A",
                "indicator_id": "A_1",
                "indicator_weight": 100,
                "score_0_100": 80,
                "weighted_indicator_score": 80,
            },
            {
                "country": "Estonia",
                "year": 2023,
                "dimension": "B",
                "indicator_id": "B_1",
                "indicator_weight": 100,
                "score_0_100": 85,
                "weighted_indicator_score": 85,
            },
            {
                "country": "Estonia",
                "year": 2023,
                "dimension": "C",
                "indicator_id": "C_1",
                "indicator_weight": 100,
                "score_0_100": 75,
                "weighted_indicator_score": 75,
            },
            {
                "country": "Estonia",
                "year": 2023,
                "dimension": "D",
                "indicator_id": "D_1",
                "indicator_weight": 100,
                "score_0_100": 95,
                "weighted_indicator_score": 95,
            },
        ]
    )


def test_validate_scored_values_schema_passes() -> None:
    scored_df = make_scored_values()

    validate_scored_values_schema(scored_df)


def test_validate_scored_values_schema_fails_when_column_missing() -> None:
    scored_df = make_scored_values().drop(columns=["weighted_indicator_score"])

    with pytest.raises(ValueError):
        validate_scored_values_schema(scored_df)


def test_calculate_dimension_scores() -> None:
    scored_df = make_scored_values()

    dimension_scores_df = calculate_dimension_scores(scored_df)

    latvia_a = dimension_scores_df[
        (dimension_scores_df["country"] == "Latvia")
        & (dimension_scores_df["dimension"] == "A")
    ].iloc[0]

    assert latvia_a["weighted_score_sum"] == 60
    assert latvia_a["indicator_weight_sum"] == 100
    assert latvia_a["dimension_score_0_100"] == 60


def test_calculate_overall_index_for_latvia() -> None:
    scored_df = make_scored_values()
    dimension_scores_df = calculate_dimension_scores(scored_df)

    overall_df = calculate_overall_index(
        dimension_scores_df=dimension_scores_df,
        weights_config=TEST_WEIGHTS_CONFIG,
    )

    latvia = overall_df[overall_df["country"] == "Latvia"].iloc[0]

    assert latvia["A"] == 60
    assert latvia["B"] == 80
    assert latvia["C"] == 70
    assert latvia["D"] == 90

    expected_overall = (
        60 * 0.30
        + 80 * 0.30
        + 70 * 0.30
        + 90 * 0.10
    )

    assert latvia["overall_score"] == expected_overall
    assert latvia["overall_score"] == 72
    assert latvia["grade"] == "C"


def test_calculate_overall_index_rank() -> None:
    scored_df = make_scored_values()
    dimension_scores_df = calculate_dimension_scores(scored_df)

    overall_df = calculate_overall_index(
        dimension_scores_df=dimension_scores_df,
        weights_config=TEST_WEIGHTS_CONFIG,
    )

    estonia = overall_df[overall_df["country"] == "Estonia"].iloc[0]
    latvia = overall_df[overall_df["country"] == "Latvia"].iloc[0]

    assert estonia["rank"] == 1
    assert latvia["rank"] == 2


def test_assign_grade() -> None:
    assert assign_grade(90) == "A"
    assert assign_grade(80) == "B"
    assert assign_grade(70) == "C"
    assert assign_grade(55) == "D"
    assert assign_grade(40) == "E"


def test_overall_index_fails_if_dimension_missing() -> None:
    scored_df = make_scored_values()

    scored_df = scored_df[
        ~(
            (scored_df["country"] == "Latvia")
            & (scored_df["dimension"] == "D")
        )
    ]

    dimension_scores_df = calculate_dimension_scores(scored_df)

    with pytest.raises(ValueError):
        calculate_overall_index(
            dimension_scores_df=dimension_scores_df,
            weights_config=TEST_WEIGHTS_CONFIG,
        )