"""Integrate rebuilt raw-derived TRILEMMA indicators into indicator_values.csv.

This script replaces the three indicators that were rebuilt from raw/auditable sources:
  * A2b_interconnection_capacity_to_demand  -> ENTSO-E A31/A65, stored as ratio
  * A2c_storage_capacity_to_demand          -> ENTSO-E A68/A65 + public storage assets, stored as ratio
  * B1b_evs_per_public_charging_point       -> EAFO graph exports, stored as EV/charging point

It does not calculate the indicators itself; run the builder scripts first.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from typing import Iterable

import pandas as pd

TARGET_INDICATORS = {
    "A2b_interconnection_capacity_to_demand",
    "A2c_storage_capacity_to_demand",
    "B1b_evs_per_public_charging_point",
}

A2B_ID = "A2b_interconnection_capacity_to_demand"
A2C_ID = "A2c_storage_capacity_to_demand"
B1B_ID = "B1b_evs_per_public_charging_point"

DEFAULT_COUNTRIES = ["Estonia", "Latvia", "Lithuania"]
DEFAULT_YEARS = [2020, 2021, 2022, 2023, 2024, 2025]


def parse_csv_list(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return default
    return [x.strip() for x in value.split(",") if x.strip()]


def parse_years(value: str | None) -> list[int]:
    if not value:
        return DEFAULT_YEARS
    years: list[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        years.append(int(part))
    return years


def read_csv_required(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")
    return pd.read_csv(path)


def ensure_columns(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        if col not in out.columns:
            out[col] = ""
    return out


def first_existing_column(df: pd.DataFrame, candidates: list[str]) -> str:
    for col in candidates:
        if col in df.columns:
            return col
    raise ValueError(f"None of the candidate columns exist: {candidates}. Available columns: {list(df.columns)}")


def standardize_a2b(processed_dir: Path, countries: set[str], years: set[int]) -> pd.DataFrame:
    path = processed_dir / "indicator_values_a2b.csv"
    df = read_csv_required(path)
    df = ensure_columns(df, ["indicator_id", "country", "year", "value"])
    value_col = first_existing_column(df, ["value", "A2b", "a2b", "value_pct"])

    out = df.copy()
    out["indicator_id"] = A2B_ID
    out["year"] = pd.to_numeric(out["year"], errors="coerce").astype("Int64")
    out = out[out["country"].isin(countries) & out["year"].isin(years)].copy()
    out["value"] = pd.to_numeric(out[value_col], errors="coerce") / 100.0
    out["source_hint"] = "entsoe_a31_a65"
    out["quality_flag"] = "raw_derived_verified"
    out["method_note"] = (
        "ENTSO-E A31 annual p95 day-ahead implicit agreed import capacity divided by "
        "ENTSO-E A65 annual peak load. Stored as ratio."
    )
    return out


def standardize_a2c(processed_dir: Path, countries: set[str], years: set[int]) -> pd.DataFrame:
    path = processed_dir / "indicator_values_a2c.csv"
    df = read_csv_required(path)
    df = ensure_columns(df, ["indicator_id", "country", "year", "value"])
    value_col = first_existing_column(df, ["value", "A2c", "a2c", "value_pct"])

    out = df.copy()
    out["indicator_id"] = A2C_ID
    out["year"] = pd.to_numeric(out["year"], errors="coerce").astype("Int64")
    out = out[out["country"].isin(countries) & out["year"].isin(years)].copy()
    out["value"] = pd.to_numeric(out[value_col], errors="coerce") / 100.0
    out["source_hint"] = "entsoe_a68_a65_plus_public_storage_assets"
    out["quality_flag"] = "raw_derived_verified"
    out["method_note"] = (
        "ENTSO-E A68 B10 pumped storage plus public BESS asset MW divided by "
        "ENTSO-E A65 annual peak load. Stored as ratio."
    )
    return out


def read_b1b_year_file(processed_dir: Path, year: int) -> pd.DataFrame | None:
    # Prefer explicitly saved yearly files. Fallback to current working b1b_eafo_values.csv only
    # when it contains the requested year.
    candidates = [
        processed_dir / f"b1b_eafo_values_{year}.csv",
        processed_dir / "b1b_eafo_values.csv",
    ]
    for path in candidates:
        if path.exists():
            df = pd.read_csv(path)
            if "year" in df.columns:
                years_in_file = set(pd.to_numeric(df["year"], errors="coerce").dropna().astype(int).tolist())
                if year in years_in_file:
                    return df[df["year"].astype(str).eq(str(year))].copy()
    return None


def standardize_b1b(processed_dir: Path, countries: set[str], years: set[int]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for year in sorted(years):
        df = read_b1b_year_file(processed_dir, year)
        if df is not None and not df.empty:
            frames.append(df)

    if not frames:
        raise FileNotFoundError(
            "No B1b EAFO files found. Expected data/processed/b1b_eafo_values_<year>.csv "
            "or b1b_eafo_values.csv containing requested years."
        )

    df = pd.concat(frames, ignore_index=True)
    value_col = first_existing_column(df, ["value_evs_per_public_recharging_point", "value", "b1b"])
    df = ensure_columns(df, ["country", "year"])
    out = df.copy()
    out["indicator_id"] = B1B_ID
    out["year"] = pd.to_numeric(out["year"], errors="coerce").astype("Int64")
    out = out[out["country"].isin(countries) & out["year"].isin(years)].copy()
    out["value"] = pd.to_numeric(out[value_col], errors="coerce")
    out["source_hint"] = "eafo_graph_export"
    out["quality_flag"] = "raw_derived_verified"
    out["method_note"] = (
        "EAFO chart CSV exports. B1b calculated as BEV+PHEV fleet for M1 and N1/light vehicles "
        "divided by public AC+DC recharging points."
    )
    return out


def align_to_columns(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        if col not in out.columns:
            out[col] = ""
    return out[columns]


def replace_rows(base: pd.DataFrame, updates: pd.DataFrame, countries: set[str], years: set[int]) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    base = base.copy()
    updates = updates.copy()
    base["year"] = pd.to_numeric(base["year"], errors="coerce").astype("Int64")
    updates["year"] = pd.to_numeric(updates["year"], errors="coerce").astype("Int64")

    mask_old = (
        base["indicator_id"].isin(TARGET_INDICATORS)
        & base["country"].isin(countries)
        & base["year"].isin(years)
    )
    old_rows = base.loc[mask_old].copy()
    base_without_old = base.loc[~mask_old].copy()

    updates = updates.dropna(subset=["country", "year", "indicator_id", "value"]).copy()
    updates = updates.drop_duplicates(subset=["country", "year", "indicator_id"], keep="last")
    updates_aligned = align_to_columns(updates, list(base_without_old.columns))

    combined = pd.concat([base_without_old, updates_aligned], ignore_index=True)
    return combined, old_rows, int(mask_old.sum())


def main() -> int:
    parser = argparse.ArgumentParser(description="Integrate rebuilt raw-derived A2b/A2c/B1b indicators.")
    parser.add_argument("--indicator-values", default="data/processed/indicator_values.csv")
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--years", default="2020,2021,2022,2023,2024,2025")
    parser.add_argument("--countries", default="Estonia,Latvia,Lithuania")
    parser.add_argument("--output", default="data/processed/indicator_values_with_rebuilt_raw_indicators.csv")
    parser.add_argument("--in-place", action="store_true", help="Overwrite indicator_values.csv after creating a timestamped backup.")
    parser.add_argument("--also-patch-model-ready", action="store_true", help="Also patch data/processed/indicator_values_model_ready.csv with the same updates.")
    args = parser.parse_args()

    indicator_path = Path(args.indicator_values)
    processed_dir = Path(args.processed_dir)
    years = set(parse_years(args.years))
    countries = set(parse_csv_list(args.countries, DEFAULT_COUNTRIES))

    base = read_csv_required(indicator_path)
    required = {"country", "year", "indicator_id", "value"}
    missing = required - set(base.columns)
    if missing:
        raise ValueError(f"Missing required columns in {indicator_path}: {sorted(missing)}")

    a2b = standardize_a2b(processed_dir, countries, years)
    a2c = standardize_a2c(processed_dir, countries, years)
    b1b = standardize_b1b(processed_dir, countries, years)
    updates = pd.concat([a2b, a2c, b1b], ignore_index=True)

    expected = len(countries) * len(years) * len(TARGET_INDICATORS)
    actual = len(updates.drop_duplicates(subset=["country", "year", "indicator_id"]))
    if actual != expected:
        print(f"WARNING: Expected {expected} update rows, found {actual} unique update rows.")

    combined, old_rows, old_count = replace_rows(base, updates, countries, years)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = indicator_path.with_name(f"indicator_values_backup_before_rebuilt_raw_indicators_{timestamp}.csv")
    output_path = indicator_path if args.in_place else Path(args.output)

    if args.in_place:
        base.to_csv(backup_path, index=False, encoding="utf-8-sig")

    combined.to_csv(output_path, index=False, encoding="utf-8-sig")

    audit_path = processed_dir / "indicator_values_rebuilt_raw_indicators_audit.csv"
    audit_updates = updates[["country", "year", "indicator_id", "value", "source_hint", "quality_flag"]].copy()
    audit_updates["audit_type"] = "new_update"
    audit_old = old_rows[[c for c in ["country", "year", "indicator_id", "value", "source_hint", "quality_flag"] if c in old_rows.columns]].copy()
    audit_old["audit_type"] = "old_replaced"
    pd.concat([audit_old, audit_updates], ignore_index=True, sort=False).to_csv(audit_path, index=False, encoding="utf-8-sig")

    if args.also_patch_model_ready:
        model_path = processed_dir / "indicator_values_model_ready.csv"
        if model_path.exists():
            model = pd.read_csv(model_path)
            model_backup = model_path.with_name(f"indicator_values_model_ready_backup_before_rebuilt_raw_indicators_{timestamp}.csv")
            model.to_csv(model_backup, index=False, encoding="utf-8-sig")
            model_combined, _, model_old_count = replace_rows(model, updates, countries, years)
            model_combined.to_csv(model_path, index=False, encoding="utf-8-sig")
            print(f"Model-ready patched: {model_path} | old rows removed: {model_old_count} | backup: {model_backup}")
        else:
            print(f"WARNING: --also-patch-model-ready requested, but file not found: {model_path}")

    print("Rebuilt raw indicator integration completed")
    print(f"Input indicator values: {indicator_path}")
    if args.in_place:
        print(f"Backup created:       {backup_path}")
    print(f"Output:               {output_path}")
    print(f"Audit:                {audit_path}")
    print(f"Old rows removed:     {old_count}")
    print(f"Update rows appended: {actual}")

    check = combined[
        combined["indicator_id"].isin(TARGET_INDICATORS)
        & combined["country"].isin(countries)
        & pd.to_numeric(combined["year"], errors="coerce").eq(2024)
    ][["country", "year", "indicator_id", "value", "source_hint", "quality_flag"]].sort_values(["country", "indicator_id"])
    print("\n2024 check:")
    print(check.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
