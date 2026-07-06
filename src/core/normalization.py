from __future__ import annotations


def clip_score(score: float) -> float:
    """
    Restricts any score to the 0-100 interval.
    """
    return max(0.0, min(100.0, float(score)))


def benefit_minmax_score(value: float, worst: float, best: float) -> float:
    """
    Benefit indicator:
    higher value = better result.

    Formula:
    score = 100 * (value - worst) / (best - worst)
    """
    value = float(value)
    worst = float(worst)
    best = float(best)

    if best == worst:
        return 100.0

    score = 100.0 * (value - worst) / (best - worst)
    return clip_score(score)


def cost_minmax_score(value: float, best: float, worst: float) -> float:
    """
    Cost indicator:
    lower value = better result.

    Here:
    best = lowest observed or target value
    worst = highest observed or boundary value

    Formula:
    score = 100 * (worst - value) / (worst - best)
    """
    value = float(value)
    best = float(best)
    worst = float(worst)

    if best == worst:
        return 100.0

    score = 100.0 * (worst - value) / (worst - best)
    return clip_score(score)


def target_score(value: float, target: float, tolerance: float) -> float:
    """
    Target indicator:
    best result is close to a defined target.

    Formula:
    score = 100 * (1 - abs(value - target) / tolerance)
    """
    value = float(value)
    target = float(target)
    tolerance = float(tolerance)

    if tolerance <= 0:
        raise ValueError("Tolerance must be greater than zero.")

    score = 100.0 * (1.0 - abs(value - target) / tolerance)
    return clip_score(score)


def band_score(
    value: float,
    hard_min: float,
    optimal_min: float,
    optimal_max: float,
    hard_max: float,
) -> float:
    """
    Band indicator:
    best result is inside an optimal interval.

    Example:
    EVs per public charging point:
    too low  = overbuilt infrastructure
    optimal  = balanced infrastructure
    too high = insufficient charging availability
    """
    value = float(value)
    hard_min = float(hard_min)
    optimal_min = float(optimal_min)
    optimal_max = float(optimal_max)
    hard_max = float(hard_max)

    if not hard_min <= optimal_min <= optimal_max <= hard_max:
        raise ValueError(
            "Band scoring requires: "
            "hard_min <= optimal_min <= optimal_max <= hard_max"
        )

    if optimal_min <= value <= optimal_max:
        return 100.0

    if value <= hard_min or value >= hard_max:
        return 0.0

    if hard_min < value < optimal_min:
        score = 100.0 * (value - hard_min) / (optimal_min - hard_min)
        return clip_score(score)

    if optimal_max < value < hard_max:
        score = 100.0 * (hard_max - value) / (hard_max - optimal_max)
        return clip_score(score)

    return 0.0


def normalize_value(
    value: float,
    direction: str,
    normalization: str,
    best: float | None = None,
    worst: float | None = None,
    target: float | None = None,
    tolerance: float | None = None,
    hard_min: float | None = None,
    optimal_min: float | None = None,
    optimal_max: float | None = None,
    hard_max: float | None = None,
) -> float:
    """
    General normalization router.

    This function will later be used by scoring.py.
    It decides which scoring method should be applied
    based on indicator metadata from indicators.yaml.
    """
    if normalization == "minmax" and direction == "benefit":
        if best is None or worst is None:
            raise ValueError("Benefit minmax scoring requires best and worst values.")

        return benefit_minmax_score(
            value=value,
            worst=worst,
            best=best,
        )

    if normalization == "minmax" and direction == "cost":
        if best is None or worst is None:
            raise ValueError("Cost minmax scoring requires best and worst values.")

        return cost_minmax_score(
            value=value,
            best=best,
            worst=worst,
        )

    if normalization == "target":
        if target is None or tolerance is None:
            raise ValueError("Target scoring requires target and tolerance.")

        return target_score(
            value=value,
            target=target,
            tolerance=tolerance,
        )

    if normalization == "band":
        required_values = [hard_min, optimal_min, optimal_max, hard_max]

        if any(item is None for item in required_values):
            raise ValueError(
                "Band scoring requires hard_min, optimal_min, optimal_max and hard_max."
            )

        return band_score(
            value=value,
            hard_min=hard_min,
            optimal_min=optimal_min,
            optimal_max=optimal_max,
            hard_max=hard_max,
        )

    raise ValueError(
        f"Unsupported normalization method: "
        f"normalization={normalization}, direction={direction}"
    )