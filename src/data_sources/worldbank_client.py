from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pandas as pd
import requests


DATA360_API_BASE_URL = "https://data360api.worldbank.org"
DATA360_DATA_ENDPOINT = f"{DATA360_API_BASE_URL}/data360/data"
WORLD_BANK_REQUEST_TIMEOUT_SECONDS = 30


WORLD_BANK_TRILEMMA_INDICATORS = {
    "D1a_gdp_per_capita": {
        "database_id": "WB_WDI",
        "worldbank_indicator_code": "NY.GDP.PCAP.CD",
        "data360_indicator_code": "WB_WDI_NY_GDP_PCAP_CD",
        "unit": "current_usd_per_capita",
        "notes": "GDP per capita, current US dollars.",
    },
    "D1b_gdp_growth": {
        "database_id": "WB_WDI",
        "worldbank_indicator_code": "NY.GDP.MKTP.KD.ZG",
        "data360_indicator_code": "WB_WDI_NY_GDP_MKTP_KD_ZG",
        "unit": "percent",
        "notes": "GDP growth, annual percentage.",
    },
    "D2a_regulatory_quality": {
        "database_id": "WB_WGI",
        "worldbank_indicator_code": "GOV_WGI_RQ",
        "data360_indicator_code": "GOV_WGI_RQ",
        "preferred_unit_measure": "WGI_SC",
        "unit_measure_preference_order": [
            "WGI_SC",
            "WGI_SCORE",
            "SCORE",
            "SC",
            "WGI_PR",
            "PERCENTILE",
            "RANK",
            "PR",
            "ESTIMATE",
            "EST",
        ],
        "unit": "wgi_score_0_100",
        "max_available_year": 2024,
        "notes": "Regulatory Quality: WGI score on a 0-100 scale.",
    },
    "D2b_political_stability": {
        "database_id": "WB_WGI",
        "worldbank_indicator_code": "GOV_WGI_PV",
        "data360_indicator_code": "GOV_WGI_PV",
        "preferred_unit_measure": "WGI_SC",
        "unit_measure_preference_order": [
            "WGI_SC",
            "WGI_SCORE",
            "SCORE",
            "SC",
            "WGI_PR",
            "PERCENTILE",
            "RANK",
            "PR",
            "ESTIMATE",
            "EST",
        ],
        "unit": "wgi_score_0_100",
        "max_available_year": 2024,
        "notes": (
            "Political Stability and Absence of Violence/Terrorism: "
            "WGI score on a 0-100 scale."
        ),
    },
    "D2c_government_effectiveness": {
        "database_id": "WB_WGI",
        "worldbank_indicator_code": "GOV_WGI_GE",
        "data360_indicator_code": "GOV_WGI_GE",
        "preferred_unit_measure": "WGI_SC",
        "unit_measure_preference_order": [
            "WGI_SC",
            "WGI_SCORE",
            "SCORE",
            "SC",
            "WGI_PR",
            "PERCENTILE",
            "RANK",
            "PR",
            "ESTIMATE",
            "EST",
        ],
        "unit": "wgi_score_0_100",
        "max_available_year": 2024,
        "notes": "Government Effectiveness: WGI score on a 0-100 scale.",
    },
    "D3a_rd_expenditure_to_gdp": {
        "database_id": "WB_WDI",
        "worldbank_indicator_code": "GB.XPD.RSDV.GD.ZS",
        "data360_indicator_code": "WB_WDI_GB_XPD_RSDV_GD_ZS",
        "unit": "percent_of_gdp",
        "notes": "Research and development expenditure as percentage of GDP.",
    },
    "D3b_digital_readiness_proxy": {
        "database_id": "WB_WDI",
        "worldbank_indicator_code": "IT.NET.USER.ZS",
        "data360_indicator_code": "WB_WDI_IT_NET_USER_ZS",
        "unit": "percent_of_population",
        "notes": "Individuals using the Internet as percentage of population.",
    },
}


def resolve_worldbank_year_range(
    selected_year: int | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
) -> tuple[int, int]:
    if selected_year is not None and (start_year is not None or end_year is not None):
        raise ValueError("Use either selected_year or start_year/end_year, not both.")

    if selected_year is not None:
        return selected_year, selected_year

    if start_year is None and end_year is None:
        raise ValueError(
            "Either selected_year or both start_year and end_year must be provided."
        )

    if start_year is None or end_year is None:
        raise ValueError(
            "Both start_year and end_year must be provided for range fetch."
        )

    if start_year > end_year:
        raise ValueError("start_year cannot be greater than end_year.")

    return start_year, end_year


def build_worldbank_country_segment(
    countries_config: dict[str, Any],
    selected_countries: list[str] | None = None,
) -> str:
    countries = countries_config["countries"]

    if selected_countries is None:
        selected_countries = list(countries.keys())

    codes: list[str] = []

    for country_name in selected_countries:
        if country_name not in countries:
            raise ValueError(f"Country is not defined in countries.yaml: {country_name}")

        worldbank_code = countries[country_name].get("worldbank_code")

        if not worldbank_code:
            raise ValueError(
                f"Country '{country_name}' does not have worldbank_code in countries.yaml."
            )

        codes.append(str(worldbank_code).upper())

    return ";".join(codes)


def split_country_segment(country_segment: str) -> list[str]:
    return [
        country_code.strip().upper()
        for country_code in country_segment.replace(",", ";").split(";")
        if country_code.strip()
    ]


def build_iso3_to_country_name_map(
    countries_config: dict[str, Any],
) -> dict[str, str]:
    countries = countries_config["countries"]

    return {
        str(metadata["worldbank_code"]).upper(): country_name
        for country_name, metadata in countries.items()
        if metadata.get("worldbank_code")
    }


def infer_data360_indicator_code(
    indicator_code: str,
    database_id: str,
) -> str:
    indicator_code = str(indicator_code).strip()

    if not indicator_code:
        raise ValueError("indicator_code cannot be empty.")

    if indicator_code.startswith("WB_"):
        return indicator_code

    if database_id == "WB_WGI" and indicator_code.startswith("GOV_WGI_"):
        return indicator_code

    return f"{database_id}_{indicator_code.replace('.', '_')}"


def parse_float_or_none(value: Any) -> float | None:
    if value is None:
        return None

    value_text = str(value).strip()

    if not value_text:
        return None

    try:
        return float(value_text)
    except ValueError:
        return None


def parse_int_or_none(value: Any) -> int | None:
    if value is None:
        return None

    value_text = str(value).strip()

    if not value_text:
        return None

    try:
        return int(value_text)
    except ValueError:
        return None


def build_data360_source_url(params: dict[str, Any]) -> str:
    return f"{DATA360_DATA_ENDPOINT}?{urlencode(params)}"


def fetch_data360_indicator_for_country(
    country_code: str,
    database_id: str,
    indicator_code: str,
    start_year: int | None = None,
    end_year: int | None = None,
    unit_measure: str | None = None,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    if start_year is not None and end_year is not None and start_year > end_year:
        raise ValueError("start_year cannot be greater than end_year.")

    active_session = session or requests.Session()

    data360_indicator_code = infer_data360_indicator_code(
        indicator_code=indicator_code,
        database_id=database_id,
    )

    base_params: dict[str, Any] = {
        "DATABASE_ID": database_id,
        "INDICATOR": data360_indicator_code,
        "REF_AREA": country_code,
        "FREQ": "A",
        "format": "json",
    }

    # Parasti nelietojam WB_WGI filtrēšanai, jo dažiem WGI pieprasījumiem
    # UNIT_MEASURE API pusē atgriež tukšu rezultātu.
    if unit_measure is not None:
        base_params["UNIT_MEASURE"] = unit_measure

    if start_year is not None:
        base_params["timePeriodFrom"] = str(start_year)

    if end_year is not None:
        base_params["timePeriodTo"] = str(end_year)

    all_records: list[dict[str, Any]] = []
    skip = 0

    while True:
        params = dict(base_params)
        params["skip"] = skip

        response = active_session.get(
            DATA360_DATA_ENDPOINT,
            params=params,
            timeout=WORLD_BANK_REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()

        payload = response.json()

        if not isinstance(payload, dict):
            raise ValueError(
                "Unexpected Data360 API response structure. "
                "Expected a dictionary with count and value. "
                f"Database: {database_id}; indicator: {data360_indicator_code}; "
                f"country: {country_code}; response preview: {str(payload)[:500]}"
            )

        records = payload.get("value") or []

        if not isinstance(records, list):
            raise ValueError(
                "Unexpected Data360 API records structure. "
                "Expected payload['value'] to be a list. "
                f"Database: {database_id}; indicator: {data360_indicator_code}; "
                f"country: {country_code}; records preview: {str(records)[:500]}"
            )

        if not records:
            break

        all_records.extend(records)

        total_count = parse_int_or_none(payload.get("count")) or len(all_records)
        skip += len(records)

        if skip >= total_count:
            break

        if len(records) < 1000:
            break

    parsed_rows: list[dict[str, Any]] = []

    for record in all_records:
        if not isinstance(record, dict):
            continue

        parsed_year = parse_int_or_none(record.get("TIME_PERIOD"))
        parsed_value = parse_float_or_none(record.get("OBS_VALUE"))

        if parsed_year is None or parsed_value is None:
            continue

        parsed_rows.append(
            {
                "countryiso3code": record.get("REF_AREA") or country_code,
                "country_name_worldbank": None,
                "country_code_worldbank": record.get("REF_AREA") or country_code,
                "year": parsed_year,
                "worldbank_indicator_code": record.get("INDICATOR")
                or data360_indicator_code,
                "value": parsed_value,
                "obs_status": record.get("OBS_STATUS"),
                "decimal": record.get("DECIMALS"),
                "database_id": record.get("DATABASE_ID") or database_id,
                "data_source": record.get("DATA_SOURCE"),
                "unit_measure": record.get("UNIT_MEASURE"),
                "unit_type": record.get("UNIT_TYPE"),
                "unit_mult": record.get("UNIT_MULT"),
                "latest_data": record.get("LATEST_DATA"),
                "comment_ts": record.get("COMMENT_TS"),
                "sex": record.get("SEX"),
                "age": record.get("AGE"),
                "urbanisation": record.get("URBANISATION"),
                "comp_breakdown_1": record.get("COMP_BREAKDOWN_1"),
                "comp_breakdown_2": record.get("COMP_BREAKDOWN_2"),
                "comp_breakdown_3": record.get("COMP_BREAKDOWN_3"),
            }
        )

    return pd.DataFrame(parsed_rows)


def parse_legacy_worldbank_v2_payload(
    payload: Any,
    indicator_code: str,
) -> pd.DataFrame:
    if not isinstance(payload, list) or len(payload) < 2:
        raise ValueError(
            "Unexpected World Bank API response structure. "
            "Expected a list with metadata and records. "
            f"Indicator code: {indicator_code}; "
            f"response preview: {str(payload)[:500]}"
        )

    records = payload[1]

    if records is None:
        return pd.DataFrame(
            columns=[
                "countryiso3code",
                "country_name_worldbank",
                "year",
                "worldbank_indicator_code",
                "value",
                "obs_status",
                "decimal",
            ]
        )

    if not isinstance(records, list):
        raise ValueError(
            "Unexpected World Bank API records structure. "
            "Expected records to be a list or None. "
            f"Indicator code: {indicator_code}; "
            f"records preview: {str(records)[:500]}"
        )

    parsed_rows: list[dict[str, Any]] = []

    for record in records:
        if not isinstance(record, dict):
            continue

        raw_value = record.get("value")
        raw_year = record.get("date")

        parsed_value = parse_float_or_none(raw_value)
        parsed_year = parse_int_or_none(raw_year)

        if parsed_value is None or parsed_year is None:
            continue

        country_info = record.get("country") or {}
        indicator_info = record.get("indicator") or {}

        parsed_rows.append(
            {
                "countryiso3code": record.get("countryiso3code"),
                "country_name_worldbank": (
                    country_info.get("value")
                    if isinstance(country_info, dict)
                    else None
                ),
                "country_code_worldbank": (
                    country_info.get("id")
                    if isinstance(country_info, dict)
                    else None
                ),
                "year": parsed_year,
                "worldbank_indicator_code": (
                    indicator_info.get("id")
                    if isinstance(indicator_info, dict)
                    else indicator_code
                )
                or indicator_code,
                "value": parsed_value,
                "obs_status": record.get("obs_status"),
                "decimal": record.get("decimal"),
            }
        )

    return pd.DataFrame(parsed_rows)


def fetch_worldbank_indicator(
    country_segment: str,
    indicator_code: str,
    start_year: int | None = None,
    end_year: int | None = None,
    source_id: str | None = None,
    session: requests.Session | None = None,
    database_id: str = "WB_WDI",
    unit_measure: str | None = None,
) -> pd.DataFrame:
    country_codes = split_country_segment(country_segment)

    if not country_codes:
        return pd.DataFrame()

    frames: list[pd.DataFrame] = []

    for country_code in country_codes:
        frame = fetch_data360_indicator_for_country(
            country_code=country_code,
            database_id=database_id,
            indicator_code=indicator_code,
            start_year=start_year,
            end_year=end_year,
            unit_measure=unit_measure,
            session=session,
        )

        frames.append(frame)

    if not frames:
        return pd.DataFrame()

    return pd.concat(frames, ignore_index=True)


def build_selection_text(df: pd.DataFrame) -> pd.Series:
    text_columns = [
        "unit_measure",
        "unit_type",
        "comment_ts",
        "comp_breakdown_1",
        "comp_breakdown_2",
        "comp_breakdown_3",
        "data_source",
    ]

    available_columns = [column for column in text_columns if column in df.columns]

    if not available_columns:
        return pd.Series([""] * len(df), index=df.index)

    text_series = pd.Series([""] * len(df), index=df.index)

    for column in available_columns:
        text_series = (
            text_series
            + " "
            + df[column].fillna("").astype(str).str.strip().str.upper()
        )

    return text_series.str.strip()


def select_preferred_data360_unit_measure(
    raw_df: pd.DataFrame,
    metadata: dict[str, Any],
) -> pd.DataFrame:
    """
    WB_WGI atgriež vairākas rindas vienam country/year/indicator.
    Šī funkcija izvēlas vienu piemērotāko rindu un beigās obligāti
    deduplikē pēc countryiso3code + year + worldbank_indicator_code.
    """
    if raw_df.empty:
        return raw_df

    if metadata.get("database_id") != "WB_WGI":
        return raw_df

    dedup_keys = [
        "countryiso3code",
        "year",
        "worldbank_indicator_code",
    ]

    missing_dedup_keys = [key for key in dedup_keys if key not in raw_df.columns]

    if missing_dedup_keys:
        return raw_df.drop_duplicates(keep="first")

    df = raw_df.copy()

    df["_selection_text"] = build_selection_text(df)

    unit_measure_norm = (
        df["unit_measure"].fillna("").astype(str).str.strip().str.upper()
        if "unit_measure" in df.columns
        else pd.Series([""] * len(df), index=df.index)
    )

    df["_unit_measure_norm"] = unit_measure_norm

    preferred_unit_measure = metadata.get("preferred_unit_measure")
    preference_order = metadata.get(
        "unit_measure_preference_order",
        [
            "WGI_SC",
            "WGI_SCORE",
            "SCORE",
            "SC",
            "WGI_PR",
            "PERCENTILE",
            "RANK",
            "PR",
            "ESTIMATE",
            "EST",
        ],
    )

    excluded_keywords = [
        "LOWER",
        "UPPER",
        "BOUND",
        "LB",
        "UB",
        "STD",
        "STANDARD",
        "ERROR",
        "SE",
        "COUNT",
        "SOURCE",
        "SOURCES",
        "SRC",
        "NUMBER",
        "NUM",
        "N_SOURCE",
        "NSOURCE",
    ]

    df["_priority"] = 1000

    if preferred_unit_measure:
        preferred_norm = str(preferred_unit_measure).strip().upper()
        df.loc[df["_unit_measure_norm"] == preferred_norm, "_priority"] = 0

    for rank, preferred_keyword in enumerate(preference_order, start=10):
        keyword = str(preferred_keyword).strip().upper()

        if not keyword:
            continue

        mask = df["_selection_text"].str.contains(keyword, regex=False, na=False)
        df.loc[mask, "_priority"] = df.loc[mask, "_priority"].clip(upper=rank)

    for excluded_keyword in excluded_keywords:
        mask = df["_selection_text"].str.contains(
            excluded_keyword,
            regex=False,
            na=False,
        )
        df.loc[mask, "_priority"] = df.loc[mask, "_priority"] + 500

    # WGI score vajadzētu būt 0-100 skalā.
    # Ja vērtība nav šajā intervālā, to neatmetam, bet pazeminām prioritāti.
    value_in_score_range = df["value"].between(0, 100, inclusive="both")
    df.loc[~value_in_score_range, "_priority"] = df.loc[
        ~value_in_score_range,
        "_priority",
    ] + 250

    # Tukša atlases metadata = zemāka prioritāte.
    empty_selection_text = df["_selection_text"].str.len() == 0
    df.loc[empty_selection_text, "_priority"] = df.loc[
        empty_selection_text,
        "_priority",
    ] + 100

    df = df.sort_values(
        by=dedup_keys + ["_priority"],
        ascending=True,
        kind="mergesort",
    )

    selected_df = df.drop_duplicates(
        subset=dedup_keys,
        keep="first",
    )

    return selected_df.drop(
        columns=[
            "_selection_text",
            "_unit_measure_norm",
            "_priority",
        ],
        errors="ignore",
    )


def standardize_worldbank_indicator_values(
    raw_df: pd.DataFrame,
    countries_config: dict[str, Any],
    indicator_id: str,
    unit: str,
    source_url: str,
    notes: str,
) -> pd.DataFrame:
    output_columns = [
        "country",
        "year",
        "indicator_id",
        "value",
        "unit",
        "source",
        "quality_status",
        "retrieval_date",
        "source_url",
        "notes",
        "raw_database_id",
        "raw_worldbank_indicator_code",
        "raw_unit_measure",
        "raw_unit_type",
        "raw_comment_ts",
        "raw_comp_breakdown_1",
        "raw_comp_breakdown_2",
        "raw_comp_breakdown_3",
    ]

    if raw_df.empty:
        return pd.DataFrame(columns=output_columns)

    required_columns = {
        "year",
        "worldbank_indicator_code",
        "value",
    }

    missing_columns = required_columns - set(raw_df.columns)

    if missing_columns:
        raise ValueError(
            "World Bank/Data360 raw dataframe is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    iso3_to_country = build_iso3_to_country_name_map(countries_config)

    countries = countries_config["countries"]

    worldbank_name_to_country = {
        country_name.strip().lower(): country_name
        for country_name in countries.keys()
    }

    for country_name, metadata in countries.items():
        aliases = metadata.get("aliases", [])

        for alias in aliases:
            worldbank_name_to_country[str(alias).strip().lower()] = country_name

    standardized_rows: list[dict[str, Any]] = []
    retrieval_date = date.today().isoformat()

    for _, row in raw_df.iterrows():
        project_country: str | None = None

        iso3_code = row.get("countryiso3code")

        if pd.notna(iso3_code):
            project_country = iso3_to_country.get(str(iso3_code).upper())

        if project_country is None:
            worldbank_country_name = row.get("country_name_worldbank")

            if pd.notna(worldbank_country_name):
                project_country = worldbank_name_to_country.get(
                    str(worldbank_country_name).strip().lower()
                )

        if project_country is None:
            continue

        standardized_rows.append(
            {
                "country": project_country,
                "year": int(row["year"]),
                "indicator_id": indicator_id,
                "value": float(row["value"]),
                "unit": unit,
                "source": "worldbank_data360",
                "quality_status": "observed_api",
                "retrieval_date": retrieval_date,
                "source_url": source_url,
                "notes": notes,
                "raw_database_id": row.get("database_id"),
                "raw_worldbank_indicator_code": row.get("worldbank_indicator_code"),
                "raw_unit_measure": row.get("unit_measure"),
                "raw_unit_type": row.get("unit_type"),
                "raw_comment_ts": row.get("comment_ts"),
                "raw_comp_breakdown_1": row.get("comp_breakdown_1"),
                "raw_comp_breakdown_2": row.get("comp_breakdown_2"),
                "raw_comp_breakdown_3": row.get("comp_breakdown_3"),
            }
        )

    standardized_df = pd.DataFrame(standardized_rows, columns=output_columns)

    if standardized_df.empty:
        return standardized_df

    standardized_df = standardized_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ],
        kind="mergesort",
    )

    standardized_df = standardized_df.drop_duplicates(
        subset=[
            "country",
            "year",
            "indicator_id",
        ],
        keep="first",
    ).reset_index(drop=True)

    return standardized_df


def fetch_worldbank_trilemma_values(
    countries_config: dict[str, Any],
    selected_year: int | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    selected_countries: list[str] | None = None,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    resolved_start_year, resolved_end_year = resolve_worldbank_year_range(
        selected_year=selected_year,
        start_year=start_year,
        end_year=end_year,
    )

    country_segment = build_worldbank_country_segment(
        countries_config=countries_config,
        selected_countries=selected_countries,
    )

    standardized_frames: list[pd.DataFrame] = []

    for indicator_id, metadata in WORLD_BANK_TRILEMMA_INDICATORS.items():
        database_id = metadata["database_id"]
        data360_indicator_code = metadata["data360_indicator_code"]

        # Svarīgi: WB_WGI nefiltrējam API pusē ar UNIT_MEASURE.
        # Paņemam visus ierakstus un pēc tam atlasām lokāli.
        unit_measure = None

        indicator_start_year = resolved_start_year
        indicator_end_year = resolved_end_year

        max_available_year = metadata.get("max_available_year")

        if max_available_year is not None:
            indicator_end_year = min(indicator_end_year, int(max_available_year))

        if indicator_start_year > indicator_end_year:
            continue

        raw_df = fetch_worldbank_indicator(
            country_segment=country_segment,
            indicator_code=data360_indicator_code,
            start_year=indicator_start_year,
            end_year=indicator_end_year,
            source_id=None,
            session=session,
            database_id=database_id,
            unit_measure=unit_measure,
        )

        raw_df = select_preferred_data360_unit_measure(
            raw_df=raw_df,
            metadata=metadata,
        )

        source_params = {
            "DATABASE_ID": database_id,
            "INDICATOR": data360_indicator_code,
            "REF_AREA": country_segment,
            "FREQ": "A",
            "timePeriodFrom": indicator_start_year,
            "timePeriodTo": indicator_end_year,
            "skip": 0,
            "format": "json",
        }

        source_url = build_data360_source_url(source_params)

        standardized_df = standardize_worldbank_indicator_values(
            raw_df=raw_df,
            countries_config=countries_config,
            indicator_id=indicator_id,
            unit=metadata["unit"],
            source_url=source_url,
            notes=metadata["notes"],
        )

        standardized_frames.append(standardized_df)

    if not standardized_frames:
        return pd.DataFrame()

    combined_df = pd.concat(
        standardized_frames,
        ignore_index=True,
    )

    if combined_df.empty:
        return combined_df

    combined_df = combined_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ],
        kind="mergesort",
    ).reset_index(drop=True)

    combined_df = combined_df.drop_duplicates(
        subset=[
            "country",
            "year",
            "indicator_id",
        ],
        keep="first",
    ).reset_index(drop=True)

    return combined_df


def export_worldbank_trilemma_values(
    values_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if values_df.empty:
        raise ValueError("Cannot export empty World Bank/Data360 values dataframe.")

    values_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path