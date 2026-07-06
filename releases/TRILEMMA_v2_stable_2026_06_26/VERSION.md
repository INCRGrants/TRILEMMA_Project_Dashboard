# TRILEMMA v2 Version

## 1. Version

```text
TRILEMMA v2 stable release
```

## 2. Release name

```text
TRILEMMA_v2_stable_2026_06_26
```

## 3. Status

```text
Stable local working version
```

## 4. Confirmed components

```text
Pipeline: OK
Dashboard: OK
Validation reports: Failed 0
ENTSO-E monitor: OK
Excel export: OK
README: OK
PROJECT_STATUS: OK
requirements.txt: OK
.gitignore: OK
ZIP release: OK
```

## 5. Main interpretation year

```text
2024
```

2024 is the latest complete Baltic year with full indicator coverage for Latvia, Estonia and Lithuania.

2020 and 2025 are partial-indicator years and should be interpreted cautiously.

## 6. Primary countries

```text
Latvia
Estonia
Lithuania
```

Scores and ranks are calculated within the Baltic comparison group.

Sweden is included only as a reference country where data are available. Sweden is not part of the main Baltic normalization benchmark.

## 7. Main 2024 result

```text
Lithuania 2024: 64.42 points, rank 1
Latvia 2024:    53.39 points, rank 2
Estonia 2024:   46.09 points, rank 3
```

Baltic average in 2024:

```text
54.63 points
```

Latvia’s 2024 position:

```text
Latvia ranks 2nd among Latvia, Estonia and Lithuania.
Latvia is 1.25 points below the Baltic average.
Latvia is 11.04 points below Lithuania, the Baltic leader.
```

## 8. Latvia V2 extension impact

```text
Baseline 28 score: 48.65
Full v2 32 score:  53.39
Delta:             +4.74
Rank change:       improves from rank 3 to rank 2
```

Main interpretation:

```text
The four ENTSO-E-based v2 indicators improve Latvia’s score and ranking compared with the baseline 28-indicator model.
```

## 9. V2 extension indicators

The full v2 32-indicator model adds four ENTSO-E-based indicators:

```text
A2e_peak_load_pressure
A2f_grid_congestion_price_spread
A2g_demand_side_flexibility_gap
B3e_energy_price_volatility
```

The baseline 28-indicator model excludes these four indicators.

## 10. ENTSO-E monitor status

The ENTSO-E monitor is implemented and validated for:

```text
Day-ahead electricity prices
Actual total load
Daily aggregations
Monthly aggregations
Yearly aggregations
System metrics
Load duration curve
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

## 11. Required ENTSO-E refresh command

Use this command only when ENTSO-E data must be refreshed:

```powershell
python tools\fetch_entsoe_v2_data.py --start-year 2020 --end-year 2025 --price-countries LV EE LT --load-countries LV EE LT
```

Important:

```text
Do not run ENTSO-E refresh without --load-countries LV EE LT.
```

If load data are fetched only for Latvia, ENTSO-E validation will fail because Estonia and Lithuania load data will be missing.

## 12. Main pipeline command

```powershell
python tools\run_trilemma_v2_calculation_pipeline.py
```

Expected successful result:

```text
TRILEMMA v2 calculation pipeline completed successfully
```

## 13. Dashboard command

```powershell
streamlit run dashboard_app.py
```

## 14. Validation reports

Main validation reports:

```text
data\processed\dashboard_ready\validation_report_v2_32.csv
data\processed\dashboard_ready\validation_report_v2_impact.csv
data\processed\dashboard_ready\validation_report_entsoe_system_monitor.csv
```

Expected status for all validation reports:

```text
Failed: 0
```

## 15. Main dashboard sections

```text
Executive overview
Key findings
Country trends
Dimension analysis
Indicator comparison
Latvia deep dive
V2 impact
ENTSO-E system monitor
Methodology
Validation
Downloads
```

## 16. Excel export

The dashboard includes a full Excel export in the Downloads tab.

The Excel export includes:

```text
Overview
Latest complete year
Country trends
Dimension diagnostics
Indicator diagnostics
Latvia deep dive
V2 impact overall
V2 impact dimensions
ENTSO-E system metrics
ENTSO-E yearly prices
ENTSO-E yearly load
Methodology
Validation
```

## 17. Documentation files

Current documentation files:

```text
README.md
PROJECT_STATUS.md
VERSION.md
CHANGELOG.md
requirements.txt
.gitignore
```

## 18. Stable release checklist

The current release is considered stable when the following are true:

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
VERSION.md exists
CHANGELOG.md exists
requirements.txt exists
.gitignore exists
ZIP release exists
```

## 19. Known cautions

```text
Do not store the ENTSO-E API token in source code or documentation.
Do not recreate .venv if it already exists.
Do not refresh ENTSO-E load data only for Latvia.
Do not mix baseline 28 and full v2 32 model results without explicitly stating which model is used.
Treat 2020 and 2025 as partial-indicator years.
Treat Sweden as reference only, not as part of Baltic normalization.
```

## 20. Release conclusion

```text
The TRILEMMA v2 stable release is ready for local use.

The model, pipeline, validations, dashboard, ENTSO-E system monitor, Excel export and documentation are implemented.

In the latest complete year, 2024, Lithuania leads the Baltic TRILEMMA v2 ranking, Latvia ranks second, and Estonia ranks third.

The v2 ENTSO-E-based extension improves Latvia’s score and rank compared with the baseline 28-indicator model.
```
