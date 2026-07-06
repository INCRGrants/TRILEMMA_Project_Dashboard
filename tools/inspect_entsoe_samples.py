from pathlib import Path
import pandas as pd


SAMPLES_DIR = Path("data/raw/entsoe/samples")
OUTPUT_PATH = Path("data/processed/entsoe_sample_inventory.csv")


TIME_COLUMNS = [
    "MTU (CET/CEST)",
    "MTU",
    "Time Interval",
    "ISP (CET/CEST)",
]


def detect_data_type(filename: str) -> str:
    name = filename.upper()

    if "ENERGY_PRICES" in name and "BALANCING" not in name:
        return "energy_prices_tr_12_1_d"
    if "TOTAL_LOAD_DAYAHEAD" in name:
        return "total_load_tr_6_1_ab"
    if "NET_CROSS_BORDER_PHYSICAL_FLOWS" in name:
        return "cross_border_physical_flows_tr_12_1_g"
    if "SCHEDULED_EXCHANGE" in name:
        return "scheduled_exchange_tr_12_1_f"
    if "TOTAL_NOMINATED_CAPACITY" in name:
        return "total_nominated_capacity_tr_12_1_b"
    if "FORECASTED_TRANSFER_CAPACITIES" in name:
        return "forecasted_transfer_capacities_tr_11_1"
    if "AGGREGATED_GENERATION_PER_TYPE" in name:
        return "generation_per_type_tr_16_1_bc"
    if "WIND_SOLAR_GENERATION_FORECAST" in name:
        return "wind_solar_forecast_tr_14_1_d"
    if "WATER_RESERVOIRS" in name:
        return "water_reservoirs_tr_16_1_d"
    if "BALANCING_ENERGY_PRICES" in name:
        return "balancing_energy_prices_tr_17_1_f"
    if "BALANCING_AFRR" in name:
        return "afrr_cbmp_prices"

    return "unknown"


def clean_area(value):
    if pd.isna(value):
        return None
    value = str(value).strip()
    if "|" in value:
        return value.split("|", 1)[1]
    return value


def find_time_column(df: pd.DataFrame):
    for col in TIME_COLUMNS:
        if col in df.columns:
            return col
    return None


def parse_interval_start(value):
    if pd.isna(value):
        return pd.NaT

    text = str(value).strip()
    if " - " in text:
        text = text.split(" - ", 1)[0].strip()

    return pd.to_datetime(text, dayfirst=True, errors="coerce")


def estimate_resolution_minutes(times: pd.Series):
    times = times.dropna().sort_values().drop_duplicates()
    if len(times) < 2:
        return None

    delta = times.iloc[1] - times.iloc[0]
    return int(delta.total_seconds() / 60)


def inspect_file(path: Path) -> dict:
    try:
        df = pd.read_csv(
            path,
            na_values=["n/e", "N/A", "", " "],
            keep_default_na=True,
        )
    except Exception as exc:
        return {
            "file_name": path.name,
            "data_type": detect_data_type(path.name),
            "read_status": f"ERROR: {exc}",
        }

    time_col = find_time_column(df)

    if time_col:
        start_times = df[time_col].apply(parse_interval_start)
        min_time = start_times.min()
        max_time = start_times.max()
        resolution_minutes = estimate_resolution_minutes(start_times)
    else:
        min_time = pd.NaT
        max_time = pd.NaT
        resolution_minutes = None

    area_values = set()

    for col in ["Area", "Out Area", "In Area"]:
        if col in df.columns:
            values = df[col].dropna().map(clean_area).dropna().unique().tolist()
            area_values.update(values)

    numeric_like_columns = []
    for col in df.columns:
        if col == time_col:
            continue
        converted = pd.to_numeric(df[col], errors="coerce")
        if converted.notna().sum() > 0:
            numeric_like_columns.append(col)

    return {
        "file_name": path.name,
        "data_type": detect_data_type(path.name),
        "read_status": "OK",
        "rows": len(df),
        "columns_count": len(df.columns),
        "time_column": time_col,
        "period_start": min_time,
        "period_end": max_time,
        "resolution_minutes": resolution_minutes,
        "areas": ";".join(sorted(area_values)),
        "columns": " | ".join(df.columns),
        "numeric_like_columns": " | ".join(numeric_like_columns),
    }


def main():
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    files = sorted(SAMPLES_DIR.glob("*.csv"))

    if not files:
        raise FileNotFoundError(f"No CSV files found in {SAMPLES_DIR}")

    rows = [inspect_file(path) for path in files]
    inventory = pd.DataFrame(rows)
    inventory.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")

    print("ENTSO-E sample inventory created")
    print("================================")
    print(f"Input folder: {SAMPLES_DIR}")
    print(f"Files found:   {len(files)}")
    print(f"Output path:  {OUTPUT_PATH}")
    print()
    print(inventory[["file_name", "data_type", "rows", "areas", "resolution_minutes"]].to_string(index=False))


if __name__ == "__main__":
    main()