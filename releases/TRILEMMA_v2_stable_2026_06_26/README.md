# TRILEMMA v2 Energy Dashboard

## 1. Purpose

TRILEMMA v2 is a Baltic energy trilemma assessment and dashboard project.

It compares Latvia, Estonia and Lithuania across 32 indicators grouped into four dimensions:

1. Energy Security
2. Energy Equity
3. Environmental Sustainability
4. Country Context

The dashboard provides:

* overall TRILEMMA v2 score;
* dimension-level scores;
* indicator-level comparison;
* country trends;
* Latvia deep dive;
* baseline 28-indicator model vs full v2 32-indicator model comparison;
* ENTSO-E system monitor;
* methodology reference;
* validation reports;
* Excel export.

## 2. Main interpretation year

The main interpretation year is 2024.

2024 is the latest complete Baltic year with full indicator coverage for Latvia, Estonia and Lithuania.

2020 and 2025 are partial-indicator years and should be interpreted cautiously.

## 3. Primary countries

The primary benchmark group is:

* Latvia
* Estonia
* Lithuania

Scores and ranks are calculated within this Baltic comparison group.

Sweden is included only as a reference country where data are available. Sweden is not part of the main Baltic normalization benchmark.

## 4. Project structure

```text
config/
  indicators.yaml
  weights.yaml

data/
  processed/
    dashboard_ready/
    scoring/
    v2/

tools/
  calculate_trilemma_v2_scores.py
  build_dashboard_ready_v2_tables.py
  build_methodology_reference_v2.py
  calculate_v2_extension_impact.py
  build_entsoe_system_monitor_tables.py
  validate_v2_extension_impact.py
  validate_entsoe_system_monitor.py
  validate_dashboard_ready_v2_tables.py
  run_trilemma_v2_calculation_pipeline.py

dashboard_app.py
README.md
```

## 5. Python environment

If the virtual environment already exists, do not recreate it.

Activate the existing environment:

```powershell
.venv\Scripts\activate
```

Install or update required packages:

```powershell
pip install pandas numpy streamlit plotly openpyxl entsoe-py
```

## 6. ENTSO-E API key

The ENTSO-E API key must be stored only as an environment variable.

Do not store the token in source code, README files, CSV files or committed configuration files.

Set the token in PowerShell:

```powershell
$env:ENTSOE_API_KEY="YOUR_TOKEN_HERE"
```

## 7. ENTSO-E data refresh

Use this command when ENTSO-E source data must be refreshed:

```powershell
python tools\fetch_entsoe_v2_data.py --start-year 2020 --end-year 2025 --price-countries LV EE LT --load-countries LV EE LT
```

This is important because both price and load data must include all three Baltic countries:

```text
LV
EE
LT
```

Do not run the ENTSO-E fetch command only for Latvia unless a Latvia-only test is intended.

The standardized ENTSO-E files are:

```text
data\processed\v2\standardized_entsoe_energy_prices_2020_2025.csv
data\processed\v2\standardized_entsoe_total_load_2020_2025.csv
```

Expected standardized coverage:

```text
Price countries: Latvia, Estonia, Lithuania
Load countries:  Latvia, Estonia, Lithuania
Price years:     2020–2025
Load years:      2020–2025
```

## 8. Full calculation pipeline

Run the full calculation pipeline:

```powershell
python tools\run_trilemma_v2_calculation_pipeline.py
```

The pipeline performs 8 steps:

1. Calculate TRILEMMA v2 32 scores
2. Build dashboard-ready v2 tables
3. Build methodology reference
4. Calculate v2 extension impact
5. Validate v2 extension impact
6. Build ENTSO-E system monitor tables
7. Validate ENTSO-E system monitor
8. Validate dashboard-ready v2 tables

Successful result:

```text
TRILEMMA v2 calculation pipeline completed successfully
```

## 9. Dashboard

Run the dashboard:

```powershell
streamlit run dashboard_app.py
```

Dashboard sections:

1. Executive overview
2. Key findings
3. Country trends
4. Dimension analysis
5. Indicator comparison
6. Latvia deep dive
7. V2 impact
8. ENTSO-E system monitor
9. Methodology
10. Validation
11. Downloads

## 10. Dashboard-ready files

Main dashboard-ready files:

```text
data\processed\dashboard_ready\country_year_summary_v2_32.csv
data\processed\dashboard_ready\latest_complete_year_summary_v2_32.csv
data\processed\dashboard_ready\indicator_dashboard_v2_32.csv
data\processed\dashboard_ready\dimension_dashboard_v2_32.csv
data\processed\dashboard_ready\baltic_vs_sweden_reference_v2_32.csv
data\processed\dashboard_ready\methodology_indicator_reference_v2_32.csv
data\processed\dashboard_ready\v2_extension_impact_overall.csv
data\processed\dashboard_ready\v2_extension_impact_dimensions.csv
data\processed\dashboard_ready\v2_extension_impact_latest_complete_year.csv
data\processed\dashboard_ready\entsoe_price_daily.csv
data\processed\dashboard_ready\entsoe_price_monthly.csv
data\processed\dashboard_ready\entsoe_price_yearly.csv
data\processed\dashboard_ready\entsoe_load_daily.csv
data\processed\dashboard_ready\entsoe_load_monthly.csv
data\processed\dashboard_ready\entsoe_load_yearly.csv
data\processed\dashboard_ready\entsoe_system_metrics_yearly.csv
data\processed\dashboard_ready\entsoe_load_duration_curve.csv
data\processed\dashboard_ready\validation_report_v2_32.csv
data\processed\dashboard_ready\validation_report_v2_impact.csv
data\processed\dashboard_ready\validation_report_entsoe_system_monitor.csv
data\processed\dashboard_ready\calculation_pipeline_manifest_v2_32.txt
```

## 11. Expected validation status

All validation reports should have:

```text
Failed: 0
```

Main validation reports:

```text
validation_report_v2_32.csv
validation_report_v2_impact.csv
validation_report_entsoe_system_monitor.csv
```

## 12. Expected ENTSO-E monitor output sizes

For 2020–2025 and three Baltic countries, expected ENTSO-E monitor table sizes are:

```text
entsoe_price_yearly.csv              18 rows
entsoe_load_yearly.csv               18 rows
entsoe_system_metrics_yearly.csv     18 rows
entsoe_load_duration_curve.csv     1818 rows
```

The logic is:

```text
3 countries × 6 years = 18 yearly rows
3 countries × 6 years × 101 load-duration points = 1818 load-duration rows
```

## 13. Methodological notes

### 13.1 Score interpretation

Indicator scores are normalized to a 0–100 scale.

* Benefit indicators: higher raw value gives a higher score.
* Cost indicators: lower raw value gives a higher score.
* Band indicators: values within the optimal band receive the highest score.

Dimension scores are weighted averages of normalized indicator scores.

The overall TRILEMMA v2 score is a weighted average of dimension scores.

### 13.2 Complete and partial years

2021–2024 are complete years for the Baltic comparison.

2020 and 2025 are partial-indicator years. These years are useful for trend context, but they should not be interpreted with the same confidence as complete years.

### 13.3 V2 model extension

The full TRILEMMA v2 model includes 32 indicators.

The baseline model includes 28 indicators and excludes the four new ENTSO-E-based v2 indicators:

```text
A2e_peak_load_pressure
A2f_grid_congestion_price_spread
A2g_demand_side_flexibility_gap
B3e_energy_price_volatility
```

The V2 impact section compares the baseline 28-indicator model with the full v2 32-indicator model.

### 13.4 ENTSO-E system monitor

The ENTSO-E system monitor shows factual electricity-system and market values:

* day-ahead electricity price, EUR/MWh;
* actual load, MW;
* observed electricity consumption, GWh;
* peak load, MW;
* price volatility;
* negative-price hours;
* high-price hours;
* extreme-price hours;
* load duration curve.

These values are not normalized TRILEMMA scores. They provide factual energy-system context behind selected indicators.

## 14. Methodological limitations

The following limitations should be considered when interpreting the results:

* The primary benchmark group includes only Latvia, Estonia and Lithuania.
* Indicator scores are relative to the Baltic comparison group.
* A high score means stronger performance relative to the selected benchmark, not necessarily absolute policy sufficiency.
* Sweden is used as a reference country where data are available, but it is not part of the main Baltic normalization benchmark.
* 2024 is the main interpretation year because it is the latest complete Baltic year.
* 2020 and 2025 are partial-indicator years and should be interpreted cautiously.
* The full v2 32-indicator model and the baseline 28-indicator model should not be mixed without explicitly stating which model is used.
* Rank changes should be interpreted carefully because the primary comparison group contains only three countries.
* ENTSO-E system-monitor values are factual electricity-system and market indicators, not normalized TRILEMMA scores.
* ENTSO-E data help explain power-system context, but they do not capture all aspects of energy policy, governance or long-term resilience.
* Missing or partial data can affect trend interpretation.

## 15. Excel export

The dashboard can export a full Excel report from the Downloads tab.

The Excel export includes:

* overview;
* latest complete year;
* country trends;
* dimension diagnostics;
* indicator diagnostics;
* Latvia deep dive;
* V2 impact;
* ENTSO-E system metrics;
* ENTSO-E yearly prices;
* ENTSO-E yearly load;
* methodology;
* validation.

## 16. Recommended final check

After data refresh or code changes, run:

```powershell
python tools\run_trilemma_v2_calculation_pipeline.py
```

Then run the dashboard:

```powershell
streamlit run dashboard_app.py
```

Check that:

```text
Pipeline completed successfully
V2 impact validation Failed: 0
ENTSO-E validation Failed: 0
Dashboard-ready validation Failed: 0
Dashboard opens without errors
Excel export works
```
