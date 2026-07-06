from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests


EAFO_BASE_URL = "https://alternative-fuels-observatory.ec.europa.eu"
EAFO_REQUEST_TIMEOUT_SECONDS = 60

EAFO_COUNTRY_SLUGS = {
    "Latvia": "latvia",
    "Estonia": "estonia",
    "Lithuania": "lithuania",
    "Sweden": "sweden",
}

EAFO_B1B_REQUIRED_CSV_FILES = {
    "ev_fleet": "total_number_of_af_passenger_cars_and_vans_m1_n1.csv",
    "recharging_points": "recharging_points_afir.csv",
}

EAFO_EV_FLEET_COLUMNS = [
    "BEV",
    "PHEV",
]

EAFO_RECHARGING_POINT_COLUMNS = [
    "AC",
    "DC",
]


@dataclass
class EafoCsvUrlDiscoveryResult:
    country: str
    country_slug: str
    page_url: str
    csv_urls: dict[str, str]


def normalize_eafo_url(raw_url: str) -> str:
    """
    Converts escaped EAFO URLs from Drupal HTML into normal URLs.
    """
    value = str(raw_url).strip()

    value = value.replace("\\/", "/")
    value = value.replace("&amp;", "&")

    if value.startswith("//"):
        value = "https:" + value

    if value.startswith("/"):
        value = urljoin(EAFO_BASE_URL, value)

    return value


def fetch_text(
    url: str,
    session: requests.Session | None = None,
) -> str:
    active_session = session or requests.Session()

    response = active_session.get(
        url,
        timeout=EAFO_REQUEST_TIMEOUT_SECONDS,
        headers={
            "User-Agent": "TRILEMMA-Research-Prototype/1.0",
            "Accept": "text/html,text/csv,*/*",
        },
    )
    response.raise_for_status()

    return response.text


def discover_eafo_csv_urls_for_country(
    country: str,
    session: requests.Session | None = None,
) -> EafoCsvUrlDiscoveryResult:
    """
    Discovers required EAFO CSV URLs for one country.

    Required for B1b:
    - total_number_of_af_passenger_cars_and_vans_m1_n1.csv
    - recharging_points_afir.csv
    """
    if country not in EAFO_COUNTRY_SLUGS:
        raise ValueError(
            f"Unsupported country: {country}. "
            f"Supported countries: {sorted(EAFO_COUNTRY_SLUGS)}"
        )

    country_slug = EAFO_COUNTRY_SLUGS[country]

    page_urls = [
        f"{EAFO_BASE_URL}/transport-mode/road/{country_slug}",
        f"{EAFO_BASE_URL}/transport-mode/road/{country_slug}/vehicles-and-fleet",
        f"{EAFO_BASE_URL}/transport-mode/road/{country_slug}/infrastructure",
    ]

    discovered_urls: dict[str, str] = {}

    for page_url in page_urls:
        html = fetch_text(page_url, session=session)

        for logical_name, csv_file_name in EAFO_B1B_REQUIRED_CSV_FILES.items():
            if logical_name in discovered_urls:
                continue

            escaped_pattern = (
                r"https:\\/\\/alternative-fuels-observatory\.ec\.europa\.eu"
                r"\\/sites\\/default\\/files\\/csv\\/"
                + re.escape(country_slug)
                + r"\\/"
                + re.escape(csv_file_name)
                + r"[^\"']*"
            )

            match = re.search(escaped_pattern, html)

            if match:
                discovered_urls[logical_name] = normalize_eafo_url(match.group(0))
                continue

            normal_pattern = (
                r"https://alternative-fuels-observatory\.ec\.europa\.eu"
                r"/sites/default/files/csv/"
                + re.escape(country_slug)
                + r"/"
                + re.escape(csv_file_name)
                + r"[^\"']*"
            )

            match = re.search(normal_pattern, html)

            if match:
                discovered_urls[logical_name] = normalize_eafo_url(match.group(0))

    missing = set(EAFO_B1B_REQUIRED_CSV_FILES) - set(discovered_urls)

    if missing:
        raise ValueError(
            f"Could not discover required EAFO CSV URLs for {country}: {sorted(missing)}"
        )

    return EafoCsvUrlDiscoveryResult(
        country=country,
        country_slug=country_slug,
        page_url=f"{EAFO_BASE_URL}/transport-mode/road/{country_slug}",
        csv_urls=discovered_urls,
    )


def read_eafo_csv_from_url(
    url: str,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    active_session = session or requests.Session()

    response = active_session.get(
        url,
        timeout=EAFO_REQUEST_TIMEOUT_SECONDS,
        headers={
            "User-Agent": "TRILEMMA-Research-Prototype/1.0",
            "Accept": "text/csv,*/*",
        },
    )
    response.raise_for_status()

    text = response.text

    try:
        return pd.read_csv(io.StringIO(text))
    except pd.errors.ParserError:
        return pd.read_csv(io.StringIO(text), sep=";")


def find_time_period_column(df: pd.DataFrame) -> str:
    candidates = [
        "year",
        "Year",
        "YEAR",
        "quarter",
        "Quarter",
        "QUARTER",
        "date",
        "Date",
        "DATE",
        "TIME_PERIOD",
        "time",
        "Time",
        "TIME",
    ]

    for candidate in candidates:
        if candidate in df.columns:
            return candidate

    for column in df.columns:
        normalized = str(column).strip().lower()

        if normalized in {
            "year",
            "quarter",
            "date",
            "time",
            "time_period",
        }:
            return column

    raise ValueError(
        f"Could not detect time period column. Columns: {df.columns.tolist()}"
    )


def extract_year_from_period(value: object) -> int | None:
    text = str(value)
    match = re.search(r"(20\d{2}|19\d{2})", text)

    if not match:
        return None

    return int(match.group(1))


def extract_period_order(value: object) -> int:
    """
    Quarter/month order inside the year.

    If no quarter/month exists, returns 12 so annual values are treated as
    final annual observations.
    """
    text = str(value).upper()

    quarter_match = re.search(r"Q([1-4])", text)

    if quarter_match:
        return int(quarter_match.group(1))

    month_match = re.search(r"(?:^|[-/ ])(0?[1-9]|1[0-2])(?:$|[-/ ])", text)

    if month_match:
        return int(month_match.group(1))

    return 12


def require_columns(
    df: pd.DataFrame,
    required_columns: list[str],
    context: str,
) -> None:
    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"{context}: missing required columns {missing_columns}. "
            f"Available columns: {df.columns.tolist()}"
        )


def normalize_eafo_ev_fleet_df(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Normalizes EAFO EV fleet time series.

    Source:
    total_number_of_af_passenger_cars_and_vans_m1_n1.csv

    Numerator for B1b:
    BEV + PHEV

    Do NOT include:
    - H2
    - LPG
    - CNG
    - LNG
    """
    time_column = find_time_period_column(df)

    require_columns(
        df=df,
        required_columns=EAFO_EV_FLEET_COLUMNS,
        context="EAFO EV fleet CSV",
    )

    normalized_df = df.copy()

    normalized_df["year"] = normalized_df[time_column].apply(extract_year_from_period)
    normalized_df["period_order"] = normalized_df[time_column].apply(extract_period_order)

    for column in EAFO_EV_FLEET_COLUMNS:
        normalized_df[column] = pd.to_numeric(
            normalized_df[column],
            errors="coerce",
        )

    normalized_df["ev_fleet"] = normalized_df[EAFO_EV_FLEET_COLUMNS].sum(
        axis=1,
        min_count=1,
    )

    normalized_df = normalized_df.dropna(
        subset=[
            "year",
            "period_order",
            "ev_fleet",
        ]
    ).copy()

    normalized_df["year"] = normalized_df["year"].astype(int)
    normalized_df["period_order"] = normalized_df["period_order"].astype(int)

    normalized_df = normalized_df.sort_values(
        by=[
            "year",
            "period_order",
        ],
        kind="mergesort",
    )

    annual_df = normalized_df.groupby(
        "year",
        as_index=False,
    ).tail(1)

    annual_df = annual_df[
        [
            "year",
            "ev_fleet",
            "BEV",
            "PHEV",
        ]
    ].sort_values("year").reset_index(drop=True)

    return annual_df


def normalize_eafo_recharging_points_df(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Normalizes EAFO public recharging point time series.

    Source:
    recharging_points_afir.csv

    Denominator for B1b:
    AC + DC

    For quarterly stock data, annual value = latest available quarter in year.
    """
    time_column = find_time_period_column(df)

    require_columns(
        df=df,
        required_columns=EAFO_RECHARGING_POINT_COLUMNS,
        context="EAFO recharging points CSV",
    )

    normalized_df = df.copy()

    normalized_df["year"] = normalized_df[time_column].apply(extract_year_from_period)
    normalized_df["period_order"] = normalized_df[time_column].apply(extract_period_order)

    for column in EAFO_RECHARGING_POINT_COLUMNS:
        normalized_df[column] = pd.to_numeric(
            normalized_df[column],
            errors="coerce",
        )

    normalized_df["public_recharging_points"] = normalized_df[
        EAFO_RECHARGING_POINT_COLUMNS
    ].sum(
        axis=1,
        min_count=1,
    )

    normalized_df = normalized_df.dropna(
        subset=[
            "year",
            "period_order",
            "public_recharging_points",
        ]
    ).copy()

    normalized_df["year"] = normalized_df["year"].astype(int)
    normalized_df["period_order"] = normalized_df["period_order"].astype(int)

    normalized_df = normalized_df.sort_values(
        by=[
            "year",
            "period_order",
        ],
        kind="mergesort",
    )

    annual_df = normalized_df.groupby(
        "year",
        as_index=False,
    ).tail(1)

    annual_df = annual_df[
        [
            "year",
            "public_recharging_points",
            "AC",
            "DC",
        ]
    ].sort_values("year").reset_index(drop=True)

    return annual_df


def fetch_eafo_b1b_for_country(
    country: str,
    start_year: int,
    end_year: int,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    """
    Fetches B1b for one country.

    B1b = (BEV + PHEV passenger cars and vans M1+N1) / (AC + DC public recharging points)
    """
    if start_year > end_year:
        raise ValueError("start_year cannot be greater than end_year.")

    discovery = discover_eafo_csv_urls_for_country(
        country=country,
        session=session,
    )

    ev_fleet_raw_df = read_eafo_csv_from_url(
        discovery.csv_urls["ev_fleet"],
        session=session,
    )

    recharging_points_raw_df = read_eafo_csv_from_url(
        discovery.csv_urls["recharging_points"],
        session=session,
    )

    ev_fleet_df = normalize_eafo_ev_fleet_df(ev_fleet_raw_df)

    recharging_points_df = normalize_eafo_recharging_points_df(
        recharging_points_raw_df
    )

    merged_df = ev_fleet_df.merge(
        recharging_points_df,
        on="year",
        how="inner",
    )

    merged_df = merged_df[
        (merged_df["year"] >= start_year)
        & (merged_df["year"] <= end_year)
    ].copy()

    merged_df = merged_df[merged_df["public_recharging_points"] > 0].copy()

    merged_df["value"] = (
        merged_df["ev_fleet"] / merged_df["public_recharging_points"]
    )

    retrieval_date = date.today().isoformat()

    output_df = pd.DataFrame(
        {
            "country": country,
            "year": merged_df["year"].astype(int),
            "indicator_id": "B1b_evs_per_public_charging_point",
            "value": merged_df["value"].astype(float),
            "unit": "evs_per_public_charging_point",
            "source": "eafo",
            "quality_status": "observed_api",
            "retrieval_date": retrieval_date,
            "source_url": (
                discovery.csv_urls["ev_fleet"]
                + " | "
                + discovery.csv_urls["recharging_points"]
            ),
            "notes": (
                "Calculated as EAFO BEV+PHEV passenger cars and vans M1+N1 "
                "divided by EAFO AFIR AC+DC public recharging points. "
                "Annual infrastructure value uses the latest available quarter."
            ),
            "raw_ev_fleet": merged_df["ev_fleet"].astype(float),
            "raw_bev": merged_df["BEV"].astype(float),
            "raw_phev": merged_df["PHEV"].astype(float),
            "raw_public_recharging_points": merged_df[
                "public_recharging_points"
            ].astype(float),
            "raw_ac_recharging_points": merged_df["AC"].astype(float),
            "raw_dc_recharging_points": merged_df["DC"].astype(float),
        }
    )

    return output_df.reset_index(drop=True)


def fetch_eafo_b1b_values(
    countries: list[str],
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []

    with requests.Session() as session:
        for country in countries:
            country_df = fetch_eafo_b1b_for_country(
                country=country,
                start_year=start_year,
                end_year=end_year,
                session=session,
            )

            frames.append(country_df)

    if not frames:
        return pd.DataFrame()

    return pd.concat(
        frames,
        ignore_index=True,
    )


def export_eafo_indicator_values(
    values_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if values_df.empty:
        raise ValueError("Cannot export empty EAFO values dataframe.")

    values_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path
