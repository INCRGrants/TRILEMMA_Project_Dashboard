# TRILEMMA Project

Raw-audited Energy Trilemma dashboard and scoring model for Baltic electricity-system comparison.

## Overview

This project implements a TRILEMMA scoring and dashboard framework for comparing Estonia, Latvia, and Lithuania across four dimensions:

* A — Energy Security
* B — Energy Equity
* C — Environmental Sustainability
* D — Country Context

The model uses a 32-indicator framework and produces country-year scores, dimension scores, indicator-level scores, validation reports, and an interactive Streamlit dashboard.

The current validated release is:

```text
v2.32 raw-audited dashboard-ready release
```

## Current release status

Release status: validated.

Latest complete benchmark year: 2024.

Final Baltic comparison countries:

```text
Estonia
Latvia
Lithuania
```

Sweden is retained as a reference country in selected datasets and visualisations, but the final Baltic ranking is based on Estonia, Latvia, and Lithuania.

Validation status:

```text
Dashboard-ready validation: PASS
Final smoke test: PASS
Indicator audit consistency check: PASS
Indicator audit package: PASS
```

Coverage status for 2024:

```text
Estonia:    32 / 32 indicators
Latvia:     32 / 32 indicators
Lithuania:  32 / 32 indicators
```

## Final 2024 dashboard result

| Rank | Country   | Overall score |
| ---: | --------- | ------------: |
|    1 | Lithuania |     62.806753 |
|    2 | Latvia    |     53.367752 |
|    3 | Estonia   |     45.219739 |

## Model structure

The TRILEMMA v2.32 model includes 32 indicators across four dimensions.

### A — Energy Security

Energy Security indicators cover import dependence, generation diversity, domestic generation, interconnection capacity, storage capacity, balancing need, peak load pressure, congestion price spread, and demand-side flexibility gap.

### B — Energy Equity

Energy Equity indicators cover residential electricity consumption, EV charging infrastructure, energy efficiency progress, electricity and gas affordability, household affordability pressure, and energy price volatility.

### C — Environmental Sustainability

Environmental Sustainability indicators cover final energy intensity, network losses, greenhouse gas emissions trend, low-carbon electricity generation, CO2 intensity, CO2 per capita, NOx, SO2, and NH3 indicators.

### D — Country Context

Country Context indicators cover GDP per capita, GDP growth, regulatory quality, political stability, government effectiveness, R&D expenditure, and digital readiness proxy.

## Raw-audited indicator updates

Several indicators were rebuilt or verified through auditable raw-source pipelines.

### A2b_interconnection_capacity_to_demand

Source:

```text
ENTSO-E A31 day-ahead implicit agreed capacity
ENTSO-E A65 load
```

Method:

```text
Annual p95 available import interconnection capacity divided by annual peak load.
```

Stored as:

```text
ratio
```

### A2c_storage_capacity_to_demand

Source:

```text
ENTSO-E A68 generation by type
ENTSO-E A65 load
Public storage asset register
```

Method:

```text
Pumped hydro storage plus public BESS MW divided by annual peak load.
```

Stored as:

```text
ratio
```

### B1b_evs_per_public_charging_point

Source:

```text
EAFO graph CSV exports
```

Method:

```text
BEV+PHEV fleet divided by public AC+DC recharging points.
```

### A2e_peak_load_pressure

Source:

```text
ENTSO-E A65 load
```

Method:

```text
Annual peak load divided by annual average load.
```

### A2f_grid_congestion_price_spread

Source:

```text
ENTSO-E A44 day-ahead prices
```

Method:

```text
Annual average absolute price spread versus neighbouring bidding zones.
```

### A2g_demand_side_flexibility_gap

Source:

```text
ENTSO-E A44 prices
ENTSO-E A65 load
```

Method:

```text
Share of hours where load and price are both above the annual 75th percentile.
```

### B3e_energy_price_volatility

Source:

```text
ENTSO-E A44 day-ahead prices
```

Method:

```text
Annual coefficient of variation of hourly day-ahead electricity prices.
```

## Main folders

```text
config/
    indicators.yaml
    weights.yaml

data/
    raw/
        trilemma_raw/
    processed/
        indicator_values.csv
        indicator_values_model_ready.csv
        model_ready_coverage_summary.csv
        scoring/
        dashboard_ready/
    outputs/
        indicator_audit_downloads/
        release_v2_32_raw_audited/

tools/
    build_a2b_from_entsoe_a31.py
    build_a2c_storage_capacity_to_demand.py
    build_b1b_from_eafo_exports.py
    build_entsoe_derived_missing_indicators.py
    calculate_trilemma_v2_scores.py
    build_dashboard_ready_v2_tables.py
    validate_dashboard_ready_v2_tables.py
    generate_indicator_audit_downloads.py
    validate_indicator_audit_downloads.py
    run_final_smoke_test.py

dashboard_app.py
main.py
VERSION.md
README_RELEASE_V2_32.md
```

## Dashboard

Run the dashboard with:

```powershell
streamlit run dashboard_app.py
```

The dashboard uses the v2.32 dashboard-ready files from:

```text
data/processed/dashboard_ready/
```

Key dashboard-ready files:

```text
country_year_summary_v2_32.csv
latest_complete_year_summary_v2_32.csv
indicator_comparison_v2_32.csv
dimension_scores_v2_32.csv
validation_report_v2_32.csv
```

## Rebuild sequence

Use this sequence to rebuild the validated v2.32 dashboard outputs.

### 1. Prepare model-ready values

```powershell
python main.py prepare-model-values
```

### 2. Calculate v2.32 TRILEMMA scores

```powershell
python tools\calculate_trilemma_v2_scores.py --values-path data\processed\indicator_values_model_ready.csv --output-dir data\processed\scoring
```

### 3. Build dashboard-ready tables

```powershell
python tools\build_dashboard_ready_v2_tables.py
```

### 4. Validate dashboard-ready tables

```powershell
python tools\validate_dashboard_ready_v2_tables.py
```

Expected result:

```text
Failed: 0
```

### 5. Run final smoke test

```powershell
python tools\run_final_smoke_test.py
```

Expected result:

```text
FINAL SMOKE TEST PASSED
```

### 6. Generate indicator audit downloads

```powershell
Remove-Item data\outputs\indicator_audit_downloads -Recurse -Force -ErrorAction SilentlyContinue

python tools\generate_indicator_audit_downloads.py `
  --project-root . `
  --raw-root data\raw\trilemma_raw `
  --output-dir data\outputs\indicator_audit_downloads `
  --years 2020,2021,2022,2023,2024,2025 `
  --countries Estonia,Latvia,Lithuania,Sweden
```

### 7. Validate indicator audit downloads

```powershell
python tools\validate_indicator_audit_downloads.py
```

Expected result:

```text
AUDIT CONSISTENCY CHECK PASSED
```

## Indicator audit package

The project generates an indicator-level audit package under:

```text
data/outputs/indicator_audit_downloads/
```

The package includes:

```text
indicator_audit_index.csv
indicator_audit_index.xlsx
indicator_audit_downloads.zip
per_indicator/*.xlsx
```

Each per-indicator Excel file includes:

```text
overview
methodology
calculation_values
trilemma_scores
raw_inventory
dashboard_overall
dimension_scores
validation
```

Final audit consistency result:

```text
Index rows: 32
XLSX files: 32
Failures: 0
AUDIT CONSISTENCY CHECK PASSED
```

## Release artefacts

The validated release artefacts are archived under:

```text
data/outputs/release_v2_32_raw_audited/
```

Included files:

```text
latest_complete_year_summary_v2_32.csv
country_year_summary_v2_32.csv
validation_report_v2_32.csv
indicator_audit_index.csv
indicator_audit_index.xlsx
indicator_audit_downloads.zip
```

## Data sources

The project uses auditable public or API-based data sources, including:

```text
ENTSO-E Transparency Platform
EAFO graph CSV exports
Eurostat
World Bank WDI
World Bank WGI / Data360
OWID
Ember
Public storage asset register
```

The raw-data layer is stored under:

```text
data/raw/trilemma_raw/
```

Raw-source validation confirms that the current release is based on available and inspectable source files.

## Notes on 2025 data

The dataset may contain selected 2025 values, but 2025 is not used as the final complete benchmark year because not all 32 indicators are available for all Baltic countries.

The latest complete dashboard benchmark year is therefore:

```text
2024
```

## Important methodological note

This project is an analytical TRILEMMA dashboard and scoring prototype. It is not the official World Energy Council Energy Trilemma Index.

The model is designed for transparent, reproducible Baltic energy-system comparison using a documented 32-indicator framework and auditable raw-data pipelines.

## Current validated version

```text
TRILEMMA v2.32 raw-audited dashboard-ready release

Latest complete year: 2024
Baltic countries: Estonia, Latvia, Lithuania
Indicators: 32 / 32
2024 Baltic coverage: 100%
Dashboard validation: PASS
Final smoke test: PASS
Indicator audit consistency check: PASS
```
