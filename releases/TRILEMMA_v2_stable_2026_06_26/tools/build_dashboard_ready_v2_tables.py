from pathlib import Path
import argparse
import numpy as np
import pandas as pd


PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]
REFERENCE_COUNTRIES = ["Sweden"]


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    return pd.read_csv(path)


def find_latest_complete_year(overall_scores: pd.DataFrame) -> int:
    complete = overall_scores[
        (overall_scores["score_status"] == "complete")
        & (overall_scores["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    complete_counts = (
        complete.groupby("year")["country"]
        .nunique()
        .reset_index(name="complete_country_count")
    )

    complete_counts = complete_counts[
        complete_counts["complete_country_count"] == len(PRIMARY_COUNTRIES)
    ]

    if complete_counts.empty:
        raise RuntimeError("No complete year found for all primary Baltic countries.")

    return int(complete_counts["year"].max())


def build_country_year_summary(
    overall_scores: pd.DataFrame,
    baltic_overall: pd.DataFrame,
) -> pd.DataFrame:
    summary = overall_scores.copy()

    summary = summary.merge(
        baltic_overall,
        on="year",
        how="left",
    )

    summary["gap_to_baltic_average"] = (
        summary["overall_score"] - summary["baltic_average_overall_score"]
    )

    summary["gap_to_baltic_best"] = (
        summary["overall_score"] - summary["baltic_max_overall_score"]
    )

    summary["is_complete_year"] = summary["score_status"].eq("complete")

    return summary.sort_values(["year", "overall_rank", "country"])


def build_latest_complete_year_summary(
    country_year_summary: pd.DataFrame,
    latest_complete_year: int,
) -> pd.DataFrame:
    latest = country_year_summary[
        country_year_summary["year"] == latest_complete_year
    ].copy()

    latest["result_label"] = latest.apply(
        lambda row: f"{row['country']}: {row['overall_score']:.2f} points, rank {int(row['overall_rank'])}",
        axis=1,
    )

    return latest.sort_values(["overall_rank", "country"])


def build_indicator_dashboard(
    indicator_comparison: pd.DataFrame,
    latest_complete_year: int,
) -> pd.DataFrame:
    data = indicator_comparison.copy()

    data["is_latest_complete_year"] = data["year"].eq(latest_complete_year)

    for country in PRIMARY_COUNTRIES:
        data[f"{country}_gap_to_baltic_average_score"] = (
            data[f"{country}_score"] - data["baltic_average_score"]
        )

        data[f"{country}_gap_to_best_baltic_score"] = (
            data[f"{country}_score"] - data["best_baltic_score"]
        )

    # Galvenais Latvijas skaidrojuma lauks dashboardam.
    data["latvia_position_summary"] = data.apply(
        lambda row: (
            f"Latvia score {row['Latvia_score']:.2f}, "
            f"rank {int(row['Latvia_rank']) if pd.notna(row['Latvia_rank']) else 'n/a'}, "
            f"best Baltic: {row['best_baltic_country']}"
        )
        if pd.notna(row.get("Latvia_score"))
        else "Latvia score not available",
        axis=1,
    )

    return data.sort_values(["year", "dimension", "indicator_id"])


def build_dimension_dashboard(
    dimension_scores: pd.DataFrame,
    baltic_dimensions: pd.DataFrame,
    latest_complete_year: int,
) -> pd.DataFrame:
    data = dimension_scores.copy()

    data = data.merge(
        baltic_dimensions,
        on=["year", "dimension", "dimension_name"],
        how="left",
    )

    data["gap_to_baltic_average_dimension"] = (
        data["dimension_score"] - data["baltic_average_dimension_score"]
    )

    data["gap_to_best_baltic_dimension"] = (
        data["dimension_score"] - data["baltic_max_dimension_score"]
    )

    data["is_latest_complete_year"] = data["year"].eq(latest_complete_year)

    data["dimension_rank"] = (
        data.groupby(["year", "dimension"])["dimension_score"]
        .rank(method="min", ascending=False)
        .astype("Int64")
    )

    return data.sort_values(["year", "dimension", "dimension_rank", "country"])


def build_baltic_vs_sweden_reference(
    indicator_dashboard: pd.DataFrame,
    latest_complete_year: int,
) -> pd.DataFrame:
    data = indicator_dashboard.copy()

    rows = []

    for _, row in data.iterrows():
        record = {
            "year": row["year"],
            "indicator_id": row["indicator_id"],
            "indicator_name": row["indicator_name"],
            "dimension": row["dimension"],
            "dimension_name": row["dimension_name"],
            "direction": row["direction"],
            "baltic_average_value": row["baltic_average_value"],
            "baltic_average_score": row["baltic_average_score"],
            "best_baltic_country": row["best_baltic_country"],
            "best_baltic_value": row["best_baltic_value"],
            "best_baltic_score": row["best_baltic_score"],
            "latvia_value": row.get("Latvia_value", np.nan),
            "latvia_score": row.get("Latvia_score", np.nan),
            "estonia_value": row.get("Estonia_value", np.nan),
            "estonia_score": row.get("Estonia_score", np.nan),
            "lithuania_value": row.get("Lithuania_value", np.nan),
            "lithuania_score": row.get("Lithuania_score", np.nan),
            "sweden_value": row.get("Sweden_value", np.nan),
            "sweden_status": row.get("Sweden_status", "missing"),
            "is_latest_complete_year": row["year"] == latest_complete_year,
        }

        if pd.notna(record["sweden_value"]):
            record["sweden_reference_available"] = True
        else:
            record["sweden_reference_available"] = False

        rows.append(record)

    result = pd.DataFrame(rows)

    return result.sort_values(["year", "dimension", "indicator_id"])


def save_outputs(
    output_dir: Path,
    country_year_summary: pd.DataFrame,
    latest_complete_year_summary: pd.DataFrame,
    indicator_dashboard: pd.DataFrame,
    dimension_dashboard: pd.DataFrame,
    baltic_vs_sweden_reference: pd.DataFrame,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "country_year_summary": output_dir / "country_year_summary_v2_32.csv",
        "latest_complete_year_summary": output_dir / "latest_complete_year_summary_v2_32.csv",
        "indicator_dashboard": output_dir / "indicator_dashboard_v2_32.csv",
        "dimension_dashboard": output_dir / "dimension_dashboard_v2_32.csv",
        "baltic_vs_sweden_reference": output_dir / "baltic_vs_sweden_reference_v2_32.csv",
    }

    country_year_summary.to_csv(
        paths["country_year_summary"],
        index=False,
        encoding="utf-8-sig",
    )

    latest_complete_year_summary.to_csv(
        paths["latest_complete_year_summary"],
        index=False,
        encoding="utf-8-sig",
    )

    indicator_dashboard.to_csv(
        paths["indicator_dashboard"],
        index=False,
        encoding="utf-8-sig",
    )

    dimension_dashboard.to_csv(
        paths["dimension_dashboard"],
        index=False,
        encoding="utf-8-sig",
    )

    baltic_vs_sweden_reference.to_csv(
        paths["baltic_vs_sweden_reference"],
        index=False,
        encoding="utf-8-sig",
    )

    print("Dashboard-ready v2 tables saved")
    print("===============================")
    for name, path in paths.items():
        print(f"{name}: {path}")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--scoring-dir",
        default="data/processed/scoring",
    )

    parser.add_argument(
        "--output-dir",
        default="data/processed/dashboard_ready",
    )

    args = parser.parse_args()

    scoring_dir = Path(args.scoring_dir)

    overall_scores = read_csv(scoring_dir / "overall_scores_v2_32.csv")
    baltic_overall = read_csv(scoring_dir / "baltic_overall_v2_32.csv")
    indicator_comparison = read_csv(scoring_dir / "indicator_comparison_v2_32.csv")
    dimension_scores = read_csv(scoring_dir / "dimension_scores_v2_32.csv")
    baltic_dimensions = read_csv(scoring_dir / "baltic_dimensions_v2_32.csv")

    latest_complete_year = find_latest_complete_year(overall_scores)

    country_year_summary = build_country_year_summary(
        overall_scores=overall_scores,
        baltic_overall=baltic_overall,
    )

    latest_complete_year_summary = build_latest_complete_year_summary(
        country_year_summary=country_year_summary,
        latest_complete_year=latest_complete_year,
    )

    indicator_dashboard = build_indicator_dashboard(
        indicator_comparison=indicator_comparison,
        latest_complete_year=latest_complete_year,
    )

    dimension_dashboard = build_dimension_dashboard(
        dimension_scores=dimension_scores,
        baltic_dimensions=baltic_dimensions,
        latest_complete_year=latest_complete_year,
    )

    baltic_vs_sweden_reference = build_baltic_vs_sweden_reference(
        indicator_dashboard=indicator_dashboard,
        latest_complete_year=latest_complete_year,
    )

    save_outputs(
        output_dir=Path(args.output_dir),
        country_year_summary=country_year_summary,
        latest_complete_year_summary=latest_complete_year_summary,
        indicator_dashboard=indicator_dashboard,
        dimension_dashboard=dimension_dashboard,
        baltic_vs_sweden_reference=baltic_vs_sweden_reference,
    )

    print()
    print(f"Latest complete Baltic year: {latest_complete_year}")

    print()
    print("Latest complete year summary")
    print("----------------------------")
    print(latest_complete_year_summary.to_string(index=False))


if __name__ == "__main__":
    main()