from pathlib import Path
import pandas as pd


PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]
START_YEAR = 2020
END_YEAR = 2025
EXPECTED_YEARS = list(range(START_YEAR, END_YEAR + 1))

EXPECTED_YEARLY_ROWS = len(PRIMARY_COUNTRIES) * len(EXPECTED_YEARS)
EXPECTED_MONTHLY_ROWS = len(PRIMARY_COUNTRIES) * len(EXPECTED_YEARS) * 12
EXPECTED_DAILY_ROWS = len(PRIMARY_COUNTRIES) * 2192
EXPECTED_LOAD_DURATION_ROWS = EXPECTED_YEARLY_ROWS * 101

DASHBOARD_READY_DIR = Path("data/processed/dashboard_ready")

FILES = {
    "price_daily": DASHBOARD_READY_DIR / "entsoe_price_daily.csv",
    "price_monthly": DASHBOARD_READY_DIR / "entsoe_price_monthly.csv",
    "price_yearly": DASHBOARD_READY_DIR / "entsoe_price_yearly.csv",
    "load_daily": DASHBOARD_READY_DIR / "entsoe_load_daily.csv",
    "load_monthly": DASHBOARD_READY_DIR / "entsoe_load_monthly.csv",
    "load_yearly": DASHBOARD_READY_DIR / "entsoe_load_yearly.csv",
    "system_metrics": DASHBOARD_READY_DIR / "entsoe_system_metrics_yearly.csv",
    "load_duration": DASHBOARD_READY_DIR / "entsoe_load_duration_curve.csv",
}

OUTPUT_PATH = DASHBOARD_READY_DIR / "validation_report_entsoe_system_monitor.csv"


def add_check(checks: list[dict], check_name: str, status: str, details: str) -> None:
    checks.append(
        {
            "check_name": check_name,
            "status": status,
            "details": details,
        }
    )


def read_csv(path: Path, checks: list[dict], check_name: str) -> pd.DataFrame | None:
    if not path.exists():
        add_check(checks, check_name, "FAIL", f"Missing file: {path}")
        return None

    try:
        df = pd.read_csv(path)
        add_check(
            checks,
            check_name,
            "PASS",
            f"File exists and was read: {path}; rows={len(df)}",
        )
        return df
    except Exception as exc:
        add_check(checks, check_name, "FAIL", f"Could not read {path}: {exc}")
        return None


def require_columns(
    df: pd.DataFrame | None,
    required_columns: list[str],
    checks: list[dict],
    check_name: str,
) -> bool:
    if df is None:
        add_check(checks, check_name, "FAIL", "Dataframe is missing.")
        return False

    missing = [column for column in required_columns if column not in df.columns]

    if missing:
        add_check(checks, check_name, "FAIL", f"Missing columns: {missing}")
        return False

    add_check(checks, check_name, "PASS", f"Required columns present: {required_columns}")
    return True


def validate_countries_and_years(
    df: pd.DataFrame,
    checks: list[dict],
    check_prefix: str,
) -> None:
    countries = sorted(df["country"].dropna().unique().tolist())
    years = sorted(df["year"].dropna().astype(int).unique().tolist())

    missing_countries = [country for country in PRIMARY_COUNTRIES if country not in countries]
    extra_countries = [country for country in countries if country not in PRIMARY_COUNTRIES]

    if not missing_countries and not extra_countries:
        add_check(
            checks,
            f"{check_prefix}_countries",
            "PASS",
            f"Countries match expected set: {countries}",
        )
    else:
        add_check(
            checks,
            f"{check_prefix}_countries",
            "FAIL",
            f"Expected={PRIMARY_COUNTRIES}; available={countries}; missing={missing_countries}; extra={extra_countries}",
        )

    if years == EXPECTED_YEARS:
        add_check(
            checks,
            f"{check_prefix}_years",
            "PASS",
            f"Years match expected range: {years}",
        )
    else:
        add_check(
            checks,
            f"{check_prefix}_years",
            "FAIL",
            f"Expected years={EXPECTED_YEARS}; available={years}",
        )


def validate_row_count(
    df: pd.DataFrame,
    expected_rows: int,
    checks: list[dict],
    check_name: str,
) -> None:
    actual_rows = len(df)

    if actual_rows == expected_rows:
        add_check(
            checks,
            check_name,
            "PASS",
            f"Row count is correct: {actual_rows}",
        )
    else:
        add_check(
            checks,
            check_name,
            "FAIL",
            f"Expected rows={expected_rows}; actual rows={actual_rows}",
        )


def validate_no_missing_numeric(
    df: pd.DataFrame,
    numeric_columns: list[str],
    checks: list[dict],
    check_name: str,
) -> None:
    problems = []

    for column in numeric_columns:
        if column not in df.columns:
            problems.append(f"{column}: missing column")
            continue

        values = pd.to_numeric(df[column], errors="coerce")
        missing_count = int(values.isna().sum())

        if missing_count > 0:
            problems.append(f"{column}: {missing_count} missing/non-numeric values")

    if problems:
        add_check(checks, check_name, "FAIL", "; ".join(problems))
    else:
        add_check(
            checks,
            check_name,
            "PASS",
            f"No missing values in numeric columns: {numeric_columns}",
        )


def validate_price_yearly(price_yearly: pd.DataFrame, checks: list[dict]) -> None:
    required_columns = [
        "country",
        "year",
        "observations",
        "average_price_eur_mwh",
        "median_price_eur_mwh",
        "min_price_eur_mwh",
        "max_price_eur_mwh",
        "p95_price_eur_mwh",
        "price_volatility_std",
        "negative_price_hours",
        "high_price_hours",
        "extreme_price_hours",
        "baltic_average_price_spread_eur_mwh",
    ]

    if not require_columns(price_yearly, required_columns, checks, "price_yearly_required_columns"):
        return

    validate_countries_and_years(price_yearly, checks, "price_yearly")
    validate_row_count(price_yearly, EXPECTED_YEARLY_ROWS, checks, "price_yearly_row_count")

    validate_no_missing_numeric(
        price_yearly,
        [
            "average_price_eur_mwh",
            "median_price_eur_mwh",
            "min_price_eur_mwh",
            "max_price_eur_mwh",
            "p95_price_eur_mwh",
            "price_volatility_std",
            "negative_price_hours",
            "high_price_hours",
            "extreme_price_hours",
            "baltic_average_price_spread_eur_mwh",
        ],
        checks,
        "price_yearly_numeric_completeness",
    )

    invalid_order = price_yearly[
        pd.to_numeric(price_yearly["min_price_eur_mwh"], errors="coerce")
        > pd.to_numeric(price_yearly["max_price_eur_mwh"], errors="coerce")
    ]

    if invalid_order.empty:
        add_check(checks, "price_yearly_min_max_order", "PASS", "min_price <= max_price for all rows.")
    else:
        add_check(
            checks,
            "price_yearly_min_max_order",
            "FAIL",
            invalid_order[["country", "year", "min_price_eur_mwh", "max_price_eur_mwh"]].to_dict(orient="records"),
        )


def validate_load_yearly(load_yearly: pd.DataFrame, checks: list[dict]) -> None:
    required_columns = [
        "country",
        "year",
        "observations",
        "average_load_mw",
        "min_load_mw",
        "peak_load_mw",
        "p95_load_mw",
        "load_volatility_std",
        "total_energy_mwh",
        "total_energy_gwh",
        "peak_to_average_ratio",
        "load_factor",
    ]

    if not require_columns(load_yearly, required_columns, checks, "load_yearly_required_columns"):
        return

    validate_countries_and_years(load_yearly, checks, "load_yearly")
    validate_row_count(load_yearly, EXPECTED_YEARLY_ROWS, checks, "load_yearly_row_count")

    validate_no_missing_numeric(
        load_yearly,
        [
            "average_load_mw",
            "min_load_mw",
            "peak_load_mw",
            "p95_load_mw",
            "load_volatility_std",
            "total_energy_gwh",
            "peak_to_average_ratio",
            "load_factor",
        ],
        checks,
        "load_yearly_numeric_completeness",
    )

    data = load_yearly.copy()

    for column in ["average_load_mw", "min_load_mw", "peak_load_mw", "p95_load_mw", "total_energy_gwh"]:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    invalid_positive = data[
        (data["average_load_mw"] <= 0)
        | (data["min_load_mw"] <= 0)
        | (data["peak_load_mw"] <= 0)
        | (data["total_energy_gwh"] <= 0)
    ]

    if invalid_positive.empty:
        add_check(checks, "load_yearly_positive_values", "PASS", "Load and energy values are positive.")
    else:
        add_check(
            checks,
            "load_yearly_positive_values",
            "FAIL",
            invalid_positive[["country", "year", "average_load_mw", "min_load_mw", "peak_load_mw", "total_energy_gwh"]].to_dict(orient="records"),
        )

    invalid_order = data[
        data["min_load_mw"] > data["peak_load_mw"]
    ]

    if invalid_order.empty:
        add_check(checks, "load_yearly_min_peak_order", "PASS", "min_load <= peak_load for all rows.")
    else:
        add_check(
            checks,
            "load_yearly_min_peak_order",
            "FAIL",
            invalid_order[["country", "year", "min_load_mw", "peak_load_mw"]].to_dict(orient="records"),
        )


def validate_monthly_and_daily(
    price_daily: pd.DataFrame,
    price_monthly: pd.DataFrame,
    load_daily: pd.DataFrame,
    load_monthly: pd.DataFrame,
    checks: list[dict],
) -> None:
    common_daily_columns = ["country", "year", "month", "date"]
    common_monthly_columns = ["country", "year", "month"]

    if require_columns(price_daily, common_daily_columns, checks, "price_daily_required_columns"):
        validate_countries_and_years(price_daily, checks, "price_daily")
        validate_row_count(price_daily, EXPECTED_DAILY_ROWS, checks, "price_daily_row_count")

    if require_columns(load_daily, common_daily_columns, checks, "load_daily_required_columns"):
        validate_countries_and_years(load_daily, checks, "load_daily")
        validate_row_count(load_daily, EXPECTED_DAILY_ROWS, checks, "load_daily_row_count")

    if require_columns(price_monthly, common_monthly_columns, checks, "price_monthly_required_columns"):
        validate_countries_and_years(price_monthly, checks, "price_monthly")
        validate_row_count(price_monthly, EXPECTED_MONTHLY_ROWS, checks, "price_monthly_row_count")

    if require_columns(load_monthly, common_monthly_columns, checks, "load_monthly_required_columns"):
        validate_countries_and_years(load_monthly, checks, "load_monthly")
        validate_row_count(load_monthly, EXPECTED_MONTHLY_ROWS, checks, "load_monthly_row_count")


def validate_system_metrics(system_metrics: pd.DataFrame, checks: list[dict]) -> None:
    required_columns = [
        "country",
        "year",
        "average_price_eur_mwh",
        "price_volatility_std",
        "negative_price_hours",
        "high_price_hours",
        "extreme_price_hours",
        "average_load_mw",
        "peak_load_mw",
        "total_energy_gwh",
        "peak_to_average_ratio",
        "load_factor",
        "flexibility_gap_proxy",
    ]

    if not require_columns(system_metrics, required_columns, checks, "system_metrics_required_columns"):
        return

    validate_countries_and_years(system_metrics, checks, "system_metrics")
    validate_row_count(system_metrics, EXPECTED_YEARLY_ROWS, checks, "system_metrics_row_count")

    validate_no_missing_numeric(
        system_metrics,
        [
            "average_price_eur_mwh",
            "price_volatility_std",
            "negative_price_hours",
            "high_price_hours",
            "extreme_price_hours",
            "average_load_mw",
            "peak_load_mw",
            "total_energy_gwh",
            "peak_to_average_ratio",
            "load_factor",
            "flexibility_gap_proxy",
        ],
        checks,
        "system_metrics_numeric_completeness",
    )


def validate_load_duration(load_duration: pd.DataFrame, checks: list[dict]) -> None:
    required_columns = [
        "country",
        "year",
        "exceedance_pct",
        "load_mw",
    ]

    if not require_columns(load_duration, required_columns, checks, "load_duration_required_columns"):
        return

    validate_countries_and_years(load_duration, checks, "load_duration")
    validate_row_count(load_duration, EXPECTED_LOAD_DURATION_ROWS, checks, "load_duration_row_count")

    data = load_duration.copy()
    data["exceedance_pct"] = pd.to_numeric(data["exceedance_pct"], errors="coerce")
    data["load_mw"] = pd.to_numeric(data["load_mw"], errors="coerce")

    grouped = (
        data.groupby(["country", "year"], as_index=False)
        .agg(
            point_count=("exceedance_pct", "count"),
            min_exceedance=("exceedance_pct", "min"),
            max_exceedance=("exceedance_pct", "max"),
            missing_load=("load_mw", lambda s: int(s.isna().sum())),
        )
    )

    invalid = grouped[
        (grouped["point_count"] != 101)
        | (grouped["min_exceedance"] != 0)
        | (grouped["max_exceedance"] != 100)
        | (grouped["missing_load"] != 0)
    ]

    if invalid.empty:
        add_check(
            checks,
            "load_duration_points_per_country_year",
            "PASS",
            "Each country-year has 101 load duration points from 0 to 100.",
        )
    else:
        add_check(
            checks,
            "load_duration_points_per_country_year",
            "FAIL",
            invalid.to_dict(orient="records"),
        )


def main() -> None:
    checks = []

    data = {}

    for name, path in FILES.items():
        data[name] = read_csv(path, checks, f"{name}_file_exists")

    if data["price_yearly"] is not None:
        validate_price_yearly(data["price_yearly"], checks)

    if data["load_yearly"] is not None:
        validate_load_yearly(data["load_yearly"], checks)

    if all(
        data[name] is not None
        for name in ["price_daily", "price_monthly", "load_daily", "load_monthly"]
    ):
        validate_monthly_and_daily(
            price_daily=data["price_daily"],
            price_monthly=data["price_monthly"],
            load_daily=data["load_daily"],
            load_monthly=data["load_monthly"],
            checks=checks,
        )

    if data["system_metrics"] is not None:
        validate_system_metrics(data["system_metrics"], checks)

    if data["load_duration"] is not None:
        validate_load_duration(data["load_duration"], checks)

    report = pd.DataFrame(checks)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")

    failed = int((report["status"] == "FAIL").sum())

    print("ENTSO-E system monitor validation")
    print("=================================")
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