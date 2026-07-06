from pathlib import Path
import argparse
import pandas as pd


V2_INDICATOR_IDS = {
    "A2e_peak_load_pressure",
    "A2f_grid_congestion_price_spread",
    "A2g_demand_side_flexibility_gap",
    "B3e_energy_price_volatility",
}


def merge_v2_indicators(
    base_values_path: Path,
    v2_values_path: Path,
    output_path: Path,
    allow_sample_data: bool,
) -> None:
    if not base_values_path.exists():
        raise FileNotFoundError(f"Base indicator values file not found: {base_values_path}")

    if not v2_values_path.exists():
        raise FileNotFoundError(f"V2 indicator values file not found: {v2_values_path}")

    base = pd.read_csv(base_values_path)
    v2 = pd.read_csv(v2_values_path)

    required_columns = {"country", "year", "indicator_id", "value"}
    missing_base = required_columns - set(base.columns)
    missing_v2 = required_columns - set(v2.columns)

    if missing_base:
        raise ValueError(f"Base file is missing columns: {sorted(missing_base)}")

    if missing_v2:
        raise ValueError(f"V2 file is missing columns: {sorted(missing_v2)}")

    unknown_v2_ids = set(v2["indicator_id"].unique()) - V2_INDICATOR_IDS
    if unknown_v2_ids:
        raise ValueError(
            f"V2 file contains unexpected indicator IDs: {sorted(unknown_v2_ids)}"
        )

    if not allow_sample_data and "calculation_status" in v2.columns:
        sample_rows = v2["calculation_status"].astype(str).str.contains(
            "sample", case=False, na=False
        )

        if sample_rows.any():
            raise ValueError(
                "V2 file contains sample/test data. "
                "Use --allow-sample-data only for pipeline testing, not for final model."
            )

    base_without_old_v2 = base[~base["indicator_id"].isin(V2_INDICATOR_IDS)].copy()

    merged = pd.concat([base_without_old_v2, v2], ignore_index=True)

    merged["year"] = merged["year"].astype(int)

    duplicate_keys = merged.duplicated(
        subset=["country", "year", "indicator_id"],
        keep=False,
    )

    if duplicate_keys.any():
        duplicates = merged.loc[
            duplicate_keys,
            ["country", "year", "indicator_id"],
        ].drop_duplicates()

        raise ValueError(
            "Duplicate country/year/indicator_id rows found after merge:\n"
            + duplicates.to_string(index=False)
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(output_path, index=False, encoding="utf-8-sig")

    print("V2 indicators merged")
    print("====================")
    print(f"Base values path: {base_values_path}")
    print(f"V2 values path:   {v2_values_path}")
    print(f"Output path:      {output_path}")
    print(f"Base rows:        {len(base)}")
    print(f"V2 rows:          {len(v2)}")
    print(f"Merged rows:      {len(merged)}")
    print()
    print("Merged V2 rows:")
    print(
        v2[["country", "year", "indicator_id", "value", "calculation_status"]]
        .to_string(index=False)
        if "calculation_status" in v2.columns
        else v2[["country", "year", "indicator_id", "value"]].to_string(index=False)
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--base-values-path",
        default="data/processed/indicator_values.csv",
    )

    parser.add_argument(
        "--v2-values-path",
        default="data/processed/v2/v2_entsoe_indicators.csv",
    )

    parser.add_argument(
        "--output-path",
        default="data/processed/indicator_values_v2_32.csv",
    )

    parser.add_argument(
        "--allow-sample-data",
        action="store_true",
    )

    args = parser.parse_args()

    merge_v2_indicators(
        base_values_path=Path(args.base_values_path),
        v2_values_path=Path(args.v2_values_path),
        output_path=Path(args.output_path),
        allow_sample_data=args.allow_sample_data,
    )


if __name__ == "__main__":
    main()