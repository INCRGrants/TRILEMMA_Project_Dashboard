# TRILEMMA v2 Changelog

## TRILEMMA_v2_stable_2026_06_26

### Status

Stable local working release.

The release includes the full TRILEMMA v2 model, calculation pipeline, validation layer, Streamlit dashboard, ENTSO-E system monitor, Excel export and project documentation.

Latest confirmed state:

```text
TRILEMMA v2 calculation pipeline completed successfully
```

Expected validation status:

```text
Failed: 0
```

---

## Added

### Core model

* Added TRILEMMA v2 32-indicator scoring model.
* Added Baltic comparison for Latvia, Estonia and Lithuania.
* Added Sweden as reference country only.
* Added complete-year and partial-year status logic.
* Added latest complete year logic.
* Set 2024 as the latest complete Baltic interpretation year.
* Marked 2020 and 2025 as partial-indicator years.

### Indicator model extension

* Added baseline 28-indicator model vs full v2 32-indicator model comparison.
* Added four ENTSO-E-based v2 extension indicators:

```text
A2e_peak_load_pressure
A2f_grid_congestion_price_spread
A2g_demand_side_flexibility_gap
B3e_energy_price_volatility
```

### V2 impact analysis

* Added V2 extension impact calculation.
* Added V2 extension impact dashboard-ready outputs.
* Added V2 extension impact validation.

Main V2 impact files:

```text
v2_extension_impact_overall.csv
v2_extension_impact_dimensions.csv
v2_extension_impact_latest_complete_year.csv
validation_report_v2_impact.csv
```

### ENTSO-E system monitor

* Added ENTSO-E day-ahead electricity price processing.
* Added ENTSO-E actual total load processing.
* Added daily, monthly and yearly ENTSO-E aggregations.
* Added ENTSO-E system metrics table.
* Added load duration curve table.
* Added ENTSO-E system monitor validation.

Main ENTSO-E monitor files:

```text
entsoe_price_daily.csv
entsoe_price_monthly.csv
entsoe_price_yearly.csv
entsoe_load_daily.csv
entsoe_load_monthly.csv
entsoe_load_yearly.csv
entsoe_system_metrics_yearly.csv
entsoe_load_duration_curve.csv
validation_report_entsoe_system_monitor.csv
```

### Dashboard

* Added Streamlit dashboard.
* Added Executive overview tab.
* Added Key findings tab.
* Added Country trends tab.
* Added Dimension analysis tab.
* Added Indicator comparison tab.
* Added Latvia deep dive tab.
* Added V2 impact tab.
* Added ENTSO-E system monitor tab.
* Added Methodology tab.
* Added Validation tab.
* Added Downloads tab.
* Added full Excel export from dashboard.

### Documentation

* Added README.md.
* Added PROJECT_STATUS.md.
* Added VERSION.md.
* Added CHANGELOG.md.
* Added requirements.txt.
* Added .gitignore.
* Added stable release ZIP package workflow.

---

## Fixed

### Dashboard fixes

* Fixed missing `tab_downloads` reference.
* Fixed dashboard tab registration after adding V2 impact and ENTSO-E monitor sections.
* Fixed missing V2 impact dataframe loading.
* Fixed methodology and validation tab structure.
* Fixed dashboard downloads section.
* Fixed Excel export integration.

### Validation fixes

* Fixed `validate_dashboard_ready_v2_tables.py`, which had accidentally contained V2 impact validator logic.
* Restored dashboard-ready validation report output to:

```text
validation_report_v2_32.csv
```

* Fixed Sweden reference validation to match actual lowercase column schema:

```text
latvia_value
estonia_value
lithuania_value
sweden_value
sweden_status
sweden_reference_available
```

### ENTSO-E fixes

* Fixed ENTSO-E year filtering to remove 2026 spillover from standardized price data.
* Fixed ENTSO-E monitor table builder to filter both price and load data to 2020–2025.
* Fixed ENTSO-E load coverage issue by requiring all three Baltic countries for load data:

```text
--load-countries LV EE LT
```

* Fixed ENTSO-E validation expectations for yearly, monthly, daily and load-duration outputs.

### Pipeline fixes

* Integrated V2 extension impact calculation into master pipeline.
* Integrated V2 extension impact validation into master pipeline.
* Integrated ENTSO-E system monitor table generation into master pipeline.
* Integrated ENTSO-E system monitor validation into master pipeline.
* Integrated dashboard-ready validation into master pipeline.

---

## Confirmed outputs

### Scoring outputs

Generated under:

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

### Dashboard-ready outputs

Generated under:

```text
data\processed\dashboard_ready\
```

Main files:

```text
country_year_summary_v2_32.csv
latest_complete_year_summary_v2_32.csv
indicator_dashboard_v2_32.csv
dimension_dashboard_v2_32.csv
baltic_vs_sweden_reference_v2_32.csv
methodology_indicator_reference_v2_32.csv
```

### Validation reports

Main validation reports:

```text
validation_report_v2_32.csv
validation_report_v2_impact.csv
validation_report_entsoe_system_monitor.csv
```

Expected result:

```text
Failed: 0
```

---

## Confirmed 2024 results

Latest complete year:

```text
2024
```

Overall TRILEMMA v2 results:

```text
Lithuania: 64.42 points, rank 1
Latvia:    53.39 points, rank 2
Estonia:   46.09 points, rank 3
```

Baltic average:

```text
54.63 points
```

Latvia’s 2024 position:

```text
Latvia ranks 2nd among Latvia, Estonia and Lithuania.
Latvia is 1.25 points below the Baltic average.
Latvia is 11.04 points below Lithuania, the Baltic leader.
```

---

## Confirmed V2 extension impact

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
The four ENTSO-E-based v2 indicators improve Latvia’s score and ranking compared with the baseline 28-indicator model.
```

---

## Confirmed ENTSO-E monitor status

Required ENTSO-E source coverage:

```text
Price countries: Latvia, Estonia, Lithuania
Load countries:  Latvia, Estonia, Lithuania
Years:           2020–2025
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

Required ENTSO-E refresh command:

```powershell
python tools\fetch_entsoe_v2_data.py --start-year 2020 --end-year 2025 --price-countries LV EE LT --load-countries LV EE LT
```

---

## Known cautions

* Do not refresh ENTSO-E load data only for Latvia.
* Do not run ENTSO-E refresh without:

```text
--load-countries LV EE LT
```

* Do not store the ENTSO-E API token in source code, README files, documentation or repository files.
* Do not recreate `.venv` if it already exists.
* Treat 2020 and 2025 as partial-indicator years.
* Treat Sweden as reference only, not as part of Baltic normalization.
* Do not mix baseline 28 and full v2 32 model results without explicitly stating which model is used.
* Rank changes should be interpreted carefully because the primary benchmark contains only three countries.

---

## Main commands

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

---

## Stable release checklist

The release is considered stable when the following are true:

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

---

## Optional future improvements

The following improvements are optional and not required for this stable version:

1. Add automated final smoke test script.
2. Add charts to Excel export.
3. Add PDF report export.
4. Add project version number in dashboard sidebar.
5. Add Git tag for stable release.
6. Add automated data freshness check.
7. Add more detailed Sweden reference diagnostics.
8. Add scenario comparison for alternative indicator weights.
9. Add automated report text generation.
10. Add deployment instructions for Streamlit Cloud or internal server.

---

## Release conclusion

The TRILEMMA v2 stable release is ready for local use.

The model, pipeline, validations, dashboard, ENTSO-E system monitor, Excel export and documentation are implemented.

In the latest complete year, 2024, Lithuania leads the Baltic TRILEMMA v2 ranking, Latvia ranks second, and Estonia ranks third.

The v2 ENTSO-E-based extension improves Latvia’s score and rank compared with the baseline 28-indicator model.
