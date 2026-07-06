from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence

import pandas as pd

from src.core.config_loader import load_yaml, require_sections
from src.core.derived_indicators import (
    derive_price_to_gdp_per_capita_indicators,
    export_derived_indicator_values,
)
from src.core.indicator_registry import (
    load_indicators,
    summarize_indicators_by_dimension,
)
from src.core.latest_selector import (
    calculate_latest_snapshot_summary,
    export_latest_available_values,
    export_latest_snapshot_summary,
    select_latest_available_values,
)
from src.core.model_ready_values import prepare_model_ready_indicator_values
from src.core.paths import (
    CONFIG_DIR,
    OUTPUTS_DIR,
    PROCESSED_DATA_DIR,
    ensure_project_directories,
)
from src.core.pipeline import get_country_result, run_trilemma_pipeline
from src.core.value_combiner import combine_indicator_values_from_directory
from src.core.value_loader import (
    create_indicator_values_template_csv,
    load_indicator_values_csv,
)
from src.data_sources.eurostat_client import (
    export_eurostat_trilemma_values,
    fetch_eurostat_trilemma_values,
)

from src.data_sources.eafo_client import (
    EAFO_COUNTRY_SLUGS,
    export_eafo_indicator_values,
    fetch_eafo_b1b_values,
)

from src.data_sources.ember_owid_client import (
    export_ember_owid_trilemma_values,
    fetch_ember_owid_trilemma_values,
)

from src.data_sources.eurostat_inspector import (
    export_eurostat_inspection_result,
    format_eurostat_params_for_print,
    inspect_eurostat_dataset,
    parse_filter_string,
    parse_time_values_string,
)



from src.data_sources.worldbank_client import (
    export_worldbank_trilemma_values,
    fetch_worldbank_trilemma_values,
)


COMMAND_NAMES = {
    "check-config",
    "create-values-template",
    "fetch-worldbank",
    "inspect-eurostat",
    "fetch-eurostat",
    "fetch-eafo",
    "fetch-ember",
    "derive-indicators",
    "combine-values",
    "create-latest-snapshot",
    "prepare-model-values",
    "run",
}


def load_project_configs() -> dict[str, Any]:
    """
    Loads all core project configuration files.
    """
    countries_config = load_yaml(CONFIG_DIR / "countries.yaml")
    weights_config = load_yaml(CONFIG_DIR / "weights.yaml")
    benchmarks_config = load_yaml(CONFIG_DIR / "benchmarks.yaml")
    data_sources_config = load_yaml(CONFIG_DIR / "data_sources.yaml")
    issues_mapping_config = load_yaml(CONFIG_DIR / "issues_mapping.yaml")
    indicators = load_indicators(CONFIG_DIR / "indicators.yaml")

    require_sections(countries_config, ["countries"], "countries.yaml")
    require_sections(weights_config, ["dimension_weights", "dimension_names"], "weights.yaml")
    require_sections(benchmarks_config, ["benchmarks"], "benchmarks.yaml")
    require_sections(data_sources_config, ["data_sources"], "data_sources.yaml")
    require_sections(issues_mapping_config, ["issues_mapping"], "issues_mapping.yaml")

    return {
        "countries": countries_config,
        "weights": weights_config,
        "benchmarks": benchmarks_config,
        "data_sources": data_sources_config,
        "issues_mapping": issues_mapping_config,
        "indicators": indicators,
    }


def command_check_config() -> None:
    """
    Checks whether all YAML configuration files are valid.
    """
    ensure_project_directories()

    configs = load_project_configs()

    countries_config = configs["countries"]
    weights_config = configs["weights"]
    benchmarks_config = configs["benchmarks"]
    data_sources_config = configs["data_sources"]
    issues_mapping_config = configs["issues_mapping"]
    indicators = configs["indicators"]

    indicator_summary = summarize_indicators_by_dimension(indicators)

    print("\nTRILEMMA Engine configuration check")
    print("=" * 44)

    print(f"Countries loaded:      {len(countries_config['countries'])}")
    print(f"Benchmarks loaded:     {len(benchmarks_config['benchmarks'])}")
    print(f"Data sources loaded:   {len(data_sources_config['data_sources'])}")
    print(f"Issues mapped:         {len(issues_mapping_config['issues_mapping'])}")
    print(f"Indicators loaded:     {len(indicators)}")

    print("\nDimension weights:")
    for dimension, weight in weights_config["dimension_weights"].items():
        dimension_name = weights_config["dimension_names"][dimension]
        print(f"  {dimension} | {dimension_name}: {weight}%")

    print("\nIndicators by dimension:")
    for dimension in ["A", "B", "C", "D"]:
        info = indicator_summary[dimension]
        dimension_name = weights_config["dimension_names"][dimension]

        print(
            f"  {dimension} | {dimension_name}: "
            f"{info['indicator_count']} indicators, "
            f"weight sum = {info['weight_sum']:.1f}"
        )

    print("\nConfiguration status: OK")


def command_create_values_template(args: argparse.Namespace) -> None:
    """
    Creates an empty standardized indicator values CSV template.
    """
    ensure_project_directories()

    output_path = Path(args.output_path)

    written_path = create_indicator_values_template_csv(
        output_path=output_path,
        include_optional_columns=not args.required_only,
    )

    print("\nIndicator values template created")
    print("=" * 35)
    print(f"Output path: {written_path}")

    print("\nRequired columns:")
    print("country | year | indicator_id | value | unit | source | quality_status")

    if not args.required_only:
        print("\nOptional columns included:")
        print("retrieval_date | source_url | notes")


def resolve_cli_fetch_year_range(
    year: int | None,
    start_year: int | None,
    end_year: int | None,
) -> tuple[int, int]:
    """
    Resolves CLI fetch year arguments.

    Supported:
    --year 2023
    --start-year 2020 --end-year 2025
    """
    if year is not None and (start_year is not None or end_year is not None):
        raise ValueError("Use either --year or --start-year/--end-year, not both.")

    if year is not None:
        return year, year

    if start_year is None and end_year is None:
        raise ValueError(
            "You must provide either --year or both --start-year and --end-year."
        )

    if start_year is None or end_year is None:
        raise ValueError(
            "Both --start-year and --end-year are required for range fetch."
        )

    if start_year > end_year:
        raise ValueError("--start-year cannot be greater than --end-year.")

    return start_year, end_year


def command_fetch_worldbank(args: argparse.Namespace) -> None:
    """
    Fetches mapped World Bank/Data360 indicators and exports them
    to standardized indicator_values CSV format.
    """
    ensure_project_directories()

    configs = load_project_configs()

    start_year, end_year = resolve_cli_fetch_year_range(
        year=args.year,
        start_year=args.start_year,
        end_year=args.end_year,
    )

    selected_countries = parse_country_list(args.countries)

    values_df = fetch_worldbank_trilemma_values(
        countries_config=configs["countries"],
        start_year=start_year,
        end_year=end_year,
        selected_countries=selected_countries,
    )

    output_path = export_worldbank_trilemma_values(
        values_df=values_df,
        output_path=args.output_path,
    )

    print("\nWorld Bank values fetched")
    print("=" * 28)
    print(f"Year range:   {start_year}:{end_year}")
    print(f"Rows:         {len(values_df)}")
    print(f"Output path:  {output_path}")

    print("\nIndicators:")
    for indicator_id in sorted(values_df["indicator_id"].unique()):
        print(f"  - {indicator_id}")

    print("\nCountries:")
    for country in sorted(values_df["country"].unique()):
        print(f"  - {country}")

    print("\nAvailable data years:")
    for data_year in sorted(values_df["year"].unique()):
        print(f"  - {data_year}")


def command_fetch_eurostat(args: argparse.Namespace) -> None:
    """
    Fetches mapped Eurostat indicators and exports them
    to standardized indicator_values CSV format.
    """
    ensure_project_directories()

    configs = load_project_configs()

    selected_countries = parse_country_list(args.countries)
    selected_indicators = parse_csv_list(args.indicators)

    values_df = fetch_eurostat_trilemma_values(
        countries_config=configs["countries"],
        start_year=args.start_year,
        end_year=args.end_year,
        selected_countries=selected_countries,
        selected_indicators=selected_indicators,
    )

    output_path = export_eurostat_trilemma_values(
        values_df=values_df,
        output_path=args.output_path,
    )

    print("\nEurostat values fetched")
    print("=" * 26)
    print(f"Year range:   {args.start_year}:{args.end_year}")
    print(f"Rows:         {len(values_df)}")
    print(f"Output path:  {output_path}")

    print("\nIndicators:")
    for indicator_id in sorted(values_df["indicator_id"].unique()):
        print(f"  - {indicator_id}")

    print("\nCountries:")
    for country in sorted(values_df["country"].unique()):
        print(f"  - {country}")

    print("\nAvailable data years:")
    for data_year in sorted(values_df["year"].unique()):
        print(f"  - {data_year}")

def command_fetch_eafo(args: argparse.Namespace) -> None:
    """
    Fetches EAFO B1b indicator and exports it to standardized
    indicator_values CSV format.

    B1b:
    EVs per public charging point =
    (BEV + PHEV passenger cars and vans M1+N1) /
    (AC + DC public recharging points)
    """
    ensure_project_directories()

    start_year, end_year = resolve_cli_fetch_year_range(
        year=args.year,
        start_year=args.start_year,
        end_year=args.end_year,
    )

    selected_countries = parse_country_list(args.countries)

    if selected_countries is None:
        selected_countries = list(EAFO_COUNTRY_SLUGS.keys())

    values_df = fetch_eafo_b1b_values(
        countries=selected_countries,
        start_year=start_year,
        end_year=end_year,
    )

    output_path = export_eafo_indicator_values(
        values_df=values_df,
        output_path=args.output_path,
    )

    print("\nEAFO B1b indicator values fetched")
    print("=" * 38)
    print(f"Year range:   {start_year}:{end_year}")
    print(f"Rows:         {len(values_df)}")
    print(f"Output path:  {output_path}")

    print("\nIndicators:")
    for indicator_id in sorted(values_df["indicator_id"].unique()):
        print(f"  - {indicator_id}")

    print("\nCountries:")
    for country in sorted(values_df["country"].unique()):
        print(f"  - {country}")

    print("\nAvailable data years:")
    for data_year in sorted(values_df["year"].unique()):
        print(f"  - {data_year}")

    preview_columns = [
        "country",
        "year",
        "indicator_id",
        "value",
        "unit",
        "quality_status",
        "raw_electricity_generation_twh",
        "raw_electricity_demand_twh",
        "raw_low_carbon_share_elec_pct",
        "raw_carbon_intensity_gco2e_kwh",
        "raw_co2_per_capita_tonnes",
    ]

    existing_preview_columns = [
        column
        for column in preview_columns
        if column in values_df.columns
    ]

    print("\nPreview:")
    print(values_df[existing_preview_columns].to_string(index=False))

def command_fetch_ember(args: argparse.Namespace) -> None:
    """
    Fetches Ember-based electricity indicators through OWID energy data and
    exports them to standardized indicator_values CSV format.
    """
    ensure_project_directories()

    start_year, end_year = resolve_cli_fetch_year_range(
        year=args.year,
        start_year=args.start_year,
        end_year=args.end_year,
    )

    selected_countries = parse_country_list(args.countries)

    values_df = fetch_ember_owid_trilemma_values(
        start_year=start_year,
        end_year=end_year,
        selected_countries=selected_countries,
    )

    output_path = export_ember_owid_trilemma_values(
        values_df=values_df,
        output_path=args.output_path,
    )

    print("\nEmber/OWID values fetched")
    print("=" * 27)
    print(f"Year range:   {start_year}:{end_year}")
    print(f"Rows:         {len(values_df)}")
    print(f"Output path:  {output_path}")

    print("\nIndicators:")
    for indicator_id in sorted(values_df["indicator_id"].unique()):
        print(f"  - {indicator_id}")

    print("\nCountries:")
    for country in sorted(values_df["country"].unique()):
        print(f"  - {country}")

    print("\nAvailable data years:")
    for data_year in sorted(values_df["year"].unique()):
        print(f"  - {data_year}")

    preview_columns = [
        "country",
        "year",
        "indicator_id",
        "value",
        "unit",
        "quality_status",
        "raw_electricity_generation_twh",
        "raw_electricity_demand_twh",
        "raw_low_carbon_share_elec_pct",
        "raw_carbon_intensity_gco2e_kwh",
    ]

    existing_preview_columns = [
        column
        for column in preview_columns
        if column in values_df.columns
    ]

    print("\nPreview:")
    print(values_df[existing_preview_columns].head(80).to_string(index=False))

def command_inspect_eurostat(args: argparse.Namespace) -> None:
    """
    Inspects Eurostat dataset dimensions and exports diagnostic CSV files.
    """
    ensure_project_directories()

    configs = load_project_configs()

    selected_countries = parse_country_list(args.countries)
    filters = parse_filter_string(args.filters)
    time_values = parse_time_values_string(args.time_values)

    result = inspect_eurostat_dataset(
        dataset_code=args.dataset_code,
        countries_config=configs["countries"],
        selected_countries=selected_countries,
        filters=filters,
        time_values=time_values,
        max_sample_rows=args.max_sample_rows,
    )

    exported_result = export_eurostat_inspection_result(
        result=result,
        output_dir=args.output_dir,
    )

    print("\nEurostat dataset inspected")
    print("=" * 29)
    print(f"Dataset code:       {args.dataset_code}")
    print(f"Request URL:        {args.dataset_code}")
    print(f"Parameters:         {format_eurostat_params_for_print(result.params)}")
    print(f"Dimension rows:     {len(result.dimensions_df)}")
    print(f"Sample value rows:  {len(result.sample_values_df)}")
    print(f"Dimensions file:    {exported_result.dimensions_output_path}")
    print(f"Sample file:        {exported_result.sample_output_path}")

    print("\nDimensions:")
    print(
        result.dimensions_df[
            [
                "dimension_id",
                "dimension_size",
            ]
        ]
        .drop_duplicates()
        .to_string(index=False)
    )

    print("\nFirst dimension categories:")
    print(
        result.dimensions_df[
            [
                "dimension_id",
                "category_code",
                "category_label",
            ]
        ]
        .head(40)
        .to_string(index=False)
    )


def command_combine_values(args: argparse.Namespace) -> None:
    """
    Combines standardized indicator value files into one master indicator_values.csv.
    """
    ensure_project_directories()

    configs = load_project_configs()

    result = combine_indicator_values_from_directory(
        input_dir=args.input_dir,
        indicators=configs["indicators"],
        output_path=args.output_path,
        coverage_output_path=args.coverage_output_path,
        pattern=args.pattern,
    )

    print("\nIndicator value files combined")
    print("=" * 35)

    print("\nInput files:")
    for input_file in result.input_files:
        print(f"  - {input_file}")

    print(f"\nCombined rows:        {len(result.combined_df)}")
    print(f"Coverage rows:        {len(result.coverage_df)}")
    print(f"Output path:          {result.output_path}")

    if result.coverage_output_path:
        print(f"Coverage output path: {result.coverage_output_path}")

    print("\nCoverage summary:")
    print(
        result.coverage_df[
            [
                "country",
                "year",
                "available_indicator_count",
                "expected_indicator_count",
                "completeness_pct",
                "available_dimensions",
            ]
        ].to_string(index=False)
    )


def command_derive_indicators(args: argparse.Namespace) -> None:
    """
    Creates derived TRILEMMA indicators from already combined source values.
    """
    ensure_project_directories()

    values_df = pd.read_csv(args.values_path)

    derived_df = derive_price_to_gdp_per_capita_indicators(
        values_df=values_df,
    )

    output_path = export_derived_indicator_values(
        derived_df=derived_df,
        output_path=args.output_path,
    )

    print("\nDerived indicators created")
    print("=" * 27)
    print(f"Input path:    {args.values_path}")
    print(f"Rows:          {len(derived_df)}")
    print(f"Output path:   {output_path}")

    print("\nIndicators:")
    for indicator_id in sorted(derived_df["indicator_id"].unique()):
        print(f"  - {indicator_id}")

    print("\nCountries:")
    for country in sorted(derived_df["country"].unique()):
        print(f"  - {country}")

    print("\nAvailable data years:")
    for data_year in sorted(derived_df["year"].unique()):
        print(f"  - {data_year}")


def command_create_latest_snapshot(args: argparse.Namespace) -> None:
    """
    Creates latest available data snapshot for dashboard/monitoring mode.
    """
    ensure_project_directories()

    configs = load_project_configs()

    values_df = pd.read_csv(args.values_path)

    selected_countries = parse_country_list(args.countries)

    latest_df = select_latest_available_values(
        values_df=values_df,
        snapshot_year=args.snapshot_year,
        selected_countries=selected_countries,
        selected_indicators=list(configs["indicators"].keys()),
        max_data_lag_years=args.max_data_lag_years,
    )

    summary_df = calculate_latest_snapshot_summary(
        latest_df=latest_df,
        indicators=configs["indicators"],
    )

    latest_output_path = export_latest_available_values(
        latest_df=latest_df,
        output_path=args.output_path,
    )

    summary_output_path = export_latest_snapshot_summary(
        summary_df=summary_df,
        output_path=args.summary_output_path,
    )

    print("\nLatest available snapshot created")
    print("=" * 37)
    print(f"Snapshot year:        {args.snapshot_year}")
    print(f"Input path:           {args.values_path}")
    print(f"Latest values rows:   {len(latest_df)}")
    print(f"Summary rows:         {len(summary_df)}")
    print(f"Output path:          {latest_output_path}")
    print(f"Summary output path:  {summary_output_path}")

    print("\nSnapshot summary:")
    print(
        summary_df[
            [
                "country",
                "analysis_year",
                "available_indicator_count",
                "expected_indicator_count",
                "completeness_pct",
                "oldest_data_year",
                "latest_data_year",
                "average_data_lag_years",
                "max_data_lag_years",
                "available_dimensions",
            ]
        ].to_string(index=False)
    )


def command_prepare_model_values(args: argparse.Namespace) -> None:
    """
    Prepares model-ready values by removing RAW and unregistered indicators.
    """
    ensure_project_directories()

    configs = load_project_configs()

    selected_countries = parse_country_list(args.countries)
    selected_years = parse_int_csv_list(args.years)

    result = prepare_model_ready_indicator_values(
        values_path=args.values_path,
        indicators=configs["indicators"],
        output_path=args.output_path,
        coverage_output_path=args.coverage_output_path,
        selected_countries=selected_countries,
        selected_years=selected_years,
    )

    print("\nModel-ready indicator values prepared")
    print("=" * 39)
    print(f"Input path:             {result.input_path}")
    print(f"Model-ready rows:       {len(result.model_ready_df)}")
    print(f"Excluded rows:          {len(result.excluded_df)}")
    print(f"Output path:            {result.output_path}")

    if result.coverage_output_path:
        print(f"Coverage output path:   {result.coverage_output_path}")

    if not result.excluded_df.empty:
        print("\nExcluded indicator IDs:")
        for indicator_id in sorted(result.excluded_df["indicator_id"].unique()):
            print(f"  - {indicator_id}")

    print("\nModel-ready coverage summary:")
    print(
        result.coverage_df[
            [
                "country",
                "year",
                "available_indicator_count",
                "expected_indicator_count",
                "completeness_pct",
                "available_dimensions",
            ]
        ].to_string(index=False)
    )


def command_run(args: argparse.Namespace) -> None:
    """
    Runs the TRILEMMA calculation pipeline from a standardized CSV file.
    """
    ensure_project_directories()

    configs = load_project_configs()

    values_path = Path(args.values_path)
    output_dir = Path(args.output_dir)

    selected_countries = parse_country_list(args.countries)

    values_df = load_indicator_values_csv(values_path)

    result = run_trilemma_pipeline(
        values_df=values_df,
        indicators=configs["indicators"],
        benchmarks_config=configs["benchmarks"],
        weights_config=configs["weights"],
        selected_year=args.year,
        selected_countries=selected_countries,
        export_results=not args.no_export,
        output_dir=output_dir,
        scenario=args.scenario,
    )

    issues_df = None

    if args.issues_path:
        issues_path = Path(args.issues_path)

        if not issues_path.exists():
            raise FileNotFoundError(f"Issues monitor file not found: {issues_path}")

        issues_df = pd.read_csv(issues_path)



    print("\nTRILEMMA Engine run completed")
    print("=" * 36)

    print(f"Values file:    {values_path}")
    print(f"Year:           {args.year}")
    print(f"Scenario:       {args.scenario}")
    if args.issues_path:
        print(f"Issues file:    {args.issues_path}")
        print(f"Issues rows:    {len(issues_df)}")
    print(f"Rows scored:    {len(result.scored_df)}")
    print(f"Countries:      {result.overall_index_df['country'].nunique()}")

    print("\nData coverage")
    print("-" * 31)

    coverage_columns = [
        "country",
        "year",
        "available_indicator_count",
        "expected_indicator_count",
        "completeness_pct",
        "available_dimensions",
    ]

    coverage_display_df = result.coverage_df[coverage_columns]
    print(coverage_display_df.to_string(index=False))

    minimum_full_model_coverage_pct = 95.0
    average_coverage_pct = float(result.coverage_df["completeness_pct"].mean())

    print("\nModel run status")
    print("-" * 31)

    if average_coverage_pct < minimum_full_model_coverage_pct:
        print(
            "PARTIAL MODEL RUN — results are methodologically valid for testing, "
            "but not yet a full TRILEMMA index."
        )
    else:
        print("FULL MODEL RUN")

    if args.country:
        country_result = get_country_result(
            result=result,
            country=args.country,
            year=args.year,
        )

        print("\nSelected country result")
        print("-" * 31)
        print(f"Country:                       {country_result['country']}")
        print(f"Year:                          {country_result['year']}")
        print(f"Energy Security:               {country_result['A']:.2f}")
        print(f"Energy Equity:                 {country_result['B']:.2f}")
        print(f"Environmental Sustainability:  {country_result['C']:.2f}")
        print(f"Country Context:               {country_result['D']:.2f}")
        print(f"Overall TRILEMMA score:        {country_result['overall_score']:.2f}")
        print(f"Grade:                         {country_result['grade']}")
        print(f"Rank:                          {country_result['rank']}")

    print("\nOverall index table")
    print("-" * 31)
    print(
        result.overall_index_df[
            [
                "country",
                "year",
                "A",
                "B",
                "C",
                "D",
                "overall_score",
                "grade",
                "rank",
                "scenario",
            ]
        ].to_string(index=False)
    )

    if result.exported_files:
        print("\nExported files")
        print("-" * 31)

        for name, path in result.exported_files.items():
            print(f"{name}: {path}")
    else:
        print("\nExport skipped because --no-export was used.")


def parse_country_list(countries_arg: str | None) -> list[str] | None:
    """
    Parses comma-separated country names.

    Example:
    --countries Latvia,Estonia,Sweden
    """
    if not countries_arg:
        return None

    countries = [
        country.strip()
        for country in countries_arg.split(",")
        if country.strip()
    ]

    if not countries:
        return None

    return countries


def parse_int_csv_list(csv_arg: str | None) -> list[int] | None:
    """
    Parses comma-separated integer values.

    Example:
    --years 2023,2024,2025
    """
    if not csv_arg:
        return None

    values = [
        value.strip()
        for value in csv_arg.split(",")
        if value.strip()
    ]

    if not values:
        return None

    return [int(value) for value in values]


def parse_csv_list(csv_arg: str | None) -> list[str] | None:
    """
    Parses a comma-separated string into a list.

    Example:
    --indicators A1b_import_dependence,C1a_final_energy_intensity
    """
    if not csv_arg:
        return None

    values = [
        value.strip()
        for value in csv_arg.split(",")
        if value.strip()
    ]

    if not values:
        return None

    return values


def add_fetch_worldbank_parser(subparsers: argparse._SubParsersAction) -> None:
    worldbank_parser = subparsers.add_parser(
        "fetch-worldbank",
        help="Fetch World Bank/Data360 indicators and export standardized CSV.",
    )

    worldbank_parser.add_argument(
        "--year",
        type=int,
        default=None,
        help="Single year to fetch, e.g. 2023.",
    )

    worldbank_parser.add_argument(
        "--start-year",
        type=int,
        default=None,
        help="Start year for multi-year fetch, e.g. 2020.",
    )

    worldbank_parser.add_argument(
        "--end-year",
        type=int,
        default=None,
        help="End year for multi-year fetch, e.g. 2025.",
    )

    worldbank_parser.add_argument(
        "--countries",
        type=str,
        default=None,
        help="Optional comma-separated countries, e.g. Latvia,Estonia,Sweden.",
    )

    worldbank_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_worldbank.csv",
        help="Output CSV path for World Bank/Data360 standardized indicator values.",
    )


def add_inspect_eurostat_parser(subparsers: argparse._SubParsersAction) -> None:
    inspect_eurostat_parser = subparsers.add_parser(
        "inspect-eurostat",
        help="Inspect Eurostat dataset dimensions and sample values.",
    )

    inspect_eurostat_parser.add_argument(
        "--dataset-code",
        type=str,
        required=True,
        help="Eurostat dataset code, e.g. nrg_pc_204.",
    )

    inspect_eurostat_parser.add_argument(
        "--countries",
        type=str,
        default="Latvia",
        help="Optional comma-separated countries, e.g. Latvia,Estonia.",
    )

    inspect_eurostat_parser.add_argument(
        "--filters",
        type=str,
        default=None,
        help="Optional filters as key=value pairs, e.g. freq=A,unit=PC.",
    )

    inspect_eurostat_parser.add_argument(
        "--time-values",
        type=str,
        default=None,
        help="Optional comma-separated Eurostat time values, e.g. 2024 or 2024-S1,2024-S2.",
    )

    inspect_eurostat_parser.add_argument(
        "--max-sample-rows",
        type=int,
        default=50,
        help="Maximum sample rows to export.",
    )

    inspect_eurostat_parser.add_argument(
        "--output-dir",
        type=str,
        default="data/interim",
        help="Directory for Eurostat inspection output files.",
    )


def add_fetch_eurostat_parser(subparsers: argparse._SubParsersAction) -> None:
    eurostat_parser = subparsers.add_parser(
        "fetch-eurostat",
        help="Fetch Eurostat indicators and export standardized CSV.",
    )

    eurostat_parser.add_argument(
        "--start-year",
        type=int,
        required=True,
        help="Start year for Eurostat fetch.",
    )

    eurostat_parser.add_argument(
        "--end-year",
        type=int,
        required=True,
        help="End year for Eurostat fetch.",
    )

    eurostat_parser.add_argument(
        "--countries",
        type=str,
        default=None,
        help="Optional comma-separated countries, e.g. Latvia,Estonia,Sweden.",
    )

    eurostat_parser.add_argument(
        "--indicators",
        type=str,
        default=None,
        help="Optional comma-separated Eurostat TRILEMMA indicators.",
    )

    eurostat_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_eurostat.csv",
        help="Output CSV path for Eurostat standardized indicator values.",
    )

def add_fetch_eafo_parser(subparsers: argparse._SubParsersAction) -> None:
    eafo_parser = subparsers.add_parser(
        "fetch-eafo",
        help="Fetch EAFO B1b EVs per public charging point indicator.",
    )

    eafo_parser.add_argument(
        "--year",
        type=int,
        default=None,
        help="Single year to fetch, e.g. 2024.",
    )

    eafo_parser.add_argument(
        "--start-year",
        type=int,
        default=None,
        help="Start year for multi-year fetch, e.g. 2020.",
    )

    eafo_parser.add_argument(
        "--end-year",
        type=int,
        default=None,
        help="End year for multi-year fetch, e.g. 2025.",
    )

    eafo_parser.add_argument(
        "--countries",
        type=str,
        default=None,
        help="Optional comma-separated countries, e.g. Latvia,Estonia,Sweden.",
    )

    eafo_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_eafo.csv",
        help="Output CSV path for EAFO standardized indicator values.",
    )

def add_fetch_ember_parser(subparsers: argparse._SubParsersAction) -> None:
    ember_parser = subparsers.add_parser(
        "fetch-ember",
        help="Fetch Ember-based electricity indicators through OWID energy data.",
    )

    ember_parser.add_argument(
        "--year",
        type=int,
        default=None,
        help="Single year to fetch, e.g. 2024.",
    )

    ember_parser.add_argument(
        "--start-year",
        type=int,
        default=None,
        help="Start year for multi-year fetch, e.g. 2020.",
    )

    ember_parser.add_argument(
        "--end-year",
        type=int,
        default=None,
        help="End year for multi-year fetch, e.g. 2025.",
    )

    ember_parser.add_argument(
        "--countries",
        type=str,
        default=None,
        help="Optional comma-separated countries, e.g. Latvia,Estonia,Sweden.",
    )

    ember_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_ember_owid.csv",
        help="Output CSV path for Ember/OWID standardized indicator values.",
    )

def add_derive_indicators_parser(subparsers: argparse._SubParsersAction) -> None:
    derive_parser = subparsers.add_parser(
        "derive-indicators",
        help="Create derived TRILEMMA indicators from source indicator values.",
    )

    derive_parser.add_argument(
        "--values-path",
        type=str,
        default="data/processed/indicator_values.csv",
        help="Path to combined source indicator values CSV.",
    )

    derive_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_derived.csv",
        help="Output path for derived indicator values CSV.",
    )


def add_combine_values_parser(subparsers: argparse._SubParsersAction) -> None:
    combine_parser = subparsers.add_parser(
        "combine-values",
        help="Combine standardized indicator value files into indicator_values.csv.",
    )

    combine_parser.add_argument(
        "--input-dir",
        type=str,
        default=str(PROCESSED_DATA_DIR),
        help="Directory containing indicator_values_*.csv source files.",
    )

    combine_parser.add_argument(
        "--pattern",
        type=str,
        default="indicator_values_*.csv",
        help="File pattern for source indicator value files.",
    )

    combine_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values.csv",
        help="Output path for combined master indicator values CSV.",
    )

    combine_parser.add_argument(
        "--coverage-output-path",
        type=str,
        default="data/processed/indicator_coverage_summary.csv",
        help="Output path for indicator coverage summary CSV.",
    )


def add_latest_snapshot_parser(subparsers: argparse._SubParsersAction) -> None:
    latest_parser = subparsers.add_parser(
        "create-latest-snapshot",
        help="Create latest available indicator values snapshot.",
    )

    latest_parser.add_argument(
        "--values-path",
        type=str,
        default="data/processed/indicator_values.csv",
        help="Path to combined indicator values CSV.",
    )

    latest_parser.add_argument(
        "--snapshot-year",
        type=int,
        required=True,
        help="Snapshot/analysis year, e.g. 2025.",
    )

    latest_parser.add_argument(
        "--countries",
        type=str,
        default=None,
        help="Optional comma-separated countries, e.g. Latvia,Estonia,Sweden.",
    )

    latest_parser.add_argument(
        "--max-data-lag-years",
        type=int,
        default=None,
        help="Optional maximum allowed data lag in years.",
    )

    latest_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_latest.csv",
        help="Output path for latest available indicator values.",
    )

    latest_parser.add_argument(
        "--summary-output-path",
        type=str,
        default="data/processed/latest_snapshot_summary.csv",
        help="Output path for latest snapshot summary.",
    )


def add_prepare_model_values_parser(subparsers: argparse._SubParsersAction) -> None:
    model_ready_parser = subparsers.add_parser(
        "prepare-model-values",
        help="Prepare model-ready indicator values by removing RAW/unregistered indicators.",
    )

    model_ready_parser.add_argument(
        "--values-path",
        type=str,
        default="data/processed/indicator_values.csv",
        help="Path to combined indicator values CSV.",
    )

    model_ready_parser.add_argument(
        "--countries",
        type=str,
        default=None,
        help="Optional comma-separated countries, e.g. Latvia,Estonia.",
    )

    model_ready_parser.add_argument(
        "--years",
        type=str,
        default=None,
        help="Optional comma-separated years, e.g. 2023,2024.",
    )

    model_ready_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_model_ready.csv",
        help="Output path for model-ready indicator values.",
    )

    model_ready_parser.add_argument(
        "--coverage-output-path",
        type=str,
        default="data/processed/model_ready_coverage_summary.csv",
        help="Output path for model-ready coverage summary.",
    )


def add_run_parser(subparsers: argparse._SubParsersAction) -> None:
    run_parser = subparsers.add_parser(
        "run",
        help="Run TRILEMMA calculation from standardized indicator values CSV.",
    )

    run_parser.add_argument(
        "--values-path",
        type=str,
        default="data/processed/indicator_values.csv",
        help="Path to standardized indicator values CSV.",
    )

    run_parser.add_argument(
        "--year",
        type=int,
        required=True,
        help="Year to calculate.",
    )

    run_parser.add_argument(
        "--country",
        type=str,
        default=None,
        help="Optional country result to print separately.",
    )

    run_parser.add_argument(
        "--countries",
        type=str,
        default=None,
        help="Optional comma-separated countries to include, e.g. Latvia,Estonia,Sweden.",
    )

    run_parser.add_argument(
        "--scenario",
        type=str,
        default="base",
        help="Scenario name for exported results.",
    )

    run_parser.add_argument(
        "--output-dir",
        type=str,
        default=str(OUTPUTS_DIR),
        help="Directory for output files.",
    )

    run_parser.add_argument(
        "--no-export",
        action="store_true",
        help="Run calculation without exporting output files.",
    )

    run_parser.add_argument(
        "--issues-path",
        default=None,
        help="Optional issues monitor CSV path.",
    )

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "TRILEMMA Engine — Baltic/Latvia Energy Trilemma calculator.\n\n"
            "Examples:\n"
"  python main.py check-config\n"
"  python main.py fetch-worldbank --start-year 2020 --end-year 2025\n"
"  python main.py fetch-eurostat --start-year 2020 --end-year 2025\n"
"  python main.py fetch-eafo --start-year 2020 --end-year 2025\n"
"  python main.py fetch-ember --start-year 2020 --end-year 2025\n"
"  python main.py run --country Latvia --year 2024 --values-path data/processed/indicator_values_model_ready.csv\n"
"  python main.py --country Latvia --year 2024 --values-path data/processed/indicator_values_model_ready.csv\n"
        ),
        formatter_class=argparse.RawTextHelpFormatter,
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    subparsers.add_parser(
        "check-config",
        help="Validate YAML configuration files.",
    )

    template_parser = subparsers.add_parser(
        "create-values-template",
        help="Create empty standardized indicator values CSV template.",
    )

    template_parser.add_argument(
        "--output-path",
        type=str,
        default="data/processed/indicator_values_template.csv",
        help="Path where the empty indicator values template will be created.",
    )

    template_parser.add_argument(
        "--required-only",
        action="store_true",
        help="Create template only with required columns.",
    )

    add_fetch_worldbank_parser(subparsers)
    add_inspect_eurostat_parser(subparsers)
    add_fetch_eurostat_parser(subparsers)
    add_fetch_eafo_parser(subparsers)
    add_fetch_ember_parser(subparsers)
    add_derive_indicators_parser(subparsers)
    add_combine_values_parser(subparsers)
    add_latest_snapshot_parser(subparsers)
    add_prepare_model_values_parser(subparsers)
    add_run_parser(subparsers)

    return parser


def normalize_legacy_cli_args(argv: Sequence[str]) -> list[str]:
    """
    Allows convenient legacy/direct run commands.

    Supported modern command:
        python main.py run --country Latvia --year 2024 --values-path data.csv

    Also supported:
        python main.py --country Latvia --year 2024 --values-path data.csv
        python main.py data/processed/indicator_values_worldbank.csv --year 2024 --country Latvia
    """
    normalized_args = list(argv)

    if not normalized_args:
        return normalized_args

    first_arg = normalized_args[0]

    if first_arg in {"-h", "--help"}:
        return normalized_args

    if first_arg in COMMAND_NAMES:
        return normalized_args

    if first_arg.startswith("-"):
        return ["run", *normalized_args]

    path_like_suffixes = (".csv", ".xlsx", ".xls")
    first_arg_lower = first_arg.lower()

    if first_arg_lower.endswith(path_like_suffixes):
        return ["run", "--values-path", first_arg, *normalized_args[1:]]

    return normalized_args


def dispatch_command(args: argparse.Namespace) -> None:
    if args.command == "check-config":
        command_check_config()
        return

    if args.command == "create-values-template":
        command_create_values_template(args)
        return

    if args.command == "fetch-worldbank":
        command_fetch_worldbank(args)
        return

    if args.command == "inspect-eurostat":
        command_inspect_eurostat(args)
        return

    if args.command == "fetch-eurostat":
        command_fetch_eurostat(args)
        return

    if args.command == "fetch-eafo":
        command_fetch_eafo(args)
        return

    if args.command == "fetch-ember":
        command_fetch_ember(args)
        return

    if args.command == "derive-indicators":
        command_derive_indicators(args)
        return

    if args.command == "combine-values":
        command_combine_values(args)
        return

    if args.command == "prepare-model-values":
        command_prepare_model_values(args)
        return

    if args.command == "create-latest-snapshot":
        command_create_latest_snapshot(args)
        return

    if args.command == "run":
        command_run(args)
        return

    raise ValueError(f"Unsupported command: {args.command}")


def main(argv: Sequence[str] | None = None) -> None:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    normalized_args = normalize_legacy_cli_args(raw_args)

    parser = build_parser()
    args = parser.parse_args(normalized_args)

    dispatch_command(args)


if __name__ == "__main__":
    main()