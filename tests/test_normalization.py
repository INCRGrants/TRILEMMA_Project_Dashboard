import pytest

from src.core.normalization import (
    band_score,
    benefit_minmax_score,
    clip_score,
    cost_minmax_score,
    normalize_value,
    target_score,
)


def test_clip_score() -> None:
    assert clip_score(-10) == 0.0
    assert clip_score(50) == 50.0
    assert clip_score(120) == 100.0


def test_benefit_minmax_score() -> None:
    assert benefit_minmax_score(value=10, worst=0, best=20) == 50.0
    assert benefit_minmax_score(value=20, worst=0, best=20) == 100.0
    assert benefit_minmax_score(value=0, worst=0, best=20) == 0.0


def test_cost_minmax_score() -> None:
    assert cost_minmax_score(value=10, best=0, worst=20) == 50.0
    assert cost_minmax_score(value=0, best=0, worst=20) == 100.0
    assert cost_minmax_score(value=20, best=0, worst=20) == 0.0


def test_target_score() -> None:
    assert target_score(value=100, target=100, tolerance=20) == 100.0
    assert target_score(value=110, target=100, tolerance=20) == 50.0
    assert target_score(value=130, target=100, tolerance=20) == 0.0


def test_target_score_invalid_tolerance() -> None:
    with pytest.raises(ValueError):
        target_score(value=100, target=100, tolerance=0)


def test_band_score_inside_optimal_range() -> None:
    assert band_score(
        value=10,
        hard_min=0,
        optimal_min=8,
        optimal_max=11,
        hard_max=25,
    ) == 100.0


def test_band_score_below_optimal_range() -> None:
    score = band_score(
        value=4,
        hard_min=0,
        optimal_min=8,
        optimal_max=11,
        hard_max=25,
    )

    assert score == 50.0


def test_band_score_above_optimal_range() -> None:
    score = band_score(
        value=18,
        hard_min=0,
        optimal_min=8,
        optimal_max=11,
        hard_max=25,
    )

    assert score == 50.0


def test_band_score_outside_hard_limits() -> None:
    assert band_score(
        value=0,
        hard_min=0,
        optimal_min=8,
        optimal_max=11,
        hard_max=25,
    ) == 0.0

    assert band_score(
        value=25,
        hard_min=0,
        optimal_min=8,
        optimal_max=11,
        hard_max=25,
    ) == 0.0


def test_normalize_value_benefit_minmax() -> None:
    score = normalize_value(
        value=75,
        direction="benefit",
        normalization="minmax",
        worst=50,
        best=100,
    )

    assert score == 50.0


def test_normalize_value_cost_minmax() -> None:
    score = normalize_value(
        value=75,
        direction="cost",
        normalization="minmax",
        best=50,
        worst=100,
    )

    assert score == 50.0


def test_normalize_value_band() -> None:
    score = normalize_value(
        value=10,
        direction="band",
        normalization="band",
        hard_min=0,
        optimal_min=8,
        optimal_max=11,
        hard_max=25,
    )

    assert score == 100.0