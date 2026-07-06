from pathlib import Path
import argparse
import pandas as pd


PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]
EXPECTED_LATEST_COMPLETE_YEAR = 2024
COMPLETE_YEARS = [2021, 2022, 2023, 2024]
PARTIAL_YEARS = [2020, 2025]


def add_check(checks: list[dict], name: str, status: str, details: str = "") -> None:
    checks.append(
        {
            "check_name": name,
            "status": status,
            "details": details,
        }
    )


def read_csv(path: Path, checks: list[dict], name: str) -> pd.DataFrame | None:
    if not path.exists():
        add_check(checks, f"{name}_file_exists", "FAIL", f"Missing file: {path}")
        return None

    try:
        df = pd.read_csv(path)
        add_check(checks, f"{name}_file_exists", "PASS", f"Rows: {len(df)}")
        return df
    except Exception as exc:
        add_check(checks, f"{name}_file_readable", "FAIL", str(exc))
        return None


def require_columns(
    df: pd.DataFrame | None,
    required_columns: list[str],
    checks: list[dict],
    name: str,
) -> bool:
    if df is None:
        add_check(checks, f"{name}_required_columns", "FAIL", "Dataframe missing.")
        return False

    missing = [column for column in required_columns if column not in df.columns]

    if missing:
        add_check(checks, f"{name}_required_columns", "FAIL", f"Missing columns: {missing}")
        return False

    add_check(checks, f"{name}_required_columns", "PASS", "All required columns present.")
    return True


def validate_no_duplicates(
    df: pd.DataFrame | None,
    key_columns: list[str],
    checks: list[dict],
    name: str,
) -> None:
    if df is None:
        return

    missing = [column for column in key_columns if column not in df.columns]

    if missing:
        add_check(checks, f"{name}_duplicates", "FAIL", f"Missing key columns: {missing}")
        return

    duplicates = df[df.duplicated(key_columns, keep=False)]

    if duplicates.empty:
        add_check(checks, f"{name}_duplicates", "PASS", "No duplicate keys.")
    else:
        add_check(
            checks,
            f"{name}_duplicates",
            "FAIL",
            duplicates[key_columns].head(20).to_dict(orient="records"),
        )


def validate_score_range(
    df: pd.DataFrame | None,
    column: str,
    checks: list[dict],
    name: str,
) -> None:
    if df is None or column not in df.columns:
        add_check(checks, f"{name}_{column}_range", "FAIL", "Column missing.")
        return

    values = pd.to_numeric(df[column], errors="coerce")
    invalid = df[values.notna() & ~values.between(0, 100)]

    if invalid.empty:
        add_check(checks, f"{name}_{column}_range", "PASS", "Values are within 0–100.")
    else:
        add_check(
            checks,
            f"{name}_{column}_range",
            "FAIL",
            invalid[[column]].head(20).to_dict(orient="records"),
        )


def validate_latest_summary(latest_df: pd.DataFrame | None, checks: list[dict]) -> None:
    if latest_df is None or latest_df.empty:
        add_check(checks, "latest_summary_not_empty", "FAIL", "Latest summary is empty.")
        return

    years = sorted(latest_df["year"].dropna().astype(int).unique().tolist())

    if years == [EXPECTED_LATEST_COMPLETE_YEAR]:
        add_check(checks, "latest_complete_year_2024", "PASS", f"Year: {years}")
    else:
        add_check(
            checks,
            "latest_complete_year_2024",
            "FAIL",
            f"Expected {[EXPECTED_LATEST_COMPLETE_YEAR]}, got {years}",
        )

    countries = sorted(latest_df["country"].dropna().unique().tolist())
    missing = [country for country in PRIMARY_COUNTRIES if country not in countries]

    if not missing:
        add_check(checks, "latest_summary_all_baltic_countries", "PASS", f"Countries: {countries}")
    else:
        add_check(
            checks,
            "latest_summary_all_baltic_countries",
            "FAIL",
            f"Missing: {missing}; available: {countries}",
        )

    baltic = latest_df[latest_df["country"].isin(PRIMARY_COUNTRIES)].copy()

    if baltic.empty:
        add_check(checks, "latest_summary_complete_status", "FAIL", "No Baltic rows.")
        return

    statuses = sorted(baltic["score_status"].dropna().unique().tolist())
    coverage = pd.to_numeric(baltic["indicator_coverage_pct"], errors="coerce")

    if statuses == ["complete"] and coverage.min() == 100:
        add_check(checks, "latest_summary_complete_status", "PASS", "All latest-year Baltic rows complete.")
    else:
        add_check(
            checks,
            "latest_summary_complete_status",
            "FAIL",
            f"Statuses={statuses}; min coverage={coverage.min()}",
        )


def validate_country_year_summary(country_year_df: pd.DataFrame | None, checks: list[dict]) -> None:
    if country_year_df is None:
        return

    baltic = country_year_df[country_year_df["country"].isin(PRIMARY_COUNTRIES)].copy()

    expected_min_rows = len(PRIMARY_COUNTRIES) * 6

    if len(baltic) >= expected_min_rows:
        add_check(checks, "country_year_baltic_row_count", "PASS", f"Rows: {len(baltic)}")
    else:
        add_check(
            checks,
            "country_year_baltic_row_count",
            "FAIL",
            f"Expected at least {expected_min_rows}, got {len(baltic)}",
        )

    complete_data = baltic[baltic["year"].isin(COMPLETE_YEARS)].copy()
    expected_complete_rows = len(PRIMARY_COUNTRIES) * len(COMPLETE_YEARS)

    if len(complete_data) != expected_complete_rows:
        add_check(
            checks,
            "country_year_2021_2024_complete_rows",
            "FAIL",
            f"Expected {expected_complete_rows}, got {len(complete_data)}",
        )
    else:
        statuses = sorted(complete_data["score_status"].dropna().unique().tolist())
        coverage = pd.to_numeric(complete_data["indicator_coverage_pct"], errors="coerce")

        if statuses == ["complete"] and coverage.min() == 100:
            add_check(checks, "country_year_2021_2024_complete_status", "PASS")
        else:
            add_check(
                checks,
                "country_year_2021_2024_complete_status",
                "FAIL",
                f"Statuses={statuses}; min coverage={coverage.min()}",
            )

    partial_data = baltic[baltic["year"].isin(PARTIAL_YEARS)].copy()

    if partial_data.empty:
        add_check(checks, "country_year_2020_2025_partial_status", "FAIL", "No 2020/2025 rows.")
    else:
        statuses = sorted(partial_data["score_status"].dropna().unique().tolist())

        if "partial_indicators" in statuses:
            add_check(checks, "country_year_2020_2025_partial_status", "PASS", f"Statuses={statuses}")
        else:
            add_check(
                checks,
                "country_year_2020_2025_partial_status",
                "FAIL",
                f"Expected partial_indicators, got {statuses}",
            )


def validate_indicator_dashboard(indicator_df: pd.DataFrame | None, checks: list[dict]) -> None:
    if indicator_df is None:
        return

    if len(indicator_df) >= 32:
        add_check(checks, "indicator_dashboard_row_count", "PASS", f"Rows: {len(indicator_df)}")
    else:
        add_check(checks, "indicator_dashboard_row_count", "FAIL", f"Rows: {len(indicator_df)}")

    latest = indicator_df[indicator_df["year"] == EXPECTED_LATEST_COMPLETE_YEAR].copy()

    if len(latest) >= 32:
        add_check(checks, "indicator_dashboard_latest_year_32_indicators", "PASS", f"Rows: {len(latest)}")
    else:
        add_check(
            checks,
            "indicator_dashboard_latest_year_32_indicators",
            "FAIL",
            f"Expected at least 32 rows for 2024, got {len(latest)}",
        )

    for country in PRIMARY_COUNTRIES:
        score_col = f"{country}_score"
        value_col = f"{country}_value"
        rank_col = f"{country}_rank"

        if score_col in indicator_df.columns:
            score_count = int(pd.to_numeric(latest[score_col], errors="coerce").notna().sum())
            add_check(
                checks,
                f"indicator_dashboard_{country}_latest_scores",
                "PASS" if score_count >= 32 else "FAIL",
                f"Non-empty scores for 2024: {score_count}",
            )

        if value_col in indicator_df.columns:
            value_count = int(pd.to_numeric(latest[value_col], errors="coerce").notna().sum())
            add_check(
                checks,
                f"indicator_dashboard_{country}_latest_values",
                "PASS" if value_count >= 32 else "FAIL",
                f"Non-empty raw values for 2024: {value_count}",
            )

        if rank_col in indicator_df.columns:
            ranks = pd.to_numeric(latest[rank_col], errors="coerce")
            invalid_rank_count = int((ranks.notna() & ~ranks.between(1, 3)).sum())
            add_check(
                checks,
                f"indicator_dashboard_{country}_rank_range",
                "PASS" if invalid_rank_count == 0 else "FAIL",
                f"Invalid ranks: {invalid_rank_count}",
            )


def validate_dimension_dashboard(dimension_df: pd.DataFrame | None, checks: list[dict]) -> None:
    if dimension_df is None:
        return

    expected_min_rows = len(PRIMARY_COUNTRIES) * 6 * 4

    if len(dimension_df) >= expected_min_rows:
        add_check(checks, "dimension_dashboard_row_count", "PASS", f"Rows: {len(dimension_df)}")
    else:
        add_check(
            checks,
            "dimension_dashboard_row_count",
            "FAIL",
            f"Expected at least {expected_min_rows}, got {len(dimension_df)}",
        )

    latest = dimension_df[
        (dimension_df["year"] == EXPECTED_LATEST_COMPLETE_YEAR)
        & (dimension_df["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    expected_latest_rows = len(PRIMARY_COUNTRIES) * 4

    if len(latest) == expected_latest_rows:
        add_check(checks, "dimension_dashboard_latest_year_rows", "PASS", f"Rows: {len(latest)}")
    else:
        add_check(
            checks,
            "dimension_dashboard_latest_year_rows",
            "FAIL",
            f"Expected {expected_latest_rows}, got {len(latest)}",
        )


def validate_dashboard_ready_tables(dashboard_dir: Path, output_path: Path) -> None:
    checks = []

    country_year_df = read_csv(
        dashboard_dir / "country_year_summary_v2_32.csv",
        checks,
        "country_year_summary",
    )

    latest_df = read_csv(
        dashboard_dir / "latest_complete_year_summary_v2_32.csv",
        checks,
        "latest_complete_year_summary",
    )

    indicator_df = read_csv(
        dashboard_dir / "indicator_dashboard_v2_32.csv",
        checks,
        "indicator_dashboard",
    )

    dimension_df = read_csv(
        dashboard_dir / "dimension_dashboard_v2_32.csv",
        checks,
        "dimension_dashboard",
    )

    sweden_df = read_csv(
        dashboard_dir / "baltic_vs_sweden_reference_v2_32.csv",
        checks,
        "baltic_vs_sweden_reference",
    )

    methodology_df = read_csv(
        dashboard_dir / "methodology_indicator_reference_v2_32.csv",
        checks,
        "methodology_indicator_reference",
    )

    require_columns(
        country_year_df,
        [
            "country",
            "year",
            "overall_score",
            "overall_rank",
            "indicator_coverage_pct",
            "score_status",
        ],
        checks,
        "country_year_summary",
    )

    require_columns(
        latest_df,
        [
            "country",
            "year",
            "overall_score",
            "overall_rank",
            "baltic_average_overall_score",
            "gap_to_baltic_average",
            "gap_to_baltic_best",
            "indicator_coverage_pct",
            "score_status",
        ],
        checks,
        "latest_complete_year_summary",
    )

    require_columns(
        indicator_df,
        [
            "year",
            "indicator_id",
            "indicator_name",
            "dimension",
            "direction",
            "Latvia_value",
            "Latvia_score",
            "Latvia_rank",
            "Estonia_value",
            "Estonia_score",
            "Estonia_rank",
            "Lithuania_value",
            "Lithuania_score",
            "Lithuania_rank",
            "baltic_average_score",
            "best_baltic_country",
        ],
        checks,
        "indicator_dashboard",
    )

    require_columns(
        dimension_df,
        [
            "country",
            "year",
            "dimension",
            "dimension_name",
            "dimension_score",
            "dimension_rank",
            "dimension_coverage_pct",
            "score_status",
        ],
        checks,
        "dimension_dashboard",
    )

    require_columns(
        sweden_df,
        [
            "year",
            "indicator_id",
            "indicator_name",
            "dimension",
        ],
        checks,
        "baltic_vs_sweden_reference",
    )

    if sweden_df is not None:
        sweden_columns = sweden_df.columns.tolist()

        add_check(
            checks,
            "baltic_vs_sweden_reference_available_columns",
            "PASS",
            f"Available columns: {sweden_columns}",
        )

    require_columns(
        methodology_df,
        [
            "indicator_id",
            "indicator_name",
            "description",
            "dimension",
            "dimension_name",
            "direction",
            "normalization",
            "unit",
            "source",
            "indicator_weight_within_dimension",
            "dimension_weight",
            "global_weight",
        ],
        checks,
        "methodology_indicator_reference",
    )

    validate_no_duplicates(country_year_df, ["country", "year"], checks, "country_year_summary")
    validate_no_duplicates(latest_df, ["country", "year"], checks, "latest_complete_year_summary")
    validate_no_duplicates(indicator_df, ["year", "indicator_id"], checks, "indicator_dashboard")
    validate_no_duplicates(dimension_df, ["country", "year", "dimension"], checks, "dimension_dashboard")
    validate_no_duplicates(sweden_df, ["year", "indicator_id"], checks, "baltic_vs_sweden_reference")
    validate_no_duplicates(methodology_df, ["indicator_id"], checks, "methodology_indicator_reference")

    validate_score_range(country_year_df, "overall_score", checks, "country_year_summary")
    validate_score_range(latest_df, "overall_score", checks, "latest_complete_year_summary")
    validate_score_range(indicator_df, "Latvia_score", checks, "indicator_dashboard")
    validate_score_range(indicator_df, "Estonia_score", checks, "indicator_dashboard")
    validate_score_range(indicator_df, "Lithuania_score", checks, "indicator_dashboard")
    validate_score_range(indicator_df, "baltic_average_score", checks, "indicator_dashboard")
    validate_score_range(dimension_df, "dimension_score", checks, "dimension_dashboard")

    validate_latest_summary(latest_df, checks)
    validate_country_year_summary(country_year_df, checks)
    validate_indicator_dashboard(indicator_df, checks)
    validate_dimension_dashboard(dimension_df, checks)

    report = pd.DataFrame(checks)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(output_path, index=False, encoding="utf-8-sig")

    failed = int((report["status"] == "FAIL").sum())

    print("Dashboard-ready v2 validation completed")
    print("=======================================")
    print(f"Dashboard dir: {dashboard_dir}")
    print(f"Report path:   {output_path}")
    print(f"Checks:        {len(report)}")
    print(f"Failed:        {failed}")

    if failed > 0:
        print()
        print("Failed checks")
        print("-------------")
        print(report[report["status"] == "FAIL"].to_string(index=False))
        raise SystemExit(1)

    print()
    print(report.to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--dashboard-dir",
        default="data/processed/dashboard_ready",
    )

    parser.add_argument(
        "--output-path",
        default="data/processed/dashboard_ready/validation_report_v2_32.csv",
    )

    args = parser.parse_args()

    validate_dashboard_ready_tables(
        dashboard_dir=Path(args.dashboard_dir),
        output_path=Path(args.output_path),
    )


if __name__ == "__main__":
    main()