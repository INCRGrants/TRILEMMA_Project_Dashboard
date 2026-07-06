from pathlib import Path
from datetime import datetime
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = PROJECT_ROOT / "tools"
DASHBOARD_READY_DIR = PROJECT_ROOT / "data" / "processed" / "dashboard_ready"

MANIFEST_PATH = DASHBOARD_READY_DIR / "calculation_pipeline_manifest_v2_32.txt"


PIPELINE_STEPS = [
    {
        "name": "Calculate TRILEMMA v2 32 scores",
        "script": TOOLS_DIR / "calculate_trilemma_v2_scores.py",
    },
    {
        "name": "Build dashboard-ready v2 tables",
        "script": TOOLS_DIR / "build_dashboard_ready_v2_tables.py",
    },
    {
        "name": "Build methodology reference",
        "script": TOOLS_DIR / "build_methodology_reference_v2.py",
    },
    {
       "name": "Calculate v2 extension impact",
        "script": TOOLS_DIR / "calculate_v2_extension_impact.py",
    },
    {
        "name": "Validate v2 extension impact",
        "script": TOOLS_DIR / "validate_v2_extension_impact.py",
    },
    {
        "name": "Build ENTSO-E system monitor tables",
            "script": TOOLS_DIR / "build_entsoe_system_monitor_tables.py",
        },
        {
            "name": "Validate ENTSO-E system monitor",
            "script": TOOLS_DIR / "validate_entsoe_system_monitor.py",
        },
        {
            "name": "Validate dashboard-ready v2 tables",
            "script": TOOLS_DIR / "validate_dashboard_ready_v2_tables.py",
        },
]


def run_step(step_number: int, total_steps: int, name: str, script_path: Path) -> dict:
    if not script_path.exists():
        raise FileNotFoundError(f"Pipeline script not found: {script_path}")

    command = [sys.executable, str(script_path)]

    print()
    print(f"[{step_number}/{total_steps}] {name}")
    print("-" * 80)
    print("Command:")
    print(" ".join(command))
    print()

    started_at = datetime.now()

    result = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
    )

    finished_at = datetime.now()
    duration_seconds = (finished_at - started_at).total_seconds()

    if result.stdout:
        print(result.stdout)

    if result.stderr:
        print(result.stderr)

    if result.returncode != 0:
        raise RuntimeError(
            f"Pipeline step failed: {name}\n"
            f"Script: {script_path}\n"
            f"Exit code: {result.returncode}"
        )

    return {
        "step": step_number,
        "name": name,
        "script": str(script_path.relative_to(PROJECT_ROOT)),
        "status": "SUCCESS",
        "started_at": started_at.isoformat(timespec="seconds"),
        "finished_at": finished_at.isoformat(timespec="seconds"),
        "duration_seconds": round(duration_seconds, 2),
    }


def write_manifest(step_results: list[dict]) -> None:
    DASHBOARD_READY_DIR.mkdir(parents=True, exist_ok=True)

    lines = []

    lines.append("TRILEMMA v2 calculation pipeline manifest")
    lines.append("=========================================")
    lines.append(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Project root: {PROJECT_ROOT}")
    lines.append("")

    lines.append("Pipeline steps")
    lines.append("-----------------------------------------")

    for result in step_results:
        lines.append(
            f"{result['step']}. {result['name']} | "
            f"{result['status']} | "
            f"{result['duration_seconds']} sec | "
            f"{result['script']}"
        )

    lines.append("")
    lines.append("Expected dashboard-ready outputs")
    lines.append("-----------------------------------------")

    expected_outputs = [
        "v2_extension_impact_overall.csv",
        "v2_extension_impact_dimensions.csv",
        "v2_extension_impact_latest_complete_year.csv",
        "validation_report_v2_impact.csv",
        "entsoe_price_daily.csv",
        "entsoe_price_monthly.csv",
        "entsoe_price_yearly.csv",
        "entsoe_load_daily.csv",
        "entsoe_load_monthly.csv",
        "entsoe_load_yearly.csv",
        "entsoe_system_metrics_yearly.csv",
        "entsoe_load_duration_curve.csv",
        "validation_report_entsoe_system_monitor.csv",
    ]

    for filename in expected_outputs:
        path = DASHBOARD_READY_DIR / filename
        status = "OK" if path.exists() else "MISSING"
        lines.append(f"{status}: {path.relative_to(PROJECT_ROOT)}")

    MANIFEST_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    print("TRILEMMA v2 calculation pipeline")
    print("================================")
    print(f"Project root: {PROJECT_ROOT}")
    print(f"Python:       {sys.executable}")
    print(f"Steps:        {len(PIPELINE_STEPS)}")

    step_results = []

    for index, step in enumerate(PIPELINE_STEPS, start=1):
        result = run_step(
            step_number=index,
            total_steps=len(PIPELINE_STEPS),
            name=step["name"],
            script_path=step["script"],
        )

        step_results.append(result)

    write_manifest(step_results)

    print()
    print("TRILEMMA v2 calculation pipeline completed successfully")
    print("======================================================")
    print(f"Manifest: {MANIFEST_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()