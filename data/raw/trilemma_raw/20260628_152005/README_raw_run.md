# TRILEMMA raw data run

Run timestamp: `20260628_152005`
Years requested: `2020`–`2025`
Countries: Latvia, Estonia, Lithuania; Sweden as reference.

Main files:

- `_manifest.csv` — every request/file saved, with URL, params, status code and SHA-256.
- `_errors.csv` — skipped or failed requests.
- `_indicator_source_map.csv` — which raw group belongs to each TRILEMMA indicator.
- `manual_public/manual_public_template.csv` — manual input template for non-API indicators.

This folder is raw/audit material. Do not edit files in place. If an API source changes, run the fetcher again and compare manifests.
