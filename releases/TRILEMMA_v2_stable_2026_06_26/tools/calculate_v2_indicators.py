from pathlib import Path
import argparse
import numpy as np
import pandas as pd


V2_INDICATORS = [
    "A2e_peak_load_pressure",
    "A2f_grid_congestion_price_spread",
    "A2g_demand_side_flexibility_gap",
    "B3e_energy_price_volatility",
]


def read_standardized_csv(path: Path, required_columns: set[str]) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    df = pd.read_csv(path)

    missing_columns = required_columns - set(df.columns)
    if missing_columns:
        raise ValueError(
            f"{path} is missing required columns: {sorted(missing_columns)}"
        )

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])

    return df


def aggregate_to_hourly(
    df: pd.DataFrame,
    value_column: str,
    country_column: str = "country",
) -> pd.DataFrame:
    data = df[[country_column, "timestamp", value_column]].copy()

    data[value_column] = pd.to_numeric(data[value_column], errors="coerce")
    data = data.dropna(subset=[country_column, "timestamp", value_column])

    data[country_column] = data[country_column].astype(str).str.strip()
    data["timestamp"] = data["timestamp"].dt.floor("h")

    hourly = (
        data.groupby([country_column, "timestamp"], as_index=False)[value_column]
        .mean()
        .sort_values([country_column, "timestamp"])
    )

    return hourly


def calculate_price_volatility(prices_country: pd.DataFrame) -> float:
    mean_price = prices_country["price_eur_mwh"].mean()
    std_price = prices_country["price_eur_mwh"].std(ddof=0)

    if pd.isna(mean_price) or abs(mean_price) < 1e-9:
        return np.nan

    return float(std_price / abs(mean_price))


def calculate_peak_load_pressure(load_country: pd.DataFrame) -> float:
    mean_load = load_country["load_mw"].mean()
    peak_load = load_country["load_mw"].max()

    if pd.isna(mean_load) or mean_load == 0:
        return np.nan

    return float(peak_load / mean_load)


def calculate_grid_congestion_price_spread(
    prices_year: pd.DataFrame,
    country_code: str,
    peer_codes: list[str],
) -> float:
    pivot = prices_year.pivot_table(
        index="timestamp",
        columns="country",
        values="price_eur_mwh",
        aggfunc="mean",
    )

    required = {country_code, *peer_codes}
    missing = required - set(pivot.columns)

    if missing:
        return np.nan

    working = pivot[[country_code, *peer_codes]].dropna()

    if working.empty:
        return np.nan

    working = working.copy()
    working["peer_average_price"] = working[peer_codes].mean(axis=1)
    working["absolute_spread"] = (
        working[country_code] - working["peer_average_price"]
    ).abs()

    return float(working["absolute_spread"].mean())


def calculate_demand_side_flexibility_gap(
    prices_country: pd.DataFrame,
    load_country: pd.DataFrame,
) -> float:
    merged = pd.merge(
        load_country[["timestamp", "load_mw"]],
        prices_country[["timestamp", "price_eur_mwh"]],
        on="timestamp",
        how="inner",
    )

    merged = merged.dropna(subset=["load_mw", "price_eur_mwh"])

    if merged.empty:
        return np.nan

    load_threshold = merged["load_mw"].quantile(0.90)
    price_threshold = merged["price_eur_mwh"].quantile(0.75)

    high_load_high_price = (
        (merged["load_mw"] >= load_threshold)
        & (merged["price_eur_mwh"] >= price_threshold)
    )

    return float(high_load_high_price.mean())


def filter_years(
    years: list[int],
    start_year: int | None,
    end_year: int | None,
) -> list[int]:
    filtered_years = years

    if start_year is not None:
        filtered_years = [year for year in filtered_years if year >= start_year]

    if end_year is not None:
        filtered_years = [year for year in filtered_years if year <= end_year]

    return filtered_years


def calculate_v2_indicators(
    prices_path: Path,
    load_path: Path,
    output_path: Path,
    country_name: str,
    country_code: str,
    peer_codes: list[str],
    source: str,
    calculation_status: str,
    start_year: int | None = None,
    end_year: int | None = None,
) -> None:
    prices = read_standardized_csv(
        prices_path,
        required_columns={"timestamp", "country", "price_eur_mwh"},
    )

    load = read_standardized_csv(
        load_path,
        required_columns={"timestamp", "country", "load_mw"},
    )

    prices_hourly = aggregate_to_hourly(prices, "price_eur_mwh")
    load_hourly = aggregate_to_hourly(load, "load_mw")

    years = sorted(
        set(prices_hourly["timestamp"].dt.year.unique())
        | set(load_hourly["timestamp"].dt.year.unique())
    )

    years = filter_years(
        years=years,
        start_year=start_year,
        end_year=end_year,
    )

    if not years:
        raise RuntimeError(
            "No years available after applying start-year/end-year filters."
        )

    rows = []

    for year in years:
        prices_year = prices_hourly[prices_hourly["timestamp"].dt.year == year].copy()
        load_year = load_hourly[load_hourly["timestamp"].dt.year == year].copy()

        prices_country = prices_year[prices_year["country"] == country_code].copy()
        load_country = load_year[load_year["country"] == country_code].copy()

        if prices_country.empty and load_country.empty:
            continue

        rows.extend(
            [
                {
                    "country": country_name,
                    "year": int(year),
                    "indicator_id": "B3e_energy_price_volatility",
                    "value": calculate_price_volatility(prices_country)
                    if not prices_country.empty
                    else np.nan,
                    "source": source,
                    "source_year": int(year),
                    "is_fallback": False,
                    "fallback_lag_years": 0,
                    "calculation_status": calculation_status,
                },
                {
                    "country": country_name,
                    "year": int(year),
                    "indicator_id": "A2e_peak_load_pressure",
                    "value": calculate_peak_load_pressure(load_country)
                    if not load_country.empty
                    else np.nan,
                    "source": source,
                    "source_year": int(year),
                    "is_fallback": False,
                    "fallback_lag_years": 0,
                    "calculation_status": calculation_status,
                },
                {
                    "country": country_name,
                    "year": int(year),
                    "indicator_id": "A2f_grid_congestion_price_spread",
                    "value": calculate_grid_congestion_price_spread(
                        prices_year=prices_year,
                        country_code=country_code,
                        peer_codes=peer_codes,
                    ),
                    "source": source,
                    "source_year": int(year),
                    "is_fallback": False,
                    "fallback_lag_years": 0,
                    "calculation_status": calculation_status,
                },
                {
                    "country": country_name,
                    "year": int(year),
                    "indicator_id": "A2g_demand_side_flexibility_gap",
                    "value": calculate_demand_side_flexibility_gap(
                        prices_country=prices_country,
                        load_country=load_country,
                    )
                    if not prices_country.empty and not load_country.empty
                    else np.nan,
                    "source": source,
                    "source_year": int(year),
                    "is_fallback": False,
                    "fallback_lag_years": 0,
                    "calculation_status": calculation_status,
                },
            ]
        )

    result = pd.DataFrame(rows)

    if result.empty:
        raise RuntimeError("No v2 indicators were calculated.")

    result = result.sort_values(["country", "year", "indicator_id"])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")

    print("TRILEMMA v2 indicators calculated")
    print("=================================")
    print(f"Prices path:        {prices_path}")
    print(f"Load path:          {load_path}")
    print(f"Output path:        {output_path}")
    print(f"Country:            {country_name} / {country_code}")
    print(f"Peer price zones:   {peer_codes}")
    print(f"Year filter:        {start_year} to {end_year}")
    print(f"Rows:               {len(result)}")
    print()
    print(result.to_string(index=False))


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--prices-path",
        default="data/processed/v2/standardized_sample_energy_prices.csv",
    )

    parser.add_argument(
        "--load-path",
        default="data/processed/v2/standardized_sample_total_load.csv",
    )

    parser.add_argument(
        "--output-path",
        default="data/processed/v2/v2_entsoe_indicators.csv",
    )

    parser.add_argument(
        "--country-name",
        default="Latvia",
    )

    parser.add_argument(
        "--country-code",
        default="LV",
    )

    parser.add_argument(
        "--peer-codes",
        nargs="+",
        default=["EE", "LT"],
    )

    parser.add_argument(
        "--source",
        default="ENTSO-E Transparency Platform",
    )

    parser.add_argument(
        "--calculation-status",
        default="sample_test_only",
    )

    parser.add_argument(
        "--start-year",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--end-year",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    calculate_v2_indicators(
        prices_path=Path(args.prices_path),
        load_path=Path(args.load_path),
        output_path=Path(args.output_path),
        country_name=args.country_name,
        country_code=args.country_code,
        peer_codes=args.peer_codes,
        source=args.source,
        calculation_status=args.calculation_status,
        start_year=args.start_year,
        end_year=args.end_year,
    )


if __name__ == "__main__":
    main()