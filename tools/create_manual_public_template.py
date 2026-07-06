from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


MANUAL_PUBLIC_INDICATORS = {
    "A2c_storage_capacity_to_demand": {
        "unit": "mw_storage_per_twh_demand",
        "source": "manual_public",
        "quality_status": "manual_required",
        "notes": (
            "Energy storage capacity to demand. "
            "Fill manually from public national/TSO/energy storage sources."
        ),
    },
    "B1b_evs_per_public_charging_point": {
        "unit": "evs_per_public_charging_point",
        "source": "manual_public",
        "quality_status": "manual_required",
        "notes": (
            "Electric vehicles per public charging point. "
            "Fill manually from EAFO, national transport statistics or charging infrastructure statistics."
        ),
    },
}


def load_yaml(path: str | Path) -> dict[str, Any]:
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"YAML file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError(f"YAML file must contain a dictionary: {path}")

    return data


def get_country_names(countries_config: dict[str, Any]) -> list[str]:
    countries = countries_config.get("countries")

    if not isinstance(countries, dict):
        raise ValueError("countries.yaml must contain a 'countries' dictionary.")

    return sorted(countries.keys())


def create_manual_public_template(
    countries_path: str | Path,
    start_year: int,
    end_year: int,
    output_path: str | Path,
) -> Path:
    if start_year > end_year:
        raise ValueError("start_year cannot be greater than end_year.")

    countries_config = load_yaml(countries_path)
    countries = get_country_names(countries_config)

    rows: list[dict[str, Any]] = []
    retrieval_date = date.today().isoformat()

    for country in countries:
        for year in range(start_year, end_year + 1):
            for indicator_id, metadata in MANUAL_PUBLIC_INDICATORS.items():
                rows.append(
                    {
                        "country": country,
                        "year": year,
                        "indicator_id": indicator_id,
                        "value": "",
                        "unit": metadata["unit"],
                        "source": metadata["source"],
                        "quality_status": metadata["quality_status"],
                        "retrieval_date": retrieval_date,
                        "source_url": "",
                        "notes": metadata["notes"],
                    }
                )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(rows)

    df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create manual_public TRILEMMA indicator values template."
    )

    parser.add_argument(
        "--countries-path",
        type=str,
        default="config/countries.yaml",
        help="Path to countries.yaml.",
    )

    parser.add_argument(
        "--start-year",
        type=int,
        required=True,
        help="Start year, e.g. 2020.",
    )

    parser.add_argument(
        "--end-year",
        type=int,
        required=True,
        help="End year, e.g. 2025.",
    )

    parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_manual_public_template.csv",
        help="Output CSV template path.",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    output_path = create_manual_public_template(
        countries_path=args.countries_path,
        start_year=args.start_year,
        end_year=args.end_year,
        output_path=args.output_path,
    )

    print("\nManual public indicator template created")
    print("=" * 42)
    print(f"Output path: {output_path}")
    print("\nFill the empty 'value' cells and save as:")
    print("data\\processed\\indicator_values_manual_public.csv")


if __name__ == "__main__":
    main()