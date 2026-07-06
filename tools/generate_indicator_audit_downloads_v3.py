#!/usr/bin/env python3
"""
Generate per-indicator TRILEMMA audit/download workbooks.

For each indicator, the script creates one .xlsx file containing:
- indicator metadata and source mapping;
- calculation values from indicator_values / model-ready values;
- TRILEMMA indicator scoring rows;
- dimension/overall/dashboard context;
- raw manifest rows;
- raw file inventory with estimated record/point counts.

It also creates:
- indicator_audit_index.csv
- indicator_audit_index.xlsx
- indicator_audit_downloads.zip

Typical use:
  python tools/generate_indicator_audit_downloads.py \
    --project-root . \
    --raw-root data/raw/trilemma_raw \
    --output-dir data/outputs/indicator_audit_downloads
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
import xml.etree.ElementTree as ET

import pandas as pd

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None


COUNTRIES_DEFAULT = ["Estonia", "Latvia", "Lithuania", "Sweden"]
YEARS_DEFAULT = [2020, 2021, 2022, 2023, 2024, 2025]

SPECIAL_RAW_MAP = {
    "A2b_interconnection_capacity_to_demand": [
        "a2b_a31",
        "a2b_test",
    ],
    "A2c_storage_capacity_to_demand": [
        "a2c_storage",
        "a2c_test",
        "storage_public",
    ],
    "B1b_evs_per_public_charging_point": [
        "transport_data",
    ],
    "A2e_peak_load_pressure": [
        "entsoe_derived",
    ],
    "A2f_grid_congestion_price_spread": [
        "entsoe_derived",
    ],
    "A2g_demand_side_flexibility_gap": [
        "entsoe_derived",
    ],
    "B3e_energy_price_volatility": [
        "entsoe_derived",
    ],
}

# Extra processed files that explain calculations for rebuilt/derived indicators.
SPECIAL_PROCESSED_MAP = {
    "A2b_interconnection_capacity_to_demand": [
        "data/processed/a2b_interconnection_capacity_to_demand.csv",
        "data/processed/indicator_values_a2b.csv",
        "data/processed/a2b_direction_capacity_summary.csv",
        "data/processed/a2b_a31_direction_timeseries.csv",
        "data/processed/a2b_a65_load_timeseries.csv",
    ],
    "A2c_storage_capacity_to_demand": [
        "data/processed/a2c_storage_capacity_to_demand.csv",
        "data/processed/indicator_values_a2c.csv",
        "data/processed/a2c_entsoe_a68_pumped_storage.csv",
        "data/processed/a2c_entsoe_a65_peak_load.csv",
        "data/processed/a2c_storage_asset_contribution.csv",
    ],
    "B1b_evs_per_public_charging_point": [
        "data/processed/b1b_eafo_values.csv",
        "data/processed/b1b_eafo_values_2020.csv",
        "data/processed/b1b_eafo_values_2021.csv",
        "data/processed/b1b_eafo_values_2022.csv",
        "data/processed/b1b_eafo_values_2023.csv",
        "data/processed/b1b_eafo_values_2024.csv",
        "data/processed/b1b_eafo_values_2025.csv",
        "data/processed/b1b_eafo_audit.csv",
    ],
    "A2e_peak_load_pressure": [
        "data/processed/indicator_values_entsoe_derived_missing.csv",
        "data/processed/entsoe_derived_indicator_diagnostics.csv",
        "data/processed/entsoe_a65_load_timeseries.csv",
    ],
    "A2f_grid_congestion_price_spread": [
        "data/processed/indicator_values_entsoe_derived_missing.csv",
        "data/processed/entsoe_derived_indicator_diagnostics.csv",
        "data/processed/entsoe_a44_price_timeseries.csv",
    ],
    "A2g_demand_side_flexibility_gap": [
        "data/processed/indicator_values_entsoe_derived_missing.csv",
        "data/processed/entsoe_derived_indicator_diagnostics.csv",
        "data/processed/entsoe_a44_price_timeseries.csv",
        "data/processed/entsoe_a65_load_timeseries.csv",
    ],
    "B3e_energy_price_volatility": [
        "data/processed/indicator_values_entsoe_derived_missing.csv",
        "data/processed/entsoe_derived_indicator_diagnostics.csv",
        "data/processed/entsoe_a44_price_timeseries.csv",
    ],
}


@dataclass
class RawFileStats:
    path: str
    relative_path: str
    file_name: str
    suffix: str
    bytes: int
    sha256: str
    estimated_records: int | None
    xml_timeseries_count: int | None
    xml_point_count: int | None
    json_observation_count: int | None
    csv_row_count: int | None
    status: str
    note: str


def safe_read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="utf-8-sig")
    except Exception as exc:
        return pd.DataFrame({"_read_error": [str(exc)], "_path": [str(path)]})


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    return df


def parse_list_arg(value: str | None, default: list[Any], cast=str) -> list[Any]:
    if not value:
        return default
    out = []
    for part in value.split(","):
        part = part.strip()
        if part:
            out.append(cast(part))
    return out


def sanitize_filename(name: str, max_len: int = 130) -> str:
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")
    return name[:max_len] or "indicator"


def sha256_file(path: Path, max_bytes: int | None = None) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        if max_bytes is None:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        else:
            h.update(f.read(max_bytes))
    return h.hexdigest()


def estimate_json_count(path: Path) -> tuple[int | None, str]:
    try:
        with path.open("r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception as exc:
        return None, f"json_parse_error: {exc}"

    # World Bank format: [metadata, observations]
    if isinstance(payload, list):
        if len(payload) >= 2 and isinstance(payload[1], list):
            return len(payload[1]), "worldbank_or_list_observations"
        return len(payload), "json_list_length"

    if isinstance(payload, dict):
        for key in ["data", "records", "results", "items"]:
            val = payload.get(key)
            if isinstance(val, list):
                return len(val), f"dict_{key}_length"
        # Ember often returns {data:[...], stats:{...}}; handled above.
        # CKAN format: result.records
        result = payload.get("result")
        if isinstance(result, dict):
            records = result.get("records")
            if isinstance(records, list):
                return len(records), "ckan_result_records_length"
        return 1, "json_dict_no_observation_list"

    return None, "json_unknown_structure"


def estimate_csv_rows(path: Path) -> tuple[int | None, str]:
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as f:
            n = sum(1 for _ in f)
        return max(n - 1, 0), "line_count_minus_header"
    except Exception as exc:
        return None, f"csv_count_error: {exc}"


def estimate_xml_counts(path: Path) -> tuple[int | None, int | None, str]:
    try:
        # Iterparse is faster and avoids full tree for large XML.
        ts = 0
        pts = 0
        for _event, elem in ET.iterparse(path, events=("end",)):
            tag = elem.tag.split("}")[-1]
            if tag == "TimeSeries":
                ts += 1
                elem.clear()
            elif tag == "Point":
                pts += 1
                elem.clear()
        return ts, pts, "xml_iterparse_counts"
    except Exception as exc:
        return None, None, f"xml_parse_error: {exc}"


def raw_file_stats(path: Path, project_root: Path) -> RawFileStats:
    try:
        size = path.stat().st_size
    except OSError:
        size = 0

    suffix = path.suffix.lower()
    estimated = None
    json_count = None
    csv_count = None
    xml_ts = None
    xml_pts = None
    status = "OK"
    note = ""

    if suffix in [".csv", ".txt"]:
        csv_count, note = estimate_csv_rows(path)
        estimated = csv_count
    elif suffix == ".json":
        json_count, note = estimate_json_count(path)
        estimated = json_count
    elif suffix == ".xml":
        xml_ts, xml_pts, note = estimate_xml_counts(path)
        estimated = xml_pts if xml_pts is not None else xml_ts
    else:
        note = "unsupported_for_count"

    if estimated is None:
        status = "WARN"

    try:
        rel = str(path.relative_to(project_root))
    except Exception:
        rel = str(path)

    # Hash full small files; hash only metadata for very large files to keep runtime acceptable.
    try:
        digest = sha256_file(path) if size < 50 * 1024 * 1024 else sha256_file(path, max_bytes=1024 * 1024) + "_first1MB"
    except Exception:
        digest = ""

    return RawFileStats(
        path=str(path),
        relative_path=rel,
        file_name=path.name,
        suffix=suffix,
        bytes=size,
        sha256=digest,
        estimated_records=estimated,
        xml_timeseries_count=xml_ts,
        xml_point_count=xml_pts,
        json_observation_count=json_count,
        csv_row_count=csv_count,
        status=status,
        note=note,
    )


def load_yaml_indicators(path: Path) -> pd.DataFrame:
    if not path.exists() or yaml is None:
        return pd.DataFrame()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:
        return pd.DataFrame()

    rows: list[dict[str, Any]] = []

    def walk(obj: Any, inherited: dict[str, Any] | None = None) -> None:
        inherited = inherited or {}
        if isinstance(obj, dict):
            if "indicator_id" in obj or "id" in obj and any(k in obj for k in ["dimension", "weight", "source_hint", "direction"]):
                row = dict(inherited)
                row.update(obj)
                row["indicator_id"] = row.get("indicator_id", row.get("id"))
                rows.append(row)
            for k, v in obj.items():
                new_inh = dict(inherited)
                if k in ["dimension", "category"] and isinstance(v, str):
                    new_inh[k] = v
                walk(v, new_inh)
        elif isinstance(obj, list):
            for item in obj:
                walk(item, inherited)

    walk(data)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if "indicator_id" in df.columns:
        df = df.dropna(subset=["indicator_id"]).drop_duplicates("indicator_id")
    return df


def find_latest_manifest(raw_root: Path) -> Path | None:
    manifests = list(raw_root.rglob("_manifest.csv")) if raw_root.exists() else []
    if not manifests:
        return None
    manifests.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return manifests[0]


def load_manifest(raw_root: Path, manifest_path_arg: str | None) -> tuple[pd.DataFrame, Path | None]:
    manifest_path = Path(manifest_path_arg) if manifest_path_arg else find_latest_manifest(raw_root)
    if manifest_path is None or not manifest_path.exists():
        return pd.DataFrame(), None
    df = normalize_columns(safe_read_csv(manifest_path))
    if not df.empty:
        df["manifest_file"] = str(manifest_path)
        df["manifest_dir"] = str(manifest_path.parent)
    return df, manifest_path.parent


def indicator_id_contains(indicator_ids_cell: Any, indicator_id: str) -> bool:
    if pd.isna(indicator_ids_cell):
        return False
    text = str(indicator_ids_cell)
    parts = re.split(r"[;,|\s]+", text)
    return indicator_id in parts or indicator_id in text


def collect_raw_inventory_for_indicator(
    indicator_id: str,
    project_root: Path,
    raw_root: Path,
    manifest_df: pd.DataFrame,
    manifest_dir: Path | None,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []

    # 1) Manifest-linked raw files.
    if not manifest_df.empty and "indicator_ids" in manifest_df.columns:
        m = manifest_df[manifest_df["indicator_ids"].apply(lambda x: indicator_id_contains(x, indicator_id))].copy()
        for _, row in m.iterrows():
            rel = str(row.get("relative_path", ""))
            candidates: list[Path] = []
            if manifest_dir:
                candidates.append(manifest_dir / rel)
            candidates.append(raw_root / rel)
            file_path = next((p for p in candidates if p.exists()), None)
            base = row.to_dict()
            if file_path:
                st = raw_file_stats(file_path, project_root)
                base.update(st.__dict__)
            else:
                base.update({
                    "path": "",
                    "file_name": Path(rel).name if rel else "",
                    "estimated_records": None,
                    "xml_timeseries_count": None,
                    "xml_point_count": None,
                    "json_observation_count": None,
                    "csv_row_count": None,
                    "status": "WARN",
                    "note": "manifest_file_not_found_locally",
                })
            base["raw_link_type"] = "manifest_indicator_ids"
            rows.append(base)

    # 2) Special folders for indicators built outside main fetch manifest.
    for folder_name in SPECIAL_RAW_MAP.get(indicator_id, []):
        folder = raw_root / folder_name
        if not folder.exists():
            continue
        for p in folder.rglob("*"):
            if p.is_file() and p.name not in {"_manifest.csv", "_errors.csv"}:
                st = raw_file_stats(p, project_root)
                d = st.__dict__.copy()
                d.update({
                    "source": folder_name,
                    "dataset": folder_name,
                    "indicator_ids": indicator_id,
                    "raw_link_type": "special_raw_folder",
                    "relative_path": st.relative_path,
                })
                rows.append(d)

    # 3) Special processed calculation artifacts.
    for rel in SPECIAL_PROCESSED_MAP.get(indicator_id, []):
        p = project_root / rel
        if not p.exists():
            continue
        st = raw_file_stats(p, project_root)
        d = st.__dict__.copy()
        d.update({
            "source": "processed_calculation_artifact",
            "dataset": p.name,
            "indicator_ids": indicator_id,
            "raw_link_type": "processed_calculation_file",
            "relative_path": st.relative_path,
        })
        rows.append(d)

    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    # Drop duplicate files while preserving manifest rows.
    key_cols = [c for c in ["relative_path", "file_name", "raw_link_type"] if c in df.columns]
    if key_cols:
        df = df.drop_duplicates(key_cols)
    return df


def load_first_existing(paths: Iterable[Path]) -> pd.DataFrame:
    for p in paths:
        if p.exists():
            return normalize_columns(safe_read_csv(p))
    return pd.DataFrame()


def extract_indicator_rows(df: pd.DataFrame, indicator_id: str) -> pd.DataFrame:
    if df.empty or "indicator_id" not in df.columns:
        return pd.DataFrame()
    return df[df["indicator_id"].astype(str).eq(indicator_id)].copy()


def filter_year_country(df: pd.DataFrame, years: list[int], countries: list[str]) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    if "year" in out.columns:
        y = pd.to_numeric(out["year"], errors="coerce")
        out = out[y.isin(years)]
    if "country" in out.columns:
        out = out[out["country"].isin(countries)]
    return out


def sheet_name(name: str) -> str:
    bad = r"[]:*?/\\"
    for ch in bad:
        name = name.replace(ch, "_")
    return name[:31]


def autosize_worksheet(writer: pd.ExcelWriter, sheet: str, df: pd.DataFrame) -> None:
    try:
        ws = writer.sheets[sheet]
        for idx, col in enumerate(df.columns, start=1):
            sample = [str(col)] + [str(v) for v in df[col].head(100).fillna("").tolist()]
            width = min(max(max(len(x) for x in sample) + 2, 10), 45)
            ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = width
        ws.freeze_panes = "A2"
        for cell in ws[1]:
            cell.style = "Headline 4"
    except Exception:
        pass


def write_df(writer: pd.ExcelWriter, df: pd.DataFrame, name: str) -> None:
    name = sheet_name(name)
    if df is None or df.empty:
        df = pd.DataFrame({"message": ["No rows found for this sheet."]})
    # Excel row limit guard.
    max_rows = 1_048_000
    if len(df) > max_rows:
        df = df.head(max_rows).copy()
        df["_truncated_note"] = f"Sheet truncated to {max_rows} rows."
    df.to_excel(writer, sheet_name=name, index=False)
    autosize_worksheet(writer, name, df)


def make_overview(
    indicator_id: str,
    meta_row: dict[str, Any],
    values_df: pd.DataFrame,
    score_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    coverage_expected_rows: int,
) -> pd.DataFrame:
    raw_files = 0 if raw_df.empty else raw_df.get("relative_path", raw_df.get("file_name", pd.Series([]))).nunique()
    raw_est = 0
    if not raw_df.empty and "estimated_records" in raw_df.columns:
        raw_est = pd.to_numeric(raw_df["estimated_records"], errors="coerce").fillna(0).sum()
    countries = sorted(values_df["country"].dropna().unique().tolist()) if "country" in values_df.columns and not values_df.empty else []
    years = sorted(pd.to_numeric(values_df["year"], errors="coerce").dropna().astype(int).unique().tolist()) if "year" in values_df.columns and not values_df.empty else []

    rows = [
        ("generated_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("indicator_id", indicator_id),
        ("name", meta_row.get("name", meta_row.get("indicator_name", ""))),
        ("dimension", meta_row.get("dimension", "")),
        ("direction", meta_row.get("direction", "")),
        ("weight", meta_row.get("weight", "")),
        ("source_hint_metadata", meta_row.get("source_hint", meta_row.get("source", ""))),
        ("normalization", meta_row.get("normalization", meta_row.get("method", ""))),
        ("calculation_rows", len(values_df)),
        ("trilemma_score_rows", len(score_df)),
        ("raw_files_count", raw_files),
        ("raw_estimated_records_or_points", raw_est),
        ("countries_in_values", "; ".join(countries)),
        ("years_in_values", "; ".join(map(str, years))),
        ("expected_country_year_rows", coverage_expected_rows),
        ("coverage_ratio_rows_vs_expected", round(len(values_df) / coverage_expected_rows, 4) if coverage_expected_rows else ""),
    ]
    return pd.DataFrame(rows, columns=["field", "value"])


def build_indicator_metadata(project_root: Path, all_ids: list[str]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []

    yaml_df = load_yaml_indicators(project_root / "config" / "indicators.yaml")
    if not yaml_df.empty:
        frames.append(yaml_df)

    # dashboard methodology files, if available
    for p in [
        project_root / "data" / "processed" / "dashboard_ready" / "methodology_v2_32.csv",
        project_root / "data" / "processed" / "dashboard_ready" / "indicator_methodology_v2_32.csv",
        project_root / "data" / "processed" / "scoring" / "indicator_methodology_v2_32.csv",
    ]:
        df = safe_read_csv(p)
        if not df.empty and "indicator_id" in df.columns:
            frames.append(normalize_columns(df))

    if frames:
        meta = pd.concat(frames, ignore_index=True, sort=False)
        meta = meta.dropna(subset=["indicator_id"]).drop_duplicates("indicator_id", keep="last")
    else:
        meta = pd.DataFrame({"indicator_id": all_ids})

    # Ensure all ids present.
    existing = set(meta["indicator_id"].astype(str)) if "indicator_id" in meta.columns else set()
    missing = [x for x in all_ids if x not in existing]
    if missing:
        meta = pd.concat([meta, pd.DataFrame({"indicator_id": missing})], ignore_index=True, sort=False)
    return meta


def build_index_rows(
    indicators: list[str],
    meta: pd.DataFrame,
    value_df: pd.DataFrame,
    model_df: pd.DataFrame,
    score_df: pd.DataFrame,
    raw_summaries: dict[str, pd.DataFrame],
    years: list[int],
    countries: list[str],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    expected = len(years) * len(countries)
    for ind in indicators:
        vals = extract_indicator_rows(value_df, ind)
        mod = extract_indicator_rows(model_df, ind)
        scr = extract_indicator_rows(score_df, ind)
        raw = raw_summaries.get(ind, pd.DataFrame())
        vals_fc = filter_year_country(vals, years, countries)
        mod_fc = filter_year_country(mod, years, countries)
        raw_files = 0 if raw.empty else raw.get("relative_path", raw.get("file_name", pd.Series([]))).nunique()
        raw_est = 0
        if not raw.empty and "estimated_records" in raw.columns:
            raw_est = pd.to_numeric(raw["estimated_records"], errors="coerce").fillna(0).sum()
        meta_row = meta[meta["indicator_id"].astype(str).eq(ind)].head(1).to_dict("records")
        meta_row = meta_row[0] if meta_row else {}
        countries_present = sorted(vals_fc["country"].dropna().unique()) if "country" in vals_fc.columns and not vals_fc.empty else []
        years_present = sorted(pd.to_numeric(vals_fc["year"], errors="coerce").dropna().astype(int).unique()) if "year" in vals_fc.columns and not vals_fc.empty else []
        rows.append({
            "indicator_id": ind,
            "name": meta_row.get("name", meta_row.get("indicator_name", "")),
            "dimension": meta_row.get("dimension", ""),
            "direction": meta_row.get("direction", ""),
            "value_rows_indicator_values": len(vals_fc),
            "value_rows_model_ready": len(mod_fc),
            "expected_country_year_rows": expected,
            "coverage_pct_by_rows": round(len(mod_fc) / expected * 100, 2) if expected else None,
            "countries_present": ";".join(countries_present),
            "years_present": ";".join(map(str, years_present)),
            "trilemma_score_rows": len(scr),
            "raw_files_count": raw_files,
            "raw_estimated_records_or_points": raw_est,
            "raw_status": "OK" if raw_files > 0 else "CHECK_NO_RAW_LINK_FOUND",
        })
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate TRILEMMA per-indicator audit/download workbooks.")
    ap.add_argument("--project-root", default=".", help="Project root. Default: current directory.")
    ap.add_argument("--raw-root", default="data/raw/trilemma_raw", help="Raw data root. Default: data/raw/trilemma_raw")
    ap.add_argument("--manifest-path", default=None, help="Optional explicit _manifest.csv path. Default: newest under raw-root.")
    ap.add_argument("--output-dir", default="data/outputs/indicator_audit_downloads", help="Output folder.")
    ap.add_argument("--years", default=",".join(map(str, YEARS_DEFAULT)), help="Comma-separated years.")
    ap.add_argument("--countries", default=",".join(COUNTRIES_DEFAULT), help="Comma-separated country names.")
    ap.add_argument("--no-per-indicator-xlsx", action="store_true", help="Only create index outputs, not per-indicator workbooks.")
    ap.add_argument("--include-raw-helper-indicators", action="store_true", help="Include helper RAW_* rows as pseudo-indicators. Default: exclude them so the audit contains only configured/model TRILEMMA indicators.")
    ap.add_argument("--zip", action="store_true", default=True, help="Create ZIP archive of per-indicator workbooks. Default: true.")
    args = ap.parse_args()

    project_root = Path(args.project_root).resolve()
    raw_root = (project_root / args.raw_root).resolve() if not Path(args.raw_root).is_absolute() else Path(args.raw_root)
    out_dir = (project_root / args.output_dir).resolve() if not Path(args.output_dir).is_absolute() else Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    years = parse_list_arg(args.years, YEARS_DEFAULT, int)
    countries = parse_list_arg(args.countries, COUNTRIES_DEFAULT, str)

    value_df = normalize_columns(safe_read_csv(project_root / "data" / "processed" / "indicator_values.csv"))
    model_df = normalize_columns(safe_read_csv(project_root / "data" / "processed" / "indicator_values_model_ready.csv"))
    score_df = load_first_existing([
        project_root / "data" / "processed" / "scoring" / "indicator_scores_v2_32.csv",
        project_root / "data" / "outputs" / "indicator_scores.csv",
    ])
    dimension_df = load_first_existing([
        project_root / "data" / "processed" / "scoring" / "dimension_scores_v2_32.csv",
        project_root / "data" / "outputs" / "dimension_scores.csv",
    ])
    overall_df = load_first_existing([
        project_root / "data" / "processed" / "scoring" / "overall_scores_v2_32.csv",
        project_root / "data" / "processed" / "dashboard_ready" / "country_year_summary_v2_32.csv",
        project_root / "data" / "outputs" / "overall_trilemma_index.csv",
    ])
    dashboard_latest_df = load_first_existing([
        project_root / "data" / "processed" / "dashboard_ready" / "latest_complete_year_summary_v2_32.csv",
    ])
    coverage_df = load_first_existing([
        project_root / "data" / "processed" / "model_ready_coverage_summary.csv",
        project_root / "data" / "processed" / "dashboard_ready" / "coverage_summary_v2_32.csv",
    ])
    validation_df = load_first_existing([
        project_root / "data" / "processed" / "dashboard_ready" / "validation_report_v2_32.csv",
        project_root / "data" / "processed" / "dashboard_ready" / "validation_report_v2_impact.csv",
    ])

    id_sources = []
    for df in [value_df, model_df, score_df]:
        if not df.empty and "indicator_id" in df.columns:
            id_sources.extend(df["indicator_id"].dropna().astype(str).unique().tolist())
    indicators = sorted(set(id_sources))
    # Keep the audit aligned with the model indicator set. RAW_* rows are helper/input rows,
    # not final TRILEMMA indicators, so exclude them by default.
    if not args.include_raw_helper_indicators:
        indicators = [x for x in indicators if not str(x).startswith("RAW_")]
    if not indicators:
        print("ERROR: No indicators found in indicator_values/model_ready/scoring files.", file=sys.stderr)
        return 2

    meta = build_indicator_metadata(project_root, indicators)
    manifest_df, manifest_dir = load_manifest(raw_root, args.manifest_path)

    raw_summaries: dict[str, pd.DataFrame] = {}
    for ind in indicators:
        raw_summaries[ind] = collect_raw_inventory_for_indicator(ind, project_root, raw_root, manifest_df, manifest_dir)

    index_df = build_index_rows(indicators, meta, value_df, model_df, score_df, raw_summaries, years, countries)
    index_csv = out_dir / "indicator_audit_index.csv"
    index_df.to_csv(index_csv, index=False, encoding="utf-8-sig")

    # Master workbook.
    index_xlsx = out_dir / "indicator_audit_index.xlsx"
    with pd.ExcelWriter(index_xlsx, engine="openpyxl") as writer:
        write_df(writer, index_df, "indicator_index")
        write_df(writer, filter_year_country(coverage_df, years, countries), "coverage")
        write_df(writer, filter_year_country(dashboard_latest_df, years, countries), "latest_complete")
        write_df(writer, filter_year_country(overall_df, years, countries), "overall_scores")
        write_df(writer, validation_df, "validation")

    per_dir = out_dir / "per_indicator"
    per_dir.mkdir(parents=True, exist_ok=True)

    expected_rows = len(years) * len(countries)
    created_files: list[Path] = []
    if not args.no_per_indicator_xlsx:
        for ind in indicators:
            meta_match = meta[meta["indicator_id"].astype(str).eq(ind)].head(1).to_dict("records")
            meta_row = meta_match[0] if meta_match else {"indicator_id": ind}
            vals = filter_year_country(extract_indicator_rows(value_df, ind), years, countries)
            mod = filter_year_country(extract_indicator_rows(model_df, ind), years, countries)
            scr = filter_year_country(extract_indicator_rows(score_df, ind), years, countries)
            raw = raw_summaries.get(ind, pd.DataFrame())
            overview = make_overview(ind, meta_row, vals if not vals.empty else mod, scr, raw, expected_rows)

            # Include all model-ready first, then source raw values if different.
            calc = mod.copy()
            if not vals.empty:
                vals["_table_origin"] = "indicator_values"
                if not calc.empty:
                    calc["_table_origin"] = "indicator_values_model_ready"
                    calc = pd.concat([calc, vals], ignore_index=True, sort=False)
                else:
                    calc = vals

            dashboard_context = pd.DataFrame()
            if not overall_df.empty:
                dashboard_context = filter_year_country(overall_df, years, countries)

            fpath = per_dir / f"{sanitize_filename(ind)}__audit.xlsx"
            with pd.ExcelWriter(fpath, engine="openpyxl") as writer:
                write_df(writer, overview, "overview")
                write_df(writer, pd.DataFrame([meta_row]), "methodology")
                write_df(writer, calc, "calculation_values")
                write_df(writer, scr, "trilemma_scores")
                write_df(writer, raw, "raw_inventory")
                write_df(writer, dashboard_context, "dashboard_overall")
                write_df(writer, filter_year_country(dimension_df, years, countries), "dimension_scores")
                write_df(writer, validation_df, "validation")
            created_files.append(fpath)

    zip_path = out_dir / "indicator_audit_downloads.zip"
    if args.zip and created_files:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in created_files:
                zf.write(p, arcname=f"per_indicator/{p.name}")
            zf.write(index_csv, arcname="indicator_audit_index.csv")
            zf.write(index_xlsx, arcname="indicator_audit_index.xlsx")

    print("TRILEMMA indicator audit downloads generated")
    print("===========================================")
    print(f"Project root:         {project_root}")
    print(f"Raw root:             {raw_root}")
    print(f"Manifest used:        {manifest_dir / '_manifest.csv' if manifest_dir else 'not found'}")
    print(f"Output dir:           {out_dir}")
    print(f"Indicators:           {len(indicators)}")
    print(f"Per-indicator xlsx:   {len(created_files)}")
    print(f"Index CSV:            {index_csv}")
    print(f"Index XLSX:           {index_xlsx}")
    if created_files:
        print(f"ZIP:                  {zip_path}")
    print("\nCoverage status by indicator:")
    print(index_df[["indicator_id", "coverage_pct_by_rows", "raw_files_count", "raw_estimated_records_or_points", "raw_status"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
