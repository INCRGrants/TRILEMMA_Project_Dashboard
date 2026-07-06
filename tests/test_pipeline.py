from pathlib import Path

import pandas as pd
import pytest

from src.core.pipeline import (
    TrilemmaRunResult,
    get_country_result,
    run_trilemma_pipeline,
)


TEST_WEIGHTS_CONFIG = {
    "dimension_weights": {
        "A": 30,
        "B": 30,
        "C": 30,
        "D": 10,
    },
    "dimension_names": {
        "A": "Energy Security",
        "B": "Energy Equity",
        "C": "Environmental Sustainability",
        "D": "Country Context",
    },
}


TEST_BENCHMARKS_CONFIG = {
    "benchmarks": {
        "baltics_sweden": {
            "name": "Baltics + Sweden",
            "countries": [
                "Latvia",
                "Lithuania",
                "Estonia",
                "Sweden",
            ],
        }
    }
}


TEST_INDICATORS = {
    "A_security": {
        "dimension": "A",
        "group": "Security",
        "name": "Security test indicator",
        "description": "Security test indicator.",
        "weight": 100,
        "direction": "benefit",
        "normalization": "minmax",
        "benchmark": "baltics_sweden",
        "source": "test",
        "unit": "index",
        "quality_rule": "observed_or_calculated",
    },
    "B_equity": {
        "dimension": "B",
        "group": "Equity",
        "name": "Equity test indicator",
        "description": "Equity test indicator.",
        "weight": 100,
        "direction": "cost",
        "normalization": "minmax",
        "benchmark": "baltics_sweden",
        "source": "test",
        "unit": "index",
        "quality_rule": "observed_or_calculated",
    },
    "C_sustainability": {
        "dimension": "C",
        "group": "Sustainability",
        "name": "Sustainability test indicator",
        "description": "Sustainability test indicator.",
        "weight": 100,
        "direction": "benefit",
        "normalization": "minmax",
        "benchmark": "baltics_sweden",
        "source": "test",
        "unit": "index",
        "quality_rule": "observed_or_calculated",
    },
    "D_context": {
        "dimension": "D",
        "group": "Context",
        "name": "Context test indicator",
        "description": "Context test indicator.",
        "weight": 100,
        "direction": "benefit",
        "normalization": "minmax",
        "benchmark": "baltics_sweden",
        "source": "test",
        "unit": "index",
        "quality_rule": "observed_or_calculated",
    },
}


def make_pipeline_values() -> pd.DataFrame:
    return pd.DataFrame(
        [
            # Latvia
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "A_security",
                "value": 70,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "B_equity",
                "value": 30,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "C_sustainability",
                "value": 80,
                "unit": "index",
                "source": "test",
                "quality_status": "calculated",
            },
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "D_context",
                "value": 60,
                "unit": "index",
                "source": "test",
                "quality_status": "manual_public",
            },

            # Estonia
            {
                "country": "Estonia",
                "year": 2023,
                "indicator_id": "A_security",
                "value": 90,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Estonia",
                "year": 2023,
                "indicator_id": "B_equity",
                "value": 20,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Estonia",
                "year": 2023,
                "indicator_id": "C_sustainability",
                "value": 70,
                "unit": "index",
                "source": "test",
                "quality_status": "calculated",
            },
            {
                "country": "Estonia",
                "year": 2023,
                "indicator_id": "D_context",
                "value": 80,
                "unit": "index",
                "source": "test",
                "quality_status": "manual_public",
            },

            # Sweden
            {
                "country": "Sweden",
                "year": 2023,
                "indicator_id": "A_security",
                "value": 100,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Sweden",
                "year": 2023,
                "indicator_id": "B_equity",
                "value": 10,
                "unit": "index",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Sweden",
                "year": 2023,
                "indicator_id": "C_sustainability",
                "value": 100,
                "unit": "index",
                "source": "test",
                "quality_status": "calculated",
            },
            {
                "country": "Sweden",
                "year": 2023,
                "indicator_id": "D_context",
                "value": 100,
                "unit": "index",
                "source": "test",
                "quality_status": "manual_public",
            },
        ]
    )


def test_run_trilemma_pipeline_without_export() -> None:
    result = run_trilemma_pipeline(
        values_df=make_pipeline_values(),
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS_CONFIG,
        weights_config=TEST_WEIGHTS_CONFIG,
        selected_year=2023,
        selected_countries=["Latvia", "Estonia", "Sweden"],
        export_results=False,
    )

    assert isinstance(result, TrilemmaRunResult)
    assert not result.scored_df.empty
    assert not result.dimension_scores_df.empty
    assert not result.overall_index_df.empty
    assert not result.data_quality_summary_df.empty
    assert result.exported_files is None


def test_run_trilemma_pipeline_for_selected_country() -> None:
    result = run_trilemma_pipeline(
        values_df=make_pipeline_values(),
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS_CONFIG,
        weights_config=TEST_WEIGHTS_CONFIG,
        selected_year=2023,
        selected_countries=["Latvia"],
        export_results=False,
    )

    assert set(result.overall_index_df["country"]) == {"Latvia"}
    assert len(result.overall_index_df) == 1


def test_get_country_result() -> None:
    result = run_trilemma_pipeline(
        values_df=make_pipeline_values(),
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS_CONFIG,
        weights_config=TEST_WEIGHTS_CONFIG,
        selected_year=2023,
        selected_countries=["Latvia", "Estonia", "Sweden"],
        export_results=False,
    )

    latvia = get_country_result(
        result=result,
        country="Latvia",
        year=2023,
    )

    assert latvia["country"] == "Latvia"
    assert latvia["year"] == 2023
    assert "overall_score" in latvia.index


def test_get_country_result_fails_for_missing_country() -> None:
    result = run_trilemma_pipeline(
        values_df=make_pipeline_values(),
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS_CONFIG,
        weights_config=TEST_WEIGHTS_CONFIG,
        selected_year=2023,
        selected_countries=["Latvia"],
        export_results=False,
    )

    with pytest.raises(ValueError):
        get_country_result(
            result=result,
            country="Lithuania",
            year=2023,
        )


def test_run_trilemma_pipeline_with_export(tmp_path: Path) -> None:
    result = run_trilemma_pipeline(
        values_df=make_pipeline_values(),
        indicators=TEST_INDICATORS,
        benchmarks_config=TEST_BENCHMARKS_CONFIG,
        weights_config=TEST_WEIGHTS_CONFIG,
        selected_year=2023,
        selected_countries=["Latvia", "Estonia", "Sweden"],
        export_results=True,
        output_dir=tmp_path,
        scenario="base",
    )

    assert result.exported_files is not None
    assert "indicator_scores" in result.exported_files
    assert "dimension_scores" in result.exported_files
    assert "overall_trilemma_index" in result.exported_files
    assert "data_quality_summary" in result.exported_files
    assert "manifest" in result.exported_files

    for path in result.exported_files.values():
        assert path.exists()


def test_run_trilemma_pipeline_export_requires_output_dir() -> None:
    with pytest.raises(ValueError):
        run_trilemma_pipeline(
            values_df=make_pipeline_values(),
            indicators=TEST_INDICATORS,
            benchmarks_config=TEST_BENCHMARKS_CONFIG,
            weights_config=TEST_WEIGHTS_CONFIG,
            selected_year=2023,
            selected_countries=["Latvia"],
            export_results=True,
            output_dir=None,
        )

def test_run_trilemma_pipeline_returns_coverage() -> None:
    values_df = pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": "A_test",
                "value": 50.0,
                "unit": "test",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": "B_test",
                "value": 20.0,
                "unit": "test",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": "C_test",
                "value": 70.0,
                "unit": "test",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Latvia",
                "year": 2024,
                "indicator_id": "D_test",
                "value": 100.0,
                "unit": "test",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Estonia",
                "year": 2024,
                "indicator_id": "A_test",
                "value": 80.0,
                "unit": "test",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Estonia",
                "year": 2024,
                "indicator_id": "B_test",
                "value": 10.0,
                "unit": "test",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Estonia",
                "year": 2024,
                "indicator_id": "C_test",
                "value": 90.0,
                "unit": "test",
                "source": "test",
                "quality_status": "observed_api",
            },
            {
                "country": "Estonia",
                "year": 2024,
                "indicator_id": "D_test",
                "value": 120.0,
                "unit": "test",
                "source": "test",
                "quality_status": "observed_api",
            },
        ]
    )

    indicators = {
        "A_test": {
            "dimension": "A",
            "group": "Test",
            "name": "A test",
            "description": "Test indicator.",
            "weight": 100,
            "direction": "benefit",
            "normalization": "minmax",
            "benchmark": "baltics",
            "source": "test",
            "unit": "test",
            "quality_rule": "observed_api",
        },
        "B_test": {
            "dimension": "B",
            "group": "Test",
            "name": "B test",
            "description": "Test indicator.",
            "weight": 100,
            "direction": "cost",
            "normalization": "minmax",
            "benchmark": "baltics",
            "source": "test",
            "unit": "test",
            "quality_rule": "observed_api",
        },
        "C_test": {
            "dimension": "C",
            "group": "Test",
            "name": "C test",
            "description": "Test indicator.",
            "weight": 100,
            "direction": "benefit",
            "normalization": "minmax",
            "benchmark": "baltics",
            "source": "test",
            "unit": "test",
            "quality_rule": "observed_api",
        },
        "D_test": {
            "dimension": "D",
            "group": "Test",
            "name": "D test",
            "description": "Test indicator.",
            "weight": 100,
            "direction": "benefit",
            "normalization": "minmax",
            "benchmark": "baltics",
            "source": "test",
            "unit": "test",
            "quality_rule": "observed_api",
        },
    }

    benchmarks_config = {
        "benchmarks": {
            "baltics": {
                "countries": [
                    "Latvia",
                    "Estonia",
                ]
            }
        }
    }

    weights_config = {
        "dimension_weights": {
            "A": 30,
            "B": 30,
            "C": 30,
            "D": 10,
        },
        "dimension_names": {
            "A": "Energy Security",
            "B": "Energy Equity",
            "C": "Environmental Sustainability",
            "D": "Country Context",
        },
    }

    result = run_trilemma_pipeline(
        values_df=values_df,
        indicators=indicators,
        benchmarks_config=benchmarks_config,
        weights_config=weights_config,
        selected_year=2024,
        selected_countries=[
            "Latvia",
            "Estonia",
        ],
        export_results=False,
    )

    assert not result.coverage_df.empty
    assert "available_indicator_count" in result.coverage_df.columns
    assert "expected_indicator_count" in result.coverage_df.columns
    assert "completeness_pct" in result.coverage_df.columns
    assert set(result.coverage_df["available_indicator_count"]) == {4}
    assert set(result.coverage_df["expected_indicator_count"]) == {4}
    assert set(result.coverage_df["completeness_pct"]) == {100.0}