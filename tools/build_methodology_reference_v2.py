from pathlib import Path
import argparse
import yaml
import pandas as pd


def load_yaml(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"YAML file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError(f"YAML file must contain dictionary: {path}")

    return data


def build_methodology_reference(
    indicators_path: Path,
    weights_path: Path,
    output_path: Path,
) -> None:
    indicators = load_yaml(indicators_path)
    weights = load_yaml(weights_path)

    dimension_weights = weights.get("dimension_weights", {})
    dimension_names = weights.get("dimension_names", {})

    rows = []

    for indicator_id, meta in indicators.items():
        dimension = meta.get("dimension")
        indicator_weight = float(meta.get("weight", 0))
        dimension_weight = float(dimension_weights.get(dimension, 0))
        global_weight = dimension_weight * indicator_weight / 100

        direction = meta.get("direction", "")

        if direction == "benefit":
            interpretation = "Higher value is better."
        elif direction == "cost":
            interpretation = "Lower value is better."
        elif direction == "band":
            interpretation = "Best performance is within the defined optimal band."
        else:
            interpretation = "Direction not defined."

        rows.append(
            {
                "indicator_id": indicator_id,
                "indicator_name": meta.get("name", indicator_id),
                "description": meta.get("description", ""),
                "dimension": dimension,
                "dimension_name": dimension_names.get(dimension, dimension),
                "group": meta.get("group", ""),
                "direction": direction,
                "normalization": meta.get("normalization", ""),
                "benchmark": meta.get("benchmark", ""),
                "unit": meta.get("unit", ""),
                "source": meta.get("source", meta.get("source_hint", "")),
                "quality_rule": meta.get("quality_rule", ""),
                "indicator_weight_within_dimension": indicator_weight,
                "dimension_weight": dimension_weight,
                "global_weight": global_weight,
                "hard_min": meta.get("hard_min", ""),
                "optimal_min": meta.get("optimal_min", ""),
                "optimal_max": meta.get("optimal_max", ""),
                "hard_max": meta.get("hard_max", ""),
                "interpretation": interpretation,
            }
        )

    result = pd.DataFrame(rows).sort_values(["dimension", "indicator_id"])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")

    print("Methodology reference table saved")
    print("================================")
    print(f"Output path: {output_path}")
    print(f"Indicators:  {len(result)}")
    print()
    print(
        result[
            [
                "indicator_id",
                "dimension",
                "direction",
                "indicator_weight_within_dimension",
                "global_weight",
                "source",
            ]
        ].to_string(index=False)
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--indicators-path",
        default="config/indicators.yaml",
    )

    parser.add_argument(
        "--weights-path",
        default="config/weights.yaml",
    )

    parser.add_argument(
        "--output-path",
        default="data/processed/dashboard_ready/methodology_indicator_reference_v2_32.csv",
    )

    args = parser.parse_args()

    build_methodology_reference(
        indicators_path=Path(args.indicators_path),
        weights_path=Path(args.weights_path),
        output_path=Path(args.output_path),
    )


if __name__ == "__main__":
    main()