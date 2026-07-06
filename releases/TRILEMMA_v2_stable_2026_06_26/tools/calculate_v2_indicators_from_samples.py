from pathlib import Path
import pandas as pd
import numpy as np


SAMPLES_DIR = Path("data/raw/entsoe/samples")
OUTPUT_DIR = Path("data/processed/v2")
OUTPUT_PATH = OUTPUT_DIR / "v2_sample_indicators.csv"


TIME_COLUMNS = [
    "MTU (CET/CEST)",
    "MTU",
    "Time Interval",
    "ISP (CET/CEST)",
]


def detect_data_type(filename: str) -> str:
    name = filename.upper()

    if "ENERGY_PRICES" in name and "BALANCING" not in name:
        return "energy_prices"
    if "TOTAL_LOAD_DAYAHEAD" in name:
        return "total_load"

    return "other"


def find_time_column(df: pd.DataFrame) -> str | None:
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


def clean_area(value):
    if pd.isna(value):
        return None

    text = str(value).strip()

    if "|" in text:
        return text.split("|", 1)[1]

    return text


def to_number(series: pd.Series) -> pd.Series:
    return (
        series.astype(str)
        .str.strip()
        .str.replace(",", ".", regex=False)
        .replace({"n/e": np.nan, "N/A": np.nan, "": np.nan, " ": np.nan})
        .pipe(pd.to_numeric, errors="coerce")
    )


def load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(
        path,
        na_values=["n/e", "N/A", "", " "],
        keep_default_na=True,
    )


def extract_energy_prices() -> pd.DataFrame:
    rows = []

    for path in sorted(SAMPLES_DIR.glob("*.csv")):
        if detect_data_type(path.name) != "energy_prices":
            continue

        df = load_csv(path)

        time_col = find_time_column(df)
        if time_col is None:
            continue

        if "Area" not in df.columns:
            continue

        price_col_candidates = [
            "Day-ahead Price (EUR/MWh)",
            "Price (EUR/MWh)",
            "Day Ahead Price (EUR/MWh)",
        ]

        price_col = next((col for col in price_col_candidates if col in df.columns), None)

        if price_col is None:
            numeric_cols = [
                col for col in df.columns
                if pd.to_numeric(df[col], errors="coerce").notna().sum() > 0
            ]
            if not numeric_cols:
                continue
            price_col = numeric_cols[-1]

        tmp = pd.DataFrame({
            "timestamp": df[time_col].apply(parse_interval_start),
            "country": df["Area"].map(clean_area),
            "price_eur_mwh": to_number(df[price_col]),
            "source_file": path.name,
        })

        rows.append(tmp)

    if not rows:
        raise RuntimeError("No energy price sample files found.")

    prices = pd.concat(rows, ignore_index=True)
    prices = prices.dropna(subset=["timestamp", "country", "price_eur_mwh"])
    prices = prices.sort_values(["country", "timestamp"])

    return prices


def extract_total_load() -> pd.DataFrame:
    rows = []

    for path in sorted(SAMPLES_DIR.glob("*.csv")):
        if detect_data_type(path.name) != "total_load":
            continue

        df = load_csv(path)

        time_col = find_time_column(df)
        if time_col is None:
            continue

        if "Area" not in df.columns:
            continue

        load_col_candidates = [
            "Actual Total Load (MW)",
            "Actual Load (MW)",
            "Total Load (MW)",
        ]

        load_col = next((col for col in load_col_candidates if col in df.columns), None)

        if load_col is None:
            numeric_cols = [
                col for col in df.columns
                if pd.to_numeric(df[col], errors="coerce").notna().sum() > 0
            ]
            if not numeric_cols:
                continue
            load_col = numeric_cols[-1]

        tmp = pd.DataFrame({
            "timestamp": df[time_col].apply(parse_interval_start),
            "country": df["Area"].map(clean_area),
            "load_mw": to_number(df[load_col]),
            "source_file": path.name,
        })

        rows.append(tmp)

    if not rows:
        raise RuntimeError("No total load sample files found.")

    load = pd.concat(rows, ignore_index=True)
    load = load.dropna(subset=["timestamp", "country", "load_mw"])
    load = load.sort_values(["country", "timestamp"])

    return load


def calculate_price_volatility(prices_lv: pd.DataFrame) -> float:
    mean_price = prices_lv["price_eur_mwh"].mean()
    std_price = prices_lv["price_eur_mwh"].std(ddof=0)

    if mean_price == 0 or pd.isna(mean_price):
        return np.nan

    return std_price / mean_price


def calculate_peak_load_pressure(load_lv: pd.DataFrame) -> float:
    mean_load = load_lv["load_mw"].mean()
    peak_load = load_lv["load_mw"].max()

    if mean_load == 0 or pd.isna(mean_load):
        return np.nan

    return peak_load / mean_load


def calculate_price_spread(prices: pd.DataFrame) -> float:
    pivot = prices.pivot_table(
        index="timestamp",
        columns="country",
        values="price_eur_mwh",
        aggfunc="mean",
    )

    required = {"LV", "EE", "LT"}
    missing = required - set(pivot.columns)

    if missing:
        raise RuntimeError(f"Missing price areas for price spread: {sorted(missing)}")

    pivot["neighbour_avg"] = pivot[["EE", "LT"]].mean(axis=1)
    pivot["spread"] = (pivot["LV"] - pivot["neighbour_avg"]).abs()

    return pivot["spread"].mean()


def calculate_flexibility_gap(prices_lv: pd.DataFrame, load_lv: pd.DataFrame) -> float:
    merged = pd.merge(
        load_lv[["timestamp", "load_mw"]],
        prices_lv[["timestamp", "price_eur_mwh"]],
        on="timestamp",
        how="inner",
    )

    if merged.empty:
        return np.nan

    load_threshold = merged["load_mw"].quantile(0.90)
    price_threshold = merged["price_eur_mwh"].quantile(0.75)

    high_load_high_price = (
        (merged["load_mw"] >= load_threshold)
        & (merged["price_eur_mwh"] >= price_threshold)
    )

    return high_load_high_price.mean()


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    prices = extract_energy_prices()
    load = extract_total_load()

    prices.to_csv(OUTPUT_DIR / "standardized_sample_energy_prices.csv", index=False, encoding="utf-8-sig")
    load.to_csv(OUTPUT_DIR / "standardized_sample_total_load.csv", index=False, encoding="utf-8-sig")

    prices_lv = prices[prices["country"] == "LV"].copy()
    load_lv = load[load["country"] == "LV"].copy()

    if prices_lv.empty:
        raise RuntimeError("No LV energy price data found in samples.")

    if load_lv.empty:
        raise RuntimeError("No LV actual total load data found in samples.")

    indicators = [
        {
            "country": "Latvia",
            "year": 2025,
            "indicator_id": "B3e_energy_price_volatility",
            "value": calculate_price_volatility(prices_lv),
            "source": "ENTSO-E Transparency Platform sample CSV",
            "source_year": 2025,
            "calculation_status": "sample_test_only",
        },
        {
            "country": "Latvia",
            "year": 2025,
            "indicator_id": "A2e_peak_load_pressure",
            "value": calculate_peak_load_pressure(load_lv),
            "source": "ENTSO-E Transparency Platform sample CSV",
            "source_year": 2025,
            "calculation_status": "sample_test_only",
        },
        {
            "country": "Latvia",
            "year": 2025,
            "indicator_id": "A2f_grid_congestion_price_spread",
            "value": calculate_price_spread(prices),
            "source": "ENTSO-E Transparency Platform sample CSV",
            "source_year": 2025,
            "calculation_status": "sample_test_only",
        },
        {
            "country": "Latvia",
            "year": 2025,
            "indicator_id": "A2g_demand_side_flexibility_gap",
            "value": calculate_flexibility_gap(prices_lv, load_lv),
            "source": "ENTSO-E Transparency Platform sample CSV",
            "source_year": 2025,
            "calculation_status": "sample_test_only",
        },
    ]

    result = pd.DataFrame(indicators)
    result.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")

    print("TRILEMMA v2 sample indicators calculated")
    print("========================================")
    print(f"Energy price rows: {len(prices)}")
    print(f"Total load rows:   {len(load)}")
    print(f"Output path:       {OUTPUT_PATH}")
    print()
    print(result.to_string(index=False))


if __name__ == "__main__":
    main()