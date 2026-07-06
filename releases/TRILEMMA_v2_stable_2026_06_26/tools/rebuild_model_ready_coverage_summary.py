from pathlib import Path
import argparse
import yaml
import pandas as pd


def load_indicators(indicators_path: Path) -> dict:
    with indicators_path.open("r", encoding="utf-8") as file:
        indicators = yaml.safe_load(file)

    if not isinstance(indicators, dict):
        raise ValueError("indicators.yaml must contain a dictionary of indicators.")

    return indicators


def rebuild_coverage(
    values_path: Path,
    indicators_path: Path,
    output_path: Path,
) -> None:
    indicators = load_indicators(indicators_path)
    expected_indicator_ids = set(indicators.keys())
    expected_indicator_count = len(expected_indicator_ids)

    values = pd.read_csv(values_path)

    required_columns = {"country", "year", "indicator_id", "value"}
    missing_columns = required_columns - set(values.columns)

    if missing_columns:
        raise ValueError(
            f"Values file is missing required columns: {sorted(missing_columns)}"
        )

    values["year"] = values["year"].astype(int)

    rows = []

    for (country, year), group in values.groupby(["country", "year"], dropna=False):
        available_ids = set(
            group.loc[
                group["value"].notna()
                & group["indicator_id"].isin(expected_indicator_ids),
                "indicator_id",
            ]
        )

        missing_ids = sorted(expected_indicator_ids - available_ids)

        available_dimensions = sorted(
            {
                indicators[indicator_id].get("dimension")
                for indicator_id in available_ids
                if indicator_id in indicators
            }
        )

        available_indicator_count = len(available_ids)
        missing_indicator_count = len(missing_ids)

        completeness_pct = (
            available_indicator_count / expected_indicator_count * 100
            if expected_indicator_count
            else 0
        )

        rows.append(
            {
                "country": country,
                "year": year,
                "available_indicator_count": available_indicator_count,
                "expected_indicator_count": expected_indicator_count,
                "missing_indicator_count": missing_indicator_count,
                "completeness_pct": round(completeness_pct, 2),
                "available_dimensions": ";".join(available_dimensions),
                "missing_indicators": ";".join(missing_ids),
            }
        )

    coverage = pd.DataFrame(rows).sort_values(["country", "year"])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    coverage.to_csv(output_path, index=False, encoding="utf-8-sig")

    print("Model-ready coverage summary rebuilt")
    print("====================================")
    print(f"Indicators path: {indicators_path}")
    print(f"Values path:     {values_path}")
    print(f"Output path:     {output_path}")
    print(f"Expected count:  {expected_indicator_count}")
    print()
    print(
        coverage[
            [
                "country",
                "year",
                "available_indicator_count",
                "expected_indicator_count",
                "missing_indicator_count",
                "completeness_pct",
                "available_dimensions",
            ]
        ].to_string(index=False)
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--values-path",
        default="data/processed/indicator_values.csv",
    )

    parser.add_argument(
        "--indicators-path",
        default="config/indicators.yaml",
    )

    parser.add_argument(
        "--output-path",
        default="data/processed/model_ready_coverage_summary.csv",
    )

    args = parser.parse_args()

    rebuild_coverage(
        values_path=Path(args.values_path),
        indicators_path=Path(args.indicators_path),
        output_path=Path(args.output_path),
    )


if __name__ == "__main__":
    main()