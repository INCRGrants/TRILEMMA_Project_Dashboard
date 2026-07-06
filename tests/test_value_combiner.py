from pathlib import Path

import pandas as pd
import pytest

from src.core.value_combiner import (
    align_indicator_values_columns,
    calculate_indicator_coverage,
    combine_indicator_value_files,
    combine_indicator_values_from_directory,
    deduplicate_indicator_values,
    discover_indicator_value_files,
    export_combined_indicator_values,
    export_indicator_coverage_summary,
    load_standardized_indicator_values_file,
)


TEST_INDICATORS = {
    "D1a_gdp_per_capita": {
        "dimension": "D",
    },
    "D1b_gdp_growth": {
        "dimension": "D",
    },
    "A1b_import_dependence": {
        "dimension": "A",
    },
    "C2b_low_carbon_electricity": {
        "dimension": "C",
    },
}


def make_values_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 24000.5,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://api.worldbank.org/v2/test",
                "notes": "Test.",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "D1b_gdp_growth",
                "value": 2.1,
                "unit": "percent",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "https://api.worldbank.org/v2/test",
                "notes": "Test.",
            },
        ]
    )


def test_discover_indicator_value_files(tmp_path: Path) -> None:
    valid_file = tmp_path / "indicator_values_worldbank.csv"
    template_file = tmp_path / "indicator_values_template.csv"
    final_file = tmp_path / "indicator_values.csv"

    valid_file.write_text("country,year,indicator_id,value,unit,source,quality_status\n")
    template_file.write_text("country,year,indicator_id,value,unit,source,quality_status\n")
    final_file.write_text("country,year,indicator_id,value,unit,source,quality_status\n")

    discovered_files = discover_indicator_value_files(tmp_path)

    assert discovered_files == [valid_file]


def test_discover_indicator_value_files_fails_when_no_files(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        discover_indicator_value_files(tmp_path)


def test_align_indicator_values_columns_adds_optional_columns() -> None:
    df = pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 24000.5,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
            }
        ]
    )

    aligned_df = align_indicator_values_columns(df)

    assert "retrieval_date" in aligned_df.columns
    assert "source_url" in aligned_df.columns
    assert "notes" in aligned_df.columns


def test_load_standardized_indicator_values_file(tmp_path: Path) -> None:
    values_path = tmp_path / "indicator_values_worldbank.csv"

    make_values_df().to_csv(values_path, index=False)

    loaded_df = load_standardized_indicator_values_file(values_path)

    assert len(loaded_df) == 2
    assert set(loaded_df["indicator_id"]) == {
        "D1a_gdp_per_capita",
        "D1b_gdp_growth",
    }


def test_combine_indicator_value_files(tmp_path: Path) -> None:
    values_path_1 = tmp_path / "indicator_values_worldbank.csv"
    values_path_2 = tmp_path / "indicator_values_manual.csv"

    make_values_df().to_csv(values_path_1, index=False)

    manual_df = pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "A1b_import_dependence",
                "value": 55.5,
                "unit": "percent",
                "source": "manual_public",
                "quality_status": "manual_public",
                "retrieval_date": "2026-06-23",
                "source_url": "https://example.com",
                "notes": "Manual test.",
            }
        ]
    )

    manual_df.to_csv(values_path_2, index=False)

    combined_df = combine_indicator_value_files(
        [
            values_path_1,
            values_path_2,
        ]
    )

    assert len(combined_df) == 3
    assert set(combined_df["indicator_id"]) == {
        "D1a_gdp_per_capita",
        "D1b_gdp_growth",
        "A1b_import_dependence",
    }


def test_deduplicate_indicator_values_keeps_latest_retrieval_date() -> None:
    duplicate_df = pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 23000.0,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-01-01",
                "source_url": "old",
                "notes": "Old.",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "D1a_gdp_per_capita",
                "value": 24000.5,
                "unit": "current_usd_per_capita",
                "source": "worldbank",
                "quality_status": "observed_api",
                "retrieval_date": "2026-06-23",
                "source_url": "new",
                "notes": "New.",
            },
        ]
    )

    deduplicated_df = deduplicate_indicator_values(duplicate_df)

    assert len(deduplicated_df) == 1
    assert deduplicated_df.iloc[0]["value"] == 24000.5
    assert deduplicated_df.iloc[0]["source_url"] == "new"


def test_calculate_indicator_coverage() -> None:
    values_df = make_values_df()

    coverage_df = calculate_indicator_coverage(
        values_df=values_df,
        indicators=TEST_INDICATORS,
    )

    assert len(coverage_df) == 1

    row = coverage_df.iloc[0]

    assert row["country"] == "Latvia"
    assert row["year"] == 2023
    assert row["expected_indicator_count"] == 4
    assert row["available_indicator_count"] == 2
    assert row["missing_indicator_count"] == 2
    assert row["completeness_pct"] == 50.0
    assert row["available_dimensions"] == "D"


def test_export_combined_indicator_values(tmp_path: Path) -> None:
    output_path = tmp_path / "indicator_values.csv"

    written_path = export_combined_indicator_values(
        values_df=make_values_df(),
        output_path=output_path,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert len(loaded_df) == 2


def test_export_indicator_coverage_summary(tmp_path: Path) -> None:
    coverage_df = calculate_indicator_coverage(
        values_df=make_values_df(),
        indicators=TEST_INDICATORS,
    )

    output_path = tmp_path / "indicator_coverage_summary.csv"

    written_path = export_indicator_coverage_summary(
        coverage_df=coverage_df,
        output_path=output_path,
    )

    assert written_path.exists()

    loaded_df = pd.read_csv(written_path)

    assert len(loaded_df) == 1


def test_combine_indicator_values_from_directory(tmp_path: Path) -> None:
    values_path = tmp_path / "indicator_values_worldbank.csv"
    output_path = tmp_path / "indicator_values.csv"
    coverage_output_path = tmp_path / "indicator_coverage_summary.csv"

    make_values_df().to_csv(values_path, index=False)

    result = combine_indicator_values_from_directory(
        input_dir=tmp_path,
        indicators=TEST_INDICATORS,
        output_path=output_path,
        coverage_output_path=coverage_output_path,
    )

    assert result.output_path.exists()
    assert result.coverage_output_path is not None
    assert result.coverage_output_path.exists()
    assert len(result.input_files) == 1
    assert len(result.combined_df) == 2
    assert len(result.coverage_df) == 1