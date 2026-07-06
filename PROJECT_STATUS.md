# TRILEMMA v2 Project Status

## 1. Current status

The TRILEMMA v2 project is in a stable working state.

The full calculation pipeline runs successfully from source tables to dashboard-ready outputs, validation reports and dashboard export files.

Latest confirmed status:

```text
TRILEMMA v2 calculation pipeline completed successfully
```

All main validation reports are expected to show:

```text
Failed: 0
```

## 2. Implemented scope

The project currently includes:

* TRILEMMA v2 32-indicator scoring model;
* Baltic comparison for Latvia, Estonia and Lithuania;
* Sweden as reference country only;
* complete-year and partial-year status logic;
* baseline 28-indicator model vs full v2 32-indicator model comparison;
* ENTSO-E electricity price and load monitor;
* dashboard-ready analytical tables;
* Streamlit dashboard;
* full Excel export;
* validation reports;
* README and project documentation.

## 3. Main interpretation year

The main interpretation year is:

```text
2024
```

2024 is the latest complete Baltic year with full indicator coverage for Latvia, Estonia and Lithuania.

The years 2020 and 2025 are partial-indicator years and should be interpreted cautiously.

## 4. Primary benchmark countries

The primary benchmark group is:

```text
Latvia
Estonia
Lithuania
```

Scores and ranks are calculated within this Baltic comparison group.

Sweden is included only as a reference country where data are available. Sweden is not part of the main Baltic normalization benchmark.

## 5. Core model

The full TRILEMMA v2 model contains 32 indicators grouped into four dimensions:

1. Energy Security
2. Energy Equity
3. Environmental Sustainability
4. Country Context

The full model includes four ENTSO-E-based v2 extension indicators:

```text
A2e_peak_load_pressure
A2f_grid_congestion_price_spread
A2g_demand_side_flexibility_gap
B3e_energy_price_volatility
```

The baseline model contains 28 indicators and excludes these four v2 extension indicators.

## 6. Latest complete year results

Latest complete year:

```text
2024
```

Overall TRILEMMA v2 results for 2024:

```text
Lithuania 2024: 64.42 points, rank 1
Latvia 2024:    53.39 points, rank 2
Estonia 2024:   46.09 points, rank 3
```

Baltic average in 2024:

```text
54.63 points
```

Latvia’s position in 2024:

```text
Latvia ranks 2nd among the three Baltic countries.
Latvia is 1.25 points below the Baltic average.
Latvia is 11.04 points below the Baltic leader, Lithuania.
```

## 7. V2 extension impact

The V2 impact analysis compares:

```text
Baseline 28-indicator model
Full v2 32-indicator model
```

Latest complete year V2 impact:

```text
Lithuania:
  Baseline 28 score: 62.77
  Full v2 32 score:  64.42
  Delta:             +1.65
  Rank change:       no change, remains rank 1

Latvia:
  Baseline 28 score: 48.65
  Full v2 32 score:  53.39
  Delta:             +4.74
  Rank change:       improves from rank 3 to rank 2

Estonia:
  Baseline 28 score: 50.18
  Full v2 32 score:  46.09
  Delta:             -4.09
  Rank change:       worsens from rank 2 to rank 3
```

Main interpretation:

```text
The four ENTSO-E-based v2 indicators improve Latvia’s result and change Latvia’s ranking from 3rd to 2nd place in the 2024 Baltic comparison.
```

## 8. ENTSO-E system monitor

The ENTSO-E system monitor has been implemented for:

* day-ahead electricity prices;
* actual total load;
* daily aggregations;
* monthly aggregations;
* yearly aggregations;
* system metrics;
* load duration curves.

The monitor uses standardized ENTSO-E files:

```text
data\processed\v2\standardized_entsoe_energy_prices_2020_2025.csv
data\processed\v2\standardized_entsoe_total_load_2020_2025.csv
```

Required ENTSO-E country coverage:

```text
Price countries: Latvia, Estonia, Lithuania
Load countries:  Latvia, Estonia, Lithuania
```

Required ENTSO-E year coverage:

```text
2020–2025
```

Expected ENTSO-E output sizes:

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

## 9. Main source and processing files

Main scoring scripts:

```text
tools\calculate_trilemma_v2_scores.py
tools\build_dashboard_ready_v2_tables.py
tools\build_methodology_reference_v2.py
tools\calculate_v2_extension_impact.py
```

ENTSO-E scripts:

```text
tools\fetch_entsoe_v2_data.py
tools\build_entsoe_system_monitor_tables.py
```

Validation scripts:

```text
tools\validate_v2_extension_impact.py
tools\validate_entsoe_system_monitor.py
tools\validate_dashboard_ready_v2_tables.py
```

Master pipeline:

```text
tools\run_trilemma_v2_calculation_pipeline.py
```

Dashboard:

```text
dashboard_app.py
```

## 10. Scoring outputs

Scoring outputs are generated under:

```text
data\processed\scoring\
```

Main files:

```text
indicator_scores_v2_32.csv
indicator_comparison_v2_32.csv
dimension_scores_v2_32.csv
overall_scores_v2_32.csv
baltic_overall_v2_32.csv
baltic_dimensions_v2_32.csv
```

## 11. Dashboard-ready outputs

Dashboard-ready outputs are generated under:

```text
data\processed\dashboard_ready\
```

Main TRILEMMA files:

```text
country_year_summary_v2_32.csv
latest_complete_year_summary_v2_32.csv
indicator_dashboard_v2_32.csv
dimension_dashboard_v2_32.csv
baltic_vs_sweden_reference_v2_32.csv
methodology_indicator_reference_v2_32.csv
```

V2 impact files:

```text
v2_extension_impact_overall.csv
v2_extension_impact_dimensions.csv
v2_extension_impact_latest_complete_year.csv
```

ENTSO-E monitor files:

```text
entsoe_price_daily.csv
entsoe_price_monthly.csv
entsoe_price_yearly.csv
entsoe_load_daily.csv
entsoe_load_monthly.csv
entsoe_load_yearly.csv
entsoe_system_metrics_yearly.csv
entsoe_load_duration_curve.csv
```

Validation files:

```text
validation_report_v2_32.csv
validation_report_v2_impact.csv
validation_report_entsoe_system_monitor.csv
```

Pipeline manifest:

```text
calculation_pipeline_manifest_v2_32.txt
```

## 12. Validation status

The project has three main validation layers.

### 12.1 Dashboard-ready validation

Report:

```text
data\processed\dashboard_ready\validation_report_v2_32.csv
```

Expected result:

```text
Failed: 0
```

This validation checks:

* required dashboard-ready files;
* required columns;
* duplicate keys;
* score ranges;
* latest complete year;
* Baltic country coverage;
* 2021–2024 complete-year status;
* 2020 and 2025 partial-year status;
* indicator-level Latvia, Estonia and Lithuania values;
* dimension-level outputs.

### 12.2 V2 extension impact validation

Report:

```text
data\processed\dashboard_ready\validation_report_v2_impact.csv
```

Expected result:

```text
Failed: 0
```

This validation checks the baseline 28 vs full v2 32 comparison.

### 12.3 ENTSO-E system monitor validation

Report:

```text
data\processed\dashboard_ready\validation_report_entsoe_system_monitor.csv
```

Expected result:

```text
Failed: 0
```

This validation checks:

* ENTSO-E price and load files;
* country coverage;
* year coverage;
* yearly row counts;
* monthly row counts;
* daily row counts;
* system metrics completeness;
* load duration curve size and structure.

## 13. Dashboard status

Dashboard file:

```text
dashboard_app.py
```

Implemented dashboard sections:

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

Dashboard capabilities:

* overall TRILEMMA v2 comparison;
* selected-year country context;
* latest complete year results;
* Latvia-specific diagnostic view;
* indicator-level raw values and normalized scores;
* dimension-level comparison;
* V2 extension impact;
* ENTSO-E factual system monitor;
* methodology reference;
* validation report display;
* full Excel export.

## 14. Excel export

The dashboard includes a full Excel export in the Downloads tab.

The Excel export includes:

* overview;
* latest complete year;
* country trends;
* dimension diagnostics;
* indicator diagnostics;
* Latvia deep dive;
* V2 impact overall;
* V2 impact dimensions;
* ENTSO-E system metrics;
* ENTSO-E yearly prices;
* ENTSO-E yearly load;
* methodology;
* validation.

## 15. Main commands

Activate virtual environment:

```powershell
.venv\Scripts\activate
```

Run full pipeline:

```powershell
python tools\run_trilemma_v2_calculation_pipeline.py
```

Run dashboard:

```powershell
streamlit run dashboard_app.py
```

Refresh ENTSO-E data only when needed:

```powershell
python tools\fetch_entsoe_v2_data.py --start-year 2020 --end-year 2025 --price-countries LV EE LT --load-countries LV EE LT
```

Important:

```text
Do not run ENTSO-E refresh without --load-countries LV EE LT.
```

## 16. Documentation files

Current documentation files:

```text
README.md
PROJECT_STATUS.md
requirements.txt
.gitignore
```

The README contains operational instructions.

This PROJECT_STATUS file records the current stable state of the project.

## 17. Known cautions

### 17.1 ENTSO-E fetch command

The ENTSO-E refresh command must include all three Baltic countries for both prices and load:

```text
--price-countries LV EE LT
--load-countries LV EE LT
```

If load is fetched only for Latvia, ENTSO-E validation will fail because Estonia and Lithuania load data will be missing.

### 17.2 Virtual environment

If `.venv` already exists, it should not be recreated.

Use:

```powershell
.venv\Scripts\activate
```

Do not run:

```powershell
python -m venv .venv
```

unless the environment is intentionally being rebuilt.

### 17.3 ENTSO-E API key

The ENTSO-E API key must not be stored in source code, documentation or repository files.

Use an environment variable:

```powershell
$env:ENTSOE_API_KEY="YOUR_TOKEN_HERE"
```

## 18. Methodological limitations

The following limitations should be considered when interpreting the results:

* The primary benchmark group contains only three countries: Latvia, Estonia and Lithuania.
* Indicator scores are relative to the Baltic benchmark group.
* A high score means stronger performance relative to the comparison group, not necessarily absolute policy sufficiency.
* Sweden is a reference country only and is not included in the main Baltic normalization benchmark.
* 2024 is the main interpretation year because it is the latest complete Baltic year.
* 2020 and 2025 are partial-indicator years and should be interpreted cautiously.
* The baseline 28-indicator model and full v2 32-indicator model should not be mixed without explicitly stating which model is used.
* Rank changes should be interpreted carefully because the comparison group contains only three countries.
* ENTSO-E system-monitor values are factual electricity-system and market indicators, not normalized TRILEMMA scores.
* ENTSO-E monitor data help explain electricity-system context, but they do not capture all aspects of energy policy, governance, long-term resilience or investment quality.
* Missing or partial data can affect trend interpretation.

## 19. Stable version checklist

Before considering the project stable, confirm:

```text
Pipeline completed successfully
validation_report_v2_32.csv Failed: 0
validation_report_v2_impact.csv Failed: 0
validation_report_entsoe_system_monitor.csv Failed: 0
Dashboard opens without errors
Key findings tab works
Latvia deep dive tab works
V2 impact tab works
ENTSO-E system monitor tab works
Methodology tab works
Downloads Excel export works
README.md exists
PROJECT_STATUS.md exists
requirements.txt exists
.gitignore exists
```

## 20. Optional future improvements

The following improvements are optional and not required for the current stable version:

1. Add automated final smoke test script.
2. Add charts to Excel export.
3. Add PDF report export.
4. Add project version number in dashboard sidebar.
5. Add Git tag or ZIP archive for stable release.
6. Add automated data freshness check.
7. Add more detailed Sweden reference diagnostics.
8. Add scenario comparison for alternative indicator weights.
9. Add automated report text generation.
10. Add deployment instructions for Streamlit Cloud or internal server.

## 21. Current conclusion

The project is ready for stable local use.

The model, pipeline, validations, dashboard, ENTSO-E system monitor, Excel export and documentation are implemented.

The main analytical interpretation is:

```text
In the latest complete year, 2024, Lithuania leads the Baltic TRILEMMA v2 ranking, Latvia ranks second, and Estonia ranks third. The v2 ENTSO-E-based extension improves Latvia’s score and rank compared with the baseline 28-indicator model.
```
