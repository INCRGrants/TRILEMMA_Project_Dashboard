from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


COUNTRIES = [
    "Estonia",
    "Latvia",
    "Lithuania",
    "Sweden",
]


A2_INDICATORS = {
    "A2b_interconnection_capacity_to_demand": {
        "name": "Interconnection capacity to demand",
        "dimension": "A",
        "direction": "benefit",
        "unit": "ratio",
        "quality_status": "observed_api",
        "recommended_formula": (
            "interconnection_capacity_mw / peak_demand_mw. "
            "Use official ENTSO-E or national TSO/public source data."
        ),
    },
    "A2c_storage_capacity_to_demand": {
        "name": "Energy storage capacity to demand",
        "dimension": "A",
        "direction": "benefit",
        "unit": "ratio",
        "quality_status": "manual_public",
        "recommended_formula": (
            "storage_power_capacity_mw / peak_demand_mw, or "
            "storage_energy_capacity_mwh / annual_electricity_demand_mwh. "
            "Keep one consistent interpretation across all countries."
        ),
    },
    "A2d_balancing_need_proxy": {
        "name": "Balancing need proxy",
        "dimension": "A",
        "direction": "cost",
        "unit": "percent_or_ratio",
        "quality_status": "observed_api",
        "recommended_formula": (
            "Proxy option: abs(imports_exports_variability_or_residual_load_variability) "
            "relative to demand. Lower value is better."
        ),
    },
}


STANDARD_OUTPUT_COLUMNS = [
    "country",
    "year",
    "indicator_id",
    "value",
    "unit",
    "quality_status",
    "source",
    "source_url",
    "retrieval_date",
    "source_year",
    "is_fallback_year",
    "notes",
]


TEMPLATE_COLUMNS = [
    "country",
    "year",
    "indicator_id",
    "indicator_name",
    "dimension",
    "direction",
    "unit",
    "value",
    "quality_status",
    "source",
    "source_url",
    "source_year",
    "is_fallback_year",
    "recommended_formula",
    "notes",
]


def make_years(start_year: int, end_year: int) -> list[int]:
    if start_year > end_year:
        raise ValueError("--start-year cannot be greater than --end-year.")

    return list(range(start_year, end_year + 1))


def create_manual_a2_template(
    *,
    start_year: int,
    end_year: int,
    output_path: str | Path,
    overwrite: bool,
) -> Path:
    output_path = Path(output_path)

    if output_path.exists() and not overwrite:
        raise FileExistsError(
            f"Template already exists: {output_path}. "
            "Use --overwrite if you want to recreate it."
        )

    rows = []

    for country in COUNTRIES:
        for year in make_years(start_year, end_year):
            for indicator_id, meta in A2_INDICATORS.items():
                rows.append(
                    {
                        "country": country,
                        "year": year,
                        "indicator_id": indicator_id,
                        "indicator_name": meta["name"],
                        "dimension": meta["dimension"],
                        "direction": meta["direction"],
                        "unit": meta["unit"],
                        "value": "",
                        "quality_status": meta["quality_status"],
                        "source": "",
                        "source_url": "",
                        "source_year": year,
                        "is_fallback_year": False,
                        "recommended_formula": meta["recommended_formula"],
                        "notes": "",
                    }
                )

    out = pd.DataFrame(rows, columns=TEMPLATE_COLUMNS)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(output_path, index=False, encoding="utf-8")

    return output_path


def normalize_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value

    if pd.isna(value):
        return False

    value_norm = str(value).strip().lower()

    return value_norm in {"true", "1", "yes", "y"}


def load_manual_template(input_path: str | Path) -> pd.DataFrame:
    input_path = Path(input_path)

    if not input_path.exists():
        raise FileNotFoundError(f"Manual A2 template not found: {input_path}")

    df = pd.read_csv(input_path)

    required_columns = {
        "country",
        "year",
        "indicator_id",
        "value",
        "unit",
        "quality_status",
    }

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Manual A2 file is missing required columns: {sorted(missing_columns)}"
        )

    return df


def export_manual_a2_indicator_values(
    *,
    input_path: str | Path,
    output_path: str | Path,
) -> Path:
    input_path = Path(input_path)
    output_path = Path(output_path)

    df = load_manual_template(input_path)

    df = df.copy()

    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    df = df.dropna(subset=["country", "year", "indicator_id", "value"])

    if df.empty:
        raise ValueError(
            "No filled A2 values found. Fill the 'value' column in the manual template first."
        )

    if "source" not in df.columns:
        df["source"] = "manual_a2"

    df["source"] = df["source"].fillna("").astype(str).str.strip()
    df.loc[df["source"].eq(""), "source"] = "manual_a2"

    if "source_url" not in df.columns:
        df["source_url"] = ""

    if "retrieval_date" not in df.columns:
        df["retrieval_date"] = ""

    if "source_year" not in df.columns:
        df["source_year"] = df["year"]

    df["source_year"] = pd.to_numeric(df["source_year"], errors="coerce")
    df["source_year"] = df["source_year"].fillna(df["year"]).astype("Int64")

    if "is_fallback_year" not in df.columns:
        df["is_fallback_year"] = False

    df["is_fallback_year"] = df["is_fallback_year"].apply(normalize_bool)

    if "notes" not in df.columns:
        df["notes"] = ""

    df["quality_status"] = df["quality_status"].fillna("").astype(str).str.strip()

    missing_quality_status = df["quality_status"].eq("")

    if missing_quality_status.any():
        raise ValueError(
            "Some filled rows have empty quality_status. "
            "Use observed_api or manual_public according to config/indicator rules."
        )

    out = df.copy()

    for column in STANDARD_OUTPUT_COLUMNS:
        if column not in out.columns:
            out[column] = ""

    out = out[STANDARD_OUTPUT_COLUMNS]

    out = out.drop_duplicates(
        subset=["country", "year", "indicator_id"],
        keep="last",
    )

    out = out.sort_values(["country", "year", "indicator_id"]).reset_index(drop=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(output_path, index=False, encoding="utf-8")

    return output_path


def inspect_manual_a2_template(input_path: str | Path) -> pd.DataFrame:
    df = load_manual_template(input_path)

    df = df.copy()
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    filled_df = df.dropna(subset=["value"])

    if filled_df.empty:
        return pd.DataFrame(
            columns=[
                "indicator_id",
                "filled_rows",
                "countries",
                "min_year",
                "max_year",
            ]
        )

    summary = (
        filled_df.groupby("indicator_id", as_index=False)
        .agg(
            filled_rows=("value", "size"),
            countries=("country", "nunique"),
            min_year=("year", "min"),
            max_year=("year", "max"),
        )
        .sort_values("indicator_id")
    )

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create/export manual A2 indicator values for TRILEMMA."
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser(
        "create-template",
        help="Create manual A2 CSV template.",
    )

    create_parser.add_argument("--start-year", type=int, default=2020)
    create_parser.add_argument("--end-year", type=int, default=2025)
    create_parser.add_argument(
        "--output-path",
        default="data/manual/manual_a2_indicators.csv",
    )
    create_parser.add_argument(
        "--overwrite",
        action="store_true",
    )

    export_parser = subparsers.add_parser(
        "export",
        help="Export filled manual A2 template to standardized indicator_values CSV.",
    )

    export_parser.add_argument(
        "--input-path",
        default="data/manual/manual_a2_indicators.csv",
    )
    export_parser.add_argument(
        "--output-path",
        default="data/processed/indicator_values_manual_a2.csv",
    )

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect filled values in manual A2 template.",
    )

    inspect_parser.add_argument(
        "--input-path",
        default="data/manual/manual_a2_indicators.csv",
    )

    args = parser.parse_args()

    if args.command == "create-template":
        output_path = create_manual_a2_template(
            start_year=args.start_year,
            end_year=args.end_year,
            output_path=args.output_path,
            overwrite=args.overwrite,
        )

        print("Manual A2 template created")
        print("==========================")
        print(f"Output path: {output_path}")
        print(f"Rows:        {len(COUNTRIES) * len(make_years(args.start_year, args.end_year)) * len(A2_INDICATORS)}")
        print()
        print("Fill the value/source/source_url/notes columns, then run:")
        print(
            "python tools\\manual_a2_indicators.py export "
            "--input-path data\\manual\\manual_a2_indicators.csv "
            "--output-path data\\processed\\indicator_values_manual_a2.csv"
        )
        return

    if args.command == "inspect":
        summary = inspect_manual_a2_template(args.input_path)

        print("Manual A2 template inspection")
        print("=============================")
        print(f"Input path: {args.input_path}")

        if summary.empty:
            print()
            print("No filled values found yet.")
        else:
            print()
            print(summary.to_string(index=False))

        return

    if args.command == "export":
        output_path = export_manual_a2_indicator_values(
            input_path=args.input_path,
            output_path=args.output_path,
        )

        out = pd.read_csv(output_path)

        print("Manual A2 indicator values exported")
        print("===================================")
        print(f"Output path: {output_path}")
        print(f"Rows:        {len(out)}")

        print()
        print("Coverage by indicator:")
        coverage = (
            out.groupby("indicator_id", as_index=False)
            .agg(
                rows=("value", "size"),
                countries=("country", "nunique"),
                min_year=("year", "min"),
                max_year=("year", "max"),
            )
            .sort_values("indicator_id")
        )
        print(coverage.to_string(index=False))

        print()
        print("Preview:")
        print(
            out[
                [
                    "country",
                    "year",
                    "indicator_id",
                    "value",
                    "unit",
                    "quality_status",
                    "source",
                    "source_year",
                ]
            ]
            .head(80)
            .to_string(index=False)
        )
        return

    raise ValueError(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    main()