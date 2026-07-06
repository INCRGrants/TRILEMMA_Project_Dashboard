from __future__ import annotations

from collections import Counter
from pathlib import Path

import pandas as pd


REFERENCE_FILES = [
    Path("data/processed/indicator_values_worldbank.csv"),
    Path("data/processed/indicator_values_eurostat.csv"),
    Path("data/processed/indicator_values_derived.csv"),
]

EAFO_FILE = Path("data/processed/indicator_values_eafo.csv")


def main() -> None:
    if not EAFO_FILE.exists():
        raise FileNotFoundError(f"EAFO file not found: {EAFO_FILE}")

    status_counter: Counter[str] = Counter()

    for path in REFERENCE_FILES:
        if not path.exists():
            continue

        df = pd.read_csv(path)

        if "quality_status" not in df.columns:
            continue

        statuses = (
            df["quality_status"]
            .dropna()
            .astype(str)
            .str.strip()
        )

        status_counter.update(statuses.tolist())

    if not status_counter:
        raise ValueError(
            "Could not detect any reference quality_status values from existing files."
        )

    selected_status = status_counter.most_common(1)[0][0]

    eafo_df = pd.read_csv(EAFO_FILE)

    if "quality_status" not in eafo_df.columns:
        raise ValueError("EAFO file does not contain quality_status column.")

    old_statuses = sorted(
        eafo_df["quality_status"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    eafo_df["quality_status"] = selected_status

    eafo_df.to_csv(
        EAFO_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print("\nEAFO quality_status fixed")
    print("==========================")
    print(f"EAFO file:      {EAFO_FILE}")
    print(f"Old statuses:   {old_statuses}")
    print(f"New status:     {selected_status}")
    print("\nReference statuses:")
    for status, count in status_counter.most_common():
        print(f"  {status}: {count}")


if __name__ == "__main__":
    main()