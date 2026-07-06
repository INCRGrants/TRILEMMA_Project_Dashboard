from pathlib import Path
from typing import Any

from src.core.config_loader import load_yaml


REQUIRED_INDICATOR_FIELDS = {
    "dimension",
    "group",
    "name",
    "description",
    "weight",
    "direction",
    "normalization",
    "benchmark",
    "source",
    "unit",
    "quality_rule",
}

VALID_DIMENSIONS = {"A", "B", "C", "D"}
VALID_DIRECTIONS = {"benefit", "cost", "target", "band"}
VALID_NORMALIZATIONS = {"minmax", "target", "band"}


def load_indicators(path: str | Path) -> dict[str, dict[str, Any]]:
    indicators = load_yaml(path)

    if not indicators:
        raise ValueError("indicators.yaml is empty.")

    for indicator_id, metadata in indicators.items():
        validate_indicator(indicator_id, metadata)

    validate_dimension_indicator_weights(indicators)

    return indicators


def validate_indicator(indicator_id: str, metadata: dict[str, Any]) -> None:
    if not isinstance(metadata, dict):
        raise ValueError(f"Indicator metadata must be a dictionary: {indicator_id}")

    missing_fields = REQUIRED_INDICATOR_FIELDS - set(metadata.keys())

    if missing_fields:
        raise ValueError(
            f"Indicator '{indicator_id}' is missing required fields: "
            f"{sorted(missing_fields)}"
        )

    if metadata["dimension"] not in VALID_DIMENSIONS:
        raise ValueError(
            f"Indicator '{indicator_id}' has invalid dimension: "
            f"{metadata['dimension']}"
        )

    if metadata["direction"] not in VALID_DIRECTIONS:
        raise ValueError(
            f"Indicator '{indicator_id}' has invalid direction: "
            f"{metadata['direction']}"
        )

    if metadata["normalization"] not in VALID_NORMALIZATIONS:
        raise ValueError(
            f"Indicator '{indicator_id}' has invalid normalization: "
            f"{metadata['normalization']}"
        )

    weight = float(metadata["weight"])

    if weight <= 0:
        raise ValueError(
            f"Indicator '{indicator_id}' must have positive weight."
        )

    if metadata["normalization"] == "band":
        required_band_fields = {
            "hard_min",
            "optimal_min",
            "optimal_max",
            "hard_max",
        }

        missing_band_fields = required_band_fields - set(metadata.keys())

        if missing_band_fields:
            raise ValueError(
                f"Band indicator '{indicator_id}' is missing fields: "
                f"{sorted(missing_band_fields)}"
            )

    if metadata["normalization"] == "target":
        required_target_fields = {"target", "tolerance"}
        missing_target_fields = required_target_fields - set(metadata.keys())

        if missing_target_fields:
            raise ValueError(
                f"Target indicator '{indicator_id}' is missing fields: "
                f"{sorted(missing_target_fields)}"
            )


def validate_dimension_indicator_weights(indicators: dict[str, dict[str, Any]]) -> None:
    dimension_sums: dict[str, float] = {}

    for metadata in indicators.values():
        dimension = metadata["dimension"]
        dimension_sums[dimension] = dimension_sums.get(dimension, 0.0) + float(metadata["weight"])

    for dimension in VALID_DIMENSIONS:
        if dimension not in dimension_sums:
            raise ValueError(f"No indicators defined for dimension {dimension}.")

        if round(dimension_sums[dimension], 6) != 100:
            raise ValueError(
                f"Indicator weights inside dimension {dimension} must sum to 100. "
                f"Current sum: {dimension_sums[dimension]}"
            )


def summarize_indicators_by_dimension(
    indicators: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}

    for indicator_id, metadata in indicators.items():
        dimension = metadata["dimension"]

        if dimension not in summary:
            summary[dimension] = {
                "indicator_count": 0,
                "weight_sum": 0.0,
                "indicators": [],
            }

        summary[dimension]["indicator_count"] += 1
        summary[dimension]["weight_sum"] += float(metadata["weight"])
        summary[dimension]["indicators"].append(indicator_id)

    return summary