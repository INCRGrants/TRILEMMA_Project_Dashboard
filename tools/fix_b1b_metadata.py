from pathlib import Path
from datetime import datetime
import pandas as pd

path = Path("data/processed/indicator_values.csv")
backup = path.with_name(
    f"indicator_values_backup_before_b1b_metadata_fix_{datetime.now():%Y%m%d_%H%M%S}.csv"
)

df = pd.read_csv(path)
df.to_csv(backup, index=False, encoding="utf-8-sig")

mask = (
    df["indicator_id"].eq("B1b_evs_per_public_charging_point")
    & df["country"].isin(["Estonia", "Latvia", "Lithuania"])
    & df["year"].isin([2020, 2021, 2022, 2023, 2024, 2025])
)

if "source_hint" in df.columns:
    df.loc[mask, "source_hint"] = "eafo_graph_export"

if "quality_flag" in df.columns:
    df.loc[mask, "quality_flag"] = "raw_derived_verified"

if "method_note" in df.columns:
    df.loc[mask, "method_note"] = (
        "EAFO chart CSV exports. B1b calculated as BEV+PHEV fleet "
        "for M1 and N1/light vehicles divided by public AC+DC recharging points."
    )

df.to_csv(path, index=False, encoding="utf-8-sig")

print(f"Backup created: {backup}")
print(f"B1b metadata rows updated: {mask.sum()}")
print(
    df.loc[
        mask & df["year"].eq(2024),
        ["country", "year", "indicator_id", "value", "source_hint", "quality_flag"]
    ].sort_values(["country"]).to_string(index=False)
)
