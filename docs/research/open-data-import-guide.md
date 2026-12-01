# Open energy data import guide

**Checked:** 2026-11-30 UTC  
**Scope:** 69 documented-rights CSV/GeoJSON snapshots imported as separate Registry datasets, covering 381,057 rows. EIA-191 and weekly gas storage, EIA STEO, EIA-923/930, LBNL queue, NLR ATB, USGS Produced Waters, EIA-861 and USGS critical-mineral extracts regenerate into the ignored download cache. The BCER well-application artifact is held out because its reuse terms conflict.  
**State:** Local API import and readback complete; all rows accepted, zero rejected.

## Import contract

Family manifests contain a `registry_import` object with the exact `entity_type`, `source_key_field`, and `name_field`; six older public datasets use the explicit mappings in [`import_public_reference_data.py`](../../scripts/import_public_reference_data.py). Most keys are derived from each manifest's ordered `key_fields`; the two EIA project trackers and LNG file use row-number keys scoped to their hash-pinned snapshot because the sheets do not provide stable record identifiers. The original source columns and geometry remain in each record. Each file is a separate dataset import so its source and rights metadata stay clear.

| Source family | Files | Registry entity type and display field |
|---|---|---|
| CER formation tops | [`formation_tops.csv`](../../data/reference/canada/cer/formation_tops.csv) | `formation_top`; `Geological Name` |
| CER provincial oil and gas series | [`estimated_crude_oil_by_province.csv`](../../data/reference/canada/cer/estimated_crude_oil_by_province.csv), [`marketable_natural_gas_by_province.csv`](../../data/reference/canada/cer/marketable_natural_gas_by_province.csv) | `production_series_observation`; `Region` or `Province`, as specified by the file manifest |
| CER pipeline systems | [`trans_mountain_throughput_and_capacity.csv`](../../data/reference/canada/cer/trans_mountain_throughput_and_capacity.csv), [`enbridge_mainline_throughput_and_capacity.csv`](../../data/reference/canada/cer/enbridge_mainline_throughput_and_capacity.csv), [`pipeline_attributes.csv`](../../data/reference/canada/cer/pipeline_attributes.csv) | `pipeline_flow_observation` / `Pipeline` for throughput; `pipeline` / `Pipeline name` for attributes |
| BC active tenure | The 16 tables in [`canada/bc/active_tenure/`](../../data/reference/canada/bc/active_tenure/) | The manifests distinguish title, owner-interest, title-well, tract-location, tract-right, condition, project, unit-agreement and lookup entities. Check each sidecar for its display field; all use `source_key`. |
| BC well applications | [`well_surface_hole_applications.geojson`](../../data/reference/canada/bc/well_surface_hole_applications.geojson) | `well_application`; `APPLICATION_NUMBER`. **Hold out of import** until the source-page restriction note is reconciled with the open catalogue and BCER licence. |
| BC dormant wells | [`dormant_wells_fort_st_john_sample.geojson`](../../data/reference/canada/bc/dormant_wells_fort_st_john_sample.geojson) | `dormant_well`; `FIELD_NAME`. `WA_NUM` is the configured source key. Operator and well-name fields are excluded under the licence's personal-information boundary. |
| BC permitted pipeline segments | [`pipeline_segments_fort_st_john_sample.geojson`](../../data/reference/canada/bc/pipeline_segments_fort_st_john_sample.geojson) | `pipeline_segment`; `PROJECT_NUMBER`. The source `OBJECTID` generates the sample-unique key. Proponent and legacy file-number fields are excluded. |
| Ontario petroleum wells | [`petroleum_wells_sarnia_sample.geojson`](../../data/reference/canada/ontario/petroleum_wells_sarnia_sample.geojson) | `petroleum_well`; no display field selected |
| Alberta tenure sample | [`petroleum_natural_gas_agreements_fox_creek_sample.geojson`](../../data/reference/canada/alberta/petroleum_natural_gas_agreements_fox_creek_sample.geojson) | `petroleum_agreement_feature`; `BusinessKey` (display only; it repeats and is not the source key) |
| NRCan oil and gas fields | [`nrcan_900a_oil_gas_field_locations.geojson`](../../data/reference/canada/nrcan_900a_oil_gas_field_locations.geojson) | `oil_gas_field`; `operation_en` |
| Canadian wind turbines | [`wind_turbines.geojson`](../../data/reference/canada/wind_turbines.geojson) | `wind_turbine`; `Turbine_Identifier` |
| Alberta municipal oil production | [`oil_production_by_municipality.csv`](../../data/reference/canada/alberta/oil_production_by_municipality.csv) | `municipal_oil_production_observation`; `CSD` |
| Ontario renewable approvals | [`renewable_energy_projects_2025.csv`](../../data/reference/canada/ontario/renewable_energy_projects_2025.csv) | `renewable_energy_approval_project`; `Project name` |
| Statistics Canada power capacity | [`installed_plants_annual_capacity_25-10-0022.csv`](../../data/reference/canada/power/installed_plants_annual_capacity_25-10-0022.csv) | `power_capacity_observation`; `GEO` |
| EIA monthly generators | [`eia860m_2026_october_texas_generators.csv`](../../data/reference/us/eia860m_2026_october_texas_generators.csv) | `power_generator`; `Plant Name` |
| EIA liquids pipeline tracker | [`eia_liquids_pipeline_projects_texas_active_october_2026.csv`](../../data/reference/us/eia_liquids_pipeline_projects_texas_active_october_2026.csv) | `liquid_pipeline_project`; source `ID` mapped to `source_key`; `Project Name` |
| EIA natural gas pipeline tracker | [`eia_natural_gas_pipeline_projects_texas_october_2026.csv`](../../data/reference/us/eia_natural_gas_pipeline_projects_texas_october_2026.csv) | `natural_gas_pipeline_project`; hash-pinned source worksheet row key; `Project Name` |
| EIA LNG liquefaction capacity | [`eia_lng_liquefaction_capacity_texas_2026_q3.csv`](../../data/reference/us/eia_lng_liquefaction_capacity_texas_2026_q3.csv) | `lng_project_capacity_record`; sheet/row snapshot key; `project_name` |
| EIA-191 annual field capacity | Generated `downloads/eia_natural_gas_storage_field_capacity_texas_2024.csv` | `gas_storage_field_capacity`; RP7 year/record-ID key; `field_name` |
| EIA-191 monthly field capacity/status | Generated `downloads/eia_natural_gas_storage_field_capacity_texas_2026_monthly_jan-aug.csv` | `gas_storage_field_capacity_observation`; RP8 year/month/record-ID key; `field_name` |
| EIA South Central weekly working-gas inventory | Generated `downloads/eia_south_central_weekly_working_gas.csv` | `energy_market_observation`; exact workbook Sourcekey + published date; `series_name` |
| EIA STEO tight-oil production by play | Generated `downloads/eia_tight_oil_production_by_play_jan-2009-oct-2026_steo_2026-11.csv` | `play_production_observation`; EIA series ID/report-month key; `play_name` |
| USGS wind turbines | [`uswtdb_scurry_county_tx.geojson`](../../data/reference/usgs/uswtdb_scurry_county_tx.geojson) | `wind_turbine`; `p_name` |

## Rights fields for Data Registry

- For CER, Statistics Canada, BC tenure, BCER dormant wells and permitted pipeline segments, Ontario petroleum wells, Alberta agreements, NRCan 900A, Canadian wind, Alberta oil production and Ontario renewable approvals, use `rights_state=documented` and keep the licence name plus required attribution in `terms_label`.
- For EIA-860M, use `rights_state=documented`; `terms_label` should say U.S. government public-domain data and include the EIA publication/date attribution.
- For the EIA liquid/natural-gas pipeline project trackers and LNG capacity file, use `rights_state=documented`; retain the EIA publication vintage in the dataset name and `terms_label`, and attribute the U.S. Energy Information Administration. EIA's reuse policy covers its government data but excludes protected third-party material and EIA marks.
- For EIA-191 annual RP7/monthly RP8 field-level storage snapshots, use `rights_state=documented`, cite the EIA-191 report year/month, and attribute EIA. The monthly capacity table is not injection/withdrawal or inventory data; all EIA fields in these extracts have no mapped coordinates.
- For EIA South Central weekly storage, retain each workbook's exact Sourcekey as `series_id`, the weekly URL code separately, the report date, Bcf unit, workbook/source row and cell, release date and source hash. These are sample-based regional working-gas estimates; do not sum total with salt and nonsalt, assign them to a field/facility, infer injections/withdrawals from levels, or treat them as deliverability or forecasts. Attribute EIA and the 2026-11-25 release.
- For EIA STEO tight-oil play estimates, use `rights_state=documented`, attribute EIA and retain the exact monthly report vintage and source hash. Values are million barrels per day; rows are broad play estimates from state administrative data and must not be represented as well-level production or Texas-only volumes.
- For USWTDB, use `rights_state=documented` and include the USGS/ACP/LBNL acknowledgment requested by USGS.
- Do not import BC well-surface applications while the source restriction conflict remains. The parser metadata is for format readiness and does not settle reuse terms.
- Use the official catalog landing page as `source_url`, not a URL containing a query token. The file sidecar has direct resource URL, catalogue record, and output SHA-256.
- `data_as_of` is optional. Use a defensible date from the sidecar/source when one is published; otherwise leave it blank and retain the source-vintage note in the dataset description.

The `documented` value records an identified public-domain or open-government licence in the manifest; the Registry does not grant data rights. Imported GeoJSON geometry is stored as source evidence and is not automatically added to the field map.

## Reproducible preflight and import

The importer validates output hashes and manifest row counts, source URL safety, terms, row parsing, required keys and duplicate keys before making any API request. Its default mode is preview-only. The explicit `--apply` switch imports only assets with documented reuse terms; an existing dataset with a different hash causes a stop rather than an overwrite. Re-running it skips datasets whose names and hashes already match.

```powershell
python scripts/import_public_reference_data.py
python scripts/import_public_reference_data.py --apply
```

To regenerate the Texas EIA-191 capacity snapshots from the official EIA respondent query endpoint before preflight:

```powershell
python scripts/acquire_eia_storage_field_data.py
python scripts/import_public_reference_data.py --apply
```

The acquisition script stores response JSON and generated CSV/manifests in ignored `data/reference/downloads/`. This preserves the 50 MiB tracked-data cap; it still hashes and validates each generated snapshot before Registry import.

To refresh and rebuild the South Central weekly storage series before preflight:

```powershell
python scripts/acquire_eia_weekly_storage_data.py --refresh --force
python scripts/import_public_reference_data.py
python scripts/import_public_reference_data.py --apply
```

This writes the three official XLS files, normalized long CSV, manifest, blank-value and unobserved-interval ledgers, and source/output reconciliation artifact under ignored `data/reference/downloads/`. Each workbook Sourcekey remains a distinct `series_id`; the weekly history URL code is separate because it has a trailing `W`. The exact API and visible-chip results are recorded in [iteration 11](../plans/open-data-expansion-iteration-11.md).

To recreate the latest EIA STEO tight-oil-by-play extract and import all cache-backed EIA reference outputs:

```powershell
python scripts/acquire_eia_tight_oil_play_data.py
python scripts/import_public_reference_data.py --apply
```

The local API is reachable via the web proxy at `http://127.0.0.1:4173`; port 8000 is only inside the Compose network. The BCER well-application file is intentionally reported as held and not sent to the Registry. Current dataset IDs, counts and hashes are in [`public-data-import-results.csv`](public-data-import-results.csv). Registry text search supports substring discovery; `attribute_field` plus `attribute_value` performs case-insensitive exact field equality, which is useful for reproducible filters such as `county=Harris` or `respondent=ERCO`.

## Multipart API example

This is an example for importing the NRCan wind dataset when the local API is running. Copy the other field values from the artifact's `.manifest.json` sidecar.

```powershell
curl.exe -X POST http://127.0.0.1:4173/api/v1/registry/import `
  -F "file=@data/reference/canada/wind_turbines.geojson" `
  -F "name=Canadian Wind Turbine Database" `
  -F "entity_type=wind_turbine" `
  -F "source_key_field=source_key" `
  -F "name_field=Turbine_Identifier" `
  -F "source_url=https://open.canada.ca/data/en/dataset/79fdad93-9025-49ad-ba16-c26d718cc070" `
  -F "rights_state=documented" `
  -F "terms_label=Open Government Licence - Canada; attribute Natural Resources Canada"
```

The example is illustrative; the reproducible importer above is the verified path. Through the local API, 69 datasets containing 381,057 rows were registered with zero rejections. An independent dataset-list readback returned the same 69 hashes and row counts. Iteration 11 exact-field live queries returned 882 records for each South Central total, salt and nonsalt weekly inventory series, and the visible Registry Desk chips returned the matching source key and count. Earlier live scenario queries returned 3 exact Harris County utility rows, 138 reported ERCOT utility-role rows, 8,760 ERCOT hourly demand observations, 1,632 Texas PV-generation rows and 30 Utility PV ATB capacity-factor rows, among others. One additional BCER well-application artifact remains excluded pending source-term reconciliation.
