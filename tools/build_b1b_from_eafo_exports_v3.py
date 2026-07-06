#!/usr/bin/env python3
"""
Build TRILEMMA B1b indicator values from EAFO graph CSV exports.

B1b_evs_per_public_charging_point = (BEV + PHEV stock, M1 + N1) / public recharging points

EAFO exports expected in --input-dir, for each country:
  <COUNTRY>_AF_Fleet_M1_..._export.csv        -> M1 fleet, columns BEV/PHEV
  <COUNTRY>_AF_Fleet_..._export.csv           -> N1/light commercial fleet export from overview, columns BEV/PHEV
  <COUNTRY>_Recharging_points_2020-...csv     -> AC/DC public recharging points by quarter

Important: files like Growth_of_recharging_points, AC_recharging_points and DC_recharging_points
are not used as the primary denominator. AC/DC annual files are kept only as optional fallback.
"""

from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

COUNTRY_NAME_MAP = {
    "LATVIA": "Latvia",
    "ESTONIA": "Estonia",
    "LITHUANIA": "Lithuania",
    "SWEDEN": "Sweden",
}

OUTPUT_COLUMNS = [
    "indicator_id",
    "country",
    "year",
    "ev_stock_m1_bev_phev",
    "ev_stock_n1_bev_phev",
    "ev_stock_bev_phev",
    "public_recharging_points_ac",
    "public_recharging_points_dc",
    "public_recharging_points",
    "value_evs_per_public_recharging_point",
    "status",
    "method_note",
    "eafo_m1_source_file",
    "eafo_n1_source_file",
    "eafo_recharging_source_file",
]

AUDIT_COLUMNS = [
    "country",
    "year",
    "file_role",
    "source_file",
    "status",
    "rows",
    "columns",
    "selected_period",
    "selected_bev",
    "selected_phev",
    "selected_ac",
    "selected_dc",
    "selected_total",
    "note",
]


@dataclass
class FleetValue:
    source_file: str
    year: int
    bev: float
    phev: float
    total: float
    rows: int
    columns: str


@dataclass
class ChargingValue:
    source_file: str
    year: int
    selected_period: str
    ac: float
    dc: float
    total: float
    rows: int
    columns: str


def read_csv_export(path: Path) -> pd.DataFrame:
    """Read EAFO CSV export robustly."""
    # EAFO exports from the browser are simple UTF-8/UTF-8-SIG CSV files with quoted headers.
    # engine='python' is more tolerant of odd characters like replacement symbols in header labels.
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig", engine="python")
    df.columns = [str(c).strip().strip("\ufeff") for c in df.columns]
    return df


def to_number(value: Any) -> float:
    if value is None:
        return 0.0
    if pd.isna(value):
        return 0.0
    s = str(value).strip().replace("\u00a0", "")
    if not s:
        return 0.0
    s = s.replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def detect_country(path: Path) -> str | None:
    name = path.name.upper()
    for key, country in COUNTRY_NAME_MAP.items():
        if name.startswith(key + "_"):
            return country
    return None


def is_m1_fleet_file(path: Path) -> bool:
    name = path.name.upper()
    return "_AF_FLEET_M1_" in name and "PERCENTAGE" not in name


def is_n1_fleet_file(path: Path) -> bool:
    name = path.name.upper()
    if "_AF_FLEET_" not in name:
        return False
    exclusions = [
        "_AF_FLEET_M1_",
        "PERCENTAGE",
        "BUSES",
        "TRUCKS",
        "ELECTRIC_FLEET_LIGHT_VEHICLES",
        "NEW_REGISTRATIONS",
        "MARKET_SHARE",
    ]
    return not any(x in name for x in exclusions)


def is_recharging_total_file(path: Path) -> bool:
    name = path.name.upper()
    return (
        "_RECHARGING_POINTS_2020-" in name
        and "GROWTH_OF_RECHARGING_POINTS" not in name
        and "AC_RECHARGING_POINTS" not in name
        and "DC_RECHARGING_POINTS" not in name
        and "-2019" not in name
    )


def parse_fleet_file(path: Path, year: int) -> FleetValue:
    df = read_csv_export(path)
    if "Category" not in df.columns:
        raise ValueError(f"Missing Category column in {path.name}; columns={list(df.columns)}")
    if "BEV" not in df.columns or "PHEV" not in df.columns:
        raise ValueError(f"Missing BEV/PHEV columns in {path.name}; columns={list(df.columns)}")

    mask = df["Category"].astype(str).str.strip().eq(str(year))
    if not mask.any():
        raise ValueError(f"No row for year {year} in {path.name}")

    row = df.loc[mask].iloc[-1]
    bev = to_number(row.get("BEV"))
    phev = to_number(row.get("PHEV"))
    return FleetValue(
        source_file=path.name,
        year=year,
        bev=bev,
        phev=phev,
        total=bev + phev,
        rows=len(df),
        columns="|".join(df.columns),
    )


def quarter_sort_key(period: str) -> tuple[int, int]:
    m = re.match(r"^(\d{4})\s+Q([1-4])$", str(period).strip())
    if not m:
        return (0, 0)
    return (int(m.group(1)), int(m.group(2)))


def parse_recharging_file(path: Path, year: int) -> ChargingValue:
    df = read_csv_export(path)
    if "Category" not in df.columns:
        raise ValueError(f"Missing Category column in {path.name}; columns={list(df.columns)}")
    if "AC" not in df.columns or "DC" not in df.columns:
        raise ValueError(f"Missing AC/DC columns in {path.name}; columns={list(df.columns)}")

    periods = df["Category"].astype(str).str.strip()
    year_mask = periods.str.startswith(f"{year} Q")
    cand = df.loc[year_mask].copy()
    if cand.empty:
        raise ValueError(f"No quarterly rows for year {year} in {path.name}")

    cand["_period"] = cand["Category"].astype(str).str.strip()
    cand["_ac"] = cand["AC"].map(to_number)
    cand["_dc"] = cand["DC"].map(to_number)
    cand["_total"] = cand["_ac"] + cand["_dc"]
    cand["_sort"] = cand["_period"].map(quarter_sort_key)

    # Prefer Q4 for completed annual value. If Q4 is absent/empty, use the latest quarter with non-zero total.
    q4 = cand[cand["_period"].eq(f"{year} Q4") & (cand["_total"] > 0)]
    if not q4.empty:
        row = q4.iloc[-1]
    else:
        cand = cand[cand["_total"] > 0].sort_values("_sort")
        if cand.empty:
            raise ValueError(f"No non-empty AC/DC values for year {year} in {path.name}")
        row = cand.iloc[-1]

    return ChargingValue(
        source_file=path.name,
        year=year,
        selected_period=str(row["_period"]),
        ac=float(row["_ac"]),
        dc=float(row["_dc"]),
        total=float(row["_total"]),
        rows=len(df),
        columns="|".join(df.columns),
    )


def choose_latest(paths: list[Path]) -> Path | None:
    if not paths:
        return None
    # filenames contain timestamp; lexicographic sort is good enough, but mtime fallback also helps.
    return sorted(paths, key=lambda p: (p.name, p.stat().st_mtime))[-1]


def build_values(input_dir: Path, output_dir: Path, year: int) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)

    files = list(input_dir.glob("*.csv"))
    print("EAFO B1b processing")
    print(f"Input dir:  {input_dir}")
    print(f"Output dir: {output_dir}")
    print(f"Year:       {year}")
    print(f"CSV files discovered: {len(files)}")

    audit_rows: list[dict[str, Any]] = []
    value_rows: list[dict[str, Any]] = []

    countries = sorted({c for p in files if (c := detect_country(p))})
    if not countries:
        print("No country-prefixed EAFO CSV files were found.")

    for country in countries:
        country_key = country.upper()
        country_files = [p for p in files if detect_country(p) == country]
        m1_file = choose_latest([p for p in country_files if is_m1_fleet_file(p)])
        n1_file = choose_latest([p for p in country_files if is_n1_fleet_file(p)])
        rech_file = choose_latest([p for p in country_files if is_recharging_total_file(p)])

        status_parts: list[str] = []
        m1 = n1 = rech = None

        if m1_file is None:
            status_parts.append("missing_m1_fleet_file")
        else:
            try:
                m1 = parse_fleet_file(m1_file, year)
                audit_rows.append({
                    "country": country,
                    "year": year,
                    "file_role": "fleet_m1",
                    "source_file": m1.source_file,
                    "status": "OK",
                    "rows": m1.rows,
                    "columns": m1.columns,
                    "selected_period": str(year),
                    "selected_bev": m1.bev,
                    "selected_phev": m1.phev,
                    "selected_ac": "",
                    "selected_dc": "",
                    "selected_total": m1.total,
                    "note": "BEV+PHEV M1 fleet",
                })
            except Exception as exc:
                status_parts.append("failed_m1_fleet_parse")
                audit_rows.append({
                    "country": country,
                    "year": year,
                    "file_role": "fleet_m1",
                    "source_file": m1_file.name,
                    "status": "FAIL",
                    "rows": "",
                    "columns": "",
                    "selected_period": "",
                    "selected_bev": "",
                    "selected_phev": "",
                    "selected_ac": "",
                    "selected_dc": "",
                    "selected_total": "",
                    "note": str(exc),
                })

        if n1_file is None:
            status_parts.append("missing_n1_fleet_file")
        else:
            try:
                n1 = parse_fleet_file(n1_file, year)
                audit_rows.append({
                    "country": country,
                    "year": year,
                    "file_role": "fleet_n1_or_light_commercial",
                    "source_file": n1.source_file,
                    "status": "OK",
                    "rows": n1.rows,
                    "columns": n1.columns,
                    "selected_period": str(year),
                    "selected_bev": n1.bev,
                    "selected_phev": n1.phev,
                    "selected_ac": "",
                    "selected_dc": "",
                    "selected_total": n1.total,
                    "note": "BEV+PHEV N1/light commercial fleet export; filename is AF_Fleet without M1",
                })
            except Exception as exc:
                status_parts.append("failed_n1_fleet_parse")
                audit_rows.append({
                    "country": country,
                    "year": year,
                    "file_role": "fleet_n1_or_light_commercial",
                    "source_file": n1_file.name,
                    "status": "FAIL",
                    "rows": "",
                    "columns": "",
                    "selected_period": "",
                    "selected_bev": "",
                    "selected_phev": "",
                    "selected_ac": "",
                    "selected_dc": "",
                    "selected_total": "",
                    "note": str(exc),
                })

        if rech_file is None:
            status_parts.append("missing_recharging_points_2020_file")
        else:
            try:
                rech = parse_recharging_file(rech_file, year)
                audit_rows.append({
                    "country": country,
                    "year": year,
                    "file_role": "recharging_points_total",
                    "source_file": rech.source_file,
                    "status": "OK",
                    "rows": rech.rows,
                    "columns": rech.columns,
                    "selected_period": rech.selected_period,
                    "selected_bev": "",
                    "selected_phev": "",
                    "selected_ac": rech.ac,
                    "selected_dc": rech.dc,
                    "selected_total": rech.total,
                    "note": "Public recharging points = AC + DC; prefer Q4 for completed annual value",
                })
            except Exception as exc:
                status_parts.append("failed_recharging_points_parse")
                audit_rows.append({
                    "country": country,
                    "year": year,
                    "file_role": "recharging_points_total",
                    "source_file": rech_file.name,
                    "status": "FAIL",
                    "rows": "",
                    "columns": "",
                    "selected_period": "",
                    "selected_bev": "",
                    "selected_phev": "",
                    "selected_ac": "",
                    "selected_dc": "",
                    "selected_total": "",
                    "note": str(exc),
                })

        ev_m1 = m1.total if m1 else 0.0
        ev_n1 = n1.total if n1 else 0.0
        ev_total = ev_m1 + ev_n1
        charging_total = rech.total if rech else 0.0
        value = ev_total / charging_total if charging_total > 0 else None

        # Sanity checks: values below 1 or above 100 are not impossible, but they are worth flagging.
        if not status_parts:
            if ev_total <= 0:
                status_parts.append("zero_ev_stock")
            if charging_total <= 0:
                status_parts.append("zero_charging_points")
            if value is not None and not (1 <= value <= 100):
                status_parts.append("ratio_outside_sanity_range")

        value_rows.append({
            "indicator_id": "B1b_evs_per_public_charging_point",
            "country": country,
            "year": year,
            "ev_stock_m1_bev_phev": ev_m1 if m1 else "",
            "ev_stock_n1_bev_phev": ev_n1 if n1 else "",
            "ev_stock_bev_phev": ev_total if ev_total else "",
            "public_recharging_points_ac": rech.ac if rech else "",
            "public_recharging_points_dc": rech.dc if rech else "",
            "public_recharging_points": charging_total if charging_total else "",
            "value_evs_per_public_recharging_point": round(value, 6) if value is not None else "",
            "status": "OK" if not status_parts else "FAIL:" + ";".join(status_parts),
            "method_note": "EAFO graph exports: numerator = BEV+PHEV M1 plus AF_Fleet overview/N1 export; denominator = Recharging_points_2020- AC+DC, Q4 preferred.",
            "eafo_m1_source_file": m1.source_file if m1 else "",
            "eafo_n1_source_file": n1.source_file if n1 else "",
            "eafo_recharging_source_file": rech.source_file if rech else "",
        })

    values_df = pd.DataFrame(value_rows, columns=OUTPUT_COLUMNS)
    audit_df = pd.DataFrame(audit_rows, columns=AUDIT_COLUMNS)

    values_path = output_dir / "b1b_eafo_values.csv"
    audit_path = output_dir / "b1b_eafo_audit.csv"
    values_df.to_csv(values_path, index=False, encoding="utf-8-sig")
    audit_df.to_csv(audit_path, index=False, encoding="utf-8-sig")

    print(f"Output values: {values_path}")
    print(f"Output audit:  {audit_path}")
    if not values_df.empty:
        print(values_df[[
            "country",
            "year",
            "ev_stock_m1_bev_phev",
            "ev_stock_n1_bev_phev",
            "ev_stock_bev_phev",
            "public_recharging_points",
            "value_evs_per_public_recharging_point",
            "status",
        ]].to_string(index=False))
    else:
        print("No values created.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", required=True, help="Directory containing EAFO CSV exports.")
    parser.add_argument("--output-dir", default="data/processed", help="Output directory.")
    parser.add_argument("--year", type=int, required=True, help="Target year, e.g. 2025 or 2024.")
    args = parser.parse_args()
    return build_values(Path(args.input_dir), Path(args.output_dir), args.year)


if __name__ == "__main__":
    raise SystemExit(main())
