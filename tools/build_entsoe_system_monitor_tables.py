from pathlib import Path
import argparse
import numpy as np
import pandas as pd


PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]

COUNTRY_MAP = {
    "LV": "Latvia",
    "EE": "Estonia",
    "LT": "Lithuania",
    "Latvia": "Latvia",
    "Estonia": "Estonia",
    "Lithuania": "Lithuania",
}

PRICE_HIGH_THRESHOLD_EUR_MWH = 150.0
PRICE_EXTREME_THRESHOLD_EUR_MWH = 300.0


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    return pd.read_csv(path)


def find_column(df: pd.DataFrame, candidates: list[str], contains_any: list[str] | None = None) -> str:
    lower_to_original = {column.lower(): column for column in df.columns}

    for candidate in candidates:
        if candidate.lower() in lower_to_original:
            return lower_to_original[candidate.lower()]

    if contains_any:
        for column in df.columns:
            lower = column.lower()
            if any(pattern.lower() in lower for pattern in contains_any):
                return column

    raise ValueError(
        "Could not detect required column.\n"
        f"Candidates: {candidates}\n"
        f"Contains any: {contains_any}\n"
        f"Available columns: {df.columns.tolist()}"
    )


def standardize_entsoe_table(
    df: pd.DataFrame,
    value_type: str,
) -> pd.DataFrame:
    country_column = find_column(
        df,
        candidates=[
            "country",
            "country_code",
            "country_name",
            "bidding_zone",
            "area",
            "zone",
        ],
        contains_any=["country", "zone", "area"],
    )

    timestamp_column = find_column(
        df,
        candidates=[
            "timestamp",
            "datetime",
            "time",
            "date_time",
            "period_start",
            "periodStart",
            "start_time",
            "utc_time",
        ],
        contains_any=["timestamp", "datetime", "period", "time"],
    )

    if value_type == "price":
        value_column = find_column(
            df,
            candidates=[
                "price",
                "price_eur_mwh",
                "eur_mwh",
                "value",
                "day_ahead_price",
                "day_ahead_price_eur_mwh",
            ],
            contains_any=["price", "eur", "value"],
        )
    elif value_type == "load":
        value_column = find_column(
            df,
            candidates=[
                "load",
                "load_mw",
                "actual_load",
                "actual_load_mw",
                "total_load",
                "total_load_mw",
                "value",
            ],
            contains_any=["load", "mw", "value"],
        )
    else:
        raise ValueError(f"Unsupported value_type: {value_type}")

    output = df[[country_column, timestamp_column, value_column]].copy()

    output = output.rename(
        columns={
            country_column: "country_raw",
            timestamp_column: "timestamp",
            value_column: "value",
        }
    )

    output["country"] = output["country_raw"].map(COUNTRY_MAP).fillna(output["country_raw"])
    output["timestamp"] = pd.to_datetime(output["timestamp"], errors="coerce")
    output["value"] = pd.to_numeric(output["value"], errors="coerce")

    output = output[
        output["country"].isin(PRIMARY_COUNTRIES)
        & output["timestamp"].notna()
        & output["value"].notna()
    ].copy()

    output["year"] = output["timestamp"].dt.year
    output["month"] = output["timestamp"].dt.month
    output["date"] = output["timestamp"].dt.date

    return output.sort_values(["country", "timestamp"]).reset_index(drop=True)

def filter_year_range(
    df: pd.DataFrame,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    output = df[
        (df["year"] >= start_year)
        & (df["year"] <= end_year)
    ].copy()

    return output.reset_index(drop=True)

def infer_interval_hours(df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()
    data["interval_hours"] = np.nan

    for country, group in data.groupby("country"):
        group = group.sort_values("timestamp").copy()

        diffs = group["timestamp"].diff().dt.total_seconds().div(3600)
        diffs = diffs[(diffs > 0) & (diffs <= 24)]

        if diffs.empty:
            interval = 1.0
        else:
            interval = float(diffs.median())

        if interval <= 0 or interval > 24:
            interval = 1.0

        data.loc[data["country"] == country, "interval_hours"] = interval

    data["interval_hours"] = data["interval_hours"].fillna(1.0)

    return data


def build_price_daily(price_df: pd.DataFrame) -> pd.DataFrame:
    grouped = price_df.groupby(["country", "year", "month", "date"], as_index=False)

    output = grouped.agg(
        observations=("value", "count"),
        average_price_eur_mwh=("value", "mean"),
        median_price_eur_mwh=("value", "median"),
        min_price_eur_mwh=("value", "min"),
        max_price_eur_mwh=("value", "max"),
        price_volatility_std=("value", "std"),
    )

    flags = price_df.copy()
    flags["negative_price_hour"] = flags["value"] < 0
    flags["high_price_hour"] = flags["value"] >= PRICE_HIGH_THRESHOLD_EUR_MWH
    flags["extreme_price_hour"] = flags["value"] >= PRICE_EXTREME_THRESHOLD_EUR_MWH

    flag_output = (
        flags.groupby(["country", "year", "month", "date"], as_index=False)
        .agg(
            negative_price_hours=("negative_price_hour", "sum"),
            high_price_hours=("high_price_hour", "sum"),
            extreme_price_hours=("extreme_price_hour", "sum"),
        )
    )

    return output.merge(
        flag_output,
        on=["country", "year", "month", "date"],
        how="left",
    )


def build_price_monthly(price_df: pd.DataFrame) -> pd.DataFrame:
    flags = price_df.copy()
    flags["negative_price_hour"] = flags["value"] < 0
    flags["high_price_hour"] = flags["value"] >= PRICE_HIGH_THRESHOLD_EUR_MWH
    flags["extreme_price_hour"] = flags["value"] >= PRICE_EXTREME_THRESHOLD_EUR_MWH

    output = (
        flags.groupby(["country", "year", "month"], as_index=False)
        .agg(
            observations=("value", "count"),
            average_price_eur_mwh=("value", "mean"),
            median_price_eur_mwh=("value", "median"),
            min_price_eur_mwh=("value", "min"),
            max_price_eur_mwh=("value", "max"),
            price_volatility_std=("value", "std"),
            negative_price_hours=("negative_price_hour", "sum"),
            high_price_hours=("high_price_hour", "sum"),
            extreme_price_hours=("extreme_price_hour", "sum"),
        )
    )

    return output


def build_price_yearly(price_df: pd.DataFrame) -> pd.DataFrame:
    flags = price_df.copy()
    flags["negative_price_hour"] = flags["value"] < 0
    flags["high_price_hour"] = flags["value"] >= PRICE_HIGH_THRESHOLD_EUR_MWH
    flags["extreme_price_hour"] = flags["value"] >= PRICE_EXTREME_THRESHOLD_EUR_MWH

    output = (
        flags.groupby(["country", "year"], as_index=False)
        .agg(
            observations=("value", "count"),
            average_price_eur_mwh=("value", "mean"),
            median_price_eur_mwh=("value", "median"),
            min_price_eur_mwh=("value", "min"),
            max_price_eur_mwh=("value", "max"),
            p95_price_eur_mwh=("value", lambda s: s.quantile(0.95)),
            price_volatility_std=("value", "std"),
            negative_price_hours=("negative_price_hour", "sum"),
            high_price_hours=("high_price_hour", "sum"),
            extreme_price_hours=("extreme_price_hour", "sum"),
        )
    )

    yearly_spread = (
        output.groupby("year", as_index=False)
        .agg(
            baltic_average_price_eur_mwh=("average_price_eur_mwh", "mean"),
            baltic_min_average_price_eur_mwh=("average_price_eur_mwh", "min"),
            baltic_max_average_price_eur_mwh=("average_price_eur_mwh", "max"),
        )
    )

    yearly_spread["baltic_average_price_spread_eur_mwh"] = (
        yearly_spread["baltic_max_average_price_eur_mwh"]
        - yearly_spread["baltic_min_average_price_eur_mwh"]
    )

    return output.merge(yearly_spread, on="year", how="left")


def build_load_daily(load_df: pd.DataFrame) -> pd.DataFrame:
    data = infer_interval_hours(load_df)
    data["energy_mwh"] = data["value"] * data["interval_hours"]

    output = (
        data.groupby(["country", "year", "month", "date"], as_index=False)
        .agg(
            observations=("value", "count"),
            average_load_mw=("value", "mean"),
            min_load_mw=("value", "min"),
            peak_load_mw=("value", "max"),
            load_volatility_std=("value", "std"),
            total_energy_mwh=("energy_mwh", "sum"),
        )
    )

    output["peak_to_average_ratio"] = (
        output["peak_load_mw"] / output["average_load_mw"]
    )

    return output


def build_load_monthly(load_df: pd.DataFrame) -> pd.DataFrame:
    data = infer_interval_hours(load_df)
    data["energy_mwh"] = data["value"] * data["interval_hours"]

    output = (
        data.groupby(["country", "year", "month"], as_index=False)
        .agg(
            observations=("value", "count"),
            average_load_mw=("value", "mean"),
            min_load_mw=("value", "min"),
            peak_load_mw=("value", "max"),
            p95_load_mw=("value", lambda s: s.quantile(0.95)),
            load_volatility_std=("value", "std"),
            total_energy_mwh=("energy_mwh", "sum"),
        )
    )

    output["total_energy_gwh"] = output["total_energy_mwh"] / 1000
    output["peak_to_average_ratio"] = (
        output["peak_load_mw"] / output["average_load_mw"]
    )
    output["load_factor"] = (
        output["average_load_mw"] / output["peak_load_mw"]
    )

    return output


def build_load_yearly(load_df: pd.DataFrame) -> pd.DataFrame:
    data = infer_interval_hours(load_df)
    data["energy_mwh"] = data["value"] * data["interval_hours"]

    output = (
        data.groupby(["country", "year"], as_index=False)
        .agg(
            observations=("value", "count"),
            average_load_mw=("value", "mean"),
            min_load_mw=("value", "min"),
            peak_load_mw=("value", "max"),
            p95_load_mw=("value", lambda s: s.quantile(0.95)),
            load_volatility_std=("value", "std"),
            total_energy_mwh=("energy_mwh", "sum"),
        )
    )

    output["total_energy_gwh"] = output["total_energy_mwh"] / 1000
    output["peak_to_average_ratio"] = (
        output["peak_load_mw"] / output["average_load_mw"]
    )
    output["load_factor"] = (
        output["average_load_mw"] / output["peak_load_mw"]
    )

    return output


def build_load_duration_curve(load_df: pd.DataFrame) -> pd.DataFrame:
    rows = []

    for (country, year), group in load_df.groupby(["country", "year"]):
        values = group["value"].dropna().sort_values(ascending=False).to_numpy()

        if len(values) == 0:
            continue

        for exceedance_pct in range(0, 101):
            quantile = 1 - exceedance_pct / 100
            load_value = float(np.quantile(values, quantile))

            rows.append(
                {
                    "country": country,
                    "year": int(year),
                    "exceedance_pct": exceedance_pct,
                    "load_mw": load_value,
                }
            )

    return pd.DataFrame(rows)


def build_system_metrics_yearly(
    price_yearly: pd.DataFrame,
    load_yearly: pd.DataFrame,
) -> pd.DataFrame:
    price_columns = [
        "country",
        "year",
        "average_price_eur_mwh",
        "median_price_eur_mwh",
        "min_price_eur_mwh",
        "max_price_eur_mwh",
        "p95_price_eur_mwh",
        "price_volatility_std",
        "negative_price_hours",
        "high_price_hours",
        "extreme_price_hours",
        "baltic_average_price_spread_eur_mwh",
    ]

    load_columns = [
        "country",
        "year",
        "average_load_mw",
        "min_load_mw",
        "peak_load_mw",
        "p95_load_mw",
        "load_volatility_std",
        "total_energy_gwh",
        "peak_to_average_ratio",
        "load_factor",
    ]

    output = price_yearly[price_columns].merge(
        load_yearly[load_columns],
        on=["country", "year"],
        how="outer",
    )

    output["system_pressure_proxy"] = output["peak_to_average_ratio"]
    output["price_stress_proxy"] = output["price_volatility_std"]
    output["flexibility_gap_proxy"] = (
        output["p95_load_mw"] / output["average_load_mw"]
    )

    return output.sort_values(["year", "country"])


def write_output(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")


def build_entsoe_monitor_tables(
    price_path: Path,
    load_path: Path,
    output_dir: Path,
    start_year: int,
    end_year: int,
) -> None:
    raw_price = read_csv(price_path)
    raw_load = read_csv(load_path)

    price_df = standardize_entsoe_table(raw_price, value_type="price")
    load_df = standardize_entsoe_table(raw_load, value_type="load")

    price_df = filter_year_range(
        df=price_df,
        start_year=start_year,
        end_year=end_year,
    )

    load_df = filter_year_range(
        df=load_df,
        start_year=start_year,
        end_year=end_year,
    )

    price_daily = build_price_daily(price_df)
    price_monthly = build_price_monthly(price_df)
    price_yearly = build_price_yearly(price_df)

    load_daily = build_load_daily(load_df)
    load_monthly = build_load_monthly(load_df)
    load_yearly = build_load_yearly(load_df)

    load_duration_curve = build_load_duration_curve(load_df)

    system_metrics_yearly = build_system_metrics_yearly(
        price_yearly=price_yearly,
        load_yearly=load_yearly,
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    outputs = {
        "entsoe_price_daily.csv": price_daily,
        "entsoe_price_monthly.csv": price_monthly,
        "entsoe_price_yearly.csv": price_yearly,
        "entsoe_load_daily.csv": load_daily,
        "entsoe_load_monthly.csv": load_monthly,
        "entsoe_load_yearly.csv": load_yearly,
        "entsoe_system_metrics_yearly.csv": system_metrics_yearly,
        "entsoe_load_duration_curve.csv": load_duration_curve,
    }

    for filename, df in outputs.items():
        write_output(df, output_dir / filename)

    print("ENTSO-E system monitor tables created")
    print("=====================================")
    print(f"Price input: {price_path}")
    print(f"Load input:  {load_path}")
    print(f"Output dir:  {output_dir}")
    print()
    print("Standardized input coverage")
    print("---------------------------")
    print(f"Price rows: {len(price_df)}")
    print(f"Load rows:  {len(load_df)}")
    print(f"Countries in price data: {sorted(price_df['country'].unique().tolist())}")
    print(f"Countries in load data:  {sorted(load_df['country'].unique().tolist())}")
    print(f"Price years: {sorted(price_df['year'].unique().tolist())}")
    print(f"Load years:  {sorted(load_df['year'].unique().tolist())}")
    print()
    print("Output files")
    print("------------")

    for filename, df in outputs.items():
        print(f"- {output_dir / filename} | rows={len(df)}")


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--price-path",
        default="data/processed/v2/standardized_entsoe_energy_prices_2020_2025.csv",
    )

    parser.add_argument(
        "--load-path",
        default="data/processed/v2/standardized_entsoe_total_load_2020_2025.csv",
    )

    parser.add_argument(
        "--output-dir",
        default="data/processed/dashboard_ready",
    )

    parser.add_argument(
        "--start-year",
        type=int,
        default=2020,
    )

    parser.add_argument(
        "--end-year",
        type=int,
        default=2025,
    )

    args = parser.parse_args()

    build_entsoe_monitor_tables(
        price_path=Path(args.price_path),
        load_path=Path(args.load_path),
        output_dir=Path(args.output_dir),
        start_year=args.start_year,
        end_year=args.end_year,
    )


if __name__ == "__main__":
    main()