#!/usr/bin/env python3
"""
Build TRILEMMA A2b interconnection capacity to demand from ENTSO-E A31 + A65.

A2b_interconnection_capacity_to_demand = annual p95 available import capacity MW / annual peak load MW * 100

Raw sources fetched by this script:
- ENTSO-E A31 Agreed Capacity, day-ahead implicit, per import border direction
- ENTSO-E A65 Actual Total Load, realised, per target country

Environment:
    ENTSOE_API_KEY must be set.

Example:
    python tools/build_a2b_from_entsoe_a31.py --start-year 2020 --end-year 2025
"""

from __future__ import annotations

import argparse
import csv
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
from typing import Any, Iterable
import xml.etree.ElementTree as ET

import pandas as pd
import requests

ENTSOE_API_URL = "https://web-api.tp.entsoe.eu/api"
SENSITIVE_KEYS = {"securitytoken", "security_token", "token", "api_key"}

ZONES = {
    "Estonia": "10Y1001A1001A39I",
    "Latvia": "10YLV-1001A00074",
    "Lithuania": "10YLT-1001A0008Q",
    "Finland": "10YFI-1--------U",
    "Poland": "10YPL-AREA-----S",
    "Sweden_SE4": "10Y1001A1001A47J",
}

# Import directions into each target country.
# Russia/Belarus/Kaliningrad are intentionally excluded because the indicator is designed
# for EU/Baltic market-relevant import capacity.
IMPORT_DIRECTIONS = {
    "Estonia": [
        ("Finland", "Estonia"),
        ("Latvia", "Estonia"),
    ],
    "Latvia": [
        ("Estonia", "Latvia"),
        ("Lithuania", "Latvia"),
    ],
    "Lithuania": [
        ("Latvia", "Lithuania"),
        ("Sweden_SE4", "Lithuania"),
        ("Poland", "Lithuania"),
    ],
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


def find_first_text(element: ET.Element, tag_name: str) -> str | None:
    for child in element.iter():
        if local_name(child.tag) == tag_name and child.text is not None:
            return child.text.strip()
    return None


def parse_resolution(resolution: str | None) -> timedelta:
    if not resolution:
        return timedelta(hours=1)
    # ENTSO-E commonly uses PT60M, PT15M, PT30M, PT1H.
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?", resolution.strip())
    if not match:
        return timedelta(hours=1)
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    return timedelta(hours=hours, minutes=minutes)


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
    out: dict[str, str] = {}
    for key, value in params.items():
        out[key] = "<REDACTED>" if key.lower() in SENSITIVE_KEYS else value
    return out


def redact_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    q = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    redacted = []
    for key, value in q:
        redacted.append((key, "<REDACTED>" if key.lower() in SENSITIVE_KEYS else value))
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(redacted), parsed.fragment)
    )


def period_bounds(year: int) -> tuple[str, str]:
    return f"{year}01010000", f"{year + 1}01010000"


def save_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def entsoe_get_xml(
    api_key: str,
    params: dict[str, str],
    out_path: Path,
    timeout: int = 120,
    sleep_s: float = 0.15,
) -> SavedResponse:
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
    if sleep_s > 0:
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


def extract_ack_reason(root: ET.Element) -> str:
    texts = []
    for node in root.iter():
        lname = local_name(node.tag)
        if lname in {"code", "text"} and node.text:
            texts.append(node.text.strip())
    return " | ".join(texts)


def parse_entsoe_timeseries(xml_path: Path, value_label: str) -> pd.DataFrame:
    """Parse ENTSO-E XML TimeSeries/Period/Point quantities to a timestamp-value dataframe."""
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as exc:
        return pd.DataFrame(
            [{"timestamp_utc": pd.NaT, value_label: pd.NA, "parse_status": "FAIL_XML_PARSE", "parse_note": str(exc)}]
        )

    if is_acknowledgement(root):
        return pd.DataFrame(
            [
                {
                    "timestamp_utc": pd.NaT,
                    value_label: pd.NA,
                    "parse_status": "FAIL_ACKNOWLEDGEMENT",
                    "parse_note": extract_ack_reason(root),
                }
            ]
        )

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
                quantity_text = None
                for node in point:
                    lname = local_name(node.tag)
                    if lname == "position" and node.text:
                        position_text = node.text.strip()
                    elif lname == "quantity" and node.text:
                        quantity_text = node.text.strip()
                if position_text is None or quantity_text is None:
                    continue
                try:
                    position = int(position_text)
                    quantity = float(quantity_text)
                except ValueError:
                    continue
                ts_dt = start_dt + (position - 1) * step
                rows.append(
                    {
                        "timestamp_utc": ts_dt,
                        value_label: quantity,
                        "parse_status": "OK",
                        "parse_note": "",
                    }
                )

    if not rows:
        return pd.DataFrame(
            [{"timestamp_utc": pd.NaT, value_label: pd.NA, "parse_status": "FAIL_NO_POINTS", "parse_note": "No TimeSeries/Point quantities found"}]
        )

    df = pd.DataFrame(rows)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    df[value_label] = pd.to_numeric(df[value_label], errors="coerce")
    return df.dropna(subset=["timestamp_utc", value_label])


def build_a2b(
    start_year: int,
    end_year: int,
    raw_base_dir: Path,
    output_dir: Path,
    countries: list[str],
) -> int:
    api_key = os.getenv("ENTSOE_API_KEY")
    if not api_key:
        print("ERROR: ENTSOE_API_KEY environment variable is not set.", file=sys.stderr)
        return 2

    run_dir = raw_base_dir / datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_a31_dir = run_dir / "entsoe_a31_agreed_capacity"
    raw_a65_dir = run_dir / "entsoe_a65_actual_total_load"
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest_rows: list[dict[str, Any]] = []
    error_rows: list[dict[str, Any]] = []
    direction_rows: list[pd.DataFrame] = []
    load_rows: list[pd.DataFrame] = []
    direction_summary: list[dict[str, Any]] = []
    values_rows: list[dict[str, Any]] = []

    for year in range(start_year, end_year + 1):
        p_start, p_end = period_bounds(year)

        # Fetch A31 import-capacity directions.
        for target_country in countries:
            for source_country, sink_country in IMPORT_DIRECTIONS[target_country]:
                if sink_country != target_country:
                    raise RuntimeError("IMPORT_DIRECTIONS configuration error")
                source_eic = ZONES[source_country]
                sink_eic = ZONES[sink_country]
                direction_id = f"{source_country}_to_{sink_country}"
                filename = f"A31_agreed_capacity_{direction_id}_{year}.xml"
                params = {
                    "documentType": "A31",
                    "auction.Type": "A01",
                    "contract_MarketAgreement.Type": "A01",
                    "in_Domain": sink_eic,
                    "out_Domain": source_eic,
                    "periodStart": p_start,
                    "periodEnd": p_end,
                }
                saved = entsoe_get_xml(api_key, params, raw_a31_dir / filename)
                manifest_rows.append(
                    {
                        "source": "entsoe",
                        "dataset": "A31_agreed_capacity_day_ahead_implicit",
                        "country": sink_country,
                        "year": year,
                        "direction": direction_id,
                        "file_path": str(saved.path),
                        "status_code": saved.status_code,
                        "size_bytes": saved.size_bytes,
                        "sha256": saved.sha256,
                        "request_url": saved.url,
                        "params_json": json.dumps(saved.params, ensure_ascii=False),
                    }
                )
                df = parse_entsoe_timeseries(saved.path, "capacity_mw")
                ok = not df.empty and set(df.get("parse_status", [])) == {"OK"}
                if ok:
                    df["country"] = sink_country
                    df["source_country"] = source_country
                    df["direction"] = direction_id
                    df["year"] = year
                    direction_rows.append(df)
                    direction_summary.append(
                        {
                            "country": sink_country,
                            "year": year,
                            "direction": direction_id,
                            "points": int(len(df)),
                            "min_mw": float(df["capacity_mw"].min()),
                            "mean_mw": float(df["capacity_mw"].mean()),
                            "p50_mw": float(df["capacity_mw"].quantile(0.50)),
                            "p95_mw": float(df["capacity_mw"].quantile(0.95)),
                            "max_mw": float(df["capacity_mw"].max()),
                            "status": "OK",
                            "raw_file": str(saved.path),
                        }
                    )
                else:
                    note = ""
                    if "parse_note" in df.columns and not df.empty:
                        note = str(df["parse_note"].dropna().iloc[0]) if df["parse_note"].dropna().shape[0] else ""
                    error_rows.append(
                        {
                            "source": "entsoe",
                            "dataset": "A31_agreed_capacity_day_ahead_implicit",
                            "country": sink_country,
                            "year": year,
                            "direction": direction_id,
                            "file_path": str(saved.path),
                            "error": "NO_USABLE_TIMESERIES",
                            "note": note,
                        }
                    )
                    direction_summary.append(
                        {
                            "country": sink_country,
                            "year": year,
                            "direction": direction_id,
                            "points": 0,
                            "min_mw": pd.NA,
                            "mean_mw": pd.NA,
                            "p50_mw": pd.NA,
                            "p95_mw": pd.NA,
                            "max_mw": pd.NA,
                            "status": "FAIL",
                            "raw_file": str(saved.path),
                        }
                    )

        # Fetch A65 peak load denominator.
        for country in countries:
            zone = ZONES[country]
            filename = f"A65_actual_total_load_{country}_{year}.xml"
            params = {
                "documentType": "A65",
                "processType": "A16",
                "outBiddingZone_Domain": zone,
                "periodStart": p_start,
                "periodEnd": p_end,
            }
            saved = entsoe_get_xml(api_key, params, raw_a65_dir / filename)
            manifest_rows.append(
                {
                    "source": "entsoe",
                    "dataset": "A65_actual_total_load",
                    "country": country,
                    "year": year,
                    "direction": "",
                    "file_path": str(saved.path),
                    "status_code": saved.status_code,
                    "size_bytes": saved.size_bytes,
                    "sha256": saved.sha256,
                    "request_url": saved.url,
                    "params_json": json.dumps(saved.params, ensure_ascii=False),
                }
            )
            df = parse_entsoe_timeseries(saved.path, "load_mw")
            ok = not df.empty and set(df.get("parse_status", [])) == {"OK"}
            if ok:
                df["country"] = country
                df["year"] = year
                load_rows.append(df)
            else:
                note = ""
                if "parse_note" in df.columns and not df.empty:
                    note = str(df["parse_note"].dropna().iloc[0]) if df["parse_note"].dropna().shape[0] else ""
                error_rows.append(
                    {
                        "source": "entsoe",
                        "dataset": "A65_actual_total_load",
                        "country": country,
                        "year": year,
                        "direction": "",
                        "file_path": str(saved.path),
                        "error": "NO_USABLE_TIMESERIES",
                        "note": note,
                    }
                )

    all_directions = pd.concat(direction_rows, ignore_index=True) if direction_rows else pd.DataFrame()
    all_load = pd.concat(load_rows, ignore_index=True) if load_rows else pd.DataFrame()

    for country in countries:
        for year in range(start_year, end_year + 1):
            cdir = all_directions[(all_directions["country"] == country) & (all_directions["year"] == year)].copy() if not all_directions.empty else pd.DataFrame()
            cload = all_load[(all_load["country"] == country) & (all_load["year"] == year)].copy() if not all_load.empty else pd.DataFrame()

            status = "OK"
            notes: list[str] = []
            import_p95 = pd.NA
            import_max = pd.NA
            import_mean = pd.NA
            peak_load = pd.NA
            value_ratio = pd.NA
            value_percent = pd.NA
            points = 0
            expected_directions = len(IMPORT_DIRECTIONS[country])
            actual_directions = int(cdir["direction"].nunique()) if not cdir.empty else 0

            if cdir.empty:
                status = "FAIL"
                notes.append("No A31 capacity data")
            else:
                # Sum import capacity by timestamp across all import directions, then use annual p95.
                pivot = (
                    cdir.pivot_table(index="timestamp_utc", columns="direction", values="capacity_mw", aggfunc="mean")
                    .sort_index()
                )
                if actual_directions < expected_directions:
                    status = "WARN"
                    notes.append(f"Only {actual_directions}/{expected_directions} import directions available")
                summed = pivot.fillna(0).sum(axis=1)
                points = int(summed.shape[0])
                import_p95 = float(summed.quantile(0.95))
                import_max = float(summed.max())
                import_mean = float(summed.mean())

            if cload.empty:
                status = "FAIL"
                notes.append("No A65 load data")
            else:
                peak_load = float(cload["load_mw"].max())

            if status != "FAIL" and pd.notna(import_p95) and pd.notna(peak_load) and peak_load > 0:
                value_ratio = float(import_p95 / peak_load)
                value_percent = float(value_ratio * 100.0)
            else:
                status = "FAIL"

            values_rows.append(
                {
                    "indicator_id": "A2b_interconnection_capacity_to_demand",
                    "country": country,
                    "year": year,
                    "import_capacity_p95_mw": import_p95,
                    "import_capacity_mean_mw": import_mean,
                    "import_capacity_max_mw": import_max,
                    "annual_peak_load_mw": peak_load,
                    "value_ratio": value_ratio,
                    "value_percent": value_percent,
                    "value": value_percent,
                    "unit": "percent",
                    "method": "p95 annual summed ENTSO-E A31 day-ahead implicit import capacity divided by ENTSO-E A65 annual peak load",
                    "expected_import_directions": expected_directions,
                    "available_import_directions": actual_directions,
                    "summed_capacity_points": points,
                    "source": "entsoe_a31_a65",
                    "status": status,
                    "note": "; ".join(notes),
                    "raw_run_dir": str(run_dir),
                }
            )

    manifest_df = pd.DataFrame(manifest_rows)
    errors_df = pd.DataFrame(error_rows)
    direction_summary_df = pd.DataFrame(direction_summary)
    values_df = pd.DataFrame(values_rows)

    run_dir.mkdir(parents=True, exist_ok=True)
    manifest_df.to_csv(run_dir / "_a2b_manifest.csv", index=False, encoding="utf-8-sig")
    errors_df.to_csv(run_dir / "_a2b_errors.csv", index=False, encoding="utf-8-sig")
    direction_summary_df.to_csv(output_dir / "a2b_direction_capacity_summary.csv", index=False, encoding="utf-8-sig")
    values_df.to_csv(output_dir / "a2b_interconnection_capacity_to_demand.csv", index=False, encoding="utf-8-sig")

    indicator_values = values_df[
        ["indicator_id", "country", "year", "value", "unit", "source", "status", "method", "note", "raw_run_dir"]
    ].copy()
    indicator_values.to_csv(output_dir / "indicator_values_a2b.csv", index=False, encoding="utf-8-sig")

    if not all_directions.empty:
        all_directions.to_csv(output_dir / "a2b_a31_direction_timeseries.csv", index=False, encoding="utf-8-sig")
    if not all_load.empty:
        all_load.to_csv(output_dir / "a2b_a65_load_timeseries.csv", index=False, encoding="utf-8-sig")

    print("A2b ENTSO-E A31/A65 processing completed")
    print(f"Raw run dir: {run_dir}")
    print(f"Output values: {output_dir / 'a2b_interconnection_capacity_to_demand.csv'}")
    print(f"Output indicator values: {output_dir / 'indicator_values_a2b.csv'}")
    print()
    print(values_df[["country", "year", "import_capacity_p95_mw", "annual_peak_load_mw", "value_percent", "status"]].to_string(index=False))

    if not errors_df.empty:
        print()
        print(f"WARN: {len(errors_df)} raw errors/warnings written to {run_dir / '_a2b_errors.csv'}")
        return 1
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build A2b from ENTSO-E A31 + A65 raw data.")
    parser.add_argument("--start-year", type=int, default=2020)
    parser.add_argument("--end-year", type=int, default=2025)
    parser.add_argument("--raw-base-dir", default="data/raw/trilemma_raw/a2b_a31")
    parser.add_argument("--output-dir", default="data/processed")
    parser.add_argument(
        "--countries",
        default="Estonia,Latvia,Lithuania",
        help="Comma-separated target countries: Estonia,Latvia,Lithuania",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    countries = [x.strip() for x in args.countries.split(",") if x.strip()]
    unknown = [c for c in countries if c not in IMPORT_DIRECTIONS]
    if unknown:
        print(f"ERROR: unsupported countries: {unknown}", file=sys.stderr)
        return 2
    return build_a2b(
        start_year=args.start_year,
        end_year=args.end_year,
        raw_base_dir=Path(args.raw_base_dir),
        output_dir=Path(args.output_dir),
        countries=countries,
    )


if __name__ == "__main__":
    raise SystemExit(main())
