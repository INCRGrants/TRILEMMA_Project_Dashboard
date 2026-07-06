from pathlib import Path
import pandas as pd


PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]
EXPECTED_LATEST_COMPLETE_YEAR = 2024
TOLERANCE = 1e-6

DASHBOARD_READY_DIR = Path("data/processed/dashboard_ready")

IMPACT_OVERALL_PATH = DASHBOARD_READY_DIR / "v2_extension_impact_overall.csv"
IMPACT_DIMENSIONS_PATH = DASHBOARD_READY_DIR / "v2_extension_impact_dimensions.csv"
IMPACT_LATEST_PATH = DASHBOARD_READY_DIR / "v2_extension_impact_latest_complete_year.csv"

OUTPUT_PATH = DASHBOARD_READY_DIR / "validation_report_v2_impact.csv"


def add_check(checks, name, status, details):
    checks.append(
        {
            "check_name": name,
            "status": status,
            "details": details,
        }
    )


def read_required_csv(path, checks, name):
    if not path.exists():
        add_check(checks, name, "FAIL", f"Missing file: {path}")
        return None

    try:
        df = pd.read_csv(path)
        add_check(checks, name, "PASS", f"File read successfully: {path}; rows={len(df)}")
        return df
    except Exception as exc:
        add_check(checks, name, "FAIL", f"Could not read {path}: {exc}")
        return None


def check_columns(df, required_columns, checks, name):
    if df is None:
        add_check(checks, name, "FAIL", "Dataframe is missing.")
        return False

    missing = [column for column in required_columns if column not in df.columns]

    if missing:
        add_check(checks, name, "FAIL", f"Missing columns: {missing}")
        return False

    add_check(checks, name, "PASS", "Required columns are present.")
    return True


def validate_overall_impact(df, checks):
    required_columns = [
        "country",
        "year",
        "baseline_28_overall_score",
        "baseline_28_rank",
        "full_v2_32_overall_score",
        "full_v2_32_rank",
        "score_delta_v2_32_minus_baseline_28",
        "rank_delta_v2_32_minus_baseline_28",
    ]

    if not check_columns(df, required_columns, checks, "overall_required_columns"):
        return

    latest_df = df[
        (df["year"] == EXPECTED_LATEST_COMPLETE_YEAR)
        & (df["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    countries = sorted(latest_df["country"].unique().tolist())
    missing_countries = [country for country in PRIMARY_COUNTRIES if country not in countries]

    if missing_countries:
        add_check(
            checks,
            "overall_latest_year_countries",
            "FAIL",
            f"Missing countries for {EXPECTED_LATEST_COMPLETE_YEAR}: {missing_countries}",
        )
    else:
        add_check(
            checks,
            "overall_latest_year_countries",
            "PASS",
            f"All countries present for {EXPECTED_LATEST_COMPLETE_YEAR}: {countries}",
        )

    score_columns = [
        "baseline_28_overall_score",
        "full_v2_32_overall_score",
        "score_delta_v2_32_minus_baseline_28",
    ]

    missing_scores = latest_df[score_columns].isna().sum().sum()

    if missing_scores == 0:
        add_check(checks, "overall_scores_not_empty", "PASS", "No missing latest-year scores.")
    else:
        add_check(checks, "overall_scores_not_empty", "FAIL", f"Missing score values: {missing_scores}")

    for column in [
        "baseline_28_overall_score",
        "full_v2_32_overall_score",
        "score_delta_v2_32_minus_baseline_28",
        "baseline_28_rank",
        "full_v2_32_rank",
        "rank_delta_v2_32_minus_baseline_28",
    ]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df["expected_score_delta"] = (
        df["full_v2_32_overall_score"] - df["baseline_28_overall_score"]
    )

    df["score_delta_error"] = (
        df["score_delta_v2_32_minus_baseline_28"] - df["expected_score_delta"]
    ).abs()

    invalid_score_delta = df[
        (df["country"].isin(PRIMARY_COUNTRIES))
        & (df["score_delta_error"] > TOLERANCE)
    ]

    if invalid_score_delta.empty:
        add_check(
            checks,
            "overall_score_delta_formula",
            "PASS",
            "Score delta formula is correct.",
        )
    else:
        add_check(
            checks,
            "overall_score_delta_formula",
            "FAIL",
            invalid_score_delta[
                [
                    "country",
                    "year",
                    "score_delta_v2_32_minus_baseline_28",
                    "expected_score_delta",
                    "score_delta_error",
                ]
            ].to_dict(orient="records"),
        )

    df["expected_rank_delta"] = df["full_v2_32_rank"] - df["baseline_28_rank"]

    df["rank_delta_error"] = (
        df["rank_delta_v2_32_minus_baseline_28"] - df["expected_rank_delta"]
    ).abs()

    invalid_rank_delta = df[
        (df["country"].isin(PRIMARY_COUNTRIES))
        & (df["rank_delta_error"] > TOLERANCE)
    ]

    if invalid_rank_delta.empty:
        add_check(
            checks,
            "overall_rank_delta_formula",
            "PASS",
            "Rank delta formula is correct.",
        )
    else:
        add_check(
            checks,
            "overall_rank_delta_formula",
            "FAIL",
            invalid_rank_delta[
                [
                    "country",
                    "year",
                    "rank_delta_v2_32_minus_baseline_28",
                    "expected_rank_delta",
                    "rank_delta_error",
                ]
            ].to_dict(orient="records"),
        )

    invalid_ranks = latest_df[
        ~latest_df["baseline_28_rank"].between(1, 3)
        | ~latest_df["full_v2_32_rank"].between(1, 3)
    ]

    if invalid_ranks.empty:
        add_check(checks, "overall_ranks_valid", "PASS", "Ranks are within 1–3.")
    else:
        add_check(
            checks,
            "overall_ranks_valid",
            "FAIL",
            invalid_ranks[["country", "baseline_28_rank", "full_v2_32_rank"]].to_dict(orient="records"),
        )

    latvia = latest_df[latest_df["country"] == "Latvia"]

    if latvia.empty:
        add_check(checks, "latvia_positive_impact", "FAIL", "Latvia row is missing.")
    else:
        value = float(latvia.iloc[0]["score_delta_v2_32_minus_baseline_28"])

        if value > 0:
            add_check(
                checks,
                "latvia_positive_impact",
                "PASS",
                f"Latvia impact is positive: {value:.6f}",
            )
        else:
            add_check(
                checks,
                "latvia_positive_impact",
                "FAIL",
                f"Latvia impact is not positive: {value:.6f}",
            )


def validate_latest_file(df, checks):
    required_columns = [
        "country",
        "year",
        "baseline_28_overall_score",
        "baseline_28_rank",
        "full_v2_32_overall_score",
        "full_v2_32_rank",
        "score_delta_v2_32_minus_baseline_28",
        "rank_delta_v2_32_minus_baseline_28",
    ]

    if not check_columns(df, required_columns, checks, "latest_required_columns"):
        return

    years = sorted(df["year"].dropna().astype(int).unique().tolist())

    if years == [EXPECTED_LATEST_COMPLETE_YEAR]:
        add_check(
            checks,
            "latest_complete_year",
            "PASS",
            f"Latest complete year is {EXPECTED_LATEST_COMPLETE_YEAR}.",
        )
    else:
        add_check(
            checks,
            "latest_complete_year",
            "FAIL",
            f"Expected {[EXPECTED_LATEST_COMPLETE_YEAR]}, got {years}.",
        )


def validate_dimension_impact(df, checks):
    required_columns = [
        "country",
        "year",
        "dimension",
        "dimension_name",
        "baseline_28_dimension_score",
        "full_v2_32_dimension_score",
        "dimension_score_delta_v2_32_minus_baseline_28",
        "full_v2_32_dimension_rank",
    ]

    if not check_columns(df, required_columns, checks, "dimension_required_columns"):
        return

    latest_df = df[
        (df["year"] == EXPECTED_LATEST_COMPLETE_YEAR)
        & (df["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    expected_rows = len(PRIMARY_COUNTRIES) * 4

    if len(latest_df) >= expected_rows:
        add_check(
            checks,
            "dimension_latest_year_rows",
            "PASS",
            f"Rows for {EXPECTED_LATEST_COMPLETE_YEAR}: {len(latest_df)}.",
        )
    else:
        add_check(
            checks,
            "dimension_latest_year_rows",
            "FAIL",
            f"Expected at least {expected_rows} rows, got {len(latest_df)}.",
        )

    for column in [
        "baseline_28_dimension_score",
        "full_v2_32_dimension_score",
        "dimension_score_delta_v2_32_minus_baseline_28",
    ]:
        latest_df[column] = pd.to_numeric(latest_df[column], errors="coerce")

    latest_df["expected_delta"] = (
        latest_df["full_v2_32_dimension_score"]
        - latest_df["baseline_28_dimension_score"]
    )

    latest_df["delta_error"] = (
        latest_df["dimension_score_delta_v2_32_minus_baseline_28"]
        - latest_df["expected_delta"]
    ).abs()

    invalid = latest_df[latest_df["delta_error"] > TOLERANCE]

    if invalid.empty:
        add_check(
            checks,
            "dimension_delta_formula",
            "PASS",
            "Dimension delta formula is correct.",
        )
    else:
        add_check(
            checks,
            "dimension_delta_formula",
            "FAIL",
            invalid[
                [
                    "country",
                    "year",
                    "dimension",
                    "dimension_score_delta_v2_32_minus_baseline_28",
                    "expected_delta",
                    "delta_error",
                ]
            ].to_dict(orient="records"),
        )


def main():
    checks = []

    overall_df = read_required_csv(
        IMPACT_OVERALL_PATH,
        checks,
        "impact_overall_file_exists",
    )

    dimensions_df = read_required_csv(
        IMPACT_DIMENSIONS_PATH,
        checks,
        "impact_dimensions_file_exists",
    )

    latest_df = read_required_csv(
        IMPACT_LATEST_PATH,
        checks,
        "impact_latest_file_exists",
    )

    if overall_df is not None:
        validate_overall_impact(overall_df, checks)

    if latest_df is not None:
        validate_latest_file(latest_df, checks)

    if dimensions_df is not None:
        validate_dimension_impact(dimensions_df, checks)

    report = pd.DataFrame(checks)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")

    failed = int((report["status"] == "FAIL").sum())

    print("TRILEMMA v2 extension impact validation")
    print("=======================================")
    print(f"Checks: {len(report)}")
    print(f"Failed: {failed}")
    print(f"Report: {OUTPUT_PATH}")

    if failed > 0:
        print()
        print("Failed checks")
        print("-------------")
        print(report[report["status"] == "FAIL"].to_string(index=False))
        raise SystemExit(1)

    print("Validation passed.")


if __name__ == "__main__":
    main()