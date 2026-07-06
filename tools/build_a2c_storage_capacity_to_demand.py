#!/usr/bin/env python3
"""
Build TRILEMMA A2c_storage_capacity_to_demand from:
  - ENTSO-E A68 installed generation per type, psrType B10 = Hydro Pumped Storage
  - public audited BESS/storage assets CSV
  - ENTSO-E A65 actual total load annual peak

Formula:
  A2c = operational electricity storage discharge power MW / annual peak load MW * 100

Required env:
  ENTSOE_API_KEY

Default asset CSV:
  data/raw/trilemma_raw/storage_public/storage_assets.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

import pandas as pd
import requests

ENTSOE_BASE_URL = "https://web-api.tp.entsoe.eu/api"

COUNTRIES: dict[str, str] = {
    "Estonia": "10Y1001A1001A39I",
    "Latvia": "10YLV-1001A00074",
    "Lithuania": "10YLT-1001A0008Q",
}

PSR_PUMPED_STORAGE = "B10"
INDICATOR_ID = "A2c_storage_capacity_to_demand"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def redacted_url(params: dict[str, Any]) -> str:
    safe = dict(params)
    if "securityToken" in safe:
        safe["securityToken"] = "<REDACTED>"
    return ENTSOE_BASE_URL + "?" + urlencode(safe)


def fetch_entsoe_xml(params: dict[str, Any], out_path: Path, timeout: int = 120) -> tuple[int, str]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    response = requests.get(ENTSOE_BASE_URL, params=params, timeout=timeout)
    out_path.write_bytes(response.content)
    return response.status_code, response.url


def strip_namespace(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def child_text_any(element: ET.Element, local_name: str) -> str | None:
    for child in element.iter():
        if strip_namespace(child.tag) == local_name:
            return (child.text or "").strip()
    return None


def parse_acknowledgement_reason(xml_path: Path) -> str:
    try:
        root = ET.parse(xml_path).getroot()
    except Exception as exc:
        return f"XML_PARSE_ERROR: {exc}"
    reasons = []
    for el in root.iter():
        if strip_namespace(el.tag) == "Reason":
            code = child_text_any(el, "code") or ""
            text = child_text_any(el, "text") or ""
            reasons.append(f"{code} {text}".strip())
    return "; ".join(reasons)


def parse_quantities(xml_path: Path) -> list[float]:
    try:
        root = ET.parse(xml_path).getroot()
    except Exception:
        return []
    quantities: list[float] = []
    for el in root.iter():
        if strip_namespace(el.tag) == "quantity":
            try:
                quantities.append(float((el.text or "").strip()))
            except ValueError:
                pass
    return quantities


def parse_a68_pumped_storage_mw(xml_path: Path) -> tuple[float, str]:
    """Return pumped hydro storage installed capacity MW from A68 psrType B10."""
    try:
        root = ET.parse(xml_path).getroot()
    except Exception as exc:
        return 0.0, f"FAIL_XML_PARSE: {exc}"

    b10_values: list[float] = []
    timeseries_count = 0
    for ts in root.iter():
        if strip_namespace(ts.tag) != "TimeSeries":
            continue
        timeseries_count += 1
        psr = None
        for el in ts.iter():
            if strip_namespace(el.tag) == "psrType":
                psr = (el.text or "").strip()
                break
        if psr != PSR_PUMPED_STORAGE:
            continue
        for el in ts.iter():
            if strip_namespace(el.tag) == "quantity":
                try:
                    b10_values.append(float((el.text or "").strip()))
                except ValueError:
                    pass

    if b10_values:
        # A68 normally contains one point per PSR type for the selected period.
        return max(b10_values), "OK"
    reason = parse_acknowledgement_reason(xml_path)
    if reason:
        return 0.0, f"NO_B10_ACK: {reason}"
    if timeseries_count > 0:
        return 0.0, "OK_NO_B10"
    return 0.0, "FAIL_NO_TIMESERIES"


def parse_a65_peak_load_mw(xml_path: Path) -> tuple[float | None, str]:
    quantities = parse_quantities(xml_path)
    if quantities:
        return max(quantities), "OK"
    reason = parse_acknowledgement_reason(xml_path)
    if reason:
        return None, f"FAIL_ACK: {reason}"
    return None, "FAIL_NO_QUANTITY"


def parse_date(value: str | float | int | None) -> date | None:
    if value is None or pd.isna(value):
        return None
    s = str(value).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(s).date()
    except ValueError:
        return None


def asset_is_operational_in_year(row: pd.Series, year: int) -> bool:
    operational_from = parse_date(row.get("operational_from"))
    year_end = date(year, 12, 31)
    if operational_from is not None:
        return operational_from <= year_end
    # Fallback to commissioning_year if operational_from missing.
    try:
        commissioning_year = int(float(row.get("commissioning_year")))
        return commissioning_year <= year
    except Exception:
        return False


def read_storage_assets(asset_csv: Path) -> pd.DataFrame:
    required = {
        "country",
        "asset_name",
        "technology",
        "commissioning_year",
        "operational_from",
        "discharge_power_mw",
        "energy_capacity_mwh",
        "source_name",
        "source_url",
        "method_note",
    }
    if not asset_csv.exists():
        raise FileNotFoundError(
            f"Storage asset CSV not found: {asset_csv}. Create it from storage_assets_template.csv."
        )
    df = pd.read_csv(asset_csv)
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Storage asset CSV missing required columns: {sorted(missing)}")
    if df.empty:
        return df
    df["discharge_power_mw"] = pd.to_numeric(df["discharge_power_mw"], errors="coerce").fillna(0.0)
    df["energy_capacity_mwh"] = pd.to_numeric(df["energy_capacity_mwh"], errors="coerce")
    return df


def build_a2c(
    start_year: int,
    end_year: int,
    asset_csv: Path,
    raw_dir: Path,
    output_dir: Path,
) -> int:
    token = os.getenv("ENTSOE_API_KEY")
    if not token:
        print("ERROR: ENTSOE_API_KEY environment variable is not set.", file=sys.stderr)
        return 2

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_raw_dir = raw_dir / "a2c_storage" / run_id
    run_raw_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    storage_assets = read_storage_assets(asset_csv)

    manifest_rows: list[dict[str, Any]] = []
    pumped_rows: list[dict[str, Any]] = []
    peak_rows: list[dict[str, Any]] = []
    value_rows: list[dict[str, Any]] = []
    asset_rows: list[dict[str, Any]] = []

    for year in range(start_year, end_year + 1):
        period_start = f"{year}01010000"
        period_end = f"{year}12312300"

        for country, zone in COUNTRIES.items():
            # A68 installed generation per type. B10 = Hydro Pumped Storage.
            a68_params = {
                "securityToken": token,
                "documentType": "A68",
                "processType": "A33",
                "in_Domain": zone,
                "periodStart": period_start,
                "periodEnd": period_end,
            }
            a68_path = run_raw_dir / "entsoe_a68" / f"A68_{country}_{year}.xml"
            status_code, _ = fetch_entsoe_xml(a68_params, a68_path)
            pumped_mw, pumped_status = parse_a68_pumped_storage_mw(a68_path)
            manifest_rows.append({
                "source": "entsoe",
                "dataset": "A68_installed_generation_per_type",
                "country": country,
                "year": year,
                "status_code": status_code,
                "request_url": redacted_url(a68_params),
                "file_path": str(a68_path),
                "sha256": sha256_file(a68_path),
                "content_status": pumped_status,
            })
            pumped_rows.append({
                "country": country,
                "year": year,
                "psrType": PSR_PUMPED_STORAGE,
                "pumped_storage_mw": pumped_mw,
                "status": pumped_status,
                "raw_file": str(a68_path),
            })

            # A65 actual total load. Annual peak load denominator.
            a65_params = {
                "securityToken": token,
                "documentType": "A65",
                "processType": "A16",
                "outBiddingZone_Domain": zone,
                "periodStart": period_start,
                "periodEnd": period_end,
            }
            a65_path = run_raw_dir / "entsoe_a65" / f"A65_{country}_{year}.xml"
            status_code, _ = fetch_entsoe_xml(a65_params, a65_path)
            peak_load_mw, peak_status = parse_a65_peak_load_mw(a65_path)
            manifest_rows.append({
                "source": "entsoe",
                "dataset": "A65_actual_total_load",
                "country": country,
                "year": year,
                "status_code": status_code,
                "request_url": redacted_url(a65_params),
                "file_path": str(a65_path),
                "sha256": sha256_file(a65_path),
                "content_status": peak_status,
            })
            peak_rows.append({
                "country": country,
                "year": year,
                "annual_peak_load_mw": peak_load_mw,
                "status": peak_status,
                "raw_file": str(a65_path),
            })

            # Public BESS/storage asset contribution.
            country_assets = storage_assets[storage_assets["country"].astype(str).str.lower() == country.lower()].copy()
            if not country_assets.empty:
                country_assets["included_in_year"] = country_assets.apply(lambda r: asset_is_operational_in_year(r, year), axis=1)
                active_assets = country_assets[country_assets["included_in_year"]].copy()
            else:
                active_assets = pd.DataFrame(columns=storage_assets.columns)

            bess_mw = float(active_assets["discharge_power_mw"].sum()) if not active_assets.empty else 0.0
            for _, asset in active_assets.iterrows():
                asset_rows.append({
                    "country": country,
                    "year": year,
                    "asset_name": asset.get("asset_name"),
                    "technology": asset.get("technology"),
                    "operational_from": asset.get("operational_from"),
                    "discharge_power_mw": asset.get("discharge_power_mw"),
                    "energy_capacity_mwh": asset.get("energy_capacity_mwh"),
                    "source_name": asset.get("source_name"),
                    "source_url": asset.get("source_url"),
                    "method_note": asset.get("method_note"),
                })

            total_storage_mw = pumped_mw + bess_mw
            if peak_load_mw and peak_load_mw > 0:
                value = total_storage_mw / peak_load_mw * 100.0
                value_status = "OK"
            else:
                value = None
                value_status = "FAIL_NO_PEAK_LOAD"
            if pumped_status.startswith("FAIL"):
                value_status = "WARN_A68_" + pumped_status
            if peak_status.startswith("FAIL"):
                value_status = peak_status

            value_rows.append({
                "indicator_id": INDICATOR_ID,
                "country": country,
                "year": year,
                "pumped_storage_mw_entsoe_a68_b10": pumped_mw,
                "bess_storage_mw_public_assets": bess_mw,
                "storage_discharge_power_mw": total_storage_mw,
                "annual_peak_load_mw_entsoe_a65": peak_load_mw,
                "value_storage_capacity_to_demand_pct": value,
                "status": value_status,
                "source": "entsoe_a68_a65_plus_public_storage_assets",
                "method_note": (
                    "A2c = operational storage discharge power MW / annual peak load MW * 100. "
                    "Pumped hydro is ENTSO-E A68 psrType B10. BESS is from audited public storage_assets.csv. "
                    "Denominator is ENTSO-E A65 annual peak load."
                ),
            })

    pd.DataFrame(manifest_rows).to_csv(run_raw_dir / "_manifest_a2c.csv", index=False, encoding="utf-8-sig")

    pumped_df = pd.DataFrame(pumped_rows)
    peak_df = pd.DataFrame(peak_rows)
    values_df = pd.DataFrame(value_rows)
    assets_df = pd.DataFrame(asset_rows)

    pumped_df.to_csv(output_dir / "a2c_entsoe_a68_pumped_storage.csv", index=False, encoding="utf-8-sig")
    peak_df.to_csv(output_dir / "a2c_entsoe_a65_peak_load.csv", index=False, encoding="utf-8-sig")
    assets_df.to_csv(output_dir / "a2c_storage_asset_contribution.csv", index=False, encoding="utf-8-sig")
    values_df.to_csv(output_dir / "a2c_storage_capacity_to_demand.csv", index=False, encoding="utf-8-sig")

    indicator_values = values_df[["indicator_id", "country", "year", "value_storage_capacity_to_demand_pct", "source", "status", "method_note"]].copy()
    indicator_values = indicator_values.rename(columns={"value_storage_capacity_to_demand_pct": "value"})
    indicator_values["unit"] = "pct"
    indicator_values = indicator_values[["indicator_id", "country", "year", "value", "unit", "source", "status", "method_note"]]
    indicator_values.to_csv(output_dir / "indicator_values_a2c.csv", index=False, encoding="utf-8-sig")

    print("A2c storage capacity to demand processing completed")
    print(f"Raw run dir: {run_raw_dir}")
    print(f"Asset CSV:   {asset_csv}")
    print(f"Output:      {output_dir / 'a2c_storage_capacity_to_demand.csv'}")
    print(f"Indicator:   {output_dir / 'indicator_values_a2c.csv'}")
    print()
    display_cols = [
        "country",
        "year",
        "pumped_storage_mw_entsoe_a68_b10",
        "bess_storage_mw_public_assets",
        "storage_discharge_power_mw",
        "annual_peak_load_mw_entsoe_a65",
        "value_storage_capacity_to_demand_pct",
        "status",
    ]
    print(values_df[display_cols].to_string(index=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-year", type=int, required=True)
    parser.add_argument("--end-year", type=int, required=True)
    parser.add_argument(
        "--asset-csv",
        default="data/raw/trilemma_raw/storage_public/storage_assets.csv",
        help="CSV with audited public storage assets.",
    )
    parser.add_argument(
        "--raw-dir",
        default="data/raw/trilemma_raw",
        help="Base raw data directory.",
    )
    parser.add_argument(
        "--output-dir",
        default="data/processed",
        help="Processed output directory.",
    )
    args = parser.parse_args()

    if args.end_year < args.start_year:
        raise SystemExit("--end-year must be >= --start-year")

    return build_a2c(
        start_year=args.start_year,
        end_year=args.end_year,
        asset_csv=Path(args.asset_csv),
        raw_dir=Path(args.raw_dir),
        output_dir=Path(args.output_dir),
    )


if __name__ == "__main__":
    raise SystemExit(main())
