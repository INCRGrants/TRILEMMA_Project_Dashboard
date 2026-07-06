#!/usr/bin/env python3
"""
Build TRILEMMA ENTSO-E derived indicators that are currently missing from model-ready coverage:

A2e_peak_load_pressure                 = annual peak load / annual mean load
A2f_grid_congestion_price_spread        = mean absolute day-ahead price spread vs neighbouring/regional zones
A2g_demand_side_flexibility_gap         = share of hours with high load and high price, using p75 thresholds
B3e_energy_price_volatility             = coefficient of variation of hourly day-ahead prices

Raw ENTSO-E sources:
- A44 day-ahead prices
- A65 actual total load

Environment:
    ENTSOE_API_KEY must be set.

Example:
    python tools/build_entsoe_derived_missing_indicators.py --start-year 2020 --end-year 2025
    python tools/build_entsoe_derived_missing_indicators.py --start-year 2020 --end-year 2025 --integrate
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import pandas as pd
import requests

ENTSOE_API_URL = "https://web-api.tp.entsoe.eu/api"
SENSITIVE_KEYS = {"securitytoken", "security_token", "token", "api_key"}

ZONES = {
    "Estonia": "10Y1001A1001A39I",
    "Latvia": "10YLV-1001A00074",
    "Lithuania": "10YLT-1001A0008Q",
    "Sweden": "10Y1001A1001A47J",  # Sweden SE4 bidding zone as reference proxy
    "Finland": "10YFI-1--------U",
    "Poland": "10YPL-AREA-----S",
}

COUNTRIES = ["Estonia", "Latvia", "Lithuania", "Sweden"]

# Price-spread comparator zones. This intentionally follows Baltic/EU market-relevant neighbours.
PRICE_NEIGHBOURS = {
    "Estonia": ["Finland", "Latvia"],
    "Latvia": ["Estonia", "Lithuania"],
    "Lithuania": ["Latvia", "Sweden", "Poland"],
    "Sweden": ["Lithuania", "Poland"],  # SE4 reference comparator proxy
}

INDICATOR_METADATA = {
    "A2e_peak_load_pressure": {
        "unit": "ratio",
        "source_hint": "entsoe_a65",
        "quality_status": "calculated",
        "method_note": "ENTSO-E A65 actual total load. Annual peak load divided by annual average load.",
    },
    "A2f_grid_congestion_price_spread": {
        "unit": "eur_per_mwh",
        "source_hint": "entsoe_a44",
        "quality_status": "calculated",
        "method_note": "ENTSO-E A44 day-ahead prices. Mean absolute hourly price spread against neighbouring/regional bidding zones.",
    },
    "A2g_demand_side_flexibility_gap": {
        "unit": "share",
        "source_hint": "entsoe_a44_a65",
        "quality_status": "calculated",
        "method_note": "ENTSO-E A65 load and A44 prices. Share of hours where load and day-ahead price are both at or above country-year p75 thresholds.",
    },
    "B3e_energy_price_volatility": {
        "unit": "coefficient_of_variation",
        "source_hint": "entsoe_a44",
        "quality_status": "calculated",
        "method_note": "ENTSO-E A44 day-ahead prices. Coefficient of variation of hourly prices, std divided by absolute mean price.",
    },
}

@dataclass
class SavedResponse:
    path: Path
    status_code: int | str
    url: str
    params: dict[str, str]
    sha256: str
    size_bytes: int


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def parse_resolution(resolution: str | None) -> timedelta:
    if not resolution:
        return timedelta(hours=1)
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?", resolution.strip())
    if not m:
        return timedelta(hours=1)
    return timedelta(hours=int(m.group(1) or 0), minutes=int(m.group(2) or 0))


def parse_datetime_utc(value: str) -> datetime:
    value = value.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def redact_params(params: dict[str, str]) -> dict[str, str]:
    return {k: ("<REDACTED>" if k.lower() in SENSITIVE_KEYS else v) for k, v in params.items()}


def redact_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    redacted = [(k, "<REDACTED>" if k.lower() in SENSITIVE_KEYS else v) for k, v in pairs]
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(redacted), parsed.fragment))


def period_bounds(year: int) -> tuple[str, str]:
    return f"{year}01010000", f"{year + 1}01010000"


def save_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def entsoe_get_xml(api_key: str, params: dict[str, str], out_path: Path, timeout: int = 120, sleep_s: float = 0.15) -> SavedResponse:
    request_params = {"securityToken": api_key, **params}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        response = requests.get(ENTSOE_API_URL, params=request_params, timeout=timeout)
        text = response.text
        status_code: int | str = response.status_code
        request_url = response.url
    except Exception as exc:
        text = f"REQUEST_EXCEPTION: {type(exc).__name__}: {exc}"
        status_code = "REQUEST_EXCEPTION"
        request_url = ENTSOE_API_URL + "?" + urllib.parse.urlencode(request_params)
    save_text(out_path, text)
    if sleep_s:
        time.sleep(sleep_s)
    return SavedResponse(
        path=out_path,
        status_code=status_code,
        url=redact_url(request_url),
        params=redact_params(request_params),
        sha256=sha256_file(out_path),
        size_bytes=out_path.stat().st_size,
    )


def is_acknowledgement(root: ET.Element) -> bool:
    return local_name(root.tag) == "Acknowledgement_MarketDocument"


def ack_reason(root: ET.Element) -> str:
    out = []
    for node in root.iter():
        lname = local_name(node.tag)
        if lname in {"code", "text"} and node.text:
            out.append(node.text.strip())
    return " | ".join(out)


def get_child_text(parent: ET.Element, lname: str) -> str | None:
    for child in parent:
        if local_name(child.tag) == lname and child.text:
            return child.text.strip()
    return None


def parse_entsoe_points(xml_path: Path, value_label: str, value_tag: str) -> pd.DataFrame:
    """Parse ENTSO-E Period/Point values. value_tag can be 'quantity' or 'price.amount'."""
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as exc:
        return pd.DataFrame([{"timestamp_utc": pd.NaT, value_label: pd.NA, "parse_status": "FAIL_XML_PARSE", "parse_note": str(exc)}])

    if is_acknowledgement(root):
        return pd.DataFrame([{"timestamp_utc": pd.NaT, value_label: pd.NA, "parse_status": "FAIL_ACKNOWLEDGEMENT", "parse_note": ack_reason(root)}])

    rows: list[dict[str, Any]] = []
    for ts in root.iter():
        if local_name(ts.tag) != "TimeSeries":
            continue
        for period in ts:
            if local_name(period.tag) != "Period":
                continue
            start_text = None
            resolution_text = None
            for node in period.iter():
                lname = local_name(node.tag)
                if lname == "start" and node.text:
                    start_text = node.text.strip()
                elif lname == "resolution" and node.text:
                    resolution_text = node.text.strip()
            if not start_text:
                continue
            start_dt = parse_datetime_utc(start_text)
            step = parse_resolution(resolution_text)
            for point in period:
                if local_name(point.tag) != "Point":
                    continue
                position_text = None
                value_text = None
                for node in point:
                    lname = local_name(node.tag)
                    if lname == "position" and node.text:
                        position_text = node.text.strip()
                    elif lname == value_tag and node.text:
                        value_text = node.text.strip()
                if position_text is None or value_text is None:
                    continue
                try:
                    pos = int(position_text)
                    val = float(value_text)
                except ValueError:
                    continue
                rows.append({
                    "timestamp_utc": start_dt + (pos - 1) * step,
                    value_label: val,
                    "parse_status": "OK",
                    "parse_note": "",
                })
    if not rows:
        return pd.DataFrame([{"timestamp_utc": pd.NaT, value_label: pd.NA, "parse_status": "FAIL_NO_POINTS", "parse_note": "No TimeSeries/Point values found"}])
    df = pd.DataFrame(rows)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    df[value_label] = pd.to_numeric(df[value_label], errors="coerce")
    return df.dropna(subset=["timestamp_utc", value_label])


def fetch_or_parse_raw(api_key: str, run_dir: Path, start_year: int, end_year: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    manifest: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    price_frames: list[pd.DataFrame] = []
    load_frames: list[pd.DataFrame] = []

    raw_a44 = run_dir / "entsoe_a44_day_ahead_prices"
    raw_a65 = run_dir / "entsoe_a65_actual_total_load"

    for year in range(start_year, end_year + 1):
        p_start, p_end = period_bounds(year)
        for zone_name, eic in ZONES.items():
            # A44 prices. Needed for countries and comparator zones.
            a44_path = raw_a44 / f"A44_price_{zone_name}_{year}.xml"
            a44_params = {
                "documentType": "A44",
                "in_Domain": eic,
                "out_Domain": eic,
                "periodStart": p_start,
                "periodEnd": p_end,
            }
            saved = entsoe_get_xml(api_key, a44_params, a44_path)
            manifest.append({
                "source": "entsoe", "dataset": "A44_day_ahead_prices", "zone": zone_name, "year": year,
                "file_path": str(saved.path), "status_code": saved.status_code, "size_bytes": saved.size_bytes,
                "sha256": saved.sha256, "request_url": saved.url, "params_json": json.dumps(saved.params, ensure_ascii=False),
            })
            pdf = parse_entsoe_points(saved.path, "price_eur_per_mwh", "price.amount")
            if not pdf.empty and set(pdf.get("parse_status", [])) == {"OK"}:
                pdf["zone"] = zone_name
                pdf["year"] = year
                price_frames.append(pdf)
            else:
                note = ""
                if "parse_note" in pdf.columns and not pdf.empty:
                    nn = pdf["parse_note"].dropna()
                    note = str(nn.iloc[0]) if len(nn) else ""
                errors.append({"source": "entsoe", "dataset": "A44_day_ahead_prices", "zone": zone_name, "year": year, "file_path": str(saved.path), "error": "NO_USABLE_TIMESERIES", "note": note})

        for country in COUNTRIES:
            # A65 load for country/reference zone.
            eic = ZONES[country]
            a65_path = raw_a65 / f"A65_load_{country}_{year}.xml"
            a65_params = {
                "documentType": "A65",
                "processType": "A16",
                "outBiddingZone_Domain": eic,
                "periodStart": p_start,
                "periodEnd": p_end,
            }
            saved = entsoe_get_xml(api_key, a65_params, a65_path)
            manifest.append({
                "source": "entsoe", "dataset": "A65_actual_total_load", "zone": country, "year": year,
                "file_path": str(saved.path), "status_code": saved.status_code, "size_bytes": saved.size_bytes,
                "sha256": saved.sha256, "request_url": saved.url, "params_json": json.dumps(saved.params, ensure_ascii=False),
            })
            ldf = parse_entsoe_points(saved.path, "load_mw", "quantity")
            if not ldf.empty and set(ldf.get("parse_status", [])) == {"OK"}:
                ldf["country"] = country
                ldf["year"] = year
                load_frames.append(ldf)
            else:
                note = ""
                if "parse_note" in ldf.columns and not ldf.empty:
                    nn = ldf["parse_note"].dropna()
                    note = str(nn.iloc[0]) if len(nn) else ""
                errors.append({"source": "entsoe", "dataset": "A65_actual_total_load", "zone": country, "year": year, "file_path": str(saved.path), "error": "NO_USABLE_TIMESERIES", "note": note})

    prices = pd.concat(price_frames, ignore_index=True) if price_frames else pd.DataFrame()
    loads = pd.concat(load_frames, ignore_index=True) if load_frames else pd.DataFrame()
    manifest_df = pd.DataFrame(manifest)
    errors_df = pd.DataFrame(errors)
    return prices, loads, manifest_df, errors_df


def make_indicator_row(indicator_id: str, country: str, year: int, value: float | None, status: str, note: str = "") -> dict[str, Any]:
    meta = INDICATOR_METADATA[indicator_id]
    return {
        "indicator_id": indicator_id,
        "country": country,
        "year": year,
        "value": value,
        "unit": meta["unit"],
        "source_hint": meta["source_hint"],
        "quality_status": meta["quality_status"],
        "quality_flag": "raw_derived_verified" if status == "OK" else "raw_derived_warning",
        "status": status,
        "method_note": meta["method_note"],
        "note": note,
    }


def compute_indicators(prices: pd.DataFrame, loads: pd.DataFrame, start_year: int, end_year: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []

    for year in range(start_year, end_year + 1):
        for country in COUNTRIES:
            cprice = prices[(prices["zone"] == country) & (prices["year"] == year)].copy() if not prices.empty else pd.DataFrame()
            cload = loads[(loads["country"] == country) & (loads["year"] == year)].copy() if not loads.empty else pd.DataFrame()

            # A2e: peak load pressure.
            if cload.empty or cload["load_mw"].dropna().empty:
                rows.append(make_indicator_row("A2e_peak_load_pressure", country, year, None, "FAIL", "No A65 load data"))
            else:
                mean_load = float(cload["load_mw"].mean())
                peak_load = float(cload["load_mw"].max())
                val = peak_load / mean_load if mean_load > 0 else None
                rows.append(make_indicator_row("A2e_peak_load_pressure", country, year, val, "OK" if val is not None else "FAIL"))
                diagnostics.append({"country": country, "year": year, "metric": "A2e", "points": len(cload), "mean_load_mw": mean_load, "peak_load_mw": peak_load, "value": val})

            # B3e: price volatility.
            if cprice.empty or cprice["price_eur_per_mwh"].dropna().empty:
                rows.append(make_indicator_row("B3e_energy_price_volatility", country, year, None, "FAIL", "No A44 price data"))
            else:
                mean_price = float(cprice["price_eur_per_mwh"].mean())
                std_price = float(cprice["price_eur_per_mwh"].std(ddof=0))
                denom = abs(mean_price)
                val = std_price / denom if denom > 1e-9 else None
                rows.append(make_indicator_row("B3e_energy_price_volatility", country, year, val, "OK" if val is not None else "FAIL"))
                diagnostics.append({"country": country, "year": year, "metric": "B3e", "points": len(cprice), "mean_price": mean_price, "std_price": std_price, "value": val})

            # A2g: load-price high-high share using p75 thresholds.
            if cprice.empty or cload.empty:
                rows.append(make_indicator_row("A2g_demand_side_flexibility_gap", country, year, None, "FAIL", "No paired A44/A65 data"))
            else:
                m = pd.merge(
                    cload[["timestamp_utc", "load_mw"]],
                    cprice[["timestamp_utc", "price_eur_per_mwh"]],
                    on="timestamp_utc",
                    how="inner",
                ).dropna()
                if m.empty:
                    rows.append(make_indicator_row("A2g_demand_side_flexibility_gap", country, year, None, "FAIL", "No overlapping A44/A65 timestamps"))
                else:
                    load_thr = float(m["load_mw"].quantile(0.75))
                    price_thr = float(m["price_eur_per_mwh"].quantile(0.75))
                    val = float(((m["load_mw"] >= load_thr) & (m["price_eur_per_mwh"] >= price_thr)).mean())
                    rows.append(make_indicator_row("A2g_demand_side_flexibility_gap", country, year, val, "OK"))
                    diagnostics.append({"country": country, "year": year, "metric": "A2g", "points": len(m), "load_p75": load_thr, "price_p75": price_thr, "value": val})

            # A2f: price spread against neighbours.
            if cprice.empty:
                rows.append(make_indicator_row("A2f_grid_congestion_price_spread", country, year, None, "FAIL", "No country A44 price data"))
            else:
                spread_frames: list[pd.DataFrame] = []
                missing_neighbours: list[str] = []
                for nb in PRICE_NEIGHBOURS[country]:
                    nbp = prices[(prices["zone"] == nb) & (prices["year"] == year)].copy() if not prices.empty else pd.DataFrame()
                    if nbp.empty:
                        missing_neighbours.append(nb)
                        continue
                    m = pd.merge(
                        cprice[["timestamp_utc", "price_eur_per_mwh"]].rename(columns={"price_eur_per_mwh": "country_price"}),
                        nbp[["timestamp_utc", "price_eur_per_mwh"]].rename(columns={"price_eur_per_mwh": "neighbour_price"}),
                        on="timestamp_utc",
                        how="inner",
                    ).dropna()
                    if m.empty:
                        missing_neighbours.append(nb)
                        continue
                    m["abs_spread"] = (m["country_price"] - m["neighbour_price"]).abs()
                    m["neighbour"] = nb
                    spread_frames.append(m)
                if not spread_frames:
                    rows.append(make_indicator_row("A2f_grid_congestion_price_spread", country, year, None, "FAIL", "No neighbour A44 price data"))
                else:
                    sp = pd.concat(spread_frames, ignore_index=True)
                    val = float(sp["abs_spread"].mean())
                    status = "WARN" if missing_neighbours else "OK"
                    note = "Missing neighbour data: " + ",".join(missing_neighbours) if missing_neighbours else ""
                    rows.append(make_indicator_row("A2f_grid_congestion_price_spread", country, year, val, status, note))
                    diagnostics.append({"country": country, "year": year, "metric": "A2f", "points": len(sp), "neighbours_used": ",".join(sorted(sp["neighbour"].unique())), "missing_neighbours": ",".join(missing_neighbours), "value": val})

    return pd.DataFrame(rows), pd.DataFrame(diagnostics)


def integrate_rows(values_path: Path, rows_df: pd.DataFrame, years: set[int]) -> None:
    if not values_path.exists():
        raise FileNotFoundError(values_path)
    backup = values_path.with_name(f"indicator_values_backup_before_entsoe_derived_{datetime.now():%Y%m%d_%H%M%S}.csv")
    base = pd.read_csv(values_path)
    base.to_csv(backup, index=False, encoding="utf-8-sig")

    target_indicators = set(INDICATOR_METADATA)
    base["year"] = pd.to_numeric(base["year"], errors="coerce").astype("Int64")
    rows_df["year"] = pd.to_numeric(rows_df["year"], errors="coerce").astype("Int64")

    ok_rows = rows_df[rows_df["status"].isin(["OK", "WARN"])].copy()
    old_mask = base["indicator_id"].isin(target_indicators) & base["country"].isin(COUNTRIES) & base["year"].isin(years)
    without_old = base.loc[~old_mask].copy()

    for col in without_old.columns:
        if col not in ok_rows.columns:
            ok_rows[col] = ""
    ok_rows = ok_rows[without_old.columns]
    out = pd.concat([without_old, ok_rows], ignore_index=True)
    out.to_csv(values_path, index=False, encoding="utf-8-sig")
    print(f"Integrated into: {values_path}")
    print(f"Backup created: {backup}")
    print(f"Old rows removed: {old_mask.sum()}")
    print(f"Rows appended: {len(ok_rows)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-year", type=int, default=2020)
    parser.add_argument("--end-year", type=int, default=2025)
    parser.add_argument("--raw-base-dir", default="data/raw/trilemma_raw/entsoe_derived")
    parser.add_argument("--output-dir", default="data/processed")
    parser.add_argument("--integrate", action="store_true", help="Replace these 4 indicators in data/processed/indicator_values.csv")
    parser.add_argument("--indicator-values-path", default="data/processed/indicator_values.csv")
    args = parser.parse_args()

    api_key = os.getenv("ENTSOE_API_KEY")
    if not api_key:
        print("ERROR: ENTSOE_API_KEY environment variable is not set.", file=sys.stderr)
        return 2

    raw_base = Path(args.raw_base_dir)
    run_dir = raw_base / datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    prices, loads, manifest, errors = fetch_or_parse_raw(api_key, run_dir, args.start_year, args.end_year)
    indicators, diagnostics = compute_indicators(prices, loads, args.start_year, args.end_year)

    run_dir.mkdir(parents=True, exist_ok=True)
    manifest.to_csv(run_dir / "_entsoe_derived_manifest.csv", index=False, encoding="utf-8-sig")
    errors.to_csv(run_dir / "_entsoe_derived_errors.csv", index=False, encoding="utf-8-sig")
    prices.to_csv(out_dir / "entsoe_a44_price_timeseries.csv", index=False, encoding="utf-8-sig")
    loads.to_csv(out_dir / "entsoe_a65_load_timeseries.csv", index=False, encoding="utf-8-sig")
    diagnostics.to_csv(out_dir / "entsoe_derived_indicator_diagnostics.csv", index=False, encoding="utf-8-sig")
    indicators.to_csv(out_dir / "indicator_values_entsoe_derived_missing.csv", index=False, encoding="utf-8-sig")

    print("ENTSO-E derived indicator build completed")
    print(f"Raw run dir: {run_dir}")
    print(f"Rows:        {len(indicators)}")
    print(f"OK/WARN:     {indicators['status'].isin(['OK', 'WARN']).sum()}")
    print(f"FAIL:        {(indicators['status'] == 'FAIL').sum()}")
    print(f"Output:      {out_dir / 'indicator_values_entsoe_derived_missing.csv'}")
    print()
    print(indicators[indicators["year"].eq(2024)][["country", "year", "indicator_id", "value", "status"]].sort_values(["country", "indicator_id"]).to_string(index=False))

    if args.integrate:
        integrate_rows(Path(args.indicator_values_path), indicators, set(range(args.start_year, args.end_year + 1)))

    return 0 if (indicators["status"] == "FAIL").sum() == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
