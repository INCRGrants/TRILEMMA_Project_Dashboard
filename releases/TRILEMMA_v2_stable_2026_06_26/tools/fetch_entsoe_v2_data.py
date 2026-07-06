from pathlib import Path
import argparse
import os
import time

import pandas as pd


def require_entsoe_client():
    try:
        from entsoe import EntsoePandasClient
    except ImportError as exc:
        raise ImportError(
            "Package 'entsoe-py' is not installed. Run: pip install entsoe-py"
        ) from exc

    return EntsoePandasClient


def ensure_series(data, value_name: str) -> pd.Series:
    """
    entsoe-py can return either Series or DataFrame depending on endpoint/version.
    This function converts it to a single numeric Series.
    """
    if isinstance(data, pd.Series):
        series = data.copy()
        series.name = value_name
        return series

    if isinstance(data, pd.DataFrame):
        preferred_columns = [
            value_name,
            "Actual Load",
            "Actual Total Load",
            "Load",
            "price",
            "Price",
        ]

        for col in preferred_columns:
            if col in data.columns:
                series = data[col].copy()
                series.name = value_name
                return series

        numeric_cols = [
            col for col in data.columns
            if pd.to_numeric(data[col], errors="coerce").notna().sum() > 0
        ]

        if not numeric_cols:
            raise ValueError(f"No numeric column found in returned DataFrame: {data.columns.tolist()}")

        series = data[numeric_cols[0]].copy()
        series.name = value_name
        return series

    raise TypeError(f"Unsupported ENTSO-E response type: {type(data)}")


def normalize_timestamp_index(series: pd.Series) -> pd.Series:
    series = series.copy()

    if not isinstance(series.index, pd.DatetimeIndex):
        series.index = pd.to_datetime(series.index, errors="coerce")

    series = series[series.index.notna()]

    # Saglabājam market-time loģiku kā naive timestamp, lai gada grupēšana strādā paredzami.
    if series.index.tz is not None:
        series.index = series.index.tz_convert("Europe/Brussels").tz_localize(None)

    series = pd.to_numeric(series, errors="coerce")
    series = series.dropna()

    return series.sort_index()


def fetch_day_ahead_prices(client, country_code: str, year: int, timezone: str) -> pd.DataFrame:
    start = pd.Timestamp(f"{year}-01-01", tz=timezone)
    end = pd.Timestamp(f"{year + 1}-01-01", tz=timezone)

    raw = client.query_day_ahead_prices(country_code, start=start, end=end)
    series = ensure_series(raw, "price_eur_mwh")
    series = normalize_timestamp_index(series)

    df = series.reset_index()
    df.columns = ["timestamp", "price_eur_mwh"]
    df["country"] = country_code
    df["source_year"] = year
    df["source"] = "ENTSO-E Transparency Platform, Energy Prices TR 12.1.D"

    return df[["timestamp", "country", "price_eur_mwh", "source_year", "source"]]


def fetch_actual_total_load(client, country_code: str, year: int, timezone: str) -> pd.DataFrame:
    start = pd.Timestamp(f"{year}-01-01", tz=timezone)
    end = pd.Timestamp(f"{year + 1}-01-01", tz=timezone)

    raw = client.query_load(country_code, start=start, end=end)
    series = ensure_series(raw, "load_mw")
    series = normalize_timestamp_index(series)

    df = series.reset_index()
    df.columns = ["timestamp", "load_mw"]
    df["country"] = country_code
    df["source_year"] = year
    df["source"] = "ENTSO-E Transparency Platform, Total Load TR 6.1.A&B"

    return df[["timestamp", "country", "load_mw", "source_year", "source"]]


def fetch_with_cache(
    client,
    data_type: str,
    country_code: str,
    year: int,
    timezone: str,
    cache_dir: Path,
    sleep_seconds: float,
) -> pd.DataFrame:
    cache_dir.mkdir(parents=True, exist_ok=True)

    cache_path = cache_dir / f"{data_type}_{country_code}_{year}.csv"

    if cache_path.exists():
        print(f"Using cache: {cache_path}")
        return pd.read_csv(cache_path, parse_dates=["timestamp"])

    print(f"Fetching {data_type}: {country_code}, {year}")

    if data_type == "day_ahead_prices":
        df = fetch_day_ahead_prices(client, country_code, year, timezone)
    elif data_type == "actual_total_load":
        df = fetch_actual_total_load(client, country_code, year, timezone)
    else:
        raise ValueError(f"Unknown data_type: {data_type}")

    df.to_csv(cache_path, index=False, encoding="utf-8-sig")

    if sleep_seconds > 0:
        time.sleep(sleep_seconds)

    return df


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--start-year", type=int, default=2020)
    parser.add_argument("--end-year", type=int, default=2025)

    parser.add_argument(
        "--price-countries",
        nargs="+",
        default=["LV", "EE", "LT"],
        help="ENTSO-E bidding zones for day-ahead prices.",
    )

    parser.add_argument(
        "--load-countries",
        nargs="+",
        default=["LV"],
        help="ENTSO-E areas for actual total load. For first v2 Latvia run, use LV.",
    )

    parser.add_argument(
        "--timezone",
        default="Europe/Brussels",
    )

    parser.add_argument(
        "--cache-root",
        default="data/raw/entsoe/cache",
    )

    parser.add_argument(
        "--prices-output",
        default="data/processed/v2/standardized_entsoe_energy_prices_2020_2025.csv",
    )

    parser.add_argument(
        "--load-output",
        default="data/processed/v2/standardized_entsoe_total_load_2020_2025.csv",
    )

    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=1.0,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only print planned fetches. Does not require API token.",
    )

    args = parser.parse_args()

    years = list(range(args.start_year, args.end_year + 1))

    print("ENTSO-E v2 data fetch plan")
    print("=========================")
    print(f"Years:           {years}")
    print(f"Price countries: {args.price_countries}")
    print(f"Load countries:  {args.load_countries}")
    print(f"Timezone:        {args.timezone}")
    print()

    if args.dry_run:
        print("Dry run only. No API calls were made.")
        return

    api_key = os.getenv("ENTSOE_API_KEY")

    if not api_key:
        raise RuntimeError(
            "ENTSOE_API_KEY environment variable is not set. "
            "In PowerShell use: $env:ENTSOE_API_KEY='YOUR_TOKEN'"
        )

    EntsoePandasClient = require_entsoe_client()
    client = EntsoePandasClient(api_key=api_key)

    cache_root = Path(args.cache_root)

    price_frames = []
    load_frames = []

    for year in years:
        for country_code in args.price_countries:
            df = fetch_with_cache(
                client=client,
                data_type="day_ahead_prices",
                country_code=country_code,
                year=year,
                timezone=args.timezone,
                cache_dir=cache_root / "day_ahead_prices",
                sleep_seconds=args.sleep_seconds,
            )
            price_frames.append(df)

        for country_code in args.load_countries:
            df = fetch_with_cache(
                client=client,
                data_type="actual_total_load",
                country_code=country_code,
                year=year,
                timezone=args.timezone,
                cache_dir=cache_root / "actual_total_load",
                sleep_seconds=args.sleep_seconds,
            )
            load_frames.append(df)

    prices = pd.concat(price_frames, ignore_index=True)
    load = pd.concat(load_frames, ignore_index=True)

    prices["timestamp"] = pd.to_datetime(prices["timestamp"], errors="coerce")
    load["timestamp"] = pd.to_datetime(load["timestamp"], errors="coerce")

    prices = prices.dropna(subset=["timestamp", "country", "price_eur_mwh"])
    load = load.dropna(subset=["timestamp", "country", "load_mw"])

    prices = prices.sort_values(["country", "timestamp"])
    load = load.sort_values(["country", "timestamp"])

    prices_output = Path(args.prices_output)
    load_output = Path(args.load_output)

    prices_output.parent.mkdir(parents=True, exist_ok=True)
    load_output.parent.mkdir(parents=True, exist_ok=True)

    prices.to_csv(prices_output, index=False, encoding="utf-8-sig")
    load.to_csv(load_output, index=False, encoding="utf-8-sig")

    print()
    print("ENTSO-E v2 data fetched and standardized")
    print("========================================")
    print(f"Prices output: {prices_output}")
    print(f"Price rows:    {len(prices)}")
    print(f"Load output:   {load_output}")
    print(f"Load rows:     {len(load)}")


if __name__ == "__main__":
    main()