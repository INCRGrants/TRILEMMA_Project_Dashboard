"""
Validate one TRILEMMA raw fetch run folder.

Usage from project root:
    python tools/validate_trilemma_raw_run.py --run-dir data/raw/trilemma_raw/20260628_144936

Outputs:
    <run-dir>/_raw_content_validation.csv
    <run-dir>/_raw_content_validation_summary.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pandas as pd


def _read_text(path: Path, max_chars: int = 20000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:max_chars]
    except Exception as exc:
        return f"__READ_ERROR__: {exc}"


def _json_payload(path: Path) -> tuple[bool, Any, str]:
    try:
        return True, json.loads(path.read_text(encoding="utf-8-sig", errors="replace")), ""
    except Exception as exc:
        return False, None, str(exc)


def _validate_worldbank_json(path: Path) -> tuple[str, str]:
    ok, payload, err = _json_payload(path)
    if not ok:
        return "FAIL", f"Invalid JSON: {err}"
    if not isinstance(payload, list) or not payload:
        return "FAIL", "Unexpected World Bank JSON structure"
    meta = payload[0] if isinstance(payload[0], dict) else {}
    total = meta.get("total")
    data = payload[1] if len(payload) > 1 else None
    if total in (0, "0") or data in (None, [], ""):
        return "FAIL", f"World Bank returned no observations; meta.total={total}; data_present={data not in (None, [], '')}"
    if isinstance(data, list):
        non_null = sum(1 for row in data if isinstance(row, dict) and row.get("value") is not None)
        if non_null == 0:
            return "WARN", f"World Bank response has {len(data)} rows but all values are null"
        return "OK", f"World Bank observations={len(data)}, non_null_values={non_null}"
    return "WARN", "World Bank response parsed, but data block is not a list"


def _validate_ember_json(path: Path) -> tuple[str, str]:
    ok, payload, err = _json_payload(path)
    if not ok:
        return "FAIL", f"Invalid JSON: {err}"
    data = None
    if isinstance(payload, dict):
        data = payload.get("data")
        if data is None:
            # Some API versions may use records/results.
            data = payload.get("results") or payload.get("records")
    elif isinstance(payload, list):
        data = payload
    if data in (None, [], ""):
        keys = list(payload.keys()) if isinstance(payload, dict) else type(payload).__name__
        return "FAIL", f"Ember returned no data rows; top_level={keys}"
    if isinstance(data, list):
        return "OK", f"Ember data rows={len(data)}"
    return "WARN", f"Ember data field exists but is {type(data).__name__}"


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _validate_entsoe_xml(path: Path) -> tuple[str, str]:
    text = _read_text(path, max_chars=5000)
    if "Acknowledgement_MarketDocument" in text:
        reason = re.sub(r"\s+", " ", text)
        return "FAIL", f"ENTSO-E acknowledgement/no usable dataset: {reason[:240]}"
    try:
        root = ET.fromstring(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:
        return "FAIL", f"Invalid XML: {exc}"
    tags = [_strip_ns(el.tag) for el in root.iter()]
    time_series = tags.count("TimeSeries")
    points = tags.count("Point")
    if time_series == 0 or points == 0:
        return "FAIL", f"ENTSO-E XML has no TimeSeries/Point data; root={_strip_ns(root.tag)}, TimeSeries={time_series}, Point={points}"
    return "OK", f"ENTSO-E TimeSeries={time_series}, Points={points}"


def _validate_eurostat_json(path: Path) -> tuple[str, str]:
    ok, payload, err = _json_payload(path)
    if not ok:
        return "FAIL", f"Invalid JSON: {err}"
    if isinstance(payload, dict) and payload.get("error"):
        return "FAIL", f"Eurostat error: {payload.get('error')}"
    values = payload.get("value") if isinstance(payload, dict) else None
    if not values:
        return "FAIL", "Eurostat JSON has no value block"
    return "OK", f"Eurostat values={len(values)}"


def _validate_csv(path: Path) -> tuple[str, str]:
    try:
        with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            rows = sum(1 for _ in reader)
    except Exception as exc:
        return "FAIL", f"Invalid CSV: {exc}"
    if not header:
        return "FAIL", "CSV has no header"
    if rows == 0:
        return "FAIL", "CSV has header but no data rows"
    return "OK", f"CSV rows={rows}, columns={len(header)}"


def validate_file(run_dir: Path, row: pd.Series) -> dict[str, str]:
    rel_path = str(row.get("relative_path", ""))
    path = run_dir / rel_path
    result = {
        "source": str(row.get("source", "")),
        "dataset": str(row.get("dataset", "")),
        "indicator_ids": str(row.get("indicator_ids", "")),
        "relative_path": rel_path,
        "http_status_code": str(row.get("status_code", "")),
        "bytes": str(row.get("bytes", "")),
        "content_status": "",
        "content_note": "",
    }
    if not path.exists():
        result["content_status"] = "FAIL"
        result["content_note"] = "File missing on disk"
        return result

    source = result["source"].lower()
    suffix = path.suffix.lower()
    if source == "worldbank" and suffix == ".json":
        status, note = _validate_worldbank_json(path)
    elif source == "ember" and suffix == ".json":
        status, note = _validate_ember_json(path)
    elif source == "entsoe" and suffix == ".xml":
        status, note = _validate_entsoe_xml(path)
    elif source == "eurostat" and suffix == ".json":
        status, note = _validate_eurostat_json(path)
    elif suffix == ".csv":
        status, note = _validate_csv(path)
    else:
        status, note = "WARN", "No source-specific validator; file exists"
    result["content_status"] = status
    result["content_note"] = note
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True, help="Path to one data/raw/trilemma_raw/<run_id> folder")
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    manifest_path = run_dir / "_manifest.csv"
    errors_path = run_dir / "_errors.csv"
    if not manifest_path.exists():
        print(f"ERROR: manifest not found: {manifest_path}", file=sys.stderr)
        return 2

    manifest = pd.read_csv(manifest_path, encoding="utf-8-sig")
    rows = [validate_file(run_dir, row) for _, row in manifest.iterrows()]
    out = pd.DataFrame(rows)
    out_path = run_dir / "_raw_content_validation.csv"
    out.to_csv(out_path, index=False, encoding="utf-8-sig")

    summary = (
        out.groupby(["source", "content_status"])
        .size()
        .reset_index(name="count")
        .sort_values(["source", "content_status"])
    )
    summary_path = run_dir / "_raw_content_validation_summary.csv"
    summary.to_csv(summary_path, index=False, encoding="utf-8-sig")

    print("Raw content validation completed")
    print(f"Run dir: {run_dir}")
    print(f"Manifest rows: {len(manifest)}")
    if errors_path.exists():
        errors = pd.read_csv(errors_path, encoding="utf-8-sig")
        print(f"Errors rows: {len(errors)}")
    print("\nSummary:")
    print(summary.to_string(index=False))
    print(f"\nDetailed output: {out_path}")
    print(f"Summary output:  {summary_path}")

    failed = out[out["content_status"] == "FAIL"]
    if not failed.empty:
        print("\nFailures:")
        print(failed[["source", "dataset", "relative_path", "content_note"]].to_string(index=False, max_colwidth=120))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
