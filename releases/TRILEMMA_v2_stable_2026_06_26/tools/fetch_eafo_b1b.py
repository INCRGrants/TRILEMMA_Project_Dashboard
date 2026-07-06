from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_sources.eafo_client import (
    EAFO_COUNTRY_SLUGS,
    export_eafo_indicator_values,
    fetch_eafo_b1b_values,
)


def parse_country_list(countries_arg: str | None) -> list[str]:
    if not countries_arg:
        return list(EAFO_COUNTRY_SLUGS.keys())

    countries = [
        country.strip()
        for country in countries_arg.split(",")
        if country.strip()
    ]

    if not countries:
        return list(EAFO_COUNTRY_SLUGS.keys())

    return countries


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch EAFO B1b EVs per public charging point indicator."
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
        "--countries",
        type=str,
        default=None,
        help="Comma-separated country names. Default: Latvia,Estonia,Lithuania,Sweden.",
    )

    parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_eafo.csv",
        help="Output CSV path.",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    countries = parse_country_list(args.countries)

    values_df = fetch_eafo_b1b_values(
        countries=countries,
        start_year=args.start_year,
        end_year=args.end_year,
    )

    output_path = export_eafo_indicator_values(
        values_df=values_df,
        output_path=args.output_path,
    )

    print("\nEAFO B1b indicator values fetched")
    print("=" * 38)
    print(f"Countries:   {', '.join(countries)}")
    print(f"Year range:  {args.start_year}:{args.end_year}")
    print(f"Rows:        {len(values_df)}")
    print(f"Output path: {output_path}")

    print("\nPreview:")
    preview_columns = [
        "country",
        "year",
        "indicator_id",
        "value",
        "raw_ev_fleet",
        "raw_bev",
        "raw_phev",
        "raw_public_recharging_points",
        "raw_ac_recharging_points",
        "raw_dc_recharging_points",
    ]

    existing_preview_columns = [
        column
        for column in preview_columns
        if column in values_df.columns
    ]

    print(
        values_df[existing_preview_columns].to_string(index=False)
    )

if __name__ == "__main__":
    main()