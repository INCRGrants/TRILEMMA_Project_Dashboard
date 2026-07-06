from pathlib import Path
from datetime import datetime
import pandas as pd

path = Path("data/processed/indicator_values.csv")

backup = path.with_name(
    f"indicator_values_backup_before_quality_status_fix_{datetime.now():%Y%m%d_%H%M%S}.csv"
)

df = pd.read_csv(path)
df.to_csv(backup, index=False, encoding="utf-8-sig")

if "quality_status" not in df.columns:
    df["quality_status"] = ""

if "quality_flag" not in df.columns:
    df["quality_flag"] = ""

target_countries = ["Estonia", "Latvia", "Lithuania"]
target_years = [2020, 2021, 2022, 2023, 2024, 2025]

mask_a2b = (
    df["indicator_id"].eq("A2b_interconnection_capacity_to_demand")
    & df["country"].isin(target_countries)
    & df["year"].isin(target_years)
)

mask_a2c = (
    df["indicator_id"].eq("A2c_storage_capacity_to_demand")
    & df["country"].isin(target_countries)
    & df["year"].isin(target_years)
)

mask_b1b = (
    df["indicator_id"].eq("B1b_evs_per_public_charging_point")
    & df["country"].isin(target_countries)
    & df["year"].isin(target_years)
)

# Must match the rules in src/core/data_quality.py
df.loc[mask_a2b, "quality_status"] = "observed_api"
df.loc[mask_a2c, "quality_status"] = "observed_file"
df.loc[mask_b1b, "quality_status"] = "calculated"

# Keep our audit flag as well
df.loc[mask_a2b | mask_a2c | mask_b1b, "quality_flag"] = "raw_derived_verified"

df.to_csv(path, index=False, encoding="utf-8-sig")

print(f"Backup created: {backup}")
print(f"A2b rows fixed: {mask_a2b.sum()}")
print(f"A2c rows fixed: {mask_a2c.sum()}")
print(f"B1b rows fixed: {mask_b1b.sum()}")

print(
    df.loc[
        (mask_a2b | mask_a2c | mask_b1b) & df["year"].eq(2024),
        ["country", "year", "indicator_id", "value", "source_hint", "quality_status", "quality_flag"]
    ].sort_values(["country", "indicator_id"]).to_string(index=False)
)
