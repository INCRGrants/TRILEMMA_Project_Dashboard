from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


def load_yaml(path: str | Path) -> dict[str, Any]:
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"YAML file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError(f"YAML file must contain a dictionary: {path}")

    return data


def normalize_indicators_config(raw_config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    Supports both:
    indicators:
      A1a:
        ...
    and flat:
      A1a:
        ...
    """
    if "indicators" in raw_config and isinstance(raw_config["indicators"], dict):
        return raw_config["indicators"]

    return raw_config


def split_semicolon_list(value: Any) -> list[str]:
    if pd.isna(value):
        return []

    return [
        item.strip()
        for item in str(value).split(";")
        if item.strip()
    ]


def get_indicator_name(metadata: dict[str, Any]) -> str:
    return str(
        metadata.get("name")
        or metadata.get("label")
        or metadata.get("title")
        or ""
    )


def get_indicator_source(metadata: dict[str, Any]) -> str:
    return str(
        metadata.get("source")
        or metadata.get("data_source")
        or metadata.get("preferred_source")
        or metadata.get("api_source")
        or ""
    )


def build_missing_indicator_table(
    missing_indicator_ids: list[str],
    indicators: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []

    for indicator_id in missing_indicator_ids:
        metadata = indicators.get(indicator_id, {})

        rows.append(
            {
                "indicator_id": indicator_id,
                "dimension": metadata.get("dimension", "?"),
                "weight": metadata.get("weight", ""),
                "name": get_indicator_name(metadata),
                "source_hint": get_indicator_source(metadata),
                "direction": metadata.get("direction", ""),
            }
        )

    if not rows:
        return pd.DataFrame(
            columns=[
                "indicator_id",
                "dimension",
                "weight",
                "name",
                "source_hint",
                "direction",
            ]
        )

    df = pd.DataFrame(rows)

    return df.sort_values(
        by=[
            "dimension",
            "indicator_id",
        ]
    ).reset_index(drop=True)


def diagnose_missing_indicators(
    coverage_path: str | Path,
    indicators_path: str | Path,
    country: str | None = None,
    year: int | None = None,
) -> None:
    coverage_path = Path(coverage_path)
    indicators_path = Path(indicators_path)

    if not coverage_path.exists():
        raise FileNotFoundError(f"Coverage CSV not found: {coverage_path}")

    coverage_df = pd.read_csv(coverage_path)
    indicators_raw = load_yaml(indicators_path)
    indicators = normalize_indicators_config(indicators_raw)

    required_columns = {
        "country",
        "year",
        "expected_indicator_count",
        "available_indicator_count",
        "completeness_pct",
        "available_dimensions",
        "missing_indicators",
    }

    missing_columns = required_columns - set(coverage_df.columns)

    if missing_columns:
        raise ValueError(
            f"Coverage file is missing required columns: {sorted(missing_columns)}"
        )

    filtered_df = coverage_df.copy()

    if country:
        filtered_df = filtered_df[filtered_df["country"] == country]

    if year is not None:
        filtered_df = filtered_df[filtered_df["year"] == year]

    if filtered_df.empty:
        raise ValueError(
            f"No coverage rows found for country={country!r}, year={year!r}."
        )

    print("\nTRILEMMA missing indicator diagnostics")
    print("=" * 42)
    print(f"Coverage path:   {coverage_path}")
    print(f"Indicators path: {indicators_path}")

    print("\nSelected coverage rows")
    print("-" * 42)
    print(
        filtered_df[
            [
                "country",
                "year",
                "available_indicator_count",
                "expected_indicator_count",
                "completeness_pct",
                "available_dimensions",
            ]
        ].to_string(index=False)
    )

    for _, row in filtered_df.iterrows():
        row_country = row["country"]
        row_year = int(row["year"])
        missing_ids = split_semicolon_list(row["missing_indicators"])

        missing_table = build_missing_indicator_table(
            missing_indicator_ids=missing_ids,
            indicators=indicators,
        )

        print(f"\nMissing indicators for {row_country}, {row_year}")
        print("-" * 42)

        if missing_table.empty:
            print("No missing indicators.")
            continue

        print(missing_table.to_string(index=False))

        print("\nMissing count by dimension")
        print("-" * 42)
        print(
            missing_table.groupby("dimension")
            .size()
            .reset_index(name="missing_count")
            .sort_values("dimension")
            .to_string(index=False)
        )

    print("\nMost frequent missing indicators in selected rows")
    print("-" * 42)

    all_missing: list[str] = []

    for value in filtered_df["missing_indicators"]:
        all_missing.extend(split_semicolon_list(value))

    if not all_missing:
        print("No missing indicators.")
        return

    frequency_df = (
        pd.Series(all_missing)
        .value_counts()
        .reset_index()
    )

    frequency_df.columns = [
        "indicator_id",
        "missing_frequency",
    ]

    details_df = build_missing_indicator_table(
        missing_indicator_ids=frequency_df["indicator_id"].tolist(),
        indicators=indicators,
    )

    frequency_df = frequency_df.merge(
        details_df,
        on="indicator_id",
        how="left",
    )

    print(
        frequency_df[
            [
                "indicator_id",
                "dimension",
                "missing_frequency",
                "weight",
                "name",
                "source_hint",
                "direction",
            ]
        ].to_string(index=False)
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Diagnose missing TRILEMMA indicators from coverage CSV."
    )

    parser.add_argument(
        "--coverage-path",
        type=str,
        default="data/processed/model_ready_coverage_summary.csv",
        help="Path to model-ready or combined coverage summary CSV.",
    )

    parser.add_argument(
        "--indicators-path",
        type=str,
        default="config/indicators.yaml",
        help="Path to indicators.yaml.",
    )

    parser.add_argument(
        "--country",
        type=str,
        default=None,
        help="Optional country filter, e.g. Latvia.",
    )

    parser.add_argument(
        "--year",
        type=int,
        default=None,
        help="Optional year filter, e.g. 2024.",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    diagnose_missing_indicators(
        coverage_path=args.coverage_path,
        indicators_path=args.indicators_path,
        country=args.country,
        year=args.year,
    )


if __name__ == "__main__":
    main()