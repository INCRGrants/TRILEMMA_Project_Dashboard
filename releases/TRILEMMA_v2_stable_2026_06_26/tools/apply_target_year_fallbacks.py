from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


DEFAULT_FALLBACK_INDICATORS = [
    "D3a_rd_expenditure_to_gdp",
]


def parse_indicator_ids(raw: str | None) -> list[str]:
    if not raw:
        return DEFAULT_FALLBACK_INDICATORS

    return [x.strip() for x in raw.split(",") if x.strip()]


def normalize_bool_value(value: object) -> bool:
    if isinstance(value, bool):
        return value

    if pd.isna(value):
        return False

    value_norm = str(value).strip().lower()

    return value_norm in {"true", "1", "yes", "y"}


def apply_target_year_fallbacks(
    df: pd.DataFrame,
    *,
    start_year: int,
    end_year: int,
    indicator_ids: list[str],
    max_lag_years: int,
) -> pd.DataFrame:
    required_columns = {"country", "year", "indicator_id", "value"}
    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(f"Input file is missing required columns: {sorted(missing_columns)}")

    df = df.copy()

    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    df = df.dropna(subset=["country", "indicator_id", "year", "value"])

    if "quality_status" not in df.columns:
        df["quality_status"] = "observed_api"

    if "source_year" not in df.columns:
        df["source_year"] = df["year"]

    if "is_fallback_year" not in df.columns:
        df["is_fallback_year"] = False

    if "notes" not in df.columns:
        df["notes"] = ""

    fallback_rows = []

    for indicator_id in indicator_ids:
        indicator_df = df[df["indicator_id"].eq(indicator_id)].copy()

        if indicator_df.empty:
            continue

        for country in sorted(indicator_df["country"].dropna().unique()):
            country_indicator_df = indicator_df[
                indicator_df["country"].eq(country)
            ].sort_values("year")

            for target_year in range(start_year, end_year + 1):
                has_target = (
                    country_indicator_df["year"].astype(int).eq(target_year).any()
                )

                if has_target:
                    continue

                candidates = country_indicator_df[
                    (country_indicator_df["year"].astype(int) < target_year)
                    & (country_indicator_df["year"].astype(int) >= target_year - max_lag_years)
                ].copy()

                if candidates.empty:
                    continue

                source_row = candidates.sort_values("year").iloc[-1].copy()
                fallback_row = source_row.copy()

                source_year = int(source_row["year"])

                fallback_row["year"] = target_year
                fallback_row["source_year"] = source_year
                fallback_row["is_fallback_year"] = True

                # Important:
                # Keep the original source quality status.
                # Example: a World Bank value from 2023 used for 2024 is still observed_api,
                # but source_year/is_fallback_year/notes document the temporal fallback.
                fallback_row["quality_status"] = source_row.get("quality_status", "observed_api")

                existing_notes = str(fallback_row.get("notes", "") or "").strip()
                fallback_note = (
                    f"Temporal fallback: target_year={target_year}, "
                    f"source_year={source_year}, max_lag_years={max_lag_years}."
                )

                fallback_row["notes"] = (
                    f"{existing_notes} {fallback_note}".strip()
                    if existing_notes
                    else fallback_note
                )

                if "source" in fallback_row.index:
                    source_value = str(fallback_row.get("source", "") or "").strip()

                    if source_value and "temporal_fallback" not in source_value:
                        fallback_row["source"] = f"{source_value}|temporal_fallback"

                fallback_rows.append(fallback_row)

    if not fallback_rows:
        preferred_columns = [
            "country",
            "year",
            "indicator_id",
            "value",
            "unit",
            "quality_status",
            "source",
            "source_year",
            "is_fallback_year",
            "notes",
        ]

        existing_preferred = [c for c in preferred_columns if c in df.columns]
        remaining = [c for c in df.columns if c not in existing_preferred]

        return pd.DataFrame(columns=existing_preferred + remaining)

    out = pd.DataFrame(fallback_rows)

    preferred_columns = [
        "country",
        "year",
        "indicator_id",
        "value",
        "unit",
        "quality_status",
        "source",
        "source_year",
        "is_fallback_year",
        "notes",
    ]

    existing_preferred = [c for c in preferred_columns if c in out.columns]
    remaining = [c for c in out.columns if c not in existing_preferred]

    out = out[existing_preferred + remaining]

    out["year"] = pd.to_numeric(out["year"], errors="coerce").astype("Int64")
    out["source_year"] = pd.to_numeric(out["source_year"], errors="coerce").astype("Int64")
    out["value"] = pd.to_numeric(out["value"], errors="coerce")

    out = out.dropna(subset=["country", "year", "indicator_id", "value"])

    return out.sort_values(["country", "indicator_id", "year"]).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-path", default="data/processed/indicator_values.csv")
    parser.add_argument("--output-path", default="data/processed/indicator_values_temporal_fallbacks.csv")
    parser.add_argument("--start-year", type=int, default=2020)
    parser.add_argument("--end-year", type=int, default=2025)
    parser.add_argument("--max-lag-years", type=int, default=3)
    parser.add_argument(
        "--indicator-ids",
        default="D3a_rd_expenditure_to_gdp",
        help="Comma-separated indicator IDs for temporal fallback.",
    )

    args = parser.parse_args()

    input_path = Path(args.input_path)
    output_path = Path(args.output_path)

    if args.start_year > args.end_year:
        raise ValueError("--start-year cannot be greater than --end-year.")

    df = pd.read_csv(input_path)
    indicator_ids = parse_indicator_ids(args.indicator_ids)

    out = apply_target_year_fallbacks(
        df,
        start_year=args.start_year,
        end_year=args.end_year,
        indicator_ids=indicator_ids,
        max_lag_years=args.max_lag_years,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(output_path, index=False, encoding="utf-8")

    print("Temporal fallback values created")
    print("================================")
    print(f"Input path:       {input_path}")
    print(f"Output path:      {output_path}")
    print(f"Rows:             {len(out)}")
    print(f"Indicators:       {indicator_ids}")
    print(f"Year range:       {args.start_year}:{args.end_year}")
    print(f"Max lag years:    {args.max_lag_years}")

    if not out.empty:
        display_columns = [
            "country",
            "year",
            "indicator_id",
            "value",
            "source_year",
            "is_fallback_year",
            "quality_status",
        ]

        existing_display_columns = [
            column
            for column in display_columns
            if column in out.columns
        ]

        print()
        print(out[existing_display_columns].to_string(index=False))


if __name__ == "__main__":
    main()