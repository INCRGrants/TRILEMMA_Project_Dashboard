#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TRILEMMA v2 raw data fetcher
============================

Purpose
-------
Downloads auditable raw source data for the 32 TRILEMMA v2 indicators.
It does NOT calculate final scores. It only creates a reproducible raw-data layer:

    data/raw/trilemma_raw/<run_timestamp>/
        _manifest.csv
        _errors.csv
        _indicator_source_map.csv
        eurostat/*.json
        worldbank/*.json
        ember/*.json
        entsoe/*.xml
        owid/*.csv
        manual_public/manual_public_template.csv

Run from project root:

    python tools/fetch_trilemma_raw_data.py --start-year 2020 --end-year 2025

Optional API keys:

    set ENTSOE_API_KEY=your_entsoe_token
    set EMBER_API_KEY=your_ember_token

PowerShell examples:

    $env:ENTSOE_API_KEY="..."
    $env:EMBER_API_KEY="..."
    python tools\fetch_trilemma_raw_data.py --start-year 2020 --end-year 2025

Notes
-----
1) World Bank, Eurostat and OWID are public and do not need API keys.
2) ENTSO-E Transparency Platform needs an API security token.
3) Ember API requires an API key according to the current Ember API documentation.
4) manual_public indicators cannot be fully automated. This script creates a manual
   template with source URL and accessed-date columns. A2b is also templated because ENTSO-E A61 day-ahead forecasted NTC publication is optional and may return no usable TimeSeries for Baltic borders.
5) Eurostat downloads are intentionally raw/broad by dataset + geo + time, because
   final indicator-specific filtering belongs in the processing layer.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from typing import Any, Iterable

try:
    import requests
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: requests. Install with: pip install requests"
    ) from exc


# -----------------------------------------------------------------------------
# Core TRILEMMA countries
# -----------------------------------------------------------------------------

COUNTRIES: dict[str, dict[str, str]] = {
    "Latvia": {
        "iso2": "LV",
        "iso3": "LVA",
        "worldbank": "LVA",
        "ember": "LVA",
        "entsoe_eic": "10YLV-1001A00074",
    },
    "Estonia": {
        "iso2": "EE",
        "iso3": "EST",
        "worldbank": "EST",
        "ember": "EST",
        "entsoe_eic": "10Y1001A1001A39I",
    },
    "Lithuania": {
        "iso2": "LT",
        "iso3": "LTU",
        "worldbank": "LTU",
        "ember": "LTU",
        "entsoe_eic": "10YLT-1001A0008Q",
    },
    "Sweden": {
        "iso2": "SE",
        "iso3": "SWE",
        "worldbank": "SWE",
        "ember": "SWE",
        # Sweden has several bidding zones. National SE is not valid for all ENTSO-E queries.
        # SE4 is included as the closest Baltic-facing proxy for price/interconnection checks.
        "entsoe_eic": "10Y1001A1001A47J",  # SE4
    },
}

PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]
REFERENCE_COUNTRY = "Sweden"


# -----------------------------------------------------------------------------
# Indicator/source map from the current 32-indicator TRILEMMA methodology
# -----------------------------------------------------------------------------

INDICATOR_SOURCE_MAP: list[dict[str, str]] = [
    {"indicator_id": "A1b_import_dependence", "source": "eurostat", "raw_group": "eurostat:nrg_ind_id"},
    {"indicator_id": "A1c_electricity_generation_diversity", "source": "ember", "raw_group": "ember:electricity-generation/yearly"},
    {"indicator_id": "A2a_domestic_generation_to_consumption", "source": "ember", "raw_group": "ember:generation+demand"},
    {"indicator_id": "A2b_interconnection_capacity_to_demand", "source": "manual_public_entsoe", "raw_group": "manual_public:interconnection_capacity + entsoe:A65_load"},
    {"indicator_id": "A2c_storage_capacity_to_demand", "source": "manual_public", "raw_group": "manual_public"},
    {"indicator_id": "A2d_balancing_need_proxy", "source": "entsoe", "raw_group": "entsoe:A65_load + entsoe:A44_price"},
    {"indicator_id": "A2e_peak_load_pressure", "source": "entsoe", "raw_group": "entsoe:A65_load"},
    {"indicator_id": "A2f_grid_congestion_price_spread", "source": "entsoe", "raw_group": "entsoe:A44_price"},
    {"indicator_id": "A2g_demand_side_flexibility_gap", "source": "entsoe", "raw_group": "entsoe:A65_load + entsoe:A44_price"},
    {"indicator_id": "B1a_residential_electricity_consumption_per_capita", "source": "eurostat", "raw_group": "eurostat:nrg_d_hhq + population"},
    {"indicator_id": "B1b_evs_per_public_charging_point", "source": "manual_public", "raw_group": "manual_public"},
    {"indicator_id": "B2c_energy_efficiency_target_progress", "source": "eurostat", "raw_group": "eurostat:nrg_ind_eff"},
    {"indicator_id": "B3a_electricity_price_to_gdp_per_capita", "source": "eurostat_worldbank", "raw_group": "eurostat:nrg_pc_204 + worldbank:GDP"},
    {"indicator_id": "B3b_gas_price_to_gdp_per_capita", "source": "eurostat_worldbank", "raw_group": "eurostat:nrg_pc_202 + worldbank:GDP"},
    {"indicator_id": "B3d_household_affordability_pressure", "source": "eurostat", "raw_group": "eurostat:nrg_pc_204+nrg_pc_202+nrg_d_hhq"},
    {"indicator_id": "B3e_energy_price_volatility", "source": "entsoe", "raw_group": "entsoe:A44_price"},
    {"indicator_id": "C1a_final_energy_intensity", "source": "eurostat", "raw_group": "eurostat:nrg_ind_ei"},
    {"indicator_id": "C1c_transmission_distribution_losses", "source": "eurostat", "raw_group": "eurostat:nrg_bal_c; optional worldbank:EG.ELC.LOSS.ZS"},
    {"indicator_id": "C2a_ghg_emissions_from_energy_trend", "source": "eurostat", "raw_group": "eurostat:env_air_gge"},
    {"indicator_id": "C2b_low_carbon_electricity_generation", "source": "ember", "raw_group": "ember:electricity-generation/yearly"},
    {"indicator_id": "C3a_co2_intensity", "source": "ember_owid", "raw_group": "ember:carbon-intensity/yearly + owid_energy"},
    {"indicator_id": "C3b_co2_per_capita", "source": "owid", "raw_group": "owid_co2"},
    {"indicator_id": "C3f_nox_per_capita", "source": "eurostat_eea", "raw_group": "eurostat:env_air_emis + population"},
    {"indicator_id": "C3g_so2_per_capita", "source": "eurostat_eea", "raw_group": "eurostat:env_air_emis + population"},
    {"indicator_id": "C3h_nh3_per_capita", "source": "eurostat_eea", "raw_group": "eurostat:env_air_emis + population"},
    {"indicator_id": "D1a_gdp_per_capita", "source": "worldbank", "raw_group": "worldbank:NY.GDP.PCAP.CD"},
    {"indicator_id": "D1b_gdp_growth", "source": "worldbank", "raw_group": "worldbank:NY.GDP.MKTP.KD.ZG"},
    {"indicator_id": "D2a_regulatory_quality", "source": "worldbank_wgi", "raw_group": "worldbank:WGI RQ.EST"},
    {"indicator_id": "D2b_political_stability", "source": "worldbank_wgi", "raw_group": "worldbank:WGI PV.EST"},
    {"indicator_id": "D2c_government_effectiveness", "source": "worldbank_wgi", "raw_group": "worldbank:WGI GE.EST"},
    {"indicator_id": "D3a_rd_expenditure_to_gdp", "source": "eurostat", "raw_group": "eurostat:rd_e_gerdtot; optional worldbank:GB.XPD.RSDV.GD.ZS"},
    {"indicator_id": "D3b_digital_readiness_proxy", "source": "eurostat", "raw_group": "eurostat:isoc_ci_in_h or isoc_sk_dskl_i21"},
]


# -----------------------------------------------------------------------------
# Raw endpoint definitions
# -----------------------------------------------------------------------------

WORLD_BANK_INDICATORS: list[dict[str, str]] = [
    {
        "indicator_id": "D1a_gdp_per_capita",
        "wb_code": "NY.GDP.PCAP.CD",
        "name": "GDP per capita, current US$",
        "source_id": "2",
    },
    {
        "indicator_id": "D1b_gdp_growth",
        "wb_code": "NY.GDP.MKTP.KD.ZG",
        "name": "GDP growth, annual %",
        "source_id": "2",
    },
    {
        "indicator_id": "D3a_rd_expenditure_to_gdp_optional_fallback",
        "wb_code": "GB.XPD.RSDV.GD.ZS",
        "name": "Research and development expenditure (% of GDP)",
        "source_id": "2",
    },
    {
        "indicator_id": "C1c_transmission_distribution_losses_optional_fallback",
        "wb_code": "EG.ELC.LOSS.ZS",
        "name": "Electric power transmission and distribution losses (% of output)",
        "source_id": "2",
    },
    {
        "indicator_id": "_population_denominator",
        "wb_code": "SP.POP.TOTL",
        "name": "Population, total",
        "source_id": "2",
    },
]

WORLD_BANK_WGI_DOWNLOADS: list[dict[str, Any]] = [
    {
        "name": "WB_WGI_WIDEF",
        "url": "https://data360files.worldbank.org/data360-data/data/WB_WGI/WB_WGI_WIDEF.csv",
        "filename": "WB_WGI_WIDEF.csv",
        "indicator_ids": ["D2a_regulatory_quality", "D2b_political_stability", "D2c_government_effectiveness"],
        "note": "World Bank Data360 Worldwide Governance Indicators wide-format CSV. Use columns/series for RQ.EST, PV.EST and GE.EST in the processing layer.",
    },
]

EUROSTAT_DATASETS: list[dict[str, Any]] = [
    {
        "dataset": "nrg_ind_id",
        "indicator_ids": ["A1b_import_dependence"],
        "note": "Energy imports dependency.",
    },
    {
        "dataset": "nrg_d_hhq",
        "indicator_ids": ["B1a_residential_electricity_consumption_per_capita", "B3d_household_affordability_pressure"],
        "note": "Disaggregated final energy consumption in households.",
    },
    {
        "dataset": "nrg_ind_eff",
        "indicator_ids": ["B2c_energy_efficiency_target_progress"],
        "note": "Energy efficiency target progress / distance to targets.",
    },
    {
        "dataset": "nrg_pc_204",
        "indicator_ids": ["B3a_electricity_price_to_gdp_per_capita", "B3d_household_affordability_pressure"],
        "note": "Household electricity prices, bi-annual.",
        "since_suffix": "-S1",
    },
    {
        "dataset": "nrg_pc_202",
        "indicator_ids": ["B3b_gas_price_to_gdp_per_capita", "B3d_household_affordability_pressure"],
        "note": "Household gas prices, bi-annual.",
        "since_suffix": "-S1",
    },
    {
        "dataset": "nrg_ind_ei",
        "indicator_ids": ["C1a_final_energy_intensity"],
        "note": "Energy intensity.",
    },
    {
        "dataset": "nrg_bal_c",
        "indicator_ids": ["C1c_transmission_distribution_losses"],
        "note": "Complete energy balances; filtered to electricity losses to avoid too-large Eurostat responses.",
        "filters": [("nrg_bal", "DL"), ("siec", "E7000"), ("unit", "GWH")],
    },
    {
        "dataset": "env_air_gge",
        "indicator_ids": ["C2a_ghg_emissions_from_energy_trend"],
        "note": "Greenhouse gas emissions by source sector.",
    },
    {
        "dataset": "env_air_emis",
        "indicator_ids": ["C3f_nox_per_capita", "C3g_so2_per_capita", "C3h_nh3_per_capita"],
        "note": "Air pollutants by source sector, disseminated by Eurostat from EEA inventory.",
    },
    {
        "dataset": "rd_e_gerdtot",
        "indicator_ids": ["D3a_rd_expenditure_to_gdp"],
        "note": "Gross domestic expenditure on R&D by sector of performance.",
    },
    {
        "dataset": "isoc_ci_in_h",
        "indicator_ids": ["D3b_digital_readiness_proxy"],
        "note": "Household internet access candidate dataset for digital readiness proxy.",
    },
    {
        "dataset": "isoc_sk_dskl_i21",
        "indicator_ids": ["D3b_digital_readiness_proxy"],
        "note": "Digital skills candidate dataset for digital readiness proxy. Keep if this is the selected proxy.",
    },
]

EMBER_REQUESTS: list[dict[str, Any]] = [
    {
        "name": "electricity_generation_yearly_all_series",
        "endpoint": "electricity-generation/yearly",
        "indicator_ids": [
            "A1c_electricity_generation_diversity",
            "A2a_domestic_generation_to_consumption",
            "C2b_low_carbon_electricity_generation",
        ],
        "params": {"is_aggregate_series": "false"},
    },
    {
        "name": "electricity_generation_yearly_aggregate_series",
        "endpoint": "electricity-generation/yearly",
        "indicator_ids": ["C2b_low_carbon_electricity_generation"],
        "params": {"is_aggregate_series": "true"},
    },
    {
        "name": "electricity_demand_yearly",
        "endpoint": "electricity-demand/yearly",
        "indicator_ids": ["A2a_domestic_generation_to_consumption"],
        "params": {},
    },
    {
        "name": "power_sector_emissions_yearly",
        "endpoint": "power-sector-emissions/yearly",
        "indicator_ids": ["C3a_co2_intensity"],
        "params": {},
    },
    {
        "name": "carbon_intensity_yearly",
        "endpoint": "carbon-intensity/yearly",
        "indicator_ids": ["C3a_co2_intensity"],
        "params": {},
    },
]

OWID_DOWNLOADS: list[dict[str, str]] = [
    {
        "name": "owid_co2_data",
        "url": "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv",
        "filename": "owid-co2-data.csv",
        "indicator_ids": "C3b_co2_per_capita;C3a_co2_intensity_optional_crosscheck",
    },
    {
        "name": "owid_co2_codebook",
        "url": "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-codebook.csv",
        "filename": "owid-co2-codebook.csv",
        "indicator_ids": "metadata",
    },
    {
        "name": "owid_energy_data",
        "url": "https://owid-public.owid.io/data/energy/owid-energy-data.csv",
        "filename": "owid-energy-data.csv",
        "indicator_ids": "C3a_co2_intensity_optional_crosscheck;electricity_context",
    },
    {
        "name": "owid_energy_codebook",
        "url": "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-codebook.csv",
        "filename": "owid-energy-codebook.csv",
        "indicator_ids": "metadata",
    },
]

# ENTSO-E EIC aliases for neighbouring-zone raw extraction.
# The exact pairs can be adjusted if the indicator methodology fixes a different regional comparator.
ENTSOE_ZONES: dict[str, str] = {
    "LV": COUNTRIES["Latvia"]["entsoe_eic"],
    "EE": COUNTRIES["Estonia"]["entsoe_eic"],
    "LT": COUNTRIES["Lithuania"]["entsoe_eic"],
    "SE4": COUNTRIES["Sweden"]["entsoe_eic"],
    "FI": "10YFI-1--------U",
    "PL": "10YPL-AREA-----S",
}

ENTSOE_INTERCONNECTOR_PAIRS: list[tuple[str, str]] = [
    ("LV", "EE"),
    ("EE", "LV"),
    ("LV", "LT"),
    ("LT", "LV"),
    ("LT", "SE4"),
    ("SE4", "LT"),
    ("EE", "FI"),
    ("FI", "EE"),
    ("LT", "PL"),
    ("PL", "LT"),
]

SENSITIVE_PARAM_KEYS = {"api_key", "securitytoken", "security_token", "token"}


def redact_value(key: str, value: Any) -> Any:
    if key.lower() in SENSITIVE_PARAM_KEYS:
        return "<REDACTED>"
    return value


def redact_params(params: Any) -> Any:
    if params is None:
        return None
    if isinstance(params, dict):
        return {key: redact_value(str(key), value) for key, value in params.items()}
    if isinstance(params, list):
        redacted = []
        for item in params:
            if isinstance(item, tuple) and len(item) == 2:
                key, value = item
                redacted.append((key, redact_value(str(key), value)))
            else:
                redacted.append(item)
        return redacted
    return params


def redact_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        query = parse_qsl(parts.query, keep_blank_values=True)
        redacted_query = [(key, redact_value(key, value)) for key, value in query]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(redacted_query, doseq=True), parts.fragment))
    except Exception:
        return url


# -----------------------------------------------------------------------------
# Fetching utility
# -----------------------------------------------------------------------------

def utc_ts() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class RawDataFetcher:
    def __init__(
        self,
        out_dir: Path,
        start_year: int,
        end_year: int,
        timeout: int = 60,
        sleep_seconds: float = 0.25,
        retries: int = 3,
        dry_run: bool = False,
    ) -> None:
        self.out_dir = out_dir
        self.start_year = start_year
        self.end_year = end_year
        self.timeout = timeout
        self.sleep_seconds = sleep_seconds
        self.retries = retries
        self.dry_run = dry_run
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": "TRILEMMA-raw-fetcher/1.0 (+local research audit)",
                "Accept": "application/json, text/csv, application/xml, text/xml, */*",
            }
        )
        self.manifest_rows: list[dict[str, Any]] = []
        self.error_rows: list[dict[str, Any]] = []
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def log(self, msg: str) -> None:
        print(msg, flush=True)

    def add_error(
        self,
        source: str,
        dataset: str,
        indicator_ids: Iterable[str] | str,
        url: str,
        params: Any,
        error: str,
    ) -> None:
        self.error_rows.append(
            {
                "timestamp_utc": utc_ts(),
                "source": source,
                "dataset": dataset,
                "indicator_ids": ";".join(indicator_ids) if not isinstance(indicator_ids, str) else indicator_ids,
                "url": redact_url(url),
                "params_json": json.dumps(redact_params(params), ensure_ascii=False, sort_keys=True),
                "error": error,
            }
        )
        self.log(f"  ERROR [{source}:{dataset}] {error}")

    def request_get(self, url: str, params: Any | None = None, headers: dict[str, str] | None = None) -> requests.Response:
        last_exc: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                response = self.session.get(url, params=params, headers=headers, timeout=self.timeout)
                if response.status_code in {429, 500, 502, 503, 504} and attempt < self.retries:
                    time.sleep(self.sleep_seconds * attempt * 4)
                    continue
                return response
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < self.retries:
                    time.sleep(self.sleep_seconds * attempt * 4)
                    continue
        assert last_exc is not None
        raise last_exc

    @staticmethod
    def sha256_bytes(content: bytes) -> str:
        return hashlib.sha256(content).hexdigest()

    def save_response(
        self,
        *,
        source: str,
        dataset: str,
        indicator_ids: Iterable[str] | str,
        url: str,
        params: Any | None,
        folder: str,
        filename: str,
        expected_status: int = 200,
    ) -> None:
        ids = ";".join(indicator_ids) if not isinstance(indicator_ids, str) else indicator_ids
        target_dir = self.out_dir / folder
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / filename

        self.log(f"Fetching {source}:{dataset} -> {target_path.relative_to(self.out_dir)}")

        if self.dry_run:
            self.manifest_rows.append(
                {
                    "timestamp_utc": utc_ts(),
                    "source": source,
                    "dataset": dataset,
                    "indicator_ids": ids,
                    "status_code": "DRY_RUN",
                    "bytes": 0,
                    "sha256": "",
                    "relative_path": str(target_path.relative_to(self.out_dir)).replace("\\", "/"),
                    "request_url": redact_url(url),
                    "params_json": json.dumps(redact_params(params), ensure_ascii=False, sort_keys=True),
                    "content_type": "",
                }
            )
            return

        try:
            response = self.request_get(url, params=params)
        except Exception as exc:  # noqa: BLE001
            self.add_error(source, dataset, ids, url, params, repr(exc))
            return

        content = response.content or b""
        target_path.write_bytes(content)

        if response.status_code != expected_status:
            # Keep the file anyway because API error bodies are useful for debugging params.
            self.add_error(
                source,
                dataset,
                ids,
                url,
                params,
                f"HTTP {response.status_code}; body saved to {target_path}",
            )

        self.manifest_rows.append(
            {
                "timestamp_utc": utc_ts(),
                "source": source,
                "dataset": dataset,
                "indicator_ids": ids,
                "status_code": response.status_code,
                "bytes": len(content),
                "sha256": self.sha256_bytes(content),
                "relative_path": str(target_path.relative_to(self.out_dir)).replace("\\", "/"),
                "request_url": redact_url(response.url),
                "params_json": json.dumps(redact_params(params), ensure_ascii=False, sort_keys=True),
                "content_type": response.headers.get("content-type", ""),
            }
        )
        time.sleep(self.sleep_seconds)

    def write_csv(self, relative_path: str, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
        path = self.out_dir / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

    def write_text(self, relative_path: str, text: str) -> None:
        path = self.out_dir / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def finalize(self) -> None:
        manifest_fields = [
            "timestamp_utc",
            "source",
            "dataset",
            "indicator_ids",
            "status_code",
            "bytes",
            "sha256",
            "relative_path",
            "request_url",
            "params_json",
            "content_type",
        ]
        error_fields = [
            "timestamp_utc",
            "source",
            "dataset",
            "indicator_ids",
            "url",
            "params_json",
            "error",
        ]
        self.write_csv("_manifest.csv", self.manifest_rows, manifest_fields)
        self.write_csv("_errors.csv", self.error_rows, error_fields)
        self.write_csv(
            "_indicator_source_map.csv",
            INDICATOR_SOURCE_MAP,
            ["indicator_id", "source", "raw_group"],
        )


# -----------------------------------------------------------------------------
# Source-specific fetchers
# -----------------------------------------------------------------------------

def fetch_worldbank(fetcher: RawDataFetcher) -> None:
    source = "worldbank"
    countries = ";".join(COUNTRIES[c]["worldbank"] for c in COUNTRIES)
    for item in WORLD_BANK_INDICATORS:
        code = item["wb_code"]
        source_id = item.get("source_id")
        params: dict[str, Any] = {
            "format": "json",
            "date": f"{fetcher.start_year}:{fetcher.end_year}",
            "per_page": 20000,
        }
        if source_id:
            params["source"] = source_id
        url = f"https://api.worldbank.org/v2/country/{countries}/indicator/{code}"
        filename = f"{code.replace('.', '_')}_{fetcher.start_year}_{fetcher.end_year}.json"
        fetcher.save_response(
            source=source,
            dataset=code,
            indicator_ids=item["indicator_id"],
            url=url,
            params=params,
            folder="worldbank",
            filename=filename,
        )

    # WGI estimate series (RQ.EST, PV.EST, GE.EST) are no longer reliable through
    # the simple country/indicator endpoint for this project run. Download the
    # official World Bank Data360 WGI wide-format CSV as the auditable raw source.
    for item in WORLD_BANK_WGI_DOWNLOADS:
        fetcher.save_response(
            source="worldbank_wgi",
            dataset=item["name"],
            indicator_ids=item["indicator_ids"],
            url=item["url"],
            params=None,
            folder="worldbank_wgi",
            filename=item["filename"],
        )


def fetch_eurostat(fetcher: RawDataFetcher) -> None:
    source = "eurostat"
    base = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
    geo_params = [("geo", COUNTRIES[c]["iso2"]) for c in COUNTRIES]

    for item in EUROSTAT_DATASETS:
        dataset = item["dataset"]
        since = f"{fetcher.start_year}{item.get('since_suffix', '')}"
        # Keep Eurostat calls broad but constrained to countries + period start.
        # This stores raw API data and all dimension metadata needed for later parsing.
        params: list[tuple[str, str]] = [("lang", "en"), ("sinceTimePeriod", since)] + item.get("filters", []) + geo_params
        url = f"{base}/{dataset}"
        filename = f"{dataset}_{fetcher.start_year}_latest.json"
        fetcher.save_response(
            source=source,
            dataset=dataset,
            indicator_ids=item["indicator_ids"],
            url=url,
            params=params,
            folder="eurostat",
            filename=filename,
        )


def fetch_ember(fetcher: RawDataFetcher) -> None:
    source = "ember"
    api_key = os.getenv("EMBER_API_KEY", "").strip()
    if not api_key:
        fetcher.add_error(
            source,
            "all",
            "ember indicators",
            "https://api.ember-energy.org/v1",
            {},
            "Skipped: EMBER_API_KEY environment variable is not set.",
        )
        return

    base = "https://api.ember-energy.org/v1"
    entity_codes = ",".join(COUNTRIES[c]["ember"] for c in COUNTRIES)
    for item in EMBER_REQUESTS:
        endpoint = item["endpoint"]
        monthly = bool(item.get("monthly"))
        start_date = f"{fetcher.start_year}-01" if monthly else str(fetcher.start_year)
        end_date = f"{fetcher.end_year}-12" if monthly else str(fetcher.end_year)
        params: dict[str, Any] = {
            "entity_code": entity_codes,
            "start_date": start_date,
            "end_date": end_date,
            "include_all_dates_value_range": "true",
            "api_key": api_key,
        }
        params.update(item.get("params", {}))
        url = f"{base}/{endpoint}"
        filename = f"{item['name']}_{fetcher.start_year}_{fetcher.end_year}.json"
        fetcher.save_response(
            source=source,
            dataset=endpoint,
            indicator_ids=item["indicator_ids"],
            url=url,
            params=params,
            folder="ember",
            filename=filename,
        )


def fetch_owid(fetcher: RawDataFetcher) -> None:
    source = "owid"
    for item in OWID_DOWNLOADS:
        fetcher.save_response(
            source=source,
            dataset=item["name"],
            indicator_ids=item["indicator_ids"],
            url=item["url"],
            params=None,
            folder="owid",
            filename=item["filename"],
        )


def entsoe_period_for_year(year: int) -> tuple[str, str]:
    return f"{year}01010000", f"{year + 1}01010000"


def fetch_entsoe(fetcher: RawDataFetcher) -> None:
    source = "entsoe"
    token = os.getenv("ENTSOE_API_KEY", "").strip()
    if not token:
        fetcher.add_error(
            source,
            "all",
            "entsoe indicators",
            "https://web-api.tp.entsoe.eu/api",
            {},
            "Skipped: ENTSOE_API_KEY environment variable is not set.",
        )
        return

    base = "https://web-api.tp.entsoe.eu/api"

    for year in range(fetcher.start_year, fetcher.end_year + 1):
        period_start, period_end = entsoe_period_for_year(year)

        # A44: Day-ahead prices. This supports price volatility, price spread and load-price flexibility metrics.
        for zone_code in ["LV", "EE", "LT", "SE4"]:
            eic = ENTSOE_ZONES[zone_code]
            params = {
                "securityToken": token,
                "documentType": "A44",
                "in_Domain": eic,
                "out_Domain": eic,
                "contract_MarketAgreement.Type": "A01",
                "periodStart": period_start,
                "periodEnd": period_end,
            }
            fetcher.save_response(
                source=source,
                dataset="A44_day_ahead_prices",
                indicator_ids=["A2f_grid_congestion_price_spread", "A2g_demand_side_flexibility_gap", "B3e_energy_price_volatility"],
                url=base,
                params=params,
                folder="entsoe/price_day_ahead",
                filename=f"A44_price_{zone_code}_{year}.xml",
            )

        # A65: Actual total load. This supports peak-load pressure, balancing proxy and flexibility-gap metrics.
        for zone_code in ["LV", "EE", "LT", "SE4"]:
            eic = ENTSOE_ZONES[zone_code]
            params = {
                "securityToken": token,
                "documentType": "A65",
                "processType": "A16",
                "outBiddingZone_Domain": eic,
                "periodStart": period_start,
                "periodEnd": period_end,
            }
            fetcher.save_response(
                source=source,
                dataset="A65_actual_total_load",
                indicator_ids=["A2d_balancing_need_proxy", "A2e_peak_load_pressure", "A2g_demand_side_flexibility_gap"],
                url=base,
                params=params,
                folder="entsoe/actual_total_load",
                filename=f"A65_load_{zone_code}_{year}.xml",
            )

        # A61 day-ahead forecasted NTC is optional on the ENTSO-E Transparency Platform and
        # returned acknowledgements/no usable TimeSeries for the Baltic interconnectors in validation.
        # Therefore A2b numerator is handled in manual_public with audited public source URLs,
        # while the denominator/peak-demand part remains covered by ENTSO-E A65.
        # A68/A75 are kept as raw context for generation/infrastructure cross-checking.
        # ENTSO-E uses different processType values here:
        #   A68 installed generation per type -> A33
        #   A75 actual generation per type    -> A16
        for zone_code in ["LV", "EE", "LT", "SE4"]:
            eic = ENTSOE_ZONES[zone_code]

            if zone_code != "SE4":
                params = {
                    "securityToken": token,
                    "documentType": "A68",
                    "processType": "A33",
                    "in_Domain": eic,
                    "periodStart": period_start,
                    "periodEnd": period_end,
                }
                fetcher.save_response(
                    source=source,
                    dataset="A68_installed_generation_per_type",
                    indicator_ids=["_context_generation_and_security"],
                    url=base,
                    params=params,
                    folder="entsoe/installed_generation_per_type",
                    filename=f"A68_installed_generation_per_type_{zone_code}_{year}.xml",
                )

            params = {
                "securityToken": token,
                "documentType": "A75",
                "processType": "A16",
                "in_Domain": eic,
                "periodStart": period_start,
                "periodEnd": period_end,
            }
            fetcher.save_response(
                source=source,
                dataset="A75_actual_generation_per_type",
                indicator_ids=["_context_generation_and_security"],
                url=base,
                params=params,
                folder="entsoe/actual_generation_per_type",
                filename=f"A75_actual_generation_per_type_{zone_code}_{year}.xml",
            )


def write_manual_public_templates(fetcher: RawDataFetcher) -> None:
    rows: list[dict[str, Any]] = []
    manual_indicators = [
        {
            "indicator_id": "A2b_interconnection_capacity_to_demand",
            "description": "Audited public interconnection / cross-border transfer capacity numerator. Use ENTSO-E A65 actual load as denominator in processing.",
            "numerator_unit": "MW",
            "denominator_unit": "MW peak demand from ENTSO-E A65 in processing layer",
        },
        {
            "indicator_id": "A2c_storage_capacity_to_demand",
            "description": "Storage capacity compared with electricity demand.",
            "numerator_unit": "MW or MWh, define consistently in processing layer",
            "denominator_unit": "MW peak demand or annual demand, define consistently in processing layer",
        },
        {
            "indicator_id": "B1b_evs_per_public_charging_point",
            "description": "Registered EVs per public charging point.",
            "numerator_unit": "EV count",
            "denominator_unit": "public charging point count",
        },
    ]
    for item in manual_indicators:
        for country_name, meta in COUNTRIES.items():
            for year in range(fetcher.start_year, fetcher.end_year + 1):
                rows.append(
                    {
                        "indicator_id": item["indicator_id"],
                        "description": item["description"],
                        "country": country_name,
                        "iso2": meta["iso2"],
                        "iso3": meta["iso3"],
                        "year": year,
                        "numerator_value": "",
                        "numerator_unit": item["numerator_unit"],
                        "denominator_value": "",
                        "denominator_unit": item["denominator_unit"],
                        "calculated_value": "",
                        "source_title": "",
                        "source_url": "",
                        "accessed_date": dt.date.today().isoformat(),
                        "notes": "",
                    }
                )

    fetcher.write_csv(
        "manual_public/manual_public_template.csv",
        rows,
        [
            "indicator_id",
            "description",
            "country",
            "iso2",
            "iso3",
            "year",
            "numerator_value",
            "numerator_unit",
            "denominator_value",
            "denominator_unit",
            "calculated_value",
            "source_title",
            "source_url",
            "accessed_date",
            "notes",
        ],
    )

    fetcher.write_text(
        "manual_public/README_manual_public.md",
        """# manual_public raw data\n\nThese indicators are not fully covered by a stable public API in this fetcher.\nFill `manual_public_template.csv` and keep exact public URLs and access dates.\n\nIndicators:\n\n- `A2c_storage_capacity_to_demand` — storage capacity raw values and denominator used by the methodology.\n- `B1b_evs_per_public_charging_point` — EV count and public charging point count.\n\nRecommended rule: never overwrite old manual values. Add a new row or keep a dated source file if the source revises history.\n""",
    )


def write_run_readme(fetcher: RawDataFetcher) -> None:
    text = f"""# TRILEMMA raw data run\n\nRun timestamp: `{fetcher.out_dir.name}`\nYears requested: `{fetcher.start_year}`–`{fetcher.end_year}`\nCountries: Latvia, Estonia, Lithuania; Sweden as reference.\n\nMain files:\n\n- `_manifest.csv` — every request/file saved, with URL, params, status code and SHA-256.\n- `_errors.csv` — skipped or failed requests.\n- `_indicator_source_map.csv` — which raw group belongs to each TRILEMMA indicator.\n- `manual_public/manual_public_template.csv` — manual input template for non-API indicators.\n\nThis folder is raw/audit material. Do not edit files in place. If an API source changes, run the fetcher again and compare manifests.\n"""
    fetcher.write_text("README_raw_run.md", text)


# -----------------------------------------------------------------------------
# CLI
# -----------------------------------------------------------------------------

def parse_sources(value: str) -> set[str]:
    valid = {"worldbank", "eurostat", "ember", "entsoe", "owid", "manual_public"}
    if value.strip().lower() in {"all", "*"}:
        return valid
    selected = {part.strip().lower() for part in value.split(",") if part.strip()}
    unknown = selected - valid
    if unknown:
        raise argparse.ArgumentTypeError(f"Unknown source(s): {', '.join(sorted(unknown))}. Valid: {', '.join(sorted(valid))}")
    return selected


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fetch raw source data for TRILEMMA v2 indicators.")
    parser.add_argument("--start-year", type=int, default=2020)
    parser.add_argument("--end-year", type=int, default=2025)
    parser.add_argument("--output-root", type=Path, default=Path("data/raw/trilemma_raw"))
    parser.add_argument("--sources", type=parse_sources, default=parse_sources("all"), help="Comma list: worldbank,eurostat,ember,entsoe,owid,manual_public or all")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--sleep-seconds", type=float, default=0.25)
    parser.add_argument("--dry-run", action="store_true", help="Do not download; only write planned manifest rows.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    if args.start_year > args.end_year:
        raise SystemExit("--start-year cannot be greater than --end-year")

    run_ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = args.output_root / run_ts
    fetcher = RawDataFetcher(
        out_dir=out_dir,
        start_year=args.start_year,
        end_year=args.end_year,
        timeout=args.timeout,
        retries=args.retries,
        sleep_seconds=args.sleep_seconds,
        dry_run=args.dry_run,
    )

    fetcher.log("TRILEMMA raw data fetcher")
    fetcher.log("=" * 32)
    fetcher.log(f"Output: {out_dir}")
    fetcher.log(f"Years:  {args.start_year}..{args.end_year}")
    fetcher.log(f"Sources: {', '.join(sorted(args.sources))}")
    if args.dry_run:
        fetcher.log("Mode:   DRY RUN")

    try:
        write_run_readme(fetcher)
        if "manual_public" in args.sources:
            write_manual_public_templates(fetcher)
        if "worldbank" in args.sources:
            fetch_worldbank(fetcher)
        if "eurostat" in args.sources:
            fetch_eurostat(fetcher)
        if "ember" in args.sources:
            fetch_ember(fetcher)
        if "entsoe" in args.sources:
            fetch_entsoe(fetcher)
        if "owid" in args.sources:
            fetch_owid(fetcher)
    finally:
        fetcher.finalize()

    fetcher.log("\nCompleted")
    fetcher.log(f"Manifest: {out_dir / '_manifest.csv'}")
    fetcher.log(f"Errors:   {out_dir / '_errors.csv'}")
    if fetcher.error_rows:
        fetcher.log(f"Warnings/errors: {len(fetcher.error_rows)}. Check _errors.csv")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
