from pathlib import Path
import pandas as pd

root = Path("data/outputs/indicator_audit_downloads")
per_dir = root / "per_indicator"
index_path = root / "indicator_audit_index.csv"

failures = []

if not index_path.exists():
    failures.append(("index", "missing", str(index_path)))
else:
    index_df = pd.read_csv(index_path)
    if len(index_df) != 32:
        failures.append(("index", "wrong_indicator_count", len(index_df)))

    if "raw_status" in index_df.columns:
        bad_raw = index_df[index_df["raw_status"].astype(str).ne("OK")]
        if len(bad_raw) > 0:
            failures.append(("index", "non_ok_raw_status", bad_raw["indicator_id"].tolist()))

xlsx_files = sorted(per_dir.glob("*.xlsx"))

if len(xlsx_files) != 32:
    failures.append(("files", "wrong_xlsx_count", len(xlsx_files)))

required_sheets = {
    "overview",
    "methodology",
    "calculation_values",
    "trilemma_scores",
    "raw_inventory",
    "dashboard_overall",
    "dimension_scores",
    "validation",
}

for path in xlsx_files:
    indicator_id = path.stem.replace("__audit", "")

    try:
        xls = pd.ExcelFile(path)
    except Exception as exc:
        failures.append((indicator_id, "cannot_open_xlsx", str(exc)))
        continue

    missing_sheets = required_sheets - set(xls.sheet_names)
    if missing_sheets:
        failures.append((indicator_id, "missing_sheets", sorted(missing_sheets)))
        continue

    calc = pd.read_excel(path, sheet_name="calculation_values")
    scores = pd.read_excel(path, sheet_name="trilemma_scores")
    raw = pd.read_excel(path, sheet_name="raw_inventory")

    if raw.empty:
        failures.append((indicator_id, "empty_raw_inventory", ""))

    required_key_cols = {"country", "year", "indicator_id"}

    if not required_key_cols.issubset(calc.columns):
        failures.append((indicator_id, "calculation_values_missing_key_columns", list(calc.columns)))
        continue

    if not required_key_cols.issubset(scores.columns):
        failures.append((indicator_id, "trilemma_scores_missing_key_columns", list(scores.columns)))
        continue

    if "value" not in calc.columns:
        failures.append((indicator_id, "calculation_values_missing_value_column", list(calc.columns)))
        continue

    if "value" not in scores.columns:
        failures.append((indicator_id, "trilemma_scores_missing_value_column", list(scores.columns)))
        continue

    calc_small = calc[["country", "year", "indicator_id", "value"]].copy()
    score_small = scores[["country", "year", "indicator_id", "value"]].copy()

    calc_small["year"] = pd.to_numeric(calc_small["year"], errors="coerce")
    score_small["year"] = pd.to_numeric(score_small["year"], errors="coerce")
    calc_small["value"] = pd.to_numeric(calc_small["value"], errors="coerce")
    score_small["value"] = pd.to_numeric(score_small["value"], errors="coerce")

    merged = calc_small.merge(
        score_small,
        on=["country", "year", "indicator_id"],
        how="inner",
        suffixes=("_calculation", "_score"),
    )

    if merged.empty:
        failures.append((indicator_id, "no_matching_rows_between_calculation_and_scores", ""))
        continue

    merged["abs_diff"] = (
        merged["value_calculation"] - merged["value_score"]
    ).abs()

    mismatches = merged[merged["abs_diff"] > 1e-9]

    if len(mismatches) > 0:
        failures.append((
            indicator_id,
            "value_mismatch_calculation_vs_trilemma_scores",
            mismatches[[
                "country",
                "year",
                "value_calculation",
                "value_score",
                "abs_diff",
            ]].head(10).to_dict("records"),
        ))

    if "normalized_score" in scores.columns:
        ns = pd.to_numeric(scores["normalized_score"], errors="coerce")
        invalid_scores = scores[ns.notna() & ((ns < 0) | (ns > 100))]
        if len(invalid_scores) > 0:
            failures.append((indicator_id, "normalized_score_out_of_range", len(invalid_scores)))

print("TRILEMMA indicator audit consistency check")
print("=========================================")
print(f"Index rows: {len(pd.read_csv(index_path)) if index_path.exists() else 'MISSING'}")
print(f"XLSX files: {len(xlsx_files)}")
print(f"Failures:   {len(failures)}")

if failures:
    print("\nFAILURES")
    for item in failures:
        print(item)
    raise SystemExit(1)

print("\nAUDIT CONSISTENCY CHECK PASSED")
