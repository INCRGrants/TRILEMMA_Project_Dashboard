from pathlib import Path
import argparse
import yaml
import numpy as np
import pandas as pd


PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]
REFERENCE_COUNTRIES = ["Sweden"]


def load_yaml(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"YAML file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError(f"YAML file must contain a dictionary: {path}")

    return data


def load_indicator_metadata(indicators_path: Path, weights_path: Path) -> pd.DataFrame:
    indicators = load_yaml(indicators_path)
    weights = load_yaml(weights_path)

    dimension_weights = weights.get("dimension_weights", {})
    dimension_names = weights.get("dimension_names", {})

    rows = []

    for indicator_id, meta in indicators.items():
        dimension = meta.get("dimension")
        indicator_weight = float(meta.get("weight", 0))
        dimension_weight = float(dimension_weights.get(dimension, 0))

        global_weight = dimension_weight * indicator_weight / 100

        band_min, band_max = extract_band_limits(meta)

        rows.append(
            {
                "indicator_id": indicator_id,
                "indicator_name": meta.get("name", indicator_id),
                "dimension": dimension,
                "dimension_name": dimension_names.get(dimension, dimension),
                "direction": meta.get("direction"),
                "indicator_weight": indicator_weight,
                "dimension_weight": dimension_weight,
                "global_weight": global_weight,
                "source_hint": meta.get("source_hint", ""),
                "band_min": band_min,
                "band_max": band_max,
            }
        )

    metadata = pd.DataFrame(rows)

    required_columns = {
        "indicator_id",
        "dimension",
        "direction",
        "indicator_weight",
        "dimension_weight",
        "global_weight",
    }

    missing_columns = required_columns - set(metadata.columns)
    if missing_columns:
        raise ValueError(f"Indicator metadata missing columns: {sorted(missing_columns)}")

    invalid_direction = metadata[~metadata["direction"].isin(["benefit", "cost", "band"])]
    if not invalid_direction.empty:
        raise ValueError(
            "Some indicators have invalid direction. Allowed values: benefit, cost, band.\n"
            + invalid_direction[["indicator_id", "direction"]].to_string(index=False)
        )

    return metadata

def to_float_or_nan(value) -> float:
    if value is None:
        return np.nan

    if isinstance(value, str) and value.strip() == "":
        return np.nan

    try:
        return float(value)
    except (TypeError, ValueError):
        return np.nan


def extract_band_limits(meta: dict) -> tuple[float, float]:
    direct_min_keys = [
        "band_min",
        "target_min",
        "optimal_min",
        "ideal_min",
        "lower_bound",
        "min_target",
    ]

    direct_max_keys = [
        "band_max",
        "target_max",
        "optimal_max",
        "ideal_max",
        "upper_bound",
        "max_target",
    ]

    band_min = np.nan
    band_max = np.nan

    for key in direct_min_keys:
        if key in meta:
            band_min = to_float_or_nan(meta.get(key))
            break

    for key in direct_max_keys:
        if key in meta:
            band_max = to_float_or_nan(meta.get(key))
            break

    if not pd.isna(band_min) and not pd.isna(band_max):
        return band_min, band_max

    container_keys = [
        "band",
        "target_band",
        "optimal_band",
        "ideal_band",
        "ideal_range",
        "target_range",
        "optimal_range",
    ]

    for key in container_keys:
        container = meta.get(key)

        if isinstance(container, dict):
            lower = (
                container.get("min")
                or container.get("lower")
                or container.get("from")
                or container.get("low")
            )

            upper = (
                container.get("max")
                or container.get("upper")
                or container.get("to")
                or container.get("high")
            )

            band_min = to_float_or_nan(lower)
            band_max = to_float_or_nan(upper)

            if not pd.isna(band_min) and not pd.isna(band_max):
                return band_min, band_max

        if isinstance(container, (list, tuple)) and len(container) == 2:
            band_min = to_float_or_nan(container[0])
            band_max = to_float_or_nan(container[1])

            if not pd.isna(band_min) and not pd.isna(band_max):
                return band_min, band_max

    return np.nan, np.nan

def load_values(values_path: Path, metadata: pd.DataFrame) -> pd.DataFrame:
    if not values_path.exists():
        raise FileNotFoundError(f"Values file not found: {values_path}")

    values = pd.read_csv(values_path)

    required_columns = {"country", "year", "indicator_id", "value"}
    missing_columns = required_columns - set(values.columns)

    if missing_columns:
        raise ValueError(f"Values file missing columns: {sorted(missing_columns)}")

    values["year"] = values["year"].astype(int)
    values["value"] = pd.to_numeric(values["value"], errors="coerce")

    # Ignorē RAW starpvērtības un visu, kas nav config/indicators.yaml
    valid_indicator_ids = set(metadata["indicator_id"])
    values = values[values["indicator_id"].isin(valid_indicator_ids)].copy()

    # Ja kādā avotā ir dublikāti, saglabājam pēdējo ierakstu.
    values = values.sort_values(["country", "year", "indicator_id"])
    values = values.drop_duplicates(
        subset=["country", "year", "indicator_id"],
        keep="last",
    )

    countries = sorted(values["country"].dropna().unique())
    years = sorted(values["year"].dropna().unique())
    indicator_ids = sorted(metadata["indicator_id"].unique())

    # Kritiska daļa:
    # izveidojam pilnu country × year × indicator režģi,
    # lai trūkstošie indikatori ne pazustu no aprēķina.
    full_grid = pd.MultiIndex.from_product(
        [countries, years, indicator_ids],
        names=["country", "year", "indicator_id"],
    ).to_frame(index=False)

    value_columns = [
        column
        for column in values.columns
        if column not in metadata.columns or column in {"country", "year", "indicator_id"}
    ]

    value_columns = list(dict.fromkeys(value_columns))

    values_for_merge = values[value_columns].copy()

    completed = full_grid.merge(
        values_for_merge,
        on=["country", "year", "indicator_id"],
        how="left",
    )

    completed = completed.merge(
        metadata,
        on="indicator_id",
        how="left",
    )

    return completed


def normalize_indicator_group(group: pd.DataFrame) -> pd.DataFrame:
    group = group.copy()

    non_missing = group[group["value"].notna()].copy()

    if non_missing.empty:
        group["normalized_score"] = np.nan
        group["normalization_min"] = np.nan
        group["normalization_max"] = np.nan
        group["normalization_status"] = "no_values"
        return group

    min_value = non_missing["value"].min()
    max_value = non_missing["value"].max()

    group["normalization_min"] = min_value
    group["normalization_max"] = max_value

    if pd.isna(min_value) or pd.isna(max_value):
        group["normalized_score"] = np.nan
        group["normalization_status"] = "invalid_range"
        return group

    direction = group["direction"].iloc[0]

    if direction == "band":
        indicator_id = (
            group["indicator_id"].iloc[0]
            if "indicator_id" in group.columns
            else "unknown_indicator")
        band_min = group["band_min"].iloc[0]
        band_max = group["band_max"].iloc[0]

        if pd.isna(band_min) or pd.isna(band_max):
            raise ValueError(
                f"Band indicator is missing band_min/band_max limits: {indicator_id}. "
                "Add band_min and band_max, or target_min and target_max, in config/indicators.yaml."
            )

        if band_min > band_max:
            raise ValueError(
                f"Invalid band limits for {indicator_id}: band_min > band_max."
            )

        def score_band_value(value: float) -> float:
            if pd.isna(value):
                return np.nan

            if band_min <= value <= band_max:
                return 100.0

            if value < band_min:
                if abs(band_min - min_value) < 1e-12:
                    return 0.0

                score = (value - min_value) / (band_min - min_value) * 100
                return float(np.clip(score, 0, 100))

            if value > band_max:
                if abs(max_value - band_max) < 1e-12:
                    return 0.0

                score = (max_value - value) / (max_value - band_max) * 100
                return float(np.clip(score, 0, 100))

            return np.nan

        group["normalized_score"] = group["value"].apply(score_band_value)
        group["normalization_status"] = "band_normalized"

        return group

    if abs(max_value - min_value) < 1e-12:
        group["normalized_score"] = np.where(group["value"].notna(), 100.0, np.nan)
        group["normalization_status"] = "equal_values"
        return group

    if direction == "benefit":
        group["normalized_score"] = (
            (group["value"] - min_value) / (max_value - min_value) * 100
        )
    elif direction == "cost":
        group["normalized_score"] = (
            (max_value - group["value"]) / (max_value - min_value) * 100
        )
    else:
        raise ValueError(f"Invalid direction: {direction}")

    group["normalized_score"] = group["normalized_score"].clip(lower=0, upper=100)
    group["normalization_status"] = "normalized"

    return group


def calculate_indicator_scores(
    values: pd.DataFrame,
    primary_countries: list[str],
    reference_countries: list[str],
) -> pd.DataFrame:
    relevant_countries = primary_countries + reference_countries

    data = values[values["country"].isin(relevant_countries)].copy()

    # Primārā normalizācija tiek veikta tikai Baltijas valstīs.
    # Sweden tiek rādīta kā reference, bet netiek izmantota min-max robežu noteikšanai.
    primary = data[data["country"].isin(primary_countries)].copy()

    normalized_frames = []

    for (year, indicator_id), group in primary.groupby(["year", "indicator_id"], dropna=False):
        normalized_group = normalize_indicator_group(group.copy())

        # Drošības labojums pandas 3.x gadījumam:
        # ja groupby ir izņēmis grupēšanas kolonnas, tās atjaunojam.
        if "year" not in normalized_group.columns:
            normalized_group["year"] = year

        if "indicator_id" not in normalized_group.columns:
            normalized_group["indicator_id"] = indicator_id

        normalized_frames.append(normalized_group)

    if normalized_frames:
        normalized_primary = pd.concat(normalized_frames, ignore_index=True)
    else:
        normalized_primary = primary.copy()
        normalized_primary["normalized_score"] = np.nan
        normalized_primary["normalization_min"] = np.nan
        normalized_primary["normalization_max"] = np.nan
        normalized_primary["normalization_status"] = "no_primary_values"

    normalized_primary["benchmark_role"] = "primary_baltics"

    reference = data[data["country"].isin(reference_countries)].copy()

    if not reference.empty:
        # Reference valstij saglabājam raw vērtības, bet normalized_score neaprēķinām,
        # jo tā nav iekļauta Baltijas min-max salīdzinājuma robežās.
        reference["normalized_score"] = np.nan
        reference["normalization_min"] = np.nan
        reference["normalization_max"] = np.nan
        reference["normalization_status"] = "reference_not_normalized"
        reference["benchmark_role"] = "reference_country"

    result = pd.concat([normalized_primary, reference], ignore_index=True)

    result["weighted_indicator_score"] = (
        result["normalized_score"] * result["indicator_weight"] / 100
    )

    result = result.sort_values(["year", "dimension", "indicator_id", "country"])

    return result


def add_indicator_ranks(indicator_scores: pd.DataFrame) -> pd.DataFrame:
    data = indicator_scores.copy()

    primary = data[data["benchmark_role"] == "primary_baltics"].copy()

    primary["indicator_rank"] = (
        primary.groupby(["year", "indicator_id"])["normalized_score"]
        .rank(method="min", ascending=False)
    )

    primary["indicator_rank"] = primary["indicator_rank"].astype("Int64")

    data = data.drop(columns=["indicator_rank"], errors="ignore")
    data = data.merge(
        primary[["country", "year", "indicator_id", "indicator_rank"]],
        on=["country", "year", "indicator_id"],
        how="left",
    )

    return data


def calculate_indicator_comparison(
    indicator_scores: pd.DataFrame,
    primary_countries: list[str],
    reference_countries: list[str],
) -> pd.DataFrame:
    primary = indicator_scores[
        indicator_scores["country"].isin(primary_countries)
    ].copy()

    reference = indicator_scores[
        indicator_scores["country"].isin(reference_countries)
    ].copy()

    rows = []

    group_columns = [
        "year",
        "indicator_id",
        "indicator_name",
        "dimension",
        "dimension_name",
        "direction",
        "indicator_weight",
        "source_hint",
    ]

    for keys, group in primary.groupby(group_columns, dropna=False):
        record = dict(zip(group_columns, keys))

        for country in primary_countries:
            sub = group[group["country"] == country]

            if sub.empty:
                record[f"{country}_value"] = np.nan
                record[f"{country}_score"] = np.nan
                record[f"{country}_rank"] = np.nan
            else:
                row = sub.iloc[0]
                record[f"{country}_value"] = row["value"]
                record[f"{country}_score"] = row["normalized_score"]
                record[f"{country}_rank"] = row["indicator_rank"]

        record["baltic_average_value"] = group["value"].mean()
        record["baltic_average_score"] = group["normalized_score"].mean()

        valid_best_group = group[group["normalized_score"].notna()].copy()
        best_row = valid_best_group.sort_values("normalized_score", ascending=False).head(1)

        if best_row.empty:
            record["best_baltic_country"] = None
            record["best_baltic_value"] = np.nan
            record["best_baltic_score"] = np.nan
        else:
            best = best_row.iloc[0]
            record["best_baltic_country"] = best["country"]
            record["best_baltic_value"] = best["value"]
            record["best_baltic_score"] = best["normalized_score"]

        for reference_country in reference_countries:
            ref = reference[
                (reference["year"] == record["year"])
                & (reference["indicator_id"] == record["indicator_id"])
                & (reference["country"] == reference_country)
            ]

            if ref.empty:
                record[f"{reference_country}_value"] = np.nan
                record[f"{reference_country}_score"] = np.nan
                record[f"{reference_country}_status"] = "missing"
            else:
                ref_row = ref.iloc[0]
                record[f"{reference_country}_value"] = ref_row["value"]
                record[f"{reference_country}_score"] = ref_row["normalized_score"]
                record[f"{reference_country}_status"] = ref_row["normalization_status"]

        rows.append(record)

    comparison = pd.DataFrame(rows)

    return comparison.sort_values(["year", "dimension", "indicator_id"])


def calculate_dimension_scores(
    indicator_scores: pd.DataFrame,
    primary_countries: list[str],
) -> pd.DataFrame:
    primary = indicator_scores[
        indicator_scores["country"].isin(primary_countries)
    ].copy()

    rows = []

    group_columns = ["country", "year", "dimension", "dimension_name", "dimension_weight"]

    for keys, group in primary.groupby(group_columns, dropna=False):
        record = dict(zip(group_columns, keys))

        valid = group[group["normalized_score"].notna()].copy()

        available_indicator_weight = valid["indicator_weight"].sum()
        expected_indicator_weight = group["indicator_weight"].sum()

        if available_indicator_weight > 0:
            dimension_score = (
                (valid["normalized_score"] * valid["indicator_weight"]).sum()
                / available_indicator_weight
            )
        else:
            dimension_score = np.nan

        record["dimension_score"] = dimension_score
        record["available_indicator_count"] = int(valid["indicator_id"].nunique())
        record["expected_indicator_count"] = int(group["indicator_id"].nunique())
        record["available_indicator_weight"] = available_indicator_weight
        record["expected_indicator_weight"] = expected_indicator_weight
        record["dimension_coverage_pct"] = (
            available_indicator_weight / expected_indicator_weight * 100
            if expected_indicator_weight > 0
            else np.nan
        )

        if record["available_indicator_count"] == record["expected_indicator_count"]:
            record["score_status"] = "complete"
        elif record["available_indicator_count"] > 0:
            record["score_status"] = "partial"
        else:
            record["score_status"] = "missing"

        rows.append(record)

    dimension_scores = pd.DataFrame(rows)

    dimension_scores["weighted_dimension_score"] = (
        dimension_scores["dimension_score"]
        * dimension_scores["dimension_weight"]
        / 100
    )

    return dimension_scores.sort_values(["year", "country", "dimension"])


def calculate_overall_scores(dimension_scores: pd.DataFrame) -> pd.DataFrame:
    rows = []

    for (country, year), group in dimension_scores.groupby(["country", "year"]):
        valid = group[group["dimension_score"].notna()].copy()

        available_dimension_weight = valid["dimension_weight"].sum()
        expected_dimension_weight = group["dimension_weight"].sum()

        available_global_indicator_weight = (
            group["dimension_weight"] * group["available_indicator_weight"] / 100
        ).sum()

        expected_global_indicator_weight = (
            group["dimension_weight"] * group["expected_indicator_weight"] / 100
        ).sum()

        if available_dimension_weight > 0:
            overall_score = (
                (valid["dimension_score"] * valid["dimension_weight"]).sum()
                / available_dimension_weight
            )
        else:
            overall_score = np.nan

        record = {
            "country": country,
            "year": int(year),
            "overall_score": overall_score,
            "available_dimension_count": int(valid["dimension"].nunique()),
            "expected_dimension_count": int(group["dimension"].nunique()),
            "available_dimension_weight": available_dimension_weight,
            "expected_dimension_weight": expected_dimension_weight,
            "overall_coverage_pct": (
                available_dimension_weight / expected_dimension_weight * 100
                if expected_dimension_weight > 0
                else np.nan
            ),
            "available_global_indicator_weight": available_global_indicator_weight,
            "expected_global_indicator_weight": expected_global_indicator_weight,
            "indicator_coverage_pct": (
                available_global_indicator_weight / expected_global_indicator_weight * 100
                if expected_global_indicator_weight > 0
                else np.nan
            ),
        }

        if record["available_dimension_count"] == 0:
            record["score_status"] = "missing"
        elif (group["score_status"] == "complete").all():
            record["score_status"] = "complete"
        elif record["available_dimension_count"] == record["expected_dimension_count"]:
            record["score_status"] = "partial_indicators"
        else:
            record["score_status"] = "partial_dimensions"

        rows.append(record)

    overall = pd.DataFrame(rows)

    overall["overall_rank"] = (
        overall.groupby("year")["overall_score"]
        .rank(method="min", ascending=False)
        .astype("Int64")
    )

    return overall.sort_values(["year", "overall_rank", "country"])


def calculate_baltic_aggregate(
    overall_scores: pd.DataFrame,
    dimension_scores: pd.DataFrame,
    primary_countries: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    primary_overall = overall_scores[
        overall_scores["country"].isin(primary_countries)
    ].copy()

    baltic_overall = (
        primary_overall.groupby("year", as_index=False)
        .agg(
            baltic_average_overall_score=("overall_score", "mean"),
            baltic_min_overall_score=("overall_score", "min"),
            baltic_max_overall_score=("overall_score", "max"),
            baltic_country_count=("country", "nunique"),
        )
        .sort_values("year")
    )

    primary_dimensions = dimension_scores[
        dimension_scores["country"].isin(primary_countries)
    ].copy()

    baltic_dimensions = (
        primary_dimensions.groupby(["year", "dimension", "dimension_name"], as_index=False)
        .agg(
            baltic_average_dimension_score=("dimension_score", "mean"),
            baltic_min_dimension_score=("dimension_score", "min"),
            baltic_max_dimension_score=("dimension_score", "max"),
            baltic_country_count=("country", "nunique"),
        )
        .sort_values(["year", "dimension"])
    )

    return baltic_overall, baltic_dimensions


def save_outputs(
    output_dir: Path,
    indicator_scores: pd.DataFrame,
    indicator_comparison: pd.DataFrame,
    dimension_scores: pd.DataFrame,
    overall_scores: pd.DataFrame,
    baltic_overall: pd.DataFrame,
    baltic_dimensions: pd.DataFrame,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "indicator_scores": output_dir / "indicator_scores_v2_32.csv",
        "indicator_comparison": output_dir / "indicator_comparison_v2_32.csv",
        "dimension_scores": output_dir / "dimension_scores_v2_32.csv",
        "overall_scores": output_dir / "overall_scores_v2_32.csv",
        "baltic_overall": output_dir / "baltic_overall_v2_32.csv",
        "baltic_dimensions": output_dir / "baltic_dimensions_v2_32.csv",
    }

    indicator_scores.to_csv(paths["indicator_scores"], index=False, encoding="utf-8-sig")
    indicator_comparison.to_csv(paths["indicator_comparison"], index=False, encoding="utf-8-sig")
    dimension_scores.to_csv(paths["dimension_scores"], index=False, encoding="utf-8-sig")
    overall_scores.to_csv(paths["overall_scores"], index=False, encoding="utf-8-sig")
    baltic_overall.to_csv(paths["baltic_overall"], index=False, encoding="utf-8-sig")
    baltic_dimensions.to_csv(paths["baltic_dimensions"], index=False, encoding="utf-8-sig")

    print("TRILEMMA v2 scoring outputs saved")
    print("=================================")
    for name, path in paths.items():
        print(f"{name}: {path}")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--values-path",
        default="data/processed/indicator_values_v2_32_baltics.csv",
    )

    parser.add_argument(
        "--indicators-path",
        default="config/indicators.yaml",
    )

    parser.add_argument(
        "--weights-path",
        default="config/weights.yaml",
    )

    parser.add_argument(
        "--output-dir",
        default="data/processed/scoring",
    )

    parser.add_argument(
        "--primary-countries",
        nargs="+",
        default=PRIMARY_COUNTRIES,
    )

    parser.add_argument(
        "--reference-countries",
        nargs="+",
        default=REFERENCE_COUNTRIES,
    )

    args = parser.parse_args()

    metadata = load_indicator_metadata(
        indicators_path=Path(args.indicators_path),
        weights_path=Path(args.weights_path),
    )

    values = load_values(
        values_path=Path(args.values_path),
        metadata=metadata,
    )

    indicator_scores = calculate_indicator_scores(
        values=values,
        primary_countries=args.primary_countries,
        reference_countries=args.reference_countries,
    )

    indicator_scores = add_indicator_ranks(indicator_scores)

    indicator_comparison = calculate_indicator_comparison(
        indicator_scores=indicator_scores,
        primary_countries=args.primary_countries,
        reference_countries=args.reference_countries,
    )

    dimension_scores = calculate_dimension_scores(
        indicator_scores=indicator_scores,
        primary_countries=args.primary_countries,
    )

    overall_scores = calculate_overall_scores(
        dimension_scores=dimension_scores,
    )

    baltic_overall, baltic_dimensions = calculate_baltic_aggregate(
        overall_scores=overall_scores,
        dimension_scores=dimension_scores,
        primary_countries=args.primary_countries,
    )

    save_outputs(
        output_dir=Path(args.output_dir),
        indicator_scores=indicator_scores,
        indicator_comparison=indicator_comparison,
        dimension_scores=dimension_scores,
        overall_scores=overall_scores,
        baltic_overall=baltic_overall,
        baltic_dimensions=baltic_dimensions,
    )

    print()
    print("Overall scores preview")
    print("----------------------")
    print(overall_scores.to_string(index=False))

    print()
    print("Baltic aggregate preview")
    print("------------------------")
    print(baltic_overall.to_string(index=False))


if __name__ == "__main__":
    main()