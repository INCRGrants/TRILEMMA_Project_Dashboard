from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


EAFO_BASE_URL = "https://alternative-fuels-observatory.ec.europa.eu"

COUNTRY_SLUGS = {
    "Latvia": "latvia",
    "Estonia": "estonia",
    "Lithuania": "lithuania",
    "Sweden": "sweden",
}

CANDIDATE_FILES = [
    "fleet_light_electric_vehicles_total_number.csv",
    "af_passenger_cars_and_vans_m1_n1_by_type.csv",
    "total_number_of_af_passenger_cars_and_vans_m1_n1.csv",
    "growth_of_passenger_cars_and_vans_vehicle_fleet_m1_n1.csv",
    "fleet_m1_total_number.csv",
    "fleet_n1_total_number.csv",
]


def normalize_eafo_url(raw_url: str) -> str:
    value = str(raw_url).strip()
    value = value.replace("\\/", "/")
    value = value.replace("&amp;", "&")

    if value.startswith("//"):
        value = "https:" + value

    if value.startswith("/"):
        value = urljoin(EAFO_BASE_URL, value)

    return value


def fetch_text(url: str) -> str:
    response = requests.get(
        url,
        timeout=60,
        headers={
            "User-Agent": "TRILEMMA-Research-Prototype/1.0",
            "Accept": "text/html,text/csv,*/*",
        },
    )
    response.raise_for_status()
    return response.text


def find_csv_url_in_html(
    html: str,
    country_slug: str,
    csv_file_name: str,
) -> str | None:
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
        return normalize_eafo_url(match.group(0))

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
        return normalize_eafo_url(match.group(0))

    return None


def discover_candidate_urls(country_slug: str) -> dict[str, str]:
    page_urls = [
        f"{EAFO_BASE_URL}/transport-mode/road/{country_slug}",
        f"{EAFO_BASE_URL}/transport-mode/road/{country_slug}/vehicles-and-fleet",
        f"{EAFO_BASE_URL}/transport-mode/road/{country_slug}/infrastructure",
    ]

    discovered: dict[str, str] = {}

    for page_url in page_urls:
        html = fetch_text(page_url)

        for candidate_file in CANDIDATE_FILES:
            if candidate_file in discovered:
                continue

            found_url = find_csv_url_in_html(
                html=html,
                country_slug=country_slug,
                csv_file_name=candidate_file,
            )

            if found_url:
                discovered[candidate_file] = found_url

    return discovered


def read_csv_url(url: str) -> pd.DataFrame:
    text = fetch_text(url)

    try:
        return pd.read_csv(pd.io.common.StringIO(text))
    except Exception:
        return pd.read_csv(pd.io.common.StringIO(text), sep=";")


def detect_time_column(df: pd.DataFrame) -> str | None:
    candidates = [
        "YEAR",
        "Year",
        "year",
        "QUARTER",
        "Quarter",
        "quarter",
        "TIME_PERIOD",
        "Date",
        "date",
    ]

    for candidate in candidates:
        if candidate in df.columns:
            return candidate

    return None


def extract_year(value: object) -> int | None:
    match = re.search(r"(20\d{2}|19\d{2})", str(value))

    if not match:
        return None

    return int(match.group(1))


def numeric_columns(df: pd.DataFrame) -> list[str]:
    result: list[str] = []

    for column in df.columns:
        lowered = str(column).lower()

        if any(
            keyword in lowered
            for keyword in [
                "year",
                "quarter",
                "time",
                "date",
                "country",
                "geo",
                "unit",
            ]
        ):
            continue

        values = pd.to_numeric(
            df[column],
            errors="coerce",
        )

        if values.notna().sum() > 0:
            result.append(column)

    return result


def summarize_candidate(
    country: str,
    file_name: str,
    url: str,
    df: pd.DataFrame,
) -> list[dict[str, object]]:
    time_column = detect_time_column(df)
    nums = numeric_columns(df)

    rows: list[dict[str, object]] = []

    if time_column is None or not nums:
        rows.append(
            {
                "country": country,
                "file_name": file_name,
                "status": "no_time_or_numeric_columns",
                "time_column": time_column,
                "numeric_columns": ";".join(nums),
                "year": "",
                "row_sum": "",
                "max_numeric_value": "",
                "url": url,
            }
        )
        return rows

    temp_df = df.copy()
    temp_df["year_detected"] = temp_df[time_column].apply(extract_year)

    for column in nums:
        temp_df[column] = pd.to_numeric(
            temp_df[column],
            errors="coerce",
        )

    temp_df["row_sum"] = temp_df[nums].sum(
        axis=1,
        min_count=1,
    )

    temp_df["max_numeric_value"] = temp_df[nums].max(
        axis=1,
        skipna=True,
    )

    temp_df = temp_df.dropna(subset=["year_detected"]).copy()
    temp_df["year_detected"] = temp_df["year_detected"].astype(int)

    for year in [2020, 2021, 2022, 2023, 2024, 2025]:
        year_df = temp_df[temp_df["year_detected"] == year]

        if year_df.empty:
            continue

        last_row = year_df.tail(1).iloc[0]

        rows.append(
            {
                "country": country,
                "file_name": file_name,
                "status": "ok",
                "time_column": time_column,
                "numeric_columns": ";".join(nums),
                "year": year,
                "row_sum": float(last_row["row_sum"])
                if pd.notna(last_row["row_sum"])
                else "",
                "max_numeric_value": float(last_row["max_numeric_value"])
                if pd.notna(last_row["max_numeric_value"])
                else "",
                "url": url,
            }
        )

    return rows


def main() -> None:
    output_dir = Path("data/interim/eafo_inspection")
    output_dir.mkdir(parents=True, exist_ok=True)

    summary_rows: list[dict[str, object]] = []

    for country, country_slug in COUNTRY_SLUGS.items():
        print("\n" + "=" * 90)
        print(f"COUNTRY: {country}")
        print("=" * 90)

        discovered = discover_candidate_urls(country_slug)

        for file_name in CANDIDATE_FILES:
            url = discovered.get(file_name)

            print("\n" + "-" * 90)
            print(file_name)
            print("-" * 90)

            if not url:
                print("NOT FOUND")
                summary_rows.append(
                    {
                        "country": country,
                        "file_name": file_name,
                        "status": "not_found",
                        "time_column": "",
                        "numeric_columns": "",
                        "year": "",
                        "row_sum": "",
                        "max_numeric_value": "",
                        "url": "",
                    }
                )
                continue

            print(f"URL: {url}")

            df = read_csv_url(url)

            print("\nColumns:")
            print(df.columns.tolist())

            print("\nHead:")
            print(df.head(12).to_string(index=False))

            print("\nTail:")
            print(df.tail(12).to_string(index=False))

            summary_rows.extend(
                summarize_candidate(
                    country=country,
                    file_name=file_name,
                    url=url,
                    df=df,
                )
            )

    summary_df = pd.DataFrame(summary_rows)

    summary_path = output_dir / "eafo_fleet_candidate_summary.csv"

    summary_df.to_csv(
        summary_path,
        index=False,
        encoding="utf-8-sig",
    )

    print("\n" + "=" * 90)
    print("SUMMARY SAVED")
    print("=" * 90)
    print(summary_path)

    print("\nCompact summary for 2024:")
    compact_df = summary_df[
        summary_df["year"].astype(str).eq("2024")
    ][
        [
            "country",
            "file_name",
            "status",
            "time_column",
            "numeric_columns",
            "row_sum",
            "max_numeric_value",
        ]
    ]

    print(compact_df.to_string(index=False))


if __name__ == "__main__":
    main()