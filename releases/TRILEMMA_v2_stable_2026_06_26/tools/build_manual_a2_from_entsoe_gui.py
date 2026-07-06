from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd


AREA_TO_COUNTRY = {
    "EE": "Estonia",
    "LV": "Latvia",
    "LT": "Lithuania",
    "SE": "Sweden",
    "SE1": "Sweden",
    "SE2": "Sweden",
    "SE3": "Sweden",
    "SE4": "Sweden",
    "ESTONIA": "Estonia",
    "LATVIA": "Latvia",
    "LITHUANIA": "Lithuania",
    "SWEDEN": "Sweden",
}

A2B_ID = "A2b_interconnection_capacity_to_demand"
A2C_ID = "A2c_storage_capacity_to_demand"
A2D_ID = "A2d_balancing_need_proxy"

STORAGE_POWER_TYPES = {
    "energy storage",
    "hydro pumped storage",
}

OPTIONAL_STORAGE_TYPES = {
    "hydro water reservoir",
}

STANDARD_A2_COLUMNS = [
    "country",
    "year",
    "indicator_id",
    "indicator_name",
    "dimension",
    "direction",
    "unit",
    "value",
    "quality_status",
    "source",
    "source_url",
    "source_year",
    "is_fallback_year",
    "recommended_formula",
    "notes",
]


def to_number(value: object) -> float | None:
    if pd.isna(value):
        return None

    text = str(value).strip()

    if text == "" or text.lower() in {"n/e", "n/a", "nan", "none", "-"}:
        return None

    text = text.replace(" ", "")

    if "," in text and "." not in text:
        text = text.replace(",", ".")

    try:
        return float(text)
    except ValueError:
        return None


def numeric(series: pd.Series) -> pd.Series:
    return series.apply(to_number)


def parse_year_from_filename(path: Path) -> int | None:
    match = re.search(r"_(20\d{2})\d{8}-", path.name)
    if match:
        return int(match.group(1))

    match = re.search(r"(20\d{2})", path.name)
    if match:
        return int(match.group(1))

    return None


def parse_year_from_interval(value: object) -> int | None:
    text = str(value or "").strip()

    years = re.findall(r"\b(20\d{2})\b", text)
    if not years:
        return None

    return int(years[0])


def add_source_year(df: pd.DataFrame, path: Path) -> pd.DataFrame:
    df = df.copy()

    if "Year" in df.columns:
        year_series = numeric(df["Year"]).astype("Int64")
        if year_series.notna().any():
            df["_source_year"] = year_series
            return df

    file_year = parse_year_from_filename(path)
    if file_year is not None:
        df["_source_year"] = file_year
        return df

    if "Time Interval" in df.columns:
        df["_source_year"] = df["Time Interval"].apply(parse_year_from_interval).astype("Int64")
        return df

    df["_source_year"] = pd.NA
    return df


def area_code(area: object) -> str | None:
    text = str(area or "").strip()

    if not text:
        return None

    if "|" in text:
        text = text.split("|")[-1]

    text = text.strip().upper()

    return text or None


def area_to_country(area: object) -> str | None:
    code = area_code(area)

    if not code:
        return None

    if code in AREA_TO_COUNTRY:
        return AREA_TO_COUNTRY[code]

    if code.startswith("SE"):
        return "Sweden"

    return None


def detect_gui_type(df: pd.DataFrame) -> str | None:
    columns = set(df.columns)

    if {"Area", "Actual max [MW]", "Forecast max [MW]"}.issubset(columns):
        return "total_load_yearahead"

    if {"Out Area", "In Area", "Capacity (MW)"}.issubset(columns):
        return "transfer_capacity_yearahead"

    if {"Area", "Production Type", "Installed Capacity (MW)"}.issubset(columns):
        return "installed_capacity_per_type"

    if {"Area", "Energy (MWh)"}.issubset(columns):
        return "water_reservoirs_hydro_storage"

    return None


def read_csv_safely(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="cp1257")


def collect_raw_frames(raw_dir: Path) -> dict[str, list[pd.DataFrame]]:
    frames: dict[str, list[pd.DataFrame]] = {
        "total_load_yearahead": [],
        "transfer_capacity_yearahead": [],
        "installed_capacity_per_type": [],
        "water_reservoirs_hydro_storage": [],
    }

    skip_names = {
        "manual_a2_indicators.csv",
        "manual_a2_indicators_filled.csv",
        "a2_entsoe_gui_metrics_debug.csv",
        "indicator_values_manual_a2.csv",
    }

    for path in sorted(raw_dir.rglob("*.csv")):
        if path.name.lower() in skip_names:
            continue

        try:
            df = read_csv_safely(path)
        except Exception as exc:
            print(f"SKIP unreadable CSV: {path} ({exc})")
            continue

        gui_type = detect_gui_type(df)

        if gui_type is None:
            continue

        df = add_source_year(df, path)
        df["_source_file"] = path.name
        frames[gui_type].append(df)

    return frames


def metric_row(
    *,
    country: str,
    source_year: int,
    metric_id: str,
    value: float,
    source_files: str,
    notes: str,
) -> dict[str, object]:
    return {
        "country": country,
        "source_year": int(source_year),
        "metric_id": metric_id,
        "value": float(value),
        "source_files": source_files,
        "notes": notes,
    }


def extract_total_load_metrics(frames: list[pd.DataFrame]) -> list[dict[str, object]]:
    if not frames:
        return []

    df = pd.concat(frames, ignore_index=True)
    df = df.copy()

    df["country"] = df["Area"].apply(area_to_country)
    df["area_code"] = df["Area"].apply(area_code)
    df["actual_max_mw"] = numeric(df["Actual max [MW]"])
    df["forecast_max_mw"] = numeric(df["Forecast max [MW]"])

    if "Week" in df.columns:
        df["period_key"] = df["Week"].astype(str)
    else:
        df["period_key"] = df["Time Interval"].astype(str)

    valid = df.dropna(subset=["country", "_source_year", "period_key", "actual_max_mw"])

    if valid.empty:
        return []

    dedup_columns = [
        "country",
        "area_code",
        "_source_year",
        "period_key",
        "actual_max_mw",
        "forecast_max_mw",
    ]

    valid = valid.drop_duplicates(subset=dedup_columns)

    weekly_country = (
        valid.groupby(["country", "_source_year", "period_key"], dropna=False)
        .agg(
            actual_max_mw=("actual_max_mw", "sum"),
            forecast_max_mw=("forecast_max_mw", "sum"),
            source_files=("_source_file", lambda x: "; ".join(sorted(set(map(str, x))))),
        )
        .reset_index()
    )

    out: list[dict[str, object]] = []

    for (country, year), group in weekly_country.groupby(["country", "_source_year"]):
        actual_values = group["actual_max_mw"].dropna()

        if actual_values.empty:
            continue

        peak = actual_values.max()

        source_files = "; ".join(sorted(set("; ".join(group["source_files"]).split("; "))))

        out.append(
            metric_row(
                country=country,
                source_year=int(year),
                metric_id="peak_demand_mw",
                value=peak,
                source_files=source_files,
                notes=(
                    "Annual peak demand from ENTSO-E GUI Total Load Week/Month/Year-ahead: "
                    "max of weekly Actual max [MW]. For countries with several bidding zones, "
                    "weekly values are first summed by country."
                ),
            )
        )

        proxy_group = group.dropna(subset=["forecast_max_mw"])

        if not proxy_group.empty and proxy_group["actual_max_mw"].mean() > 0:
            proxy = (
                (proxy_group["actual_max_mw"] - proxy_group["forecast_max_mw"]).abs().mean()
                / proxy_group["actual_max_mw"].mean()
            )

            out.append(
                metric_row(
                    country=country,
                    source_year=int(year),
                    metric_id="weekly_peak_forecast_error_ratio",
                    value=proxy,
                    source_files=source_files,
                    notes=(
                        "A2d proxy from ENTSO-E GUI Total Load Week/Month/Year-ahead: "
                        "mean(abs(Actual max - Forecast max)) / mean(Actual max). "
                        "This is a weekly peak forecast-error proxy, not a full operational balancing-volume indicator."
                    ),
                )
            )

    return out


def extract_transfer_capacity_metrics(
    frames: list[pd.DataFrame],
    capacity_stat: str,
) -> list[dict[str, object]]:
    if not frames:
        return []

    df = pd.concat(frames, ignore_index=True)
    df = df.copy()

    df["out_code"] = df["Out Area"].apply(area_code)
    df["in_code"] = df["In Area"].apply(area_code)
    df["out_country"] = df["Out Area"].apply(area_to_country)
    df["in_country"] = df["In Area"].apply(area_to_country)
    df["country"] = df["in_country"]
    df["capacity_mw"] = numeric(df["Capacity (MW)"])

    valid = df.dropna(subset=["country", "_source_year", "capacity_mw"])
    valid = valid[valid["out_code"] != valid["in_code"]]
    valid = valid[valid["out_country"] != valid["in_country"]]

    if valid.empty:
        return []

    dedup_columns = [
        "_source_year",
        "Month",
        "Out Area",
        "In Area",
        "capacity_mw",
    ]

    valid = valid.drop_duplicates(subset=dedup_columns)

    monthly = (
        valid.groupby(["country", "_source_year", "Month"], dropna=False)
        .agg(
            capacity_mw=("capacity_mw", "sum"),
            source_files=("_source_file", lambda x: "; ".join(sorted(set(map(str, x))))),
        )
        .reset_index()
    )

    out: list[dict[str, object]] = []

    for (country, year), group in monthly.groupby(["country", "_source_year"]):
        values = group["capacity_mw"].dropna()

        if values.empty:
            continue

        if capacity_stat == "min":
            capacity = values.min()
        elif capacity_stat == "max":
            capacity = values.max()
        elif capacity_stat == "mean":
            capacity = values.mean()
        else:
            capacity = values.median()

        source_files = "; ".join(sorted(set("; ".join(group["source_files"]).split("; "))))

        out.append(
            metric_row(
                country=country,
                source_year=int(year),
                metric_id="import_transfer_capacity_mw",
                value=capacity,
                source_files=source_files,
                notes=(
                    "Import transfer capacity from ENTSO-E GUI Forecasted Transfer Capacities Year-ahead. "
                    "Cross-border rows are filtered by Out Area and In Area country. "
                    f"Monthly import capacities are summed by receiving country; annual statistic = {capacity_stat}."
                ),
            )
        )

    return out


def extract_installed_capacity_metrics(
    frames: list[pd.DataFrame],
    include_hydro_reservoir_as_storage: bool,
) -> list[dict[str, object]]:
    if not frames:
        return []

    df = pd.concat(frames, ignore_index=True)
    df = df.copy()

    df["country"] = df["Area"].apply(area_to_country)
    df["production_type_norm"] = df["Production Type"].fillna("").astype(str).str.strip().str.lower()
    df["installed_capacity_mw"] = numeric(df["Installed Capacity (MW)"])

    storage_types = set(STORAGE_POWER_TYPES)

    if include_hydro_reservoir_as_storage:
        storage_types.update(OPTIONAL_STORAGE_TYPES)

    valid = df.dropna(subset=["country", "_source_year", "installed_capacity_mw"])
    valid = valid[valid["production_type_norm"].isin(storage_types)]

    if valid.empty:
        return []

    dedup_columns = [
        "country",
        "_source_year",
        "Area",
        "Production Type",
        "installed_capacity_mw",
    ]

    valid = valid.drop_duplicates(subset=dedup_columns)

    grouped = (
        valid.groupby(["country", "_source_year"], dropna=False)
        .agg(
            storage_power_capacity_mw=("installed_capacity_mw", "sum"),
            production_types=("Production Type", lambda x: "; ".join(sorted(set(map(str, x))))),
            source_files=("_source_file", lambda x: "; ".join(sorted(set(map(str, x))))),
        )
        .reset_index()
    )

    out: list[dict[str, object]] = []

    for _, row in grouped.iterrows():
        capacity = float(row["storage_power_capacity_mw"])

        if capacity <= 0:
            continue

        out.append(
            metric_row(
                country=str(row["country"]),
                source_year=int(row["_source_year"]),
                metric_id="storage_power_capacity_mw",
                value=capacity,
                source_files=str(row["source_files"]),
                notes=(
                    "Storage power capacity from ENTSO-E GUI Installed Capacity per Production Type. "
                    f"Included production types: {row['production_types']}."
                ),
            )
        )

    return out


def extract_water_reservoir_metrics(frames: list[pd.DataFrame]) -> list[dict[str, object]]:
    if not frames:
        return []

    df = pd.concat(frames, ignore_index=True)
    df = df.copy()

    df["country"] = df["Area"].apply(area_to_country)
    df["energy_mwh"] = numeric(df["Energy (MWh)"])

    valid = df.dropna(subset=["country", "_source_year", "energy_mwh"])

    if valid.empty:
        return []

    dedup_columns = [
        "country",
        "_source_year",
        "Week",
        "Area",
        "energy_mwh",
    ]

    valid = valid.drop_duplicates(subset=dedup_columns)

    grouped = (
        valid.groupby(["country", "_source_year"], dropna=False)
        .agg(
            storage_energy_mwh=("energy_mwh", "max"),
            source_files=("_source_file", lambda x: "; ".join(sorted(set(map(str, x))))),
        )
        .reset_index()
    )

    out: list[dict[str, object]] = []

    for _, row in grouped.iterrows():
        out.append(
            metric_row(
                country=str(row["country"]),
                source_year=int(row["_source_year"]),
                metric_id="storage_energy_mwh",
                value=float(row["storage_energy_mwh"]),
                source_files=str(row["source_files"]),
                notes=(
                    "Storage energy from ENTSO-E GUI Water Reservoirs and Hydro Storage Plants: "
                    "max weekly Energy (MWh). Stored for traceability; A2c is not calculated from this metric "
                    "unless a separate energy-based methodology is selected."
                ),
            )
        )

    return out


def collect_metrics(
    raw_dir: Path,
    capacity_stat: str,
    include_hydro_reservoir_as_storage: bool,
) -> pd.DataFrame:
    frames = collect_raw_frames(raw_dir)

    rows: list[dict[str, object]] = []

    rows.extend(extract_total_load_metrics(frames["total_load_yearahead"]))
    rows.extend(extract_transfer_capacity_metrics(frames["transfer_capacity_yearahead"], capacity_stat))
    rows.extend(
        extract_installed_capacity_metrics(
            frames["installed_capacity_per_type"],
            include_hydro_reservoir_as_storage,
        )
    )
    rows.extend(extract_water_reservoir_metrics(frames["water_reservoirs_hydro_storage"]))

    if not rows:
        return pd.DataFrame(
            columns=[
                "country",
                "source_year",
                "metric_id",
                "value",
                "source_files",
                "notes",
            ]
        )

    metrics = pd.DataFrame(rows)

    metrics = metrics.sort_values(
        ["country", "source_year", "metric_id"]
    ).reset_index(drop=True)

    return metrics


def select_metric(
    metrics: pd.DataFrame,
    *,
    country: str,
    metric_id: str,
    target_year: int,
    max_lag_years: int,
) -> pd.Series | None:
    subset = metrics[
        (metrics["country"] == country)
        & (metrics["metric_id"] == metric_id)
        & (metrics["source_year"] <= target_year)
        & ((target_year - metrics["source_year"]) <= max_lag_years)
    ].copy()

    if subset.empty:
        return None

    subset = subset.sort_values(["source_year"])

    return subset.iloc[-1]


def has_existing_value(row: pd.Series) -> bool:
    value = row.get("value")

    if pd.isna(value):
        return False

    text = str(value).strip()

    return text != "" and text.lower() not in {"nan", "none"}


def set_common_source_fields(
    row: pd.Series,
    *,
    source_year: int,
    is_fallback_year: bool,
    notes: str,
) -> pd.Series:
    row["source"] = "ENTSO-E GUI CSV manual raw files"
    row["source_url"] = ""
    row["source_year"] = int(source_year)
    row["is_fallback_year"] = bool(is_fallback_year)
    row["notes"] = notes

    return row


def update_row(
    row: pd.Series,
    metrics: pd.DataFrame,
    max_lag_years: int,
    overwrite_existing: bool,
    zero_missing_storage_power: bool,
) -> pd.Series:
    country = str(row["country"])
    target_year = int(row["year"])
    indicator_id = str(row["indicator_id"])

    if has_existing_value(row) and not overwrite_existing:
        return row

    if indicator_id == A2B_ID:
        peak = select_metric(
            metrics,
            country=country,
            metric_id="peak_demand_mw",
            target_year=target_year,
            max_lag_years=max_lag_years,
        )
        capacity = select_metric(
            metrics,
            country=country,
            metric_id="import_transfer_capacity_mw",
            target_year=target_year,
            max_lag_years=max_lag_years,
        )

        if peak is None or capacity is None:
            return row

        if float(peak["value"]) <= 0:
            return row

        value = float(capacity["value"]) / float(peak["value"])

        row["value"] = value

        source_year = min(int(peak["source_year"]), int(capacity["source_year"]))
        is_fallback = int(peak["source_year"]) != target_year or int(capacity["source_year"]) != target_year

        notes = (
            f"Computed as import_transfer_capacity_mw / peak_demand_mw = "
            f"{float(capacity['value']):.6f} / {float(peak['value']):.6f} = {value:.6f}. "
            f"Capacity source year/files: {int(capacity['source_year'])}; {capacity['source_files']}. "
            f"Peak source year/files: {int(peak['source_year'])}; {peak['source_files']}."
        )

        return set_common_source_fields(
            row,
            source_year=source_year,
            is_fallback_year=is_fallback,
            notes=notes,
        )

    if indicator_id == A2C_ID:
        peak = select_metric(
            metrics,
            country=country,
            metric_id="peak_demand_mw",
            target_year=target_year,
            max_lag_years=max_lag_years,
        )
        storage = select_metric(
            metrics,
            country=country,
            metric_id="storage_power_capacity_mw",
            target_year=target_year,
            max_lag_years=max_lag_years,
        )

        if peak is None:
            return row

        if float(peak["value"]) <= 0:
            return row

        if storage is not None:
            value = float(storage["value"]) / float(peak["value"])

            row["value"] = value

            source_year = min(int(peak["source_year"]), int(storage["source_year"]))
            is_fallback = int(peak["source_year"]) != target_year or int(storage["source_year"]) != target_year

            notes = (
                f"Computed as storage_power_capacity_mw / peak_demand_mw = "
                f"{float(storage['value']):.6f} / {float(peak['value']):.6f} = {value:.6f}. "
                f"Storage source year/files: {int(storage['source_year'])}; {storage['source_files']}. "
                f"Peak source year/files: {int(peak['source_year'])}; {peak['source_files']}."
            )

            return set_common_source_fields(
                row,
                source_year=source_year,
                is_fallback_year=is_fallback,
                notes=notes,
            )

        if zero_missing_storage_power:
            value = 0.0

            row["value"] = value

            is_fallback = int(peak["source_year"]) != target_year

            notes = (
                "A2c set to 0 because no Energy storage or Hydro Pumped Storage "
                "capacity was reported in ENTSO-E GUI Installed Capacity per Production Type "
                "for the selected country/year within the allowed lag window. "
                f"Peak demand exists and was used only to verify target-year denominator availability: "
                f"peak_demand_mw = {float(peak['value']):.6f}. "
                f"Peak source year/files: {int(peak['source_year'])}; {peak['source_files']}."
            )

            return set_common_source_fields(
                row,
                source_year=int(peak["source_year"]),
                is_fallback_year=is_fallback,
                notes=notes,
            )

        return row

    if indicator_id == A2D_ID:
        proxy = select_metric(
            metrics,
            country=country,
            metric_id="weekly_peak_forecast_error_ratio",
            target_year=target_year,
            max_lag_years=max_lag_years,
        )

        if proxy is None:
            return row

        value = float(proxy["value"])

        row["value"] = value

        is_fallback = int(proxy["source_year"]) != target_year

        notes = (
            f"{proxy['notes']} "
            f"Value = {value:.6f}. "
            f"Source year/files: {int(proxy['source_year'])}; {proxy['source_files']}."
        )

        return set_common_source_fields(
            row,
            source_year=int(proxy["source_year"]),
            is_fallback_year=is_fallback,
            notes=notes,
        )

    return row


def fill_template(
    *,
    template_path: Path,
    metrics: pd.DataFrame,
    output_path: Path,
    max_lag_years: int,
    overwrite_existing: bool,
    zero_missing_storage_power: bool,
) -> pd.DataFrame:
    if not template_path.exists():
        raise FileNotFoundError(f"Template not found: {template_path}")

    template = pd.read_csv(template_path, encoding="utf-8-sig")

    for column in STANDARD_A2_COLUMNS:
        if column not in template.columns:
            template[column] = ""

    template = template[STANDARD_A2_COLUMNS].copy()

    template["year"] = pd.to_numeric(template["year"], errors="coerce").astype("Int64")
    template["value"] = pd.to_numeric(template["value"], errors="coerce")

    filled = template.apply(
        lambda row: update_row(
            row=row,
            metrics=metrics,
            max_lag_years=max_lag_years,
            overwrite_existing=overwrite_existing,
            zero_missing_storage_power=zero_missing_storage_power,
        ),
        axis=1,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    filled.to_csv(output_path, index=False, encoding="utf-8")

    return filled


def print_metrics_summary(metrics: pd.DataFrame) -> None:
    print("Extracted ENTSO-E GUI metrics")
    print("-----------------------------")

    if metrics.empty:
        print("No supported ENTSO-E GUI metrics found.")
        return

    summary = metrics[
        [
            "country",
            "source_year",
            "metric_id",
            "value",
            "source_files",
        ]
    ].sort_values(["country", "source_year", "metric_id"])

    print(summary.to_string(index=False))


def print_filled_summary(filled: pd.DataFrame) -> None:
    print()
    print("Filled A2 rows")
    print("--------------")

    filled_rows = filled[
        filled["indicator_id"].isin([A2B_ID, A2C_ID, A2D_ID])
        & filled["value"].notna()
    ].copy()

    if filled_rows.empty:
        print("No A2 rows filled.")
        return

    print(
        filled_rows[
            [
                "country",
                "year",
                "indicator_id",
                "value",
                "source_year",
                "is_fallback_year",
            ]
        ]
        .sort_values(["country", "year", "indicator_id"])
        .to_string(index=False)
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fill manual A2 indicators from ENTSO-E GUI CSV exports."
    )

    parser.add_argument(
        "--template-path",
        default="data/manual/manual_a2_indicators.csv",
        help="Path to base manual A2 template.",
    )
    parser.add_argument(
        "--raw-dir",
        default="data/manual/entsoe_gui",
        help="Directory with raw ENTSO-E GUI CSV files.",
    )
    parser.add_argument(
        "--output-path",
        default="data/manual/manual_a2_indicators_filled.csv",
        help="Output filled manual A2 CSV.",
    )
    parser.add_argument(
        "--metrics-output-path",
        default="data/manual/a2_entsoe_gui_metrics_debug.csv",
        help="Debug output with extracted intermediate metrics.",
    )
    parser.add_argument(
        "--max-lag-years",
        type=int,
        default=0,
        help="Allowed fallback lag in years. 0 means exact target year only.",
    )
    parser.add_argument(
        "--capacity-stat",
        choices=["median", "mean", "min", "max"],
        default="median",
        help="Annual statistic for monthly import transfer capacity.",
    )
    parser.add_argument(
        "--include-hydro-reservoir-as-storage",
        action="store_true",
        help="Also count Hydro Water Reservoir as storage power capacity. Use carefully.",
    )
    parser.add_argument(
        "--overwrite-existing",
        action="store_true",
        help="Overwrite already filled values in template.",
    )

    parser.add_argument(
        "--disable-zero-missing-storage-power",
        action="store_true",
        help=(
            "Do not automatically set A2c to 0 when no Energy storage or Hydro Pumped Storage "
            "capacity is reported but peak demand is available."
        ),
    )

    args = parser.parse_args()

    template_path = Path(args.template_path)
    raw_dir = Path(args.raw_dir)
    output_path = Path(args.output_path)
    metrics_output_path = Path(args.metrics_output_path)

    if not raw_dir.exists():
        raise FileNotFoundError(f"Raw ENTSO-E GUI directory not found: {raw_dir}")

    metrics = collect_metrics(
        raw_dir=raw_dir,
        capacity_stat=args.capacity_stat,
        include_hydro_reservoir_as_storage=args.include_hydro_reservoir_as_storage,
    )

    metrics_output_path.parent.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(metrics_output_path, index=False, encoding="utf-8")

    filled = fill_template(
        template_path=template_path,
        metrics=metrics,
        output_path=output_path,
        max_lag_years=args.max_lag_years,
        overwrite_existing=args.overwrite_existing,
        zero_missing_storage_power=not args.disable_zero_missing_storage_power,
    )

    print("Manual A2 template filled from ENTSO-E GUI CSV files")
    print("====================================================")
    print(f"Template path:       {template_path}")
    print(f"Raw directory:       {raw_dir}")
    print(f"Output path:         {output_path}")
    print(f"Metrics debug path:  {metrics_output_path}")
    print(f"Max lag years:       {args.max_lag_years}")
    print(f"Capacity statistic:  {args.capacity_stat}")
    print(f"Overwrite existing:  {args.overwrite_existing}")
    print(f"Hydro reservoir as storage: {args.include_hydro_reservoir_as_storage}")
    print(f"Zero missing storage power: {not args.disable_zero_missing_storage_power}")
    print()

    print_metrics_summary(metrics)
    print_filled_summary(filled)


if __name__ == "__main__":
    main()