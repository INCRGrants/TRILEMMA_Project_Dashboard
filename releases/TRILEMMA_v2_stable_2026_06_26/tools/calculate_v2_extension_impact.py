from pathlib import Path
import argparse
import pandas as pd
import numpy as np


NEW_V2_INDICATORS = {
    "A2e_peak_load_pressure",
    "A2f_grid_congestion_price_spread",
    "A2g_demand_side_flexibility_gap",
    "B3e_energy_price_volatility",
}

PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    return pd.read_csv(path)


def calculate_baseline_28_from_indicator_scores(
    indicator_scores: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    data = indicator_scores[
        indicator_scores["benchmark_role"].eq("primary_baltics")
        & indicator_scores["country"].isin(PRIMARY_COUNTRIES)
        & ~indicator_scores["indicator_id"].isin(NEW_V2_INDICATORS)
    ].copy()

    data["normalized_score"] = pd.to_numeric(data["normalized_score"], errors="coerce")
    data["indicator_weight"] = pd.to_numeric(data["indicator_weight"], errors="coerce")
    data["dimension_weight"] = pd.to_numeric(data["dimension_weight"], errors="coerce")

    dimension_rows = []

    group_cols = ["country", "year", "dimension", "dimension_name", "dimension_weight"]

    for keys, group in data.groupby(group_cols, dropna=False):
        record = dict(zip(group_cols, keys))

        valid = group[group["normalized_score"].notna()].copy()

        available_weight = valid["indicator_weight"].sum()
        expected_weight = group["indicator_weight"].sum()

        if available_weight > 0:
            dimension_score = (
                valid["normalized_score"].mul(valid["indicator_weight"]).sum()
                / available_weight
            )
        else:
            dimension_score = np.nan

        record["baseline_28_dimension_score"] = dimension_score
        record["baseline_28_available_indicator_count"] = int(valid["indicator_id"].nunique())
        record["baseline_28_expected_indicator_count"] = int(group["indicator_id"].nunique())
        record["baseline_28_available_indicator_weight"] = available_weight
        record["baseline_28_expected_indicator_weight"] = expected_weight
        record["baseline_28_coverage_pct"] = (
            available_weight / expected_weight * 100 if expected_weight > 0 else np.nan
        )

        dimension_rows.append(record)

    baseline_dimensions = pd.DataFrame(dimension_rows)

    overall_rows = []

    for (country, year), group in baseline_dimensions.groupby(["country", "year"], dropna=False):
        valid = group[group["baseline_28_dimension_score"].notna()].copy()

        available_dimension_weight = valid["dimension_weight"].sum()
        expected_dimension_weight = group["dimension_weight"].sum()

        if available_dimension_weight > 0:
            overall_score = (
                valid["baseline_28_dimension_score"].mul(valid["dimension_weight"]).sum()
                / available_dimension_weight
            )
        else:
            overall_score = np.nan

        overall_rows.append(
            {
                "country": country,
                "year": int(year),
                "baseline_28_overall_score": overall_score,
                "baseline_28_available_dimension_count": int(valid["dimension"].nunique()),
                "baseline_28_expected_dimension_count": int(group["dimension"].nunique()),
                "baseline_28_available_dimension_weight": available_dimension_weight,
                "baseline_28_expected_dimension_weight": expected_dimension_weight,
                "baseline_28_dimension_coverage_pct": (
                    available_dimension_weight / expected_dimension_weight * 100
                    if expected_dimension_weight > 0
                    else np.nan
                ),
            }
        )

    baseline_overall = pd.DataFrame(overall_rows)

    baseline_overall["baseline_28_rank"] = (
        baseline_overall.groupby("year")["baseline_28_overall_score"]
        .rank(method="min", ascending=False)
        .astype("Int64")
    )

    return baseline_overall, baseline_dimensions


def build_impact_tables(
    indicator_scores_path: Path,
    full_overall_path: Path,
    full_dimensions_path: Path,
    output_dir: Path,
) -> None:
    indicator_scores = read_csv(indicator_scores_path)
    full_overall = read_csv(full_overall_path)
    full_dimensions = read_csv(full_dimensions_path)

    baseline_overall, baseline_dimensions = calculate_baseline_28_from_indicator_scores(
        indicator_scores=indicator_scores
    )

    full_overall = full_overall[
        full_overall["country"].isin(PRIMARY_COUNTRIES)
    ].copy()

    full_overall = full_overall.rename(
        columns={
            "overall_score": "full_v2_32_overall_score",
            "overall_rank": "full_v2_32_rank",
            "score_status": "full_v2_32_score_status",
            "indicator_coverage_pct": "full_v2_32_indicator_coverage_pct",
        }
    )

    overall_impact = baseline_overall.merge(
        full_overall[
            [
                "country",
                "year",
                "full_v2_32_overall_score",
                "full_v2_32_rank",
                "full_v2_32_score_status",
                "full_v2_32_indicator_coverage_pct",
            ]
        ],
        on=["country", "year"],
        how="left",
    )

    overall_impact["score_delta_v2_32_minus_baseline_28"] = (
        overall_impact["full_v2_32_overall_score"]
        - overall_impact["baseline_28_overall_score"]
    )

    overall_impact["rank_delta_v2_32_minus_baseline_28"] = (
        overall_impact["full_v2_32_rank"].astype("float")
        - overall_impact["baseline_28_rank"].astype("float")
    )

    full_dimensions = full_dimensions[
        full_dimensions["country"].isin(PRIMARY_COUNTRIES)
    ].copy()

    full_dimensions["dimension_score"] = pd.to_numeric(
        full_dimensions["dimension_score"],
        errors="coerce",
    )

    # dimension_scores_v2_32.csv vēl nesatur dimension_rank,
    # tāpēc aprēķinām to šeit: katrā gadā un dimensijā rangs starp Baltijas valstīm.
    if "dimension_rank" not in full_dimensions.columns:
        full_dimensions["dimension_rank"] = (
            full_dimensions.groupby(["year", "dimension"])["dimension_score"]
            .rank(method="min", ascending=False)
            .astype("Int64")
        )

    full_dimensions = full_dimensions.rename(
        columns={
            "dimension_score": "full_v2_32_dimension_score",
            "dimension_rank": "full_v2_32_dimension_rank",
            "score_status": "full_v2_32_dimension_status",
            "dimension_coverage_pct": "full_v2_32_dimension_coverage_pct",
        }
    )

    dimension_impact = baseline_dimensions.merge(
        full_dimensions[
            [
                "country",
                "year",
                "dimension",
                "dimension_name",
                "full_v2_32_dimension_score",
                "full_v2_32_dimension_rank",
                "full_v2_32_dimension_status",
                "full_v2_32_dimension_coverage_pct",
            ]
        ],
        on=["country", "year", "dimension", "dimension_name"],
        how="left",
    )

    dimension_impact["dimension_score_delta_v2_32_minus_baseline_28"] = (
        dimension_impact["full_v2_32_dimension_score"]
        - dimension_impact["baseline_28_dimension_score"]
    )

    latest_complete_year = int(
        full_overall[
            (full_overall["full_v2_32_score_status"] == "complete")
            & (full_overall["country"].isin(PRIMARY_COUNTRIES))
        ]
        .groupby("year")["country"]
        .nunique()
        .loc[lambda s: s == len(PRIMARY_COUNTRIES)]
        .index.max()
    )

    latest_impact = overall_impact[
        overall_impact["year"] == latest_complete_year
    ].copy()

    latest_impact = latest_impact.sort_values(
        "full_v2_32_rank"
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    overall_path = output_dir / "v2_extension_impact_overall.csv"
    dimension_path = output_dir / "v2_extension_impact_dimensions.csv"
    latest_path = output_dir / "v2_extension_impact_latest_complete_year.csv"

    overall_impact.to_csv(overall_path, index=False, encoding="utf-8-sig")
    dimension_impact.to_csv(dimension_path, index=False, encoding="utf-8-sig")
    latest_impact.to_csv(latest_path, index=False, encoding="utf-8-sig")

    print("TRILEMMA v2 extension impact calculated")
    print("======================================")
    print(f"Indicator scores: {indicator_scores_path}")
    print(f"Full overall:     {full_overall_path}")
    print(f"Full dimensions:  {full_dimensions_path}")
    print(f"Output dir:       {output_dir}")
    print(f"Latest complete year: {latest_complete_year}")
    print()
    print("Output files:")
    print(f"- {overall_path}")
    print(f"- {dimension_path}")
    print(f"- {latest_path}")
    print()
    print("Latest complete year impact")
    print("---------------------------")
    print(
        latest_impact[
            [
                "country",
                "year",
                "baseline_28_overall_score",
                "baseline_28_rank",
                "full_v2_32_overall_score",
                "full_v2_32_rank",
                "score_delta_v2_32_minus_baseline_28",
                "rank_delta_v2_32_minus_baseline_28",
            ]
        ].to_string(index=False)
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--indicator-scores-path",
        default="data/processed/scoring/indicator_scores_v2_32.csv",
    )

    parser.add_argument(
        "--full-overall-path",
        default="data/processed/scoring/overall_scores_v2_32.csv",
    )

    parser.add_argument(
        "--full-dimensions-path",
        default="data/processed/scoring/dimension_scores_v2_32.csv",
    )

    parser.add_argument(
        "--output-dir",
        default="data/processed/dashboard_ready",
    )

    args = parser.parse_args()

    build_impact_tables(
        indicator_scores_path=Path(args.indicator_scores_path),
        full_overall_path=Path(args.full_overall_path),
        full_dimensions_path=Path(args.full_dimensions_path),
        output_dir=Path(args.output_dir),
    )


if __name__ == "__main__":
    main()