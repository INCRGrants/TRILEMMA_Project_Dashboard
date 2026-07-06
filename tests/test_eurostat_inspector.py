from pathlib import Path

import pandas as pd
import pytest

from src.data_sources.eurostat_inspector import (
    build_eurostat_inspection_params,
    export_eurostat_inspection_result,
    extract_eurostat_dimensions,
    format_eurostat_params_for_print,
    inspect_eurostat_dataset,
    parse_filter_string,
    parse_time_values_string,
)


TEST_COUNTRIES_CONFIG = {
    "countries": {
        "Latvia": {
            "eurostat_code": "LV",
        },
        "Estonia": {
            "eurostat_code": "EE",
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


def make_payload():
    return {
        "version": "2.0",
        "class": "dataset",
        "label": "Test dataset",
        "id": [
            "freq",
            "unit",
            "geo",
            "time",
        ],
        "size": [
            1,
            2,
            2,
            2,
        ],
        "dimension": {
            "freq": {
                "category": {
                    "index": {
                        "A": 0,
                    },
                    "label": {
                        "A": "Annual",
                    },
                }
            },
            "unit": {
                "category": {
                    "index": {
                        "PC": 0,
                        "EUR_KWH": 1,
                    },
                    "label": {
                        "PC": "Percentage",
                        "EUR_KWH": "Euro per kilowatt-hour",
                    },
                }
            },
            "geo": {
                "category": {
                    "index": {
                        "LV": 0,
                        "EE": 1,
                    },
                    "label": {
                        "LV": "Latvia",
                        "EE": "Estonia",
                    },
                }
            },
            "time": {
                "category": {
                    "index": {
                        "2023": 0,
                        "2024": 1,
                    },
                    "label": {
                        "2023": "2023",
                        "2024": "2024",
                    },
                }
            },
        },
        "value": {
            "0": 1.0,
            "1": 2.0,
            "2": 3.0,
            "3": 4.0,
            "4": 5.0,
            "5": 6.0,
            "6": 7.0,
            "7": 8.0,
        },
    }


def test_parse_filter_string() -> None:
    filters = parse_filter_string("freq=A,unit=PC")

    assert filters == {
        "freq": "A",
        "unit": "PC",
    }


def test_parse_filter_string_returns_none_for_empty_input() -> None:
    assert parse_filter_string(None) is None
    assert parse_filter_string("") is None


def test_parse_filter_string_fails_for_invalid_input() -> None:
    with pytest.raises(ValueError):
        parse_filter_string("freq")


def test_parse_time_values_string() -> None:
    time_values = parse_time_values_string("2024-S1,2024-S2")

    assert time_values == [
        "2024-S1",
        "2024-S2",
    ]


def test_parse_time_values_string_returns_none_for_empty_input() -> None:
    assert parse_time_values_string(None) is None
    assert parse_time_values_string("") is None


def test_build_eurostat_inspection_params() -> None:
    params = build_eurostat_inspection_params(
        filters={
            "freq": "A",
            "unit": "PC",
        },
        geo_codes=[
            "LV",
            "EE",
        ],
        time_values=[
            "2024",
        ],
    )

    assert ("format", "json") in params
    assert ("lang", "en") in params
    assert ("freq", "A") in params
    assert ("unit", "PC") in params
    assert ("geo", "LV") in params
    assert ("geo", "EE") in params
    assert ("time", "2024") in params


def test_extract_eurostat_dimensions() -> None:
    dimensions_df = extract_eurostat_dimensions(
        payload=make_payload(),
        dataset_code="test_dataset",
    )

    assert not dimensions_df.empty
    assert set(dimensions_df["dimension_id"]) == {
        "freq",
        "unit",
        "geo",
        "time",
    }

    unit_rows = dimensions_df[dimensions_df["dimension_id"] == "unit"]

    assert set(unit_rows["category_code"]) == {
        "PC",
        "EUR_KWH",
    }


def test_extract_eurostat_dimensions_fails_for_bad_payload() -> None:
    with pytest.raises(ValueError):
        extract_eurostat_dimensions(
            payload={
                "bad": "payload",
            },
            dataset_code="bad_dataset",
        )


def test_inspect_eurostat_dataset() -> None:
    fake_session = FakeEurostatSession(payload=make_payload())

    result = inspect_eurostat_dataset(
        dataset_code="test_dataset",
        countries_config=TEST_COUNTRIES_CONFIG,
        selected_countries=[
            "Latvia",
            "Estonia",
        ],
        filters={
            "freq": "A",
        },
        time_values=[
            "2024",
        ],
        session=fake_session,
    )

    assert result.dataset_code == "test_dataset"
    assert not result.dimensions_df.empty
    assert not result.sample_values_df.empty
    assert ("geo", "LV") in result.params
    assert ("geo", "EE") in result.params
    assert ("time", "2024") in result.params


def test_export_eurostat_inspection_result(tmp_path: Path) -> None:
    fake_session = FakeEurostatSession(payload=make_payload())

    result = inspect_eurostat_dataset(
        dataset_code="test_dataset",
        countries_config=TEST_COUNTRIES_CONFIG,
        selected_countries=[
            "Latvia",
        ],
        session=fake_session,
    )

    exported_result = export_eurostat_inspection_result(
        result=result,
        output_dir=tmp_path,
    )

    assert exported_result.dimensions_output_path is not None
    assert exported_result.sample_output_path is not None
    assert exported_result.dimensions_output_path.exists()
    assert exported_result.sample_output_path.exists()

    dimensions_df = pd.read_csv(exported_result.dimensions_output_path)

    assert not dimensions_df.empty


def test_format_eurostat_params_for_print() -> None:
    params = [
        ("format", "json"),
        ("lang", "en"),
        ("geo", "LV"),
        ("geo", "EE"),
    ]

    formatted = format_eurostat_params_for_print(params)

    assert formatted == "format=json&lang=en&geo=LV&geo=EE"