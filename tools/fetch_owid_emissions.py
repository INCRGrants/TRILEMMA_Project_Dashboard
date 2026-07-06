from __future__ import annotations

import argparse
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd


COUNTRIES = {
    "Latvia": "LVA",
    "Estonia": "EST",
    "Lithuania": "LTU",
    "Sweden": "SWE",
}


OWID_USER_AGENT = "TRILEMMA_Project data fetch/1.0"


AIR_POLLUTION_INDICATORS = {
    "C3f_nox_per_capita": {
        "pollutant": "Nitrogen oxides",
        "unit": "tonnes_per_capita",
        "preferred_value_tokens": [
            "nitrogen_oxides",
            "nox",
            "per_capita",
            "per-capita",
            "emissions",
        ],
    },
    "C3g_so2_per_capita": {
        "pollutant": "Sulfur dioxide",
        "unit": "tonnes_per_capita",
        "preferred_value_tokens": [
            "sulfur_dioxide",
            "sulphur_dioxide",
            "so2",
            "per_capita",
            "per-capita",
            "emissions",
        ],
    },
    "C3h_nh3_per_capita": {
        "pollutant": "Ammonia",
        "unit": "tonnes_per_capita",
        "preferred_value_tokens": [
            "ammonia",
            "nh3",
            "per_capita",
            "per-capita",
            "emissions",
        ],
    },
}


NON_VALUE_COLUMNS = {
    "entity",
    "code",
    "year",
    "country",
    "name",
    "location",
    "iso3",
    "iso_code",
    "iso_code_3",
    "time",
    "population",
    "gdp",
    "continent",
}


def read_owid_csv(url: str) -> pd.DataFrame:
    return pd.read_csv(
        url,
        storage_options={"User-Agent": OWID_USER_AGENT},
    )


def normalize_column_name(value: str) -> str:
    return (
        str(value)
        .strip()
        .lower()
        .replace(" ", "_")
        .replace("-", "_")
        .replace(".", "_")
    )


def find_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    normalized = {normalize_column_name(col): col for col in df.columns}

    for candidate in candidates:
        key = normalize_column_name(candidate)
        if key in normalized:
            return normalized[key]

    return None


def find_year_column(df: pd.DataFrame) -> str:
    year_col = find_column(df, ["Year", "year", "time"])
    if year_col is None:
        raise ValueError(f"OWID dataframe has no year column. Columns: {list(df.columns)}")
    return year_col


def find_entity_column(df: pd.DataFrame) -> str | None:
    return find_column(
        df,
        [
            "Entity",
            "entity",
            "Country",
            "country",
            "name",
            "location",
        ],
    )


def find_code_column(df: pd.DataFrame) -> str | None:
    return find_column(
        df,
        [
            "Code",
            "code",
            "ISO3",
            "iso3",
            "iso_code",
            "iso_code_3",
        ],
    )


def find_value_column(
    df: pd.DataFrame,
    *,
    preferred_tokens: list[str],
) -> str:
    numeric_columns = []

    for col in df.columns:
        normalized = normalize_column_name(col)

        if normalized in NON_VALUE_COLUMNS:
            continue

        if pd.api.types.is_numeric_dtype(df[col]):
            numeric_columns.append(col)

    if not numeric_columns:
        raise ValueError(f"No numeric value column found. Columns: {list(df.columns)}")

    normalized_numeric = {
        col: normalize_column_name(col)
        for col in numeric_columns
    }

    # First: strict token matching.
    for token in preferred_tokens:
        token_norm = normalize_column_name(token)
        matches = [
            col
            for col, col_norm in normalized_numeric.items()
            if token_norm in col_norm
        ]
        if matches:
            return matches[0]

    # Second: prefer any per-capita column.
    for token in ["per_capita", "percapita", "per_capita_value"]:
        matches = [
            col
            for col, col_norm in normalized_numeric.items()
            if token in col_norm
        ]
        if matches:
            return matches[0]

    # Third: if there is only one candidate, use it.
    if len(numeric_columns) == 1:
        return numeric_columns[0]

    raise ValueError(
        "Could not safely determine OWID value column. "
        f"Numeric candidates: {numeric_columns}. "
        f"All columns: {list(df.columns)}"
    )


def filter_country_years(
    df: pd.DataFrame,
    *,
    country: str,
    iso3: str,
    start_year: int,
    end_year: int,
) -> tuple[pd.DataFrame, str]:
    df = df.copy()

    entity_col = find_entity_column(df)
    code_col = find_code_column(df)
    year_col = find_year_column(df)

    if code_col is not None:
        df = df[df[code_col].astype(str).str.upper().eq(iso3.upper())]
    elif entity_col is not None:
        df = df[df[entity_col].astype(str).eq(country)]
    else:
        raise ValueError(
            "OWID dataframe has no country/entity/code column. "
            f"Columns: {list(df.columns)}"
        )

    df[year_col] = pd.to_numeric(df[year_col], errors="coerce")
    df = df[df[year_col].between(start_year, end_year)].copy()

    return df, year_col


def fetch_co2_per_capita(
    *,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    url = (
        "https://ourworldindata.org/explorers/co2.csv"
        "?v=1"
        "&csvType=full"
        "&useColumnShortNames=true"
        "&Gas+or+Warming=CO%E2%82%82"
        "&Accounting=Territorial"
        "&Fuel+or+Land+Use+Change=All+fossil+emissions"
        "&Count=Per+capita"
        "&hideControls=false"
        "&Gas+or+warming=CO%E2%82%82"
    )

    metadata_url = (
        "https://ourworldindata.org/explorers/co2.metadata.json"
        "?v=1"
        "&csvType=full"
        "&useColumnShortNames=true"
        "&Gas+or+Warming=CO%E2%82%82"
        "&Accounting=Territorial"
        "&Fuel+or+Land+Use+Change=All+fossil+emissions"
        "&Count=Per+capita"
        "&hideControls=false"
        "&Gas+or+warming=CO%E2%82%82"
    )

    df = read_owid_csv(url)

    value_col = find_value_column(
        df,
        preferred_tokens=[
            "co2_per_capita",
            "co2_per_capita__",
            "annual_co2_emissions_per_capita",
            "per_capita",
            "co2",
        ],
    )

    rows = []

    for country, iso3 in COUNTRIES.items():
        country_df, year_col = filter_country_years(
            df,
            country=country,
            iso3=iso3,
            start_year=start_year,
            end_year=end_year,
        )

        for _, row in country_df.iterrows():
            value = pd.to_numeric(row[value_col], errors="coerce")
            year = pd.to_numeric(row[year_col], errors="coerce")

            if pd.isna(value) or pd.isna(year):
                continue

            rows.append(
                {
                    "country": country,
                    "year": int(year),
                    "indicator_id": "C3b_co2_per_capita",
                    "value": float(value),
                    "unit": "tonnes_CO2_per_capita",
                    "quality_status": "observed_api",
                    "source": "owid:co2_explorer",
                    "source_url": url,
                    "metadata_url": metadata_url,
                    "source_year": int(year),
                    "is_fallback_year": False,
                    "raw_owid_value_column": value_col,
                }
            )

    return pd.DataFrame(rows)


def build_air_pollution_url(pollutant: str) -> str:
    pollutant_encoded = quote_plus(pollutant)

    return (
        "https://ourworldindata.org/explorers/air-pollution.csv"
        "?v=1"
        "&csvType=full"
        "&useColumnShortNames=true"
        f"&Pollutant={pollutant_encoded}"
        "&Sector=All+sectors+%28total%29"
        "&Per+capita=true"
    )


def build_air_pollution_metadata_url(pollutant: str) -> str:
    pollutant_encoded = quote_plus(pollutant)

    return (
        "https://ourworldindata.org/explorers/air-pollution.metadata.json"
        "?v=1"
        "&csvType=full"
        "&useColumnShortNames=true"
        f"&Pollutant={pollutant_encoded}"
        "&Sector=All+sectors+%28total%29"
        "&Per+capita=true"
    )


def fetch_air_pollution_indicator(
    *,
    indicator_id: str,
    pollutant: str,
    unit: str,
    preferred_value_tokens: list[str],
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    url = build_air_pollution_url(pollutant)
    metadata_url = build_air_pollution_metadata_url(pollutant)

    df = read_owid_csv(url)

    value_col = find_value_column(
        df,
        preferred_tokens=preferred_value_tokens,
    )

    rows = []

    for country, iso3 in COUNTRIES.items():
        country_df, year_col = filter_country_years(
            df,
            country=country,
            iso3=iso3,
            start_year=start_year,
            end_year=end_year,
        )

        for _, row in country_df.iterrows():
            value = pd.to_numeric(row[value_col], errors="coerce")
            year = pd.to_numeric(row[year_col], errors="coerce")

            if pd.isna(value) or pd.isna(year):
                continue

            rows.append(
                {
                    "country": country,
                    "year": int(year),
                    "indicator_id": indicator_id,
                    "value": float(value),
                    "unit": unit,
                    "quality_status": "observed_api",
                    "source": f"owid:air_pollution:{pollutant}",
                    "source_url": url,
                    "metadata_url": metadata_url,
                    "source_year": int(year),
                    "is_fallback_year": False,
                    "raw_owid_value_column": value_col,
                }
            )

    return pd.DataFrame(rows)


def fetch_owid_emissions(
    *,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    frames = [
        fetch_co2_per_capita(
            start_year=start_year,
            end_year=end_year,
        )
    ]

    for indicator_id, meta in AIR_POLLUTION_INDICATORS.items():
        frames.append(
            fetch_air_pollution_indicator(
                indicator_id=indicator_id,
                pollutant=meta["pollutant"],
                unit=meta["unit"],
                preferred_value_tokens=meta["preferred_value_tokens"],
                start_year=start_year,
                end_year=end_year,
            )
        )

    frames = [frame for frame in frames if not frame.empty]

    if not frames:
        return pd.DataFrame(
            columns=[
                "country",
                "year",
                "indicator_id",
                "value",
                "unit",
                "quality_status",
                "source",
                "source_url",
                "metadata_url",
                "source_year",
                "is_fallback_year",
                "raw_owid_value_column",
            ]
        )

    out = pd.concat(frames, ignore_index=True)
    out = out.drop_duplicates(
        subset=["country", "year", "indicator_id"],
        keep="last",
    )

    return out.sort_values(["country", "year", "indicator_id"]).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-year", type=int, default=2020)
    parser.add_argument("--end-year", type=int, default=2025)
    parser.add_argument(
        "--output-path",
        default="data/processed/indicator_values_owid_emissions.csv",
    )

    args = parser.parse_args()

    out = fetch_owid_emissions(
        start_year=args.start_year,
        end_year=args.end_year,
    )

    output_path = Path(args.output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    out.to_csv(output_path, index=False, encoding="utf-8")

    print("OWID emissions values fetched")
    print("============================")
    print(f"Year range:   {args.start_year}:{args.end_year}")
    print(f"Rows:         {len(out)}")
    print(f"Output path:  {output_path}")

    if not out.empty:
        print()
        print("Indicators:")
        for indicator_id in sorted(out["indicator_id"].unique()):
            print(f"  - {indicator_id}")

        print()
        print("Countries:")
        for country in sorted(out["country"].unique()):
            print(f"  - {country}")

        print()
        print("Available data years:")
        for year in sorted(out["year"].unique()):
            print(f"  - {year}")

        print()
        print("Raw OWID value columns:")
        for indicator_id, raw_col in (
            out[["indicator_id", "raw_owid_value_column"]]
            .drop_duplicates()
            .sort_values("indicator_id")
            .itertuples(index=False)
        ):
            print(f"  - {indicator_id}: {raw_col}")

        print()
        print("Preview:")
        print(out.head(40).to_string(index=False))


if __name__ == "__main__":
    main()