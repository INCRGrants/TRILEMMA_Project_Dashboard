from pathlib import Path

import pandas as pd
import pytest

from src.data_sources.eurostat_client import (
    apply_eurostat_value_transform,
    build_eurostat_geo_codes,
    build_eurostat_geo_map,
    build_eurostat_params,
    build_eurostat_url,
    export_eurostat_trilemma_values,
    fetch_eurostat_dataset,
    fetch_eurostat_trilemma_values,
    parse_eurostat_jsonstat_to_dataframe,
    standardize_eurostat_indicator_values,
    aggregate_standardized_values_to_annual_mean,
    build_eurostat_time_values,
    parse_eurostat_time_to_year,
)


TEST_COUNTRIES_CONFIG = {
    "countries": {
        "Latvia": {
            "eurostat_code": "LV",
        },
        "Lithuania": {
            "eurostat_code": "LT",
        },
        "Estonia": {
            "eurostat_code": "EE",
        },
        "Sweden": {
            "eurostat_code": "SE",
        },
    }
}


class FakeEurostatResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeEurostatSession:
    def __init__(self, payload):
        self.payload = payload
        self.last_url = None
        self.last_params = None

    def get(self, url, params=None, timeout=60):
        self.last_url = url
        self.last_params = params

        return FakeEurostatResponse(self.payload)


def make_eurostat_payload():
    return {
        "version": "2.0",
        "class": "dataset",
        "label": "Test Eurostat dataset",
        "id": [
            "unit",
            "geo",
            "time",
        ],
        "size": [
            1,
            2,
            2,
        ],
        "dimension": {
            "unit": {
                "category": {
                    "index": {
                        "PC": 0,
                    }
                }
            },
            "geo": {
                "category": {
                    "index": {
                        "LV": 0,
                        "EE": 1,
                    }
                }
            },
            "time": {
                "category": {
                    "index": {
                        "2023": 0,
                        "2024": 1,
                    }
                }
            },
        },
        "value": {
            "0": 55.0,
            "1": 56.0,
            "2": 40.0,
            "3": 41.0,
        },
    }


def test_build_eurostat_url() -> None:
    url = build_eurostat_url("sdg_07_50")

    assert url.endswith("/sdg_07_50")


def test_build_eurostat_params_single_filter() -> None:
    params = build_eurostat_params(
        filters={
            "freq": "A",
            "unit": "PC",
            "siec": "TOTAL",
        },
        geo_codes=[
            "LV",
            "EE",
        ],
        start_year=2023,
        end_year=2024,
    )

    assert ("format", "json") in params
    assert ("lang", "en") in params
    assert ("freq", "A") in params
    assert ("unit", "PC") in params
    assert ("siec", "TOTAL") in params
    assert ("geo", "LV") in params
    assert ("geo", "EE") in params
    assert ("time", "2023") in params
    assert ("time", "2024") in params

    assert params.count(("geo", "LV")) == 1
    assert params.count(("geo", "EE")) == 1
    assert params.count(("time", "2023")) == 1
    assert params.count(("time", "2024")) == 1

def test_build_eurostat_params_with_explicit_time_values() -> None:
    params = build_eurostat_params(
        filters={
            "freq": "S",
        },
        geo_codes=[
            "LV",
        ],
        time_values=[
            "2024-S1",
            "2024-S2",
        ],
    )

    assert ("freq", "S") in params
    assert ("geo", "LV") in params
    assert ("time", "2024-S1") in params
    assert ("time", "2024-S2") in params

def test_build_eurostat_params_fails_when_only_start_year() -> None:
    with pytest.raises(ValueError):
        build_eurostat_params(
            start_year=2023,
        )


def test_build_eurostat_geo_map() -> None:
    geo_map = build_eurostat_geo_map(TEST_COUNTRIES_CONFIG)

    assert geo_map["LV"] == "Latvia"
    assert geo_map["EE"] == "Estonia"


def test_build_eurostat_geo_codes_all_countries() -> None:
    geo_codes = build_eurostat_geo_codes(TEST_COUNTRIES_CONFIG)

    assert geo_codes == [
        "LV",
        "LT",
        "EE",
        "SE",
    ]


def test_build_eurostat_geo_codes_selected_countries() -> None:
    geo_codes = build_eurostat_geo_codes(
        countries_config=TEST_COUNTRIES_CONFIG,
        selected_countries=[
            "Latvia",
            "Estonia",
        ],
    )

    assert geo_codes == [
        "LV",
        "EE",
    ]

def test_build_eurostat_time_values_annual() -> None:
    time_values = build_eurostat_time_values(
        start_year=2023,
        end_year=2024,
        time_frequency="annual",
    )

    assert time_values == [
        "2023",
        "2024",
    ]


def test_build_eurostat_time_values_semester() -> None:
    time_values = build_eurostat_time_values(
        start_year=2023,
        end_year=2024,
        time_frequency="semester",
    )

    assert time_values == [
        "2023-S1",
        "2023-S2",
        "2024-S1",
        "2024-S2",
    ]


def test_parse_eurostat_time_to_year() -> None:
    assert parse_eurostat_time_to_year("2024") == 2024
    assert parse_eurostat_time_to_year("2024-S1") == 2024
    assert parse_eurostat_time_to_year("2024-S2") == 2024

def test_build_eurostat_geo_codes_fails_for_unknown_country() -> None:
    with pytest.raises(ValueError):
        build_eurostat_geo_codes(
            countries_config=TEST_COUNTRIES_CONFIG,
            selected_countries=[
                "Finland",
            ],
        )

def test_apply_eurostat_value_transform_none() -> None:
    value = apply_eurostat_value_transform(
        value=55.5,
        transform=None,
    )

    assert value == 55.5


def test_apply_eurostat_value_transform_energy_productivity_to_intensity() -> None:
    value = apply_eurostat_value_transform(
        value=5.0,
        transform="energy_productivity_to_intensity_kgoe_per_1000_eur",
    )

    assert value == 200.0


def test_apply_eurostat_value_transform_fails_for_zero_productivity() -> None:
    with pytest.raises(ValueError):
        apply_eurostat_value_transform(
            value=0.0,
            transform="energy_productivity_to_intensity_kgoe_per_1000_eur",
        )


def test_apply_eurostat_value_transform_fails_for_unknown_transform() -> None:
    with pytest.raises(ValueError):
        apply_eurostat_value_transform(
            value=5.0,
            transform="unknown_transform",
        )

def test_fetch_eurostat_dataset() -> None:
    payload = make_eurostat_payload()
    fake_session = FakeEurostatSession(payload=payload)

    fetched_payload = fetch_eurostat_dataset(
        dataset_code="sdg_07_50",
        params={
            "format": "json",
        },
        session=fake_session,
    )

    assert fetched_payload["id"] == [
        "unit",
        "geo",
        "time",
    ]

    assert fake_session.last_url.endswith("/sdg_07_50")


def test_fetch_eurostat_dataset_fails_for_bad_payload() -> None:
    fake_session = FakeEurostatSession(payload=[])

    with pytest.raises(ValueError):
        fetch_eurostat_dataset(
            dataset_code="sdg_07_50",
            params={
                "format": "json",
            },
            session=fake_session,
        )


def test_parse_eurostat_jsonstat_to_dataframe() -> None:
    payload = make_eurostat_payload()

    df = parse_eurostat_jsonstat_to_dataframe(payload)

    assert len(df) == 4
    assert set(df["geo"]) == {
        "LV",
        "EE",
    }
    assert set(df["time"]) == {
        "2023",
        "2024",
    }
    assert set(df["unit"]) == {
        "PC",
    }


def test_standardize_eurostat_indicator_values() -> None:
    payload = make_eurostat_payload()
    parsed_df = parse_eurostat_jsonstat_to_dataframe(payload)

    standardized_df = standardize_eurostat_indicator_values(
        raw_df=parsed_df,
        countries_config=TEST_COUNTRIES_CONFIG,
        indicator_id="A1b_import_dependence",
        unit="percent",
        source_url="https://ec.europa.eu/eurostat/api/test",
        notes="Test Eurostat indicator.",
    )

    assert len(standardized_df) == 4
    assert set(standardized_df["country"]) == {
        "Latvia",
        "Estonia",
    }
    assert set(standardized_df["indicator_id"]) == {
        "A1b_import_dependence",
    }
    assert set(standardized_df["source"]) == {
        "eurostat",
    }
    assert set(standardized_df["quality_status"]) == {
        "observed_api",
    }

def test_standardize_eurostat_indicator_values_with_transform() -> None:
    raw_df = pd.DataFrame(
        [
            {
                "unit": "EUR_KGOE",
                "geo": "LV",
                "time": "2024",
                "value": 5.0,
            }
        ]
    )

    def test_aggregate_standardized_values_to_annual_mean() -> None:
        values_df = pd.DataFrame(
            [
                {
                    "country": "Latvia",
                    "year": 2024,
                    "indicator_id": "RAW_B3a_electricity_price_eur_per_kwh",
                    "value": 0.20,
                    "unit": "eur_per_kwh",
                    "source": "eurostat",
                    "quality_status": "observed_api",
                    "retrieval_date": "2026-06-23",
                    "source_url": "https://ec.europa.eu/eurostat/api/test",
                    "notes": "Test.",
                    "source_period": "2024-S1",
                },
                {
                    "country": "Latvia",
                    "year": 2024,
                    "indicator_id": "RAW_B3a_electricity_price_eur_per_kwh",
                    "value": 0.30,
                    "unit": "eur_per_kwh",
                    "source": "eurostat",
                    "quality_status": "observed_api",
                    "retrieval_date": "2026-06-23",
                    "source_url": "https://ec.europa.eu/eurostat/api/test",
                    "notes": "Test.",
                    "source_period": "2024-S2",
                },
            ]
        )

        aggregated_df = aggregate_standardized_values_to_annual_mean(values_df)

        assert len(aggregated_df) == 1
        assert aggregated_df.iloc[0]["value"] == 0.25
        assert aggregated_df.iloc[0]["source_period"] == "annual_mean"
        assert aggregated_df.iloc[0]["source_observation_count"] == 2

    standardized_df = standardize_eurostat_indicator_values(
        raw_df=raw_df,
        countries_config=TEST_COUNTRIES_CONFIG,
        indicator_id="C1a_final_energy_intensity",
        unit="kgoe_per_1000_eur",
        source_url="https://ec.europa.eu/eurostat/api/test",
        notes="Energy intensity transform test.",
        transform="energy_productivity_to_intensity_kgoe_per_1000_eur",
    )

    assert len(standardized_df) == 1
    assert standardized_df.iloc[0]["country"] == "Latvia"
    assert standardized_df.iloc[0]["indicator_id"] == "C1a_final_energy_intensity"
    assert standardized_df.iloc[0]["value"] == 200.0
    assert standardized_df.iloc[0]["unit"] == "kgoe_per_1000_eur"

def test_fetch_eurostat_trilemma_values() -> None:
    payload = make_eurostat_payload()
    fake_session = FakeEurostatSession(payload=payload)

    values_df = fetch_eurostat_trilemma_values(
        countries_config=TEST_COUNTRIES_CONFIG,
        start_year=2023,
        end_year=2024,
        selected_countries=[
            "Latvia",
            "Estonia",
        ],
        selected_indicators=[
            "A1b_import_dependence",
        ],
        session=fake_session,
    )

    assert len(values_df) == 4
    assert set(values_df["country"]) == {
        "Latvia",
        "Estonia",
    }
    assert set(values_df["year"]) == {
        2023,
        2024,
    }

def test_fetch_eurostat_trilemma_values_two_indicators() -> None:
    payload = make_eurostat_payload()
    fake_session = FakeEurostatSession(payload=payload)

    values_df = fetch_eurostat_trilemma_values(
        countries_config=TEST_COUNTRIES_CONFIG,
        start_year=2023,
        end_year=2024,
        selected_countries=[
            "Latvia",
            "Estonia",
        ],
        selected_indicators=[
            "A1b_import_dependence",
            "C1a_final_energy_intensity",
        ],
        session=fake_session,
    )

    assert not values_df.empty
    assert set(values_df["indicator_id"]) == {
        "A1b_import_dependence",
        "C1a_final_energy_intensity",
    }

def test_fetch_eurostat_trilemma_values_fails_for_unknown_indicator() -> None:
    with pytest.raises(ValueError):
        fetch_eurostat_trilemma_values(
            countries_config=TEST_COUNTRIES_CONFIG,
            start_year=2023,
            end_year=2024,
            selected_indicators=[
                "UNKNOWN",
            ],
            session=FakeEurostatSession(payload=make_eurostat_payload()),
        )


def test_export_eurostat_trilemma_values(tmp_path: Path) -> None:
    values_df = pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "A1b_import_dependence",
                "value": 55.0,
                "unit": "percent",
                "source": "eurostat",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://ec.europa.eu/eurostat/api/test",
                "notes": "Test.",
            }
        ]
    )

    output_path = tmp_path / "indicator_values_eurostat.csv"

    written_path = export_eurostat_trilemma_values(
        values_df=values_df,
        output_path=output_path,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert len(loaded_df) == 1
    assert loaded_df.iloc[0]["country"] == "Latvia"


def test_export_eurostat_trilemma_values_fails_for_empty_dataframe(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError):
        export_eurostat_trilemma_values(
            values_df=pd.DataFrame(),
            output_path=tmp_path / "empty.csv",
        )