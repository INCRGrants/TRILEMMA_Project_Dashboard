from pathlib import Path

import pandas as pd
import pytest

from src.data_sources.worldbank_client import (
    WORLD_BANK_TRILEMMA_INDICATORS,
    build_iso3_to_country_name_map,
    build_worldbank_country_segment,
    export_worldbank_trilemma_values,
    fetch_worldbank_indicator,
    fetch_worldbank_trilemma_values,
    resolve_worldbank_year_range,
    standardize_worldbank_indicator_values,
)


TEST_COUNTRIES_CONFIG = {
    "countries": {
        "Latvia": {
            "worldbank_code": "LVA",
        },
        "Lithuania": {
            "worldbank_code": "LTU",
        },
        "Estonia": {
            "worldbank_code": "EST",
        },
        "Sweden": {
            "worldbank_code": "SWE",
        },
    }
}

def test_worldbank_trilemma_indicator_mapping_contains_d_dimension_indicators() -> None:
    expected_indicator_ids = {
        "D1a_gdp_per_capita",
        "D1b_gdp_growth",
        "D2a_regulatory_quality",
        "D2b_political_stability",
        "D2c_government_effectiveness",
        "D3a_rd_expenditure_to_gdp",
        "D3b_digital_readiness_proxy",
    }

    assert expected_indicator_ids.issubset(set(WORLD_BANK_TRILEMMA_INDICATORS.keys()))

    assert (
            WORLD_BANK_TRILEMMA_INDICATORS["D2a_regulatory_quality"][
                "worldbank_indicator_code"
            ]
            == "RQ.PER.RNK"
    )
    assert (
            WORLD_BANK_TRILEMMA_INDICATORS["D2b_political_stability"][
                "worldbank_indicator_code"
            ]
            == "PV.PER.RNK"
    )
    assert (
            WORLD_BANK_TRILEMMA_INDICATORS["D2c_government_effectiveness"][
                "worldbank_indicator_code"
            ]
            == "GE.PER.RNK"
    )
    assert (
        WORLD_BANK_TRILEMMA_INDICATORS["D3a_rd_expenditure_to_gdp"][
            "worldbank_indicator_code"
        ]
        == "GB.XPD.RSDV.GD.ZS"
    )
    assert (
        WORLD_BANK_TRILEMMA_INDICATORS["D3b_digital_readiness_proxy"][
            "worldbank_indicator_code"
        ]
        == "IT.NET.USER.ZS"
    )

class FakeWorldBankResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeWorldBankSession:
    def __init__(self, payload):
        self.payload = payload
        self.last_url = None
        self.last_params = None

    def get(self, url, params=None, timeout=30):
        self.last_url = url
        self.last_params = params

        return FakeWorldBankResponse(self.payload)


def make_worldbank_payload(indicator_code: str):
    return [
        {
            "page": 1,
            "pages": 1,
            "per_page": 20000,
            "total": 4,
        },
        [
            {
                "indicator": {
                    "id": indicator_code,
                    "value": "World Bank test indicator",
                },
                "country": {
                    "id": "LV",
                    "value": "Latvia",
                },
                "countryiso3code": "LVA",
                "date": "2023",
                "value": 24000.5,
                "unit": "",
                "obs_status": "",
                "decimal": 1,
            },
            {
                "indicator": {
                    "id": indicator_code,
                    "value": "World Bank test indicator",
                },
                "country": {
                    "id": "LV",
                    "value": "Latvia",
                },
                "countryiso3code": "LVA",
                "date": "2024",
                "value": 25200.0,
                "unit": "",
                "obs_status": "",
                "decimal": 1,
            },
            {
                "indicator": {
                    "id": indicator_code,
                    "value": "World Bank test indicator",
                },
                "country": {
                    "id": "EE",
                    "value": "Estonia",
                },
                "countryiso3code": "EST",
                "date": "2023",
                "value": 30000.0,
                "unit": "",
                "obs_status": "",
                "decimal": 1,
            },
            {
                "indicator": {
                    "id": indicator_code,
                    "value": "World Bank test indicator",
                },
                "country": {
                    "id": "EE",
                    "value": "Estonia",
                },
                "countryiso3code": "EST",
                "date": "2024",
                "value": 31500.0,
                "unit": "",
                "obs_status": "",
                "decimal": 1,
            },
        ],
    ]


def test_resolve_worldbank_year_range_single_year() -> None:
    start_year, end_year = resolve_worldbank_year_range(
        selected_year=2023,
    )

    assert start_year == 2023
    assert end_year == 2023


def test_resolve_worldbank_year_range_range() -> None:
    start_year, end_year = resolve_worldbank_year_range(
        start_year=2020,
        end_year=2025,
    )

    assert start_year == 2020
    assert end_year == 2025


def test_resolve_worldbank_year_range_fails_when_mixed_modes() -> None:
    with pytest.raises(ValueError):
        resolve_worldbank_year_range(
            selected_year=2023,
            start_year=2020,
            end_year=2025,
        )


def test_resolve_worldbank_year_range_fails_when_missing_years() -> None:
    with pytest.raises(ValueError):
        resolve_worldbank_year_range()


def test_resolve_worldbank_year_range_fails_when_only_start_year() -> None:
    with pytest.raises(ValueError):
        resolve_worldbank_year_range(
            start_year=2020,
        )


def test_build_worldbank_country_segment_all_countries() -> None:
    segment = build_worldbank_country_segment(TEST_COUNTRIES_CONFIG)

    assert segment == "LVA;LTU;EST;SWE"


def test_build_worldbank_country_segment_selected_countries() -> None:
    segment = build_worldbank_country_segment(
        countries_config=TEST_COUNTRIES_CONFIG,
        selected_countries=["Latvia", "Estonia"],
    )

    assert segment == "LVA;EST"


def test_build_worldbank_country_segment_fails_for_unknown_country() -> None:
    with pytest.raises(ValueError):
        build_worldbank_country_segment(
            countries_config=TEST_COUNTRIES_CONFIG,
            selected_countries=["Latvia", "Finland"],
        )


def test_build_iso3_to_country_name_map() -> None:
    mapping = build_iso3_to_country_name_map(TEST_COUNTRIES_CONFIG)

    assert mapping["LVA"] == "Latvia"
    assert mapping["EST"] == "Estonia"


def test_fetch_worldbank_indicator_parses_response() -> None:
    indicator_code = "NY.GDP.PCAP.CD"
    fake_session = FakeWorldBankSession(
        payload=make_worldbank_payload(indicator_code)
    )

    df = fetch_worldbank_indicator(
        country_segment="LVA;EST",
        indicator_code=indicator_code,
        start_year=2023,
        end_year=2024,
        session=fake_session,
    )

    assert len(df) == 4
    assert set(df["countryiso3code"]) == {"LVA", "EST"}
    assert set(df["year"]) == {2023, 2024}
    assert fake_session.last_params["format"] == "json"
    assert fake_session.last_params["date"] == "2023:2024"


def test_fetch_worldbank_indicator_skips_missing_values() -> None:
    payload = [
        {
            "page": 1,
            "pages": 1,
            "per_page": 20000,
            "total": 1,
        },
        [
            {
                "indicator": {
                    "id": "NY.GDP.PCAP.CD",
                    "value": "GDP per capita",
                },
                "country": {
                    "id": "LV",
                    "value": "Latvia",
                },
                "countryiso3code": "LVA",
                "date": "2023",
                "value": None,
                "unit": "",
                "obs_status": "",
                "decimal": 1,
            }
        ],
    ]

    fake_session = FakeWorldBankSession(payload=payload)

    df = fetch_worldbank_indicator(
        country_segment="LVA",
        indicator_code="NY.GDP.PCAP.CD",
        start_year=2023,
        end_year=2023,
        session=fake_session,
    )

    assert df.empty


def test_fetch_worldbank_indicator_fails_for_invalid_year_range() -> None:
    with pytest.raises(ValueError):
        fetch_worldbank_indicator(
            country_segment="LVA",
            indicator_code="NY.GDP.PCAP.CD",
            start_year=2024,
            end_year=2023,
            session=FakeWorldBankSession(payload=[]),
        )


def test_fetch_worldbank_indicator_fails_for_bad_payload() -> None:
    fake_session = FakeWorldBankSession(payload={"bad": "payload"})

    with pytest.raises(ValueError):
        fetch_worldbank_indicator(
            country_segment="LVA",
            indicator_code="NY.GDP.PCAP.CD",
            start_year=2023,
            end_year=2023,
            session=fake_session,
        )


def test_standardize_worldbank_indicator_values() -> None:
    raw_df = pd.DataFrame(
        [
            {
                "countryiso3code": "LVA",
                "country_name_worldbank": "Latvia",
                "year": 2023,
                "worldbank_indicator_code": "NY.GDP.PCAP.CD",
                "value": 24000.5,
                "obs_status": "",
                "decimal": 1,
            },
            {
                "countryiso3code": "EST",
                "country_name_worldbank": "Estonia",
                "year": 2023,
                "worldbank_indicator_code": "NY.GDP.PCAP.CD",
                "value": 30000.0,
                "obs_status": "",
                "decimal": 1,
            },
        ]
    )

    standardized_df = standardize_worldbank_indicator_values(
        raw_df=raw_df,
        countries_config=TEST_COUNTRIES_CONFIG,
        indicator_id="D1a_gdp_per_capita",
        unit="current_usd_per_capita",
        source_url="https://api.worldbank.org/v2/test",
        notes="Test notes.",
    )

    assert len(standardized_df) == 2
    assert set(standardized_df["country"]) == {"Latvia", "Estonia"}
    assert set(standardized_df["indicator_id"]) == {"D1a_gdp_per_capita"}
    assert set(standardized_df["source"]) == {"worldbank"}
    assert set(standardized_df["quality_status"]) == {"observed_api"}


def test_fetch_worldbank_trilemma_values_single_year() -> None:
    fake_session = FakeWorldBankSession(
        payload=make_worldbank_payload("NY.GDP.PCAP.CD")
    )

    values_df = fetch_worldbank_trilemma_values(
        countries_config=TEST_COUNTRIES_CONFIG,
        selected_year=2023,
        selected_countries=["Latvia", "Estonia"],
        session=fake_session,
    )

    assert not values_df.empty
    assert set(values_df["country"]) == {"Latvia", "Estonia"}
    assert set(values_df["source"]) == {"worldbank"}
    assert set(values_df["indicator_id"]) == set(WORLD_BANK_TRILEMMA_INDICATORS.keys())
    assert "D1a_gdp_per_capita" in set(values_df["indicator_id"])
    assert "D1b_gdp_growth" in set(values_df["indicator_id"])
    assert "D2a_regulatory_quality" in set(values_df["indicator_id"])
    assert "D2b_political_stability" in set(values_df["indicator_id"])
    assert "D2c_government_effectiveness" in set(values_df["indicator_id"])
    assert "D3a_rd_expenditure_to_gdp" in set(values_df["indicator_id"])
    assert "D3b_digital_readiness_proxy" in set(values_df["indicator_id"])


def test_fetch_worldbank_trilemma_values_range() -> None:
    fake_session = FakeWorldBankSession(
        payload=make_worldbank_payload("NY.GDP.PCAP.CD")
    )

    values_df = fetch_worldbank_trilemma_values(
        countries_config=TEST_COUNTRIES_CONFIG,
        start_year=2023,
        end_year=2024,
        selected_countries=["Latvia", "Estonia"],
        session=fake_session,
    )

    assert not values_df.empty
    assert set(values_df["year"]) == {2023, 2024}
    assert set(values_df["country"]) == {"Latvia", "Estonia"}
    assert set(values_df["indicator_id"]) == set(WORLD_BANK_TRILEMMA_INDICATORS.keys())



def test_export_worldbank_trilemma_values(tmp_path: Path) -> None:
    values_df = pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 24000.5,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-01-01",
                "source_url": "https://api.worldbank.org/v2/test",
                "notes": "Test.",
            }
        ]
    )

    output_path = tmp_path / "indicator_values_worldbank.csv"

    written_path = export_worldbank_trilemma_values(
        values_df=values_df,
        output_path=output_path,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert len(loaded_df) == 1
    assert loaded_df.iloc[0]["country"] == "Latvia"


def test_export_worldbank_trilemma_values_fails_for_empty_dataframe(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "empty_worldbank.csv"

    with pytest.raises(ValueError):
        export_worldbank_trilemma_values(
            values_df=pd.DataFrame(),
            output_path=output_path,
        )