from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from src.core.value_schema import (
    FULL_INDICATOR_VALUE_COLUMNS,
    OPTIONAL_INDICATOR_VALUE_COLUMNS,
    validate_indicator_values_columns,
)


DEFAULT_EXCLUDED_FILE_NAMES = {
    "indicator_values.csv",
    "indicator_values_template.csv",
    "indicator_values_latest.csv",
    "indicator_values_model_ready.csv",
    "indicator_coverage_summary.csv",
    "latest_snapshot_summary.csv",
    "model_ready_coverage_summary.csv",
}


@dataclass
class CombinedIndicatorValuesResult:
    input_files: list[Path]
    combined_df: pd.DataFrame
    coverage_df: pd.DataFrame
    output_path: Path
    coverage_output_path: Path | None


def split_pattern_argument(pattern: str) -> list[str]:
    """
    Splits comma-separated pattern argument.

    Supported:
    - indicator_values_*.csv
    - indicator_values_worldbank.csv,indicator_values_eurostat.csv
    - indicator_values_worldbank.csv, indicator_values_eurostat.csv, indicator_values_derived.csv
    """
    patterns = [
        item.strip()
        for item in str(pattern).split(",")
        if item.strip()
    ]

    if not patterns:
        raise ValueError("Pattern argument cannot be empty.")

    return patterns


def is_glob_pattern(pattern: str) -> bool:
    """
    Detects whether a pattern contains glob wildcards.
    """
    return any(symbol in pattern for symbol in ["*", "?", "["])


def resolve_indicator_value_pattern(
    input_dir: Path,
    pattern: str,
) -> list[Path]:
    """
    Resolves one exact file name or one glob pattern.
    """
    pattern_path = Path(pattern)

    if pattern_path.is_absolute():
        if is_glob_pattern(pattern):
            return sorted(pattern_path.parent.glob(pattern_path.name))

        return [pattern_path] if pattern_path.exists() else []

    if is_glob_pattern(pattern):
        return sorted(input_dir.glob(pattern))

    exact_path = input_dir / pattern

    return [exact_path] if exact_path.exists() else []


def discover_indicator_value_files(
    input_dir: str | Path,
    pattern: str = "indicator_values_*.csv",
    excluded_file_names: set[str] | None = None,
) -> list[Path]:
    """
    Discovers standardized indicator value files in a directory.

    Supports:
    - one glob pattern;
    - one exact file name;
    - comma-separated exact file names or patterns.

    Excludes default generated files:
    - indicator_values.csv
    - indicator_values_template.csv
    - indicator_values_latest.csv
    - indicator_values_model_ready.csv
    - coverage/summary files
    """
    input_dir = Path(input_dir)

    if not input_dir.exists():
        raise FileNotFoundError(f"Input directory does not exist: {input_dir}")

    excluded_names = set(DEFAULT_EXCLUDED_FILE_NAMES)

    if excluded_file_names:
        excluded_names.update(excluded_file_names)

    pattern_items = split_pattern_argument(pattern)

    discovered_files: list[Path] = []
    missing_exact_files: list[str] = []

    for pattern_item in pattern_items:
        matched_files = resolve_indicator_value_pattern(
            input_dir=input_dir,
            pattern=pattern_item,
        )

        if not matched_files and not is_glob_pattern(pattern_item):
            missing_exact_files.append(pattern_item)

        for file_path in matched_files:
            if file_path.name in excluded_names:
                continue

            if file_path.name.endswith("_template.csv"):
                continue

            if not file_path.is_file():
                continue

            discovered_files.append(file_path)

    unique_files = sorted(
        set(discovered_files),
        key=lambda path: str(path).lower(),
    )

    if not unique_files:
        missing_text = ""

        if missing_exact_files:
            missing_text = f" Missing exact files: {missing_exact_files}."

        raise FileNotFoundError(
            f"No indicator value files found in {input_dir} with pattern '{pattern}'."
            f"{missing_text}"
        )

    return unique_files


def align_indicator_values_columns(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Aligns a dataframe to the standardized indicator value structure.

    Required columns must exist.
    Optional columns are added if missing.
    Extra columns are preserved after the standard columns.
    """
    validate_indicator_values_columns(df)

    aligned_df = df.copy()

    for column in OPTIONAL_INDICATOR_VALUE_COLUMNS:
        if column not in aligned_df.columns:
            aligned_df[column] = pd.NA

    standard_columns = [
        column
        for column in FULL_INDICATOR_VALUE_COLUMNS
        if column in aligned_df.columns
    ]

    extra_columns = [
        column
        for column in aligned_df.columns
        if column not in standard_columns
    ]

    return aligned_df[standard_columns + extra_columns]


def load_standardized_indicator_values_file(
    path: str | Path,
) -> pd.DataFrame:
    """
    Loads one standardized indicator values CSV file.
    """
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Indicator values file not found: {path}")

    df = pd.read_csv(path)

    aligned_df = align_indicator_values_columns(df)
    aligned_df["source_file"] = path.name

    return aligned_df


def deduplicate_indicator_values(
    values_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Deduplicates indicator values by:
    country | year | indicator_id

    If duplicate rows exist, the latest retrieval_date is kept.
    """
    if values_df.empty:
        return values_df.copy()

    deduplicated_df = values_df.copy()

    if "retrieval_date" not in deduplicated_df.columns:
        deduplicated_df["retrieval_date"] = pd.NA

    deduplicated_df = deduplicated_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
            "retrieval_date",
        ],
        ascending=[
            True,
            True,
            True,
            False,
        ],
        na_position="last",
        kind="mergesort",
    )

    deduplicated_df = deduplicated_df.drop_duplicates(
        subset=[
            "country",
            "year",
            "indicator_id",
        ],
        keep="first",
    )

    deduplicated_df = deduplicated_df.sort_values(
        by=[
            "country",
            "year",
            "indicator_id",
        ],
        kind="mergesort",
    ).reset_index(drop=True)

    return deduplicated_df


def combine_indicator_value_files(
    file_paths: list[str | Path],
) -> pd.DataFrame:
    """
    Combines multiple standardized indicator values CSV files.
    """
    if not file_paths:
        raise ValueError("At least one indicator values file must be provided.")

    frames: list[pd.DataFrame] = []

    for file_path in file_paths:
        loaded_df = load_standardized_indicator_values_file(file_path)

        if not loaded_df.empty:
            frames.append(loaded_df)

    if not frames:
        raise ValueError("All provided indicator values files are empty.")

    combined_df = pd.concat(
        frames,
        ignore_index=True,
    )

    combined_df["year"] = combined_df["year"].astype(int)
    combined_df["value"] = pd.to_numeric(
        combined_df["value"],
        errors="raise",
    )

    combined_df = deduplicate_indicator_values(combined_df)

    return combined_df


def calculate_indicator_coverage(
    values_df: pd.DataFrame,
    indicators: dict[str, dict[str, Any]],
    selected_countries: list[str] | None = None,
    selected_years: list[int] | None = None,
) -> pd.DataFrame:
    """
    Calculates indicator coverage by country and year.
    """
    if values_df.empty:
        raise ValueError("Cannot calculate coverage for empty values dataframe.")

    expected_indicator_ids = set(indicators.keys())

    indicator_to_dimension = {
        indicator_id: metadata["dimension"]
        for indicator_id, metadata in indicators.items()
    }

    if selected_countries is None:
        selected_countries = sorted(values_df["country"].dropna().unique())

    if selected_years is None:
        selected_years = sorted(
            int(year)
            for year in values_df["year"].dropna().unique()
        )

    coverage_rows: list[dict[str, Any]] = []

    for country in selected_countries:
        for year in selected_years:
            country_year_df = values_df[
                (values_df["country"] == country)
                & (values_df["year"] == year)
            ]

            available_indicator_ids = set(
                country_year_df["indicator_id"].dropna().unique()
            )

            recognized_available_ids = available_indicator_ids & expected_indicator_ids
            missing_indicator_ids = expected_indicator_ids - recognized_available_ids

            available_dimensions = sorted(
                {
                    indicator_to_dimension[indicator_id]
                    for indicator_id in recognized_available_ids
                }
            )

            expected_count = len(expected_indicator_ids)
            available_count = len(recognized_available_ids)
            missing_count = len(missing_indicator_ids)

            completeness_pct = (
                available_count / expected_count * 100
                if expected_count > 0
                else 0.0
            )

            coverage_rows.append(
                {
                    "country": country,
                    "year": year,
                    "expected_indicator_count": expected_count,
                    "available_indicator_count": available_count,
                    "missing_indicator_count": missing_count,
                    "completeness_pct": round(completeness_pct, 2),
                    "available_dimensions": ";".join(available_dimensions),
                    "missing_indicators": ";".join(sorted(missing_indicator_ids)),
                }
            )

    return pd.DataFrame(coverage_rows)


def export_combined_indicator_values(
    values_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """
    Exports combined standardized indicator values.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if values_df.empty:
        raise ValueError("Cannot export empty combined indicator values dataframe.")

    values_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path


def export_indicator_coverage_summary(
    coverage_df: pd.DataFrame,
    output_path: str | Path,
) -> Path:
    """
    Exports indicator coverage summary.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if coverage_df.empty:
        raise ValueError("Cannot export empty indicator coverage summary.")

    coverage_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    return output_path


def combine_indicator_values_from_directory(
    input_dir: str | Path,
    indicators: dict[str, dict[str, Any]],
    output_path: str | Path,
    coverage_output_path: str | Path | None = None,
    pattern: str = "indicator_values_*.csv",
) -> CombinedIndicatorValuesResult:
    """
    Discovers, combines, deduplicates and exports standardized indicator values.
    """
    output_path = Path(output_path)

    excluded_file_names = {
        output_path.name,
    }

    if coverage_output_path is not None:
        excluded_file_names.add(Path(coverage_output_path).name)

    input_files = discover_indicator_value_files(
        input_dir=input_dir,
        pattern=pattern,
        excluded_file_names=excluded_file_names,
    )

    combined_df = combine_indicator_value_files(input_files)

    coverage_df = calculate_indicator_coverage(
        values_df=combined_df,
        indicators=indicators,
    )

    written_output_path = export_combined_indicator_values(
        values_df=combined_df,
        output_path=output_path,
    )

    written_coverage_output_path: Path | None = None

    if coverage_output_path is not None:
        written_coverage_output_path = export_indicator_coverage_summary(
            coverage_df=coverage_df,
            output_path=coverage_output_path,
        )

    return CombinedIndicatorValuesResult(
        input_files=input_files,
        combined_df=combined_df,
        coverage_df=coverage_df,
        output_path=written_output_path,
        coverage_output_path=written_coverage_output_path,
    )