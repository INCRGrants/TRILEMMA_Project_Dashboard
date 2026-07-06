from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd
import requests


EUROSTAT_BASE_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
WORLD_BANK_BASE_URL = "https://api.worldbank.org/v2/country"


COUNTRIES = {
    "Estonia": {
        "eurostat_geo": "EE",
        "wb_code": "EST",
    },
    "Latvia": {
        "eurostat_geo": "LV",
        "wb_code": "LVA",
    },
    "Lithuania": {
        "eurostat_geo": "LT",
        "wb_code": "LTU",
    },
    "Sweden": {
        "eurostat_geo": "SE",
        "wb_code": "SWE",
    },
}


KTOE_TO_KWH = 11_630_000
TJ_TO_KWH = 277_777.77777777775
GWH_TO_KWH = 1_000_000


WORLD_BANK_INDICATORS = {
    "C1c_transmission_distribution_losses": {
        "wb_indicator": "EG.ELC.LOSS.ZS",
        "unit": "percent",
        "source": "worldbank:EG.ELC.LOSS.ZS",
        "notes": "Electric power transmission and distribution losses (% of output).",
    },
}


def make_years(start_year: int, end_year: int) -> list[int]:
    if start_year > end_year:
        raise ValueError("--start-year cannot be greater than --end-year.")
    return list(range(start_year, end_year + 1))


def build_eurostat_params(filters: dict[str, Any], years: list[int] | None = None) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = [
        ("format", "JSON"),
        ("lang", "en"),
    ]

    for key, value in filters.items():
        if value is None:
            continue

        if isinstance(value, list | tuple | set):
            for item in value:
                params.append((key, str(item)))
        else:
            params.append((key, str(value)))

    if years:
        for year in years:
            params.append(("time", str(year)))

    return params


def fetch_eurostat_json(
    dataset_code: str,
    filters: dict[str, Any],
    years: list[int] | None = None,
    timeout: int = 90,
) -> dict[str, Any]:
    url = f"{EUROSTAT_BASE_URL}/{dataset_code}"
    params = build_eurostat_params(filters, years)

    response = requests.get(url, params=params, timeout=timeout)
    response.raise_for_status()

    payload = response.json()

    if "error" in payload:
        raise RuntimeError(f"Eurostat API error for {dataset_code}: {payload['error']}")

    return payload


def jsonstat_to_dataframe(payload: dict[str, Any]) -> pd.DataFrame:
    dimension_ids = payload.get("id", [])
    sizes = payload.get("size", [])

    if not dimension_ids or not sizes:
        return pd.DataFrame()

    dimension_codes: dict[str, list[str]] = {}
    dimension_labels: dict[str, dict[str, str]] = {}

    for dimension_id in dimension_ids:
        dimension = payload.get("dimension", {}).get(dimension_id, {})
        category = dimension.get("category", {})
        index_map = category.get("index", {})
        label_map = category.get("label", {})

        if isinstance(index_map, list):
            codes = index_map
        else:
            position_to_code = {
                int(position): code
                for code, position in index_map.items()
            }
            codes = [
                position_to_code[position]
                for position in range(len(position_to_code))
            ]

        dimension_codes[dimension_id] = codes
        dimension_labels[dimension_id] = label_map

    values = payload.get("value", {})

    if isinstance(values, list):
        value_items = [
            (flat_index, value)
            for flat_index, value in enumerate(values)
            if value is not None
        ]
    elif isinstance(values, dict):
        value_items = [
            (int(flat_index), value)
            for flat_index, value in values.items()
            if value is not None
        ]
    else:
        value_items = []

    rows = []

    for flat_index, value in value_items:
        remainder = int(flat_index)
        positions: list[int] = []

        for size in reversed(sizes):
            positions.insert(0, remainder % int(size))
            remainder //= int(size)

        row: dict[str, Any] = {"value": value}

        for dimension_id, position in zip(dimension_ids, positions):
            codes = dimension_codes[dimension_id]
            code = codes[position]

            row[dimension_id] = code
            row[f"{dimension_id}_label"] = dimension_labels.get(dimension_id, {}).get(code, code)

        rows.append(row)

    return pd.DataFrame(rows)


def normalize_text(value: Any) -> str:
    return str(value).strip().lower()


def add_year_column(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    if "time" not in df.columns:
        return df

    df["year"] = pd.to_numeric(df["time"], errors="coerce").astype("Int64")
    return df


def tidy_eurostat_dataset(
    dataset_code: str,
    filters: dict[str, Any],
    years: list[int],
) -> pd.DataFrame:
    payload = fetch_eurostat_json(
        dataset_code=dataset_code,
        filters=filters,
        years=years,
    )

    df = jsonstat_to_dataframe(payload)
    df = add_year_column(df)

    if not df.empty:
        df["dataset_code"] = dataset_code

    return df


def value_rows_by_year(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    df = df.copy()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["year", "value"])

    return df


def totalness_score(row: pd.Series) -> int:
    score = 0

    for column, value in row.items():
        if column in {"value", "year", "time", "geo", "freq", "unit", "dataset_code"}:
            continue

        if column.endswith("_label"):
            continue

        value_norm = normalize_text(value)
        label_norm = normalize_text(row.get(f"{column}_label", ""))

        if value_norm in {"total", "tot", "t"}:
            score += 2

        if "total" in label_norm:
            score += 2

        if "all" in label_norm:
            score += 1

    return score


def select_one_row_per_year(df: pd.DataFrame) -> pd.DataFrame:
    df = value_rows_by_year(df)

    if df.empty:
        return df

    df = df.copy()
    df["_totalness_score"] = df.apply(totalness_score, axis=1)

    selected_rows = []

    for year, group in df.groupby("year", dropna=True):
        group = group.sort_values(
            by=["_totalness_score"],
            ascending=False,
        )
        selected_rows.append(group.iloc[0])

    out = pd.DataFrame(selected_rows)
    return out.drop(columns=["_totalness_score"], errors="ignore")


def fetch_worldbank_series(
    *,
    country: str,
    wb_country_code: str,
    wb_indicator: str,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    url = f"{WORLD_BANK_BASE_URL}/{wb_country_code}/indicator/{wb_indicator}"

    response = requests.get(
        url,
        params={
            "format": "json",
            "per_page": 20_000,
            "date": f"{start_year}:{end_year}",
        },
        timeout=90,
    )
    response.raise_for_status()

    payload = response.json()

    if not isinstance(payload, list) or len(payload) < 2:
        return pd.DataFrame()

    data = payload[1] or []

    rows = []

    for item in data:
        value = item.get("value")
        year = item.get("date")

        if value is None or year is None:
            continue

        rows.append(
            {
                "country": country,
                "year": int(year),
                "value": float(value),
            }
        )

    return pd.DataFrame(rows)


def fetch_worldbank_remaining_indicators(
    *,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    rows = []

    for country, meta in COUNTRIES.items():
        wb_code = meta["wb_code"]

        for indicator_id, indicator_meta in WORLD_BANK_INDICATORS.items():
            df = fetch_worldbank_series(
                country=country,
                wb_country_code=wb_code,
                wb_indicator=indicator_meta["wb_indicator"],
                start_year=start_year,
                end_year=end_year,
            )

            if df.empty:
                continue

            for _, row in df.iterrows():
                rows.append(
                    {
                        "country": country,
                        "year": int(row["year"]),
                        "indicator_id": indicator_id,
                        "value": float(row["value"]),
                        "unit": indicator_meta["unit"],
                        "quality_status": "observed_api",
                        "source": indicator_meta["source"],
                        "source_year": int(row["year"]),
                        "is_fallback_year": False,
                        "notes": indicator_meta["notes"],
                    }
                )

    return pd.DataFrame(rows)


def fetch_worldbank_population(
    *,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    frames = []

    for country, meta in COUNTRIES.items():
        df = fetch_worldbank_series(
            country=country,
            wb_country_code=meta["wb_code"],
            wb_indicator="SP.POP.TOTL",
            start_year=start_year,
            end_year=end_year,
        )

        if df.empty:
            continue

        df["indicator_id"] = "RAW_population"
        frames.append(df)

    if not frames:
        return pd.DataFrame()

    return pd.concat(frames, ignore_index=True)


def convert_energy_to_kwh(value: float, unit_code: str | None) -> float:
    unit_norm = normalize_text(unit_code)

    if unit_norm == "ktoe":
        return value * KTOE_TO_KWH

    if unit_norm == "tj":
        return value * TJ_TO_KWH

    if unit_norm == "gwh":
        return value * GWH_TO_KWH

    if unit_norm in {"mwh"}:
        return value * 1_000

    if unit_norm in {"kwh"}:
        return value

    raise ValueError(f"Unsupported energy unit for B1a conversion: {unit_code}")


def fetch_b1a_residential_electricity_per_capita(
    *,
    start_year: int,
    end_year: int,
    population_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    B1a:
    Residential electricity consumption per capita.

    Primary attempt:
    Eurostat nrg_bal_c / nrg_d_hhq electricity final consumption in households.

    The exact Eurostat energy-balance code may vary across dataset versions, so
    several candidate combinations are tried. Empty candidates are skipped.
    """
    years = make_years(start_year, end_year)

    candidates = [
        {
            "dataset": "nrg_bal_c",
            "filters": {
                "freq": "A",
                "unit": "KTOE",
                "siec": "E7000",
                "nrg_bal": "FC_OTH_HH_E",
            },
            "unit": "KTOE",
        },
        {
            "dataset": "nrg_bal_c",
            "filters": {
                "freq": "A",
                "unit": "TJ",
                "siec": "E7000",
                "nrg_bal": "FC_OTH_HH_E",
            },
            "unit": "TJ",
        },
        {
            "dataset": "nrg_bal_c",
            "filters": {
                "freq": "A",
                "unit": "GWH",
                "siec": "E7000",
                "nrg_bal": "FC_OTH_HH_E",
            },
            "unit": "GWH",
        },
        {
            "dataset": "nrg_d_hhq",
            "filters": {
                "freq": "A",
                "unit": "KTOE",
                "siec": "E7000",
            },
            "unit": "KTOE",
        },
        {
            "dataset": "nrg_d_hhq",
            "filters": {
                "freq": "A",
                "unit": "TJ",
                "siec": "E7000",
            },
            "unit": "TJ",
        },
    ]

    rows = []

    for country, meta in COUNTRIES.items():
        geo = meta["eurostat_geo"]

        population_country_df = population_df[population_df["country"].eq(country)].copy()

        if population_country_df.empty:
            continue

        for candidate in candidates:
            filters = dict(candidate["filters"])
            filters["geo"] = geo

            try:
                raw_df = tidy_eurostat_dataset(
                    dataset_code=candidate["dataset"],
                    filters=filters,
                    years=years,
                )
            except Exception:
                continue

            selected_df = select_one_row_per_year(raw_df)

            if selected_df.empty:
                continue

            for _, row in selected_df.iterrows():
                year = int(row["year"])
                value = pd.to_numeric(row["value"], errors="coerce")

                if pd.isna(value):
                    continue

                population_match = population_country_df[
                    population_country_df["year"].astype(int).eq(year)
                ]

                if population_match.empty:
                    continue

                population = float(population_match.iloc[0]["value"])

                if population <= 0:
                    continue

                kwh_total = convert_energy_to_kwh(float(value), candidate["unit"])
                kwh_per_capita = kwh_total / population

                rows.append(
                    {
                        "country": country,
                        "year": year,
                        "indicator_id": "B1a_residential_electricity_consumption_per_capita",
                        "value": kwh_per_capita,
                        "unit": "kWh_per_capita",
                        "quality_status": "observed_api",
                        "source": f"eurostat:{candidate['dataset']}|worldbank:SP.POP.TOTL",
                        "source_year": year,
                        "is_fallback_year": False,
                        "notes": (
                            f"Residential electricity consumption converted to kWh per capita. "
                            f"Eurostat dataset={candidate['dataset']}, filters={filters}."
                        ),
                    }
                )

            if rows:
                country_years = {
                    int(row["year"])
                    for row in rows
                    if row["country"] == country
                    and row["indicator_id"] == "B1a_residential_electricity_consumption_per_capita"
                }

                if country_years:
                    break

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows).drop_duplicates(
        subset=["country", "year", "indicator_id"],
        keep="last",
    )


def fetch_b3d_household_affordability_pressure(
    *,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    """
    B3d:
    Household affordability pressure.

    Proxy:
    Population unable to keep home adequately warm, percent of population.
    Eurostat official news uses ilc_mdes01 as the source dataset for this indicator.
    """
    years = make_years(start_year, end_year)

    candidates = [
        {
            "dataset": "ilc_mdes01",
            "filters": {
                "freq": "A",
                "unit": "PC",
            },
        },
        {
            "dataset": "sdg_07_60",
            "filters": {
                "freq": "A",
                "unit": "PC",
            },
        },
    ]

    rows = []

    for country, meta in COUNTRIES.items():
        geo = meta["eurostat_geo"]

        for candidate in candidates:
            filters = dict(candidate["filters"])
            filters["geo"] = geo

            try:
                raw_df = tidy_eurostat_dataset(
                    dataset_code=candidate["dataset"],
                    filters=filters,
                    years=years,
                )
            except Exception:
                continue

            selected_df = select_one_row_per_year(raw_df)

            if selected_df.empty:
                continue

            for _, row in selected_df.iterrows():
                year = int(row["year"])
                value = pd.to_numeric(row["value"], errors="coerce")

                if pd.isna(value):
                    continue

                rows.append(
                    {
                        "country": country,
                        "year": year,
                        "indicator_id": "B3d_household_affordability_pressure",
                        "value": float(value),
                        "unit": "percent",
                        "quality_status": "observed_api",
                        "source": f"eurostat:{candidate['dataset']}",
                        "source_year": year,
                        "is_fallback_year": False,
                        "notes": (
                            "Proxy: share of population unable to keep home adequately warm. "
                            f"Eurostat dataset={candidate['dataset']}, filters={filters}."
                        ),
                    }
                )

            country_years = {
                int(row["year"])
                for row in rows
                if row["country"] == country
                and row["indicator_id"] == "B3d_household_affordability_pressure"
            }

            if country_years:
                break

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows).drop_duplicates(
        subset=["country", "year", "indicator_id"],
        keep="last",
    )


def select_energy_ghg_rows(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    df = value_rows_by_year(df)

    if df.empty:
        return df

    df = df.copy()

    text_columns = [
        col
        for col in df.columns
        if col.endswith("_label") or col in {"src_crf", "src_nfr", "sector", "airpol"}
    ]

    if not text_columns:
        return df

    joined = df[text_columns].astype(str).agg(" ".join, axis=1).str.lower()

    exact_energy = df[
        joined.str.contains("energy", na=False)
        & ~joined.str.contains("industries", na=False)
        & ~joined.str.contains("manufacturing", na=False)
    ].copy()

    if not exact_energy.empty:
        return exact_energy

    code_columns = [
        col
        for col in df.columns
        if not col.endswith("_label")
    ]

    joined_codes = df[code_columns].astype(str).agg(" ".join, axis=1).str.lower()

    crf1 = df[
        joined_codes.str.contains("crf1", na=False)
        | joined_codes.str.contains("crf_1", na=False)
    ].copy()

    if not crf1.empty:
        return crf1

    return df


def fetch_c2a_ghg_emissions_from_energy_trend(
    *,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    """
    C2a:
    GHG emissions from energy trend.

    Value:
    year-over-year percentage change in energy-related GHG emissions.
    Negative value means emissions decreased.
    """
    years = make_years(start_year - 1, end_year)

    rows = []

    for country, meta in COUNTRIES.items():
        geo = meta["eurostat_geo"]

        candidate_filters = [
            {
                "freq": "A",
                "unit": "THS_T",
                "airpol": "GHG",
                "src_crf": "CRF1",
                "geo": geo,
            },
            {
                "freq": "A",
                "unit": "THS_T",
                "airpol": "GHG",
                "geo": geo,
            },
        ]

        raw_df = pd.DataFrame()
        used_filters = None

        for filters in candidate_filters:
            try:
                raw_df = tidy_eurostat_dataset(
                    dataset_code="env_air_gge",
                    filters=filters,
                    years=years,
                )
                if not raw_df.empty:
                    used_filters = filters
                    break
            except Exception:
                continue

        if raw_df.empty:
            continue

        energy_df = select_energy_ghg_rows(raw_df)

        if energy_df.empty:
            continue

        energy_df = value_rows_by_year(energy_df)

        if energy_df.empty:
            continue

        yearly = (
            energy_df
            .groupby("year", as_index=False)["value"]
            .sum()
            .sort_values("year")
        )

        yearly["previous_value"] = yearly["value"].shift(1)
        yearly["trend_pct"] = (
            (yearly["value"] - yearly["previous_value"])
            / yearly["previous_value"]
            * 100
        )

        yearly = yearly.dropna(subset=["trend_pct"])

        for _, row in yearly.iterrows():
            year = int(row["year"])

            if year < start_year or year > end_year:
                continue

            rows.append(
                {
                    "country": country,
                    "year": year,
                    "indicator_id": "C2a_ghg_emissions_from_energy_trend",
                    "value": float(row["trend_pct"]),
                    "unit": "percent_change_yoy",
                    "quality_status": "observed_api",
                    "source": "eurostat:env_air_gge",
                    "source_year": year,
                    "is_fallback_year": False,
                    "notes": (
                        "YoY trend calculated from Eurostat observed GHG emissions data. "
                        f"Filters={used_filters}."
                    ),
                }
            )

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows).drop_duplicates(
        subset=["country", "year", "indicator_id"],
        keep="last",
    )


def fetch_b2c_energy_efficiency_target_progress(
    *,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    """
    B2c:
    Energy efficiency target progress.

    This is intentionally defensive because nrg_ind_eff parameter structure can
    differ by Eurostat release. The function fetches nrg_ind_eff with minimal
    filters and then selects the most relevant final-energy/target/progress row.
    If selection is ambiguous or empty, the tool simply returns no B2c rows.
    """
    years = make_years(start_year, end_year)
    rows = []

    for country, meta in COUNTRIES.items():
        geo = meta["eurostat_geo"]

        try:
            raw_df = tidy_eurostat_dataset(
                dataset_code="nrg_ind_eff",
                filters={
                    "freq": "A",
                    "geo": geo,
                },
                years=years,
            )
        except Exception:
            continue

        if raw_df.empty:
            continue

        raw_df = value_rows_by_year(raw_df)

        if raw_df.empty:
            continue

        text_columns = [
            col
            for col in raw_df.columns
            if col.endswith("_label") or col in {"nrg_bal", "unit", "indic_nrg"}
        ]

        joined = raw_df[text_columns].astype(str).agg(" ".join, axis=1).str.lower()

        preferred = raw_df[
            joined.str.contains("final", na=False)
            & (
                joined.str.contains("target", na=False)
                | joined.str.contains("progress", na=False)
                | joined.str.contains("2030", na=False)
                | joined.str.contains("efficiency", na=False)
            )
        ].copy()

        if preferred.empty:
            preferred = raw_df[
                joined.str.contains("final", na=False)
                & joined.str.contains("energy", na=False)
            ].copy()

        if preferred.empty:
            continue

        selected_df = select_one_row_per_year(preferred)

        for _, row in selected_df.iterrows():
            year = int(row["year"])
            value = pd.to_numeric(row["value"], errors="coerce")

            if pd.isna(value):
                continue

            rows.append(
                {
                    "country": country,
                    "year": year,
                    "indicator_id": "B2c_energy_efficiency_target_progress",
                    "value": float(value),
                    "unit": str(row.get("unit", "index_or_percent")),
                    "quality_status": "observed_api",
                    "source": "eurostat:nrg_ind_eff",
                    "source_year": year,
                    "is_fallback_year": False,
                    "notes": (
                        "Selected from Eurostat nrg_ind_eff by final-energy/target/progress labels. "
                        "Validate value orientation before final publication."
                    ),
                }
            )

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows).drop_duplicates(
        subset=["country", "year", "indicator_id"],
        keep="last",
    )


def fetch_remaining_public_indicators(
    *,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    population_df = fetch_worldbank_population(
        start_year=start_year,
        end_year=end_year,
    )

    frames = [
        fetch_worldbank_remaining_indicators(
            start_year=start_year,
            end_year=end_year,
        ),
        fetch_b3d_household_affordability_pressure(
            start_year=start_year,
            end_year=end_year,
        ),
        fetch_c2a_ghg_emissions_from_energy_trend(
            start_year=start_year,
            end_year=end_year,
        ),
        fetch_b2c_energy_efficiency_target_progress(
            start_year=start_year,
            end_year=end_year,
        ),
    ]

    if not population_df.empty:
        frames.append(
            fetch_b1a_residential_electricity_per_capita(
                start_year=start_year,
                end_year=end_year,
                population_df=population_df,
            )
        )

    frames = [
        frame
        for frame in frames
        if frame is not None and not frame.empty
    ]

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
                "source_year",
                "is_fallback_year",
                "notes",
            ]
        )

    out = pd.concat(frames, ignore_index=True)

    out["year"] = pd.to_numeric(out["year"], errors="coerce").astype("Int64")
    out["source_year"] = pd.to_numeric(out["source_year"], errors="coerce").astype("Int64")
    out["value"] = pd.to_numeric(out["value"], errors="coerce")

    out = out.dropna(subset=["country", "year", "indicator_id", "value"])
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
        default="data/processed/indicator_values_remaining_public.csv",
    )

    args = parser.parse_args()

    out = fetch_remaining_public_indicators(
        start_year=args.start_year,
        end_year=args.end_year,
    )

    output_path = Path(args.output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    out.to_csv(output_path, index=False, encoding="utf-8")

    print("Remaining public indicator values fetched")
    print("========================================")
    print(f"Year range:   {args.start_year}:{args.end_year}")
    print(f"Rows:         {len(out)}")
    print(f"Output path:  {output_path}")

    if out.empty:
        print()
        print("No rows fetched.")
        return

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
    for year in sorted(out["year"].dropna().astype(int).unique()):
        print(f"  - {year}")

    print()
    print("Coverage by indicator:")
    coverage = (
        out.groupby("indicator_id", as_index=False)
        .agg(
            rows=("value", "size"),
            countries=("country", "nunique"),
            min_year=("year", "min"),
            max_year=("year", "max"),
        )
        .sort_values("indicator_id")
    )
    print(coverage.to_string(index=False))

    print()
    print("Preview:")
    print(
        out[
            [
                "country",
                "year",
                "indicator_id",
                "value",
                "unit",
                "quality_status",
                "source",
                "source_year",
            ]
        ]
        .head(80)
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()