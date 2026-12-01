# Open-energy public-data expansion iteration 2

**Status:** Source expansion complete; database import was not run because the local API was unavailable at the final check.  
**Checked:** 2026-11-29  
**Scope:** Find and acquire a second set of real, license-cleared data for power siting, renewable project research, upstream screening, and supply context.

## Research question

Which public datasets add decision value beyond the first Canada-focused acquisition by supplying installed renewable assets, project approvals, current generator status, and operating-field context, while retaining explicit reuse terms and repeatable source keys?

## Baseline

Iteration 1 acquired 26 CSV/GeoJSON assets across eight workflow families. The repository already had EIA, EPA, LBNL, OpenEI, and USGS reference files. The source review identified gaps in Canadian installed wind assets and renewable approvals, U.S. monthly generator status, and a broader source-backed oil-and-gas field context. Texas RRC fixed-width inputs remain excluded because exact planned transformation/display rights and the 12-task plus 4-holdout pilot are unresolved.

## Selection and target workflows

| Source | Acquired output | Records | Workflow fit | Main limit |
|---|---|---:|---|---|
| Natural Resources Canada, Canadian Wind Turbine Database | [`canada/wind_turbines.geojson`](../../data/reference/canada/wind_turbines.geojson) | 7,841 | Existing installed wind-asset and site context for Canadian power/renewables screening | Not proposed projects or queue requests; identifiers do not match developer asset numbering; project capacity can differ from turbine sums. |
| Natural Resources Canada, 900A oil-and-gas field locations | [`canada/nrcan_900a_oil_gas_field_locations.geojson`](../../data/reference/canada/nrcan_900a_oil_gas_field_locations.geojson) | 275 | Named significant oil/gas operation points for prospect research | Points only, not field boundaries, wells, reserves, permits, or owner records. |
| Government of Alberta, Oil Production by Municipality | [`canada/alberta/oil_production_by_municipality.csv`](../../data/reference/canada/alberta/oil_production_by_municipality.csv) | 1,744 | Regional production activity and area-screening context | Annual municipal aggregation; catalog temporal coverage ends at 2021 while the linked CSV contains values through 2025. |
| Government of Ontario, Renewable Energy Approval Projects | [`canada/ontario/renewable_energy_projects_2025.csv`](../../data/reference/canada/ontario/renewable_energy_projects_2025.csv) | 226 | Approval/project status for renewables development research | 2025 snapshot, no coordinates or interconnection status. Proponent name and website were omitted from the tracked extract. |
| U.S. Energy Information Administration, EIA-860M October 2026 | [`us/eia860m_2026_october_texas_generators.csv`](../../data/reference/us/eia860m_2026_october_texas_generators.csv) | 3,733 | Texas generator status, proposed capacity, retirement and power-site context | Preliminary monthly estimates that EIA may revise; not a capacity commitment, queue, transmission study, or wholesale market feed. |
| USGS, U.S. Wind Turbine Database v9.1 | [`usgs/uswtdb_scurry_county_tx.geojson`](../../data/reference/usgs/uswtdb_scurry_county_tx.geojson) | 685 | Installed turbine and project context for Texas wind-siting workflows | Scurry County subset only; not statewide or proposed-project coverage. USGS requests USGS/ACP/LBNL attribution. |

## Decision rule and budget

Acquire an asset only when an official catalog/service identifies the publisher and reusable terms, the source can be fetched without a paid account, and its schema maps to a named OpenEnergy task. Use a bounded geographic or temporal extract when the source is large. Public download access alone is insufficient. Do not infer project approvals, land control, title, reserves, current production, or engineering suitability from records that do not publish those facts.

The repository-wide tracked-data ceiling is 50 MiB (52,428,800 bytes), including sidecar manifests. The source cache remains Git-ignored. The full shared reference tree after both expansions is 51,885,964 bytes (49.49 MiB), leaving 542,836 bytes below the configured ceiling. No further large artifact should be added without reducing or compressing an existing tracked dataset or revising the budget with measured evidence.

## Implementation and evidence

`scripts/acquire_open_energy_reference_data.py` rechecks Government of Canada CKAN licence titles and source resource URLs, downloads/cache source responses, generates UTF-8 CSV or EPSG:4326 GeoJSON, adds a unique `source_key`, and writes an individual SHA-256 manifest. `requirements-data.txt` provides the optional `openpyxl` dependency used to extract EIA-860M. The source keys preserve per-file uniqueness without relying on a non-unique label such as Alberta's agreement `BusinessKey`.

The complete data extraction was performed in two bounded passes so all outputs stayed under the 50 MiB limit:

- Iteration 1: eight original data families and 26 tracked outputs.
- Iteration 2: six new families and six tracked outputs.
- Combined Registry parser audit: 32 output files, 219,364 rows, zero missing source keys, zero parse rejects, and zero duplicate source keys.
- All 32 sidecars carry the exact Registry entity type, source-key field, and optional display-name field. The BC well-application sample is marked with a rights discrepancy and must stay out of Registry import pending source-term resolution.
- No database import was run. The app API at `127.0.0.1:8000` refused the connection during the final check; this records current availability only and does not change the offline parser result.

This evidence establishes file acquisition, source provenance, and Registry parse compatibility. It does not establish that the app UI renders Registry geometries, that workflows resolve these files as live inputs, or that a human analyst receives value from them.

## Next integration order

1. Import the documented-license assets through Data Registry after the local API is available, using the per-file import configuration in each manifest and [`open-data-import-guide.md`](../research/open-data-import-guide.md). Hold the BC well-application file until its rights wording is resolved.
2. Connect CER production series to forecast backtesting only after choosing matching units, geography, and time periods; keep them as regional observations.
3. Connect Canadian and Texas wind assets, Ontario approval records, EIA-860M status, and LBNL queue snapshots to a source-backed project view with visible temporal and geographic gaps.
4. Research USGS Energy Geochemistry and produced-water releases, Gulf Coast wells/logs, NRCan CanVec and groundwater, CIRNAC rights, and BSEE offshore production as the next candidates. Preserve sample/table joins, individual license status, and row-level source citations.
5. Continue to keep RRC fixed-width records out until a source-specific rights basis covers the planned transformations and exports.

This iteration adds reusable public reference data; it does not close the RRC rights/join gate, 12+4 human pilot, hosted CI, or independent QA gates, and it does not claim Enverus product parity.

## Official source links

- [Canadian Wind Turbine Database](https://open.canada.ca/data/en/dataset/79fdad93-9025-49ad-ba16-c26d718cc070)
- [NRCan 900A oil-and-gas field locations](https://open.canada.ca/data/en/dataset/000183ed-8864-42f0-ae43-c4313a860720)
- [Alberta oil production by municipality](https://open.canada.ca/data/en/dataset/12f0f376-4289-4d4e-b30a-f48a91927128)
- [Ontario Renewable Energy Approval Projects](https://open.canada.ca/data/en/dataset/9d3cf9bc-4aad-4177-9698-95f79349b551)
- [EIA-860M monthly generator inventory](https://www.eia.gov/electricity/data/eia860m/)
- [EIA copyright and reuse](https://www.eia.gov/about/copyrights_reuse.php)
- [USGS U.S. Wind Turbine Database v9.1](https://www.usgs.gov/data/united-states-wind-turbine-database-ver-91-september-2026)
- [USWTDB current data, license and attribution](https://energy.usgs.gov/uswtdb/)
