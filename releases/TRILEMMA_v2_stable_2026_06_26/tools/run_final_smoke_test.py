from pathlib import Path
import pandas as pd


DASHBOARD_DIR = Path("data/processed/dashboard_ready")
SCORING_DIR = Path("data/processed/scoring")

REQUIRED_FILES = [
    DASHBOARD_DIR / "country_year_summary_v2_32.csv",
    DASHBOARD_DIR / "latest_complete_year_summary_v2_32.csv",
    DASHBOARD_DIR / "indicator_dashboard_v2_32.csv",
    DASHBOARD_DIR / "dimension_dashboard_v2_32.csv",
    DASHBOARD_DIR / "baltic_vs_sweden_reference_v2_32.csv",
    DASHBOARD_DIR / "methodology_indicator_reference_v2_32.csv",
    DASHBOARD_DIR / "v2_extension_impact_overall.csv",
    DASHBOARD_DIR / "v2_extension_impact_dimensions.csv",
    DASHBOARD_DIR / "v2_extension_impact_latest_complete_year.csv",
    DASHBOARD_DIR / "entsoe_price_yearly.csv",
    DASHBOARD_DIR / "entsoe_load_yearly.csv",
    DASHBOARD_DIR / "entsoe_system_metrics_yearly.csv",
    DASHBOARD_DIR / "entsoe_load_duration_curve.csv",
    DASHBOARD_DIR / "validation_report_v2_32.csv",
    DASHBOARD_DIR / "validation_report_v2_impact.csv",
    DASHBOARD_DIR / "validation_report_entsoe_system_monitor.csv",
    DASHBOARD_DIR / "calculation_pipeline_manifest_v2_32.txt",
    SCORING_DIR / "indicator_scores_v2_32.csv",
    SCORING_DIR / "dimension_scores_v2_32.csv",
    SCORING_DIR / "overall_scores_v2_32.csv",
]


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def pass_check(message: str) -> None:
    print(f"PASS: {message}")


def check_required_files() -> None:
    missing = [path for path in REQUIRED_FILES if not path.exists()]

    if missing:
        fail(f"Missing required files: {missing}")

    pass_check(f"All required files exist: {len(REQUIRED_FILES)}")


def check_validation_report(path: Path) -> None:
    df = pd.read_csv(path)

    if "status" not in df.columns:
        fail(f"{path} has no status column.")

    failed = int((df["status"] == "FAIL").sum())

    if failed > 0:
        fail(f"{path} has failed checks: {failed}")

    pass_check(f"{path.name}: Failed 0")


def check_latest_results() -> None:
    latest = pd.read_csv(DASHBOARD_DIR / "latest_complete_year_summary_v2_32.csv")

    expected_countries = {"Latvia", "Estonia", "Lithuania"}
    countries = set(latest["country"].dropna().tolist())
    years = sorted(latest["year"].dropna().astype(int).unique().tolist())

    if countries != expected_countries:
        fail(f"Latest summary countries mismatch: {countries}")

    if years != [2024]:
        fail(f"Latest complete year mismatch: {years}")

    if len(latest) != 3:
        fail(f"Latest summary should have 3 rows, got {len(latest)}")

    statuses = sorted(latest["score_status"].dropna().unique().tolist())

    if statuses != ["complete"]:
        fail(f"Latest year should be complete, got {statuses}")

    pass_check("Latest complete year summary is valid: 2024, 3 Baltic countries, complete.")


def check_entsoe_outputs() -> None:
    price_yearly = pd.read_csv(DASHBOARD_DIR / "entsoe_price_yearly.csv")
    load_yearly = pd.read_csv(DASHBOARD_DIR / "entsoe_load_yearly.csv")
    system_metrics = pd.read_csv(DASHBOARD_DIR / "entsoe_system_metrics_yearly.csv")
    load_duration = pd.read_csv(DASHBOARD_DIR / "entsoe_load_duration_curve.csv")

    if len(price_yearly) != 18:
        fail(f"entsoe_price_yearly rows should be 18, got {len(price_yearly)}")

    if len(load_yearly) != 18:
        fail(f"entsoe_load_yearly rows should be 18, got {len(load_yearly)}")

    if len(system_metrics) != 18:
        fail(f"entsoe_system_metrics_yearly rows should be 18, got {len(system_metrics)}")

    if len(load_duration) != 1818:
        fail(f"entsoe_load_duration_curve rows should be 1818, got {len(load_duration)}")

    countries = sorted(load_yearly["country"].dropna().unique().tolist())

    if countries != ["Estonia", "Latvia", "Lithuania"]:
        fail(f"ENTSO-E load countries mismatch: {countries}")

    pass_check("ENTSO-E monitor outputs are valid.")


def check_v2_impact() -> None:
    impact = pd.read_csv(DASHBOARD_DIR / "v2_extension_impact_latest_complete_year.csv")

    if len(impact) != 3:
        fail(f"V2 latest impact should have 3 rows, got {len(impact)}")

    latvia = impact[impact["country"] == "Latvia"]

    if latvia.empty:
        fail("Latvia missing from V2 impact latest year.")

    delta = float(latvia.iloc[0]["score_delta_v2_32_minus_baseline_28"])

    if delta <= 0:
        fail(f"Expected Latvia V2 delta to be positive, got {delta}")

    pass_check(f"V2 impact is valid. Latvia delta: {delta:.2f}")


def main() -> None:
    print("TRILEMMA final smoke test")
    print("=========================")

    check_required_files()

    check_validation_report(DASHBOARD_DIR / "validation_report_v2_32.csv")
    check_validation_report(DASHBOARD_DIR / "validation_report_v2_impact.csv")
    check_validation_report(DASHBOARD_DIR / "validation_report_entsoe_system_monitor.csv")

    check_latest_results()
    check_entsoe_outputs()
    check_v2_impact()

    print()
    print("FINAL SMOKE TEST PASSED")


if __name__ == "__main__":
    main()