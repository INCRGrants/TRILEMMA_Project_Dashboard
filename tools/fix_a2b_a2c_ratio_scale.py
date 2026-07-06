from pathlib import Path
from datetime import datetime
import pandas as pd

path = Path("data/processed/indicator_values.csv")

if not path.exists():
    raise FileNotFoundError(f"File not found: {path}")

backup = path.with_name(
    f"indicator_values_backup_before_ratio_fix_{datetime.now():%Y%m%d_%H%M%S}.csv"
)

df = pd.read_csv(path)
df.to_csv(backup, index=False, encoding="utf-8-sig")

target_indicators = {
    "A2b_interconnection_capacity_to_demand",
    "A2c_storage_capacity_to_demand",
}

target_sources = {
    "entsoe_a31_a65",
    "entsoe_a68_a65_plus_public_storage_assets",
}

required_columns = {"indicator_id", "value", "source_hint"}
missing = required_columns - set(df.columns)
if missing:
    raise ValueError(f"Missing required columns in indicator_values.csv: {sorted(missing)}")

mask = (
    df["indicator_id"].isin(target_indicators)
    & df["source_hint"].isin(target_sources)
)

before = df.loc[
    mask,
    ["country", "year", "indicator_id", "value", "source_hint"]
].copy()

df.loc[mask, "value"] = pd.to_numeric(df.loc[mask, "value"], errors="coerce") / 100.0

if "method_note" in df.columns:
    df.loc[
        mask & (df["indicator_id"] == "A2b_interconnection_capacity_to_demand"),
        "method_note",
    ] = (
        "ENTSO-E A31 annual p95 day-ahead implicit agreed import capacity "
        "divided by ENTSO-E A65 annual peak load. Stored as ratio."
    )

    df.loc[
        mask & (df["indicator_id"] == "A2c_storage_capacity_to_demand"),
        "method_note",
    ] = (
        "ENTSO-E A68 B10 pumped storage plus public BESS asset MW "
        "divided by ENTSO-E A65 annual peak load. Stored as ratio."
    )

df.to_csv(path, index=False, encoding="utf-8-sig")

after = df.loc[
    mask,
    ["country", "year", "indicator_id", "value", "source_hint"]
].copy()

print(f"Backup created: {backup}")
print(f"Rows fixed: {mask.sum()}")

print("\nBefore ratio fix:")
print(before.sort_values(["country", "indicator_id", "year"]).to_string(index=False))

print("\nAfter ratio fix:")
print(after.sort_values(["country", "indicator_id", "year"]).to_string(index=False))
