#!/usr/bin/env python3
"""
Integrate updated TRILEMMA raw-derived indicators into indicator_values.csv.

Updates currently supported:
  - A2b_interconnection_capacity_to_demand from data/processed/indicator_values_a2b.csv
  - A2c_storage_capacity_to_demand from data/processed/indicator_values_a2c.csv
  - B1b_evs_per_public_charging_point from data/processed/b1b_eafo_values*.csv

The script replaces existing rows with the same key:
  country + year + indicator_id
and appends missing rows.

It writes:
  - updated indicator values CSV
  - update-only CSV
  - audit CSV with old/new values

Usage:
  python tools/integrate_updated_trilemma_indicators.py
  python tools/integrate_updated_trilemma_indicators.py --in-place
"""

from __future__ import annotations

import argparse
import shutil
from datetime import datetime
from pathlib import Path
from typing import Iterable

import pandas as pd

KEY_COLS = ["country", "year", "indicator_id"]

UPDATE_SOURCES = {
    "A2b_interconnection_capacity_to_demand": {
        "source_hint": "entsoe_a31_a65",
        "method_note": "ENTSO-E A31 annual p95 day-ahead implicit agreed import capacity divided by ENTSO-E A65 annual peak load.",
        "unit": "%",
    },
    "A2c_storage_capacity_to_demand": {
        "source_hint": "entsoe_a68_a65_plus_public_storage_assets",
        "method_note": "ENTSO-E A68 B10 pumped storage plus public BESS asset MW divided by ENTSO-E A65 annual peak load.",
        "unit": "%",
    },
    "B1b_evs_per_public_charging_point": {
        "source_hint": "eafo_graph_export",
        "method_note": "EAFO graph CSV exports: BEV+PHEV M1 plus N1 fleet divided by public AC+DC recharging points.",
        "unit": "EVs per public recharging point",
    },
}


def read_csv_if_exists(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def clean_country(value: object) -> str:
    text = str(value).strip()
    aliases = {
        "latvija": "Latvia",
        "latvia": "Latvia",
        "igaunija": "Estonia",
        "estonia": "Estonia",
        "lietuva": "Lithuania",
        "lithuania": "Lithuania",
        "sweden": "Sweden",
        "zviedrija": "Sweden",
    }
    return aliases.get(text.lower(), text)


def standardize_common(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    if "country" in df.columns:
        df["country"] = df["country"].map(clean_country)
    if "year" in df.columns:
        df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    if "value" in df.columns:
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df


def from_indicator_values_file(path: Path, indicator_id: str) -> pd.DataFrame:
    df = read_csv_if_exists(path)
    if df.empty:
        print(f"WARN: missing or empty {path}")
        return pd.DataFrame()
    df = standardize_common(df)
    if "indicator_id" not in df.columns:
        df["indicator_id"] = indicator_id
    df = df[df["indicator_id"].astype(str) == indicator_id].copy()
    if "status" in df.columns:
        df = df[df["status"].astype(str).str.upper().eq("OK")].copy()
    needed = KEY_COLS + ["value"]
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing columns required for {indicator_id}: {missing}")
    return enrich_update_rows(df[needed + [c for c in ["unit", "source", "source_hint", "method", "method_note", "status"] if c in df.columns]], indicator_id)


def from_b1b_file(path: Path) -> pd.DataFrame:
    df = read_csv_if_exists(path)
    if df.empty:
        return pd.DataFrame()
    df = standardize_common(df)
    value_col = None
    for candidate in [
        "value_evs_per_public_recharging_point",
        "value_evs_per_public_charging_point",
        "value",
    ]:
        if candidate in df.columns:
            value_col = candidate
            break
    if value_col is None:
        raise ValueError(f"{path} does not contain a B1b value column")
    if "indicator_id" not in df.columns:
        df["indicator_id"] = "B1b_evs_per_public_charging_point"
    df["value"] = pd.to_numeric(df[value_col], errors="coerce")
    if "status" in df.columns:
        df = df[df["status"].astype(str).str.upper().eq("OK")].copy()
    needed = KEY_COLS + ["value"]
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing columns required for B1b: {missing}")
    cols = needed + [c for c in [
        "ev_stock_m1_bev_phev",
        "ev_stock_n1_bev_phev",
        "ev_stock_bev_phev",
        "public_recharging_points_ac",
        "public_recharging_points_dc",
        "public_recharging_points",
        "status",
    ] if c in df.columns]
    return enrich_update_rows(df[cols], "B1b_evs_per_public_charging_point")


def enrich_update_rows(df: pd.DataFrame, indicator_id: str) -> pd.DataFrame:
    meta = UPDATE_SOURCES[indicator_id]
    df = df.copy()
    df["indicator_id"] = indicator_id
    df["country"] = df["country"].map(clean_country)
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["unit"] = df.get("unit", meta["unit"])
    df["source_hint"] = meta["source_hint"]
    df["method_note"] = meta["method_note"]
    df["quality_flag"] = "raw_derived_verified"
    df["update_source"] = meta["source_hint"]
    return df


def collect_updates(processed_dir: Path, b1b_files: Iterable[Path]) -> pd.DataFrame:
    frames = []

    frames.append(
        from_indicator_values_file(
            processed_dir / "indicator_values_a2b.csv",
            "A2b_interconnection_capacity_to_demand",
        )
    )
    frames.append(
        from_indicator_values_file(
            processed_dir / "indicator_values_a2c.csv",
            "A2c_storage_capacity_to_demand",
        )
    )

    for path in b1b_files:
        if path.exists():
            frames.append(from_b1b_file(path))

    updates = pd.concat([f for f in frames if not f.empty], ignore_index=True) if any(not f.empty for f in frames) else pd.DataFrame()
    if updates.empty:
        return updates

    updates = updates.dropna(subset=["country", "year", "indicator_id", "value"]).copy()
    updates["year"] = updates["year"].astype(int)
    updates = updates.sort_values(KEY_COLS).drop_duplicates(KEY_COLS, keep="last")
    return updates


def align_to_base_columns(base: pd.DataFrame, updates: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    base = base.copy()
    updates = updates.copy()

    # Add useful metadata columns to base if absent.
    for col in ["source_hint", "method_note", "quality_flag", "unit", "update_source"]:
        if col not in base.columns:
            base[col] = ""

    # Ensure updates has all base columns.
    for col in base.columns:
        if col not in updates.columns:
            updates[col] = ""

    # Retain extra update evidence columns by adding them to base as blank columns.
    extra_cols = [c for c in updates.columns if c not in base.columns]
    for col in extra_cols:
        base[col] = ""

    all_cols = list(base.columns)
    updates = updates[all_cols]
    return base, updates


def build_audit(base: pd.DataFrame, updates: pd.DataFrame) -> pd.DataFrame:
    base_key = base[KEY_COLS + ["value"]].copy()
    base_key = base_key.rename(columns={"value": "old_value"})
    updates_key = updates[KEY_COLS + ["value", "source_hint", "method_note", "quality_flag"]].copy()
    updates_key = updates_key.rename(columns={"value": "new_value"})
    audit = updates_key.merge(base_key, on=KEY_COLS, how="left")
    audit["change_type"] = audit["old_value"].apply(lambda x: "append" if pd.isna(x) else "replace")
    audit["delta"] = pd.to_numeric(audit["new_value"], errors="coerce") - pd.to_numeric(audit["old_value"], errors="coerce")
    return audit[KEY_COLS + ["change_type", "old_value", "new_value", "delta", "source_hint", "quality_flag", "method_note"]]


def integrate(args: argparse.Namespace) -> int:
    processed_dir = Path(args.processed_dir)
    base_path = Path(args.base_values)
    output_path = Path(args.output)
    audit_path = Path(args.audit_output)
    updates_output = Path(args.updates_output)

    if not base_path.exists():
        raise FileNotFoundError(f"Base indicator values file not found: {base_path}")

    b1b_paths = [Path(p) for p in args.b1b_files]
    if not b1b_paths:
        b1b_paths = sorted(processed_dir.glob("b1b_eafo_values*.csv"))

    base = standardize_common(pd.read_csv(base_path))
    missing_base = [c for c in KEY_COLS + ["value"] if c not in base.columns]
    if missing_base:
        raise ValueError(f"Base indicator values file is missing required columns: {missing_base}")

    updates = collect_updates(processed_dir, b1b_paths)
    if updates.empty:
        print("No updates found. Nothing written.")
        return 2

    if args.years:
        years = {int(y) for y in args.years.split(",") if y.strip()}
        updates = updates[updates["year"].isin(years)].copy()

    base, updates_aligned = align_to_base_columns(base, updates)
    audit = build_audit(base, updates)

    base_key_index = pd.MultiIndex.from_frame(base[KEY_COLS])
    update_key_index = pd.MultiIndex.from_frame(updates[KEY_COLS])
    kept_base = base.loc[~base_key_index.isin(update_key_index)].copy()
    final_df = pd.concat([kept_base, updates_aligned], ignore_index=True)
    final_df = final_df.sort_values(["country", "year", "indicator_id"]).reset_index(drop=True)

    if args.in_place:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = base_path.with_name(f"{base_path.stem}_backup_before_a2b_a2c_b1b_{timestamp}{base_path.suffix}")
        shutil.copy2(base_path, backup_path)
        output_path = base_path
        print(f"Backup created: {backup_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    updates_output.parent.mkdir(parents=True, exist_ok=True)

    final_df.to_csv(output_path, index=False, encoding="utf-8-sig")
    audit.to_csv(audit_path, index=False, encoding="utf-8-sig")
    updates.to_csv(updates_output, index=False, encoding="utf-8-sig")

    print("TRILEMMA indicator integration completed")
    print(f"Base values:    {base_path}")
    print(f"Output values:  {output_path}")
    print(f"Updates only:   {updates_output}")
    print(f"Audit:          {audit_path}")
    print(f"Update rows:    {len(updates)}")
    print(f"Final rows:     {len(final_df)}")
    print()
    print(audit.sort_values(KEY_COLS).to_string(index=False))
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Integrate updated A2b, A2c and B1b values into TRILEMMA indicator_values.csv")
    parser.add_argument("--processed-dir", default="data/processed", help="Processed data directory")
    parser.add_argument("--base-values", default="data/processed/indicator_values.csv", help="Base indicator_values.csv")
    parser.add_argument("--output", default="data/processed/indicator_values_with_raw_updates.csv", help="Output path if not using --in-place")
    parser.add_argument("--updates-output", default="data/processed/indicator_values_updates_a2b_a2c_b1b.csv", help="Update-only output path")
    parser.add_argument("--audit-output", default="data/processed/indicator_values_updates_audit.csv", help="Audit output path")
    parser.add_argument("--b1b-files", nargs="*", default=[], help="Optional B1b EAFO value CSV files. Defaults to data/processed/b1b_eafo_values*.csv")
    parser.add_argument("--years", default="", help="Optional comma-separated years to integrate, e.g. 2024,2025")
    parser.add_argument("--in-place", action="store_true", help="Overwrite base indicator_values.csv after creating a timestamped backup")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(integrate(parse_args()))
