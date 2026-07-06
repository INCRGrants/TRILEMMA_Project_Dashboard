from pathlib import Path

import pandas as pd
import pytest

from src.reporting.export import (
    ensure_output_directory,
    export_dataframe_to_csv,
    export_model_outputs,
    read_export_manifest,
)


def make_scored_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "indicator_id": "A_test",
                "dimension": "A",
                "score_0_100": 70,
                "weighted_indicator_score": 35,
                "data_quality_score": 1.0,
                "data_quality_class": "high",
            }
        ]
    )


def make_dimension_scores_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "dimension": "A",
                "weighted_score_sum": 70,
                "indicator_weight_sum": 100,
                "indicator_count": 1,
                "average_indicator_score": 70,
                "dimension_score_0_100": 70,
            }
        ]
    )


def make_overall_index_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "year": 2023,
                "A": 70,
                "B": 75,
                "C": 80,
                "D": 85,
                "A_contribution": 21,
                "B_contribution": 22.5,
                "C_contribution": 24,
                "D_contribution": 8.5,
                "overall_score": 76,
                "grade": "B",
                "rank": 1,
                "scenario": "base",
            }
        ]
    )


def make_data_quality_summary_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country": "Latvia",
                "row_count": 1,
                "average_data_quality_score": 1.0,
                "high_quality_rows": 1,
                "medium_quality_rows": 0,
                "low_quality_rows": 0,
                "missing_quality_rows": 0,
                "manual_review_rows": 0,
            }
        ]
    )


def test_ensure_output_directory(tmp_path: Path) -> None:
    output_dir = tmp_path / "outputs"

    result = ensure_output_directory(output_dir)

    assert result.exists()
    assert result.is_dir()


def test_export_dataframe_to_csv(tmp_path: Path) -> None:
    df = make_scored_df()
    output_path = tmp_path / "indicator_scores.csv"

    exported_path = export_dataframe_to_csv(
        df=df,
        output_path=output_path,
    )

    assert exported_path.exists()

    loaded_df = pd.read_csv(exported_path)

    assert len(loaded_df) == 1
    assert loaded_df.iloc[0]["country"] == "Latvia"


def test_export_dataframe_to_csv_fails_for_empty_dataframe(tmp_path: Path) -> None:
    empty_df = pd.DataFrame()
    output_path = tmp_path / "empty.csv"

    with pytest.raises(ValueError):
        export_dataframe_to_csv(
            df=empty_df,
            output_path=output_path,
        )


def test_export_model_outputs(tmp_path: Path) -> None:
    exported_files = export_model_outputs(
        scored_df=make_scored_df(),
        dimension_scores_df=make_dimension_scores_df(),
        overall_index_df=make_overall_index_df(),
        data_quality_summary_df=make_data_quality_summary_df(),
        output_dir=tmp_path,
        scenario="base",
    )

    assert "indicator_scores" in exported_files
    assert "dimension_scores" in exported_files
    assert "overall_trilemma_index" in exported_files
    assert "data_quality_summary" in exported_files
    assert "manifest" in exported_files

    for path in exported_files.values():
        assert path.exists()


def test_read_export_manifest(tmp_path: Path) -> None:
    exported_files = export_model_outputs(
        scored_df=make_scored_df(),
        dimension_scores_df=make_dimension_scores_df(),
        overall_index_df=make_overall_index_df(),
        output_dir=tmp_path,
        scenario="base",
    )

    manifest = read_export_manifest(exported_files["manifest"])

    assert manifest["scenario"] == "base"
    assert manifest["file_count"] == 3
    assert "indicator_scores" in manifest["files"]
    assert "dimension_scores" in manifest["files"]
    assert "overall_trilemma_index" in manifest["files"]