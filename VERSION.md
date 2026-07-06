@'
# TRILEMMA Version Log

## v2.32 raw-audited dashboard-ready release

Release status: validated

### Main result

Latest complete year: 2024  
Countries included in final Baltic comparison: Estonia, Latvia, Lithuania  
Indicator framework: 32 indicators  
Baltic 2024 indicator coverage: 100%  
Dashboard validation: PASS  
Final smoke test: PASS  
Indicator audit consistency check: PASS  

### 2024 final dashboard result

| Rank | Country | Overall score |
|---:|---|---:|
| 1 | Lithuania | 62.806753 |
| 2 | Latvia | 53.367752 |
| 3 | Estonia | 45.219739 |

### Raw-audited indicator updates

The following indicators were rebuilt or verified using auditable raw-source pipelines:

- A2b_interconnection_capacity_to_demand  
  Source: ENTSO-E A31 day-ahead implicit agreed capacity and ENTSO-E A65 load  
  Method: annual p95 available import interconnection capacity divided by annual peak load  
  Stored as: ratio  

- A2c_storage_capacity_to_demand  
  Source: ENTSO-E A68 generation by type, ENTSO-E A65 load, and public storage asset register  
  Method: pumped hydro storage plus public BESS MW divided by annual peak load  
  Stored as: ratio  

- B1b_evs_per_public_charging_point  
  Source: EAFO graph CSV exports  
  Method: BEV+PHEV fleet divided by public AC+DC recharging points  

- A2e_peak_load_pressure  
  Source: ENTSO-E A65 load  
  Method: annual peak load divided by annual average load  

- A2f_grid_congestion_price_spread  
  Source: ENTSO-E A44 day-ahead prices  
  Method: annual average absolute price spread versus neighbouring bidding zones  

- A2g_demand_side_flexibility_gap  
  Source: ENTSO-E A44 prices and A65 load  
  Method: share of hours where load and price are both above the annual 75th percentile  

- B3e_energy_price_volatility  
  Source: ENTSO-E A44 day-ahead prices  
  Method: annual coefficient of variation of hourly day-ahead electricity prices  

### Validation artefacts

Release artefacts archived under:

data/outputs/release_v2_32_raw_audited/

Included files:

- latest_complete_year_summary_v2_32.csv
- country_year_summary_v2_32.csv
- validation_report_v2_32.csv
- indicator_audit_index.csv
- indicator_audit_index.xlsx
- indicator_audit_downloads.zip

### Audit package

Indicator audit package status: PASS

- Indicator index rows: 32
- Per-indicator Excel files: 32
- RAW helper rows: 0
- Non-OK raw rows: 0
- Audit consistency failures: 0

Each per-indicator Excel file includes:

- overview
- methodology
- calculation_values
- trilemma_scores
- raw_inventory
- dashboard_overall
- dimension_scores
- validation

### Notes

The release uses 2024 as the latest complete year.  
2025 data may exist for selected indicators, but it is not used as the final complete-year dashboard benchmark because not all indicators are available for the full 32-indicator framework.
'@ | Set-Content ".\VERSION.md" -Encoding UTF8