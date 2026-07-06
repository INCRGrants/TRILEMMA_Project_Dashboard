from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.core.paths import OUTPUTS_DIR


def ensure_output_directory(output_dir: str | Path = OUTPUTS_DIR) -> Path:
    """
    Ensures that the output directory exists.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    return output_path


def export_dataframe_to_csv(
    df: pd.DataFrame,
    output_path: str | Path,
    index: bool = False,
) -> Path:
    """
    Exports a dataframe to CSV using UTF-8 with BOM,
    so Latvian characters and Excel opening work correctly.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if df.empty:
        raise ValueError(f"Cannot export empty dataframe to: {output_path}")

    df.to_csv(
        output_path,
        index=index,
        encoding="utf-8-sig",
    )

    return output_path


def export_model_outputs(
    scored_df: pd.DataFrame,
    dimension_scores_df: pd.DataFrame,
    overall_index_df: pd.DataFrame,
    data_quality_summary_df: pd.DataFrame | None = None,
    output_dir: str | Path = OUTPUTS_DIR,
    scenario: str = "base",
) -> dict[str, Path]:
    """
    Exports the main TRILEMMA model outputs.

    Output files:
    - indicator_scores.csv
    - dimension_scores.csv
    - overall_trilemma_index.csv
    - data_quality_summary.csv, if provided
    - export_manifest.json
    """
    output_path = ensure_output_directory(output_dir)

    exported_files: dict[str, Path] = {}

    exported_files["indicator_scores"] = export_dataframe_to_csv(
        df=scored_df,
        output_path=output_path / "indicator_scores.csv",
    )

    exported_files["dimension_scores"] = export_dataframe_to_csv(
        df=dimension_scores_df,
        output_path=output_path / "dimension_scores.csv",
    )

    exported_files["overall_trilemma_index"] = export_dataframe_to_csv(
        df=overall_index_df,
        output_path=output_path / "overall_trilemma_index.csv",
    )

    if data_quality_summary_df is not None:
        exported_files["data_quality_summary"] = export_dataframe_to_csv(
            df=data_quality_summary_df,
            output_path=output_path / "data_quality_summary.csv",
        )

    manifest_path = export_manifest(
        exported_files=exported_files,
        output_dir=output_path,
        scenario=scenario,
    )

    exported_files["manifest"] = manifest_path

    return exported_files


def export_manifest(
    exported_files: dict[str, Path],
    output_dir: str | Path,
    scenario: str,
) -> Path:
    """
    Creates a JSON manifest describing exported files.
    This helps with auditability and reproducibility.
    """
    output_dir = Path(output_dir)
    manifest_path = output_dir / "export_manifest.json"

    manifest: dict[str, Any] = {
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenario": scenario,
        "file_count": len(exported_files),
        "files": {
            name: str(path)
            for name, path in exported_files.items()
        },
    }

    with manifest_path.open("w", encoding="utf-8") as file:
        json.dump(
            manifest,
            file,
            ensure_ascii=False,
            indent=2,
        )

    return manifest_path


def read_export_manifest(manifest_path: str | Path) -> dict[str, Any]:
    """
    Reads an export manifest JSON file.
    """
    manifest_path = Path(manifest_path)

    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest file not found: {manifest_path}")

    with manifest_path.open("r", encoding="utf-8") as file:
        manifest = json.load(file)

    if not isinstance(manifest, dict):
        raise ValueError(f"Manifest file must contain a JSON object: {manifest_path}")

    return manifest