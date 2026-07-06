from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_sources.eafo_client import (
    discover_eafo_csv_urls_for_country,
    read_eafo_csv_from_url,
)


def inspect_country(country: str) -> None:
    discovery = discover_eafo_csv_urls_for_country(country)

    print("\n" + "=" * 80)
    print(f"COUNTRY: {country}")
    print("=" * 80)

    for logical_name, url in discovery.csv_urls.items():
        print("\n" + "-" * 80)
        print(f"{logical_name}")
        print("-" * 80)
        print(f"URL: {url}")

        df = read_eafo_csv_from_url(url)

        print("\nColumns:")
        print(df.columns.tolist())

        print("\nShape:")
        print(df.shape)

        print("\nHead:")
        print(df.head(20).to_string(index=False))

        print("\nTail:")
        print(df.tail(20).to_string(index=False))

        print("\nDtypes:")
        print(df.dtypes.to_string())


def main() -> None:
    for country in [
        "Latvia",
        "Estonia",
        "Lithuania",
        "Sweden",
    ]:
        inspect_country(country)


if __name__ == "__main__":
    main()