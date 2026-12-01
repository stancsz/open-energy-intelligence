# Iteration 11 evidence index

**Plan revision:** SHA-256 `4451e153c1ec5d5484f136cb157bb8fcc8bbdae360f1b39b1a8e23d0dd6acb9d`  
**Checked:** 2026-11-30 UTC  
**Scope:** The locally accepted EIA South Central weekly gas-storage increment only. This index does not close master-plan gates 76/77.

## Scenario and source

The [iteration 11 plan](../plans/open-data-expansion-iteration-11.md) records the broader source scan and product fit in its [candidate decision table](../plans/open-data-expansion-iteration-11.md#scenario-fit-scan-and-candidate-decision). It compared ten official candidates across upstream supply, midstream, gas markets, weather, transactions, infrastructure and subsurface research. The scan selected weekly EIA stocks to complement our Texas EIA-191 field-capacity records and existing gas-price history. EIA Texas marketed-gas and crude-oil series were already in the Registry, so iteration 11 did not duplicate those imports.

The selected source is EIA's [weekly working-gas table](https://www.eia.gov/dnav/ng/ng_stor_wkly_s1_w.htm) and three official history workbooks:

| Component | Workbook Sourcekey / Registry `series_id` | Weekly-history page code | XLS file | XLS SHA-256 | Data cells |
|---|---|---|---|---|---|
| Total | `NW2_EPG0_SWO_R33_BCF` | `NW2_EPG0_SWO_R33_BCFW` | `nw2_epg0_swo_r33_bcfw.xls` | `12b6f74bf76594ce670069773c9a189206fdb12e2751127e715389c648b2a2eb` | `Data 1!A4:B885` |
| Salt | `NW2_EPG0_SSO_R33_BCF` | `NW2_EPG0_SSO_R33_BCFW` | `nw2_epg0_sso_r33_bcfw.xls` | `db653e5af0240acdbcd08ae7f89189f71e930b9d98a4369d57832e4d65f13e00` | `Data 1!A4:B885` |
| Nonsalt | `NW2_EPG0_SNO_R33_BCF` | `NW2_EPG0_SNO_R33_BCFW` | `nw2_epg0_sno_r33_bcfw.xls` | `29c893becd3cdf65bf2956d03f950951d11f36a7028178daea1c0cd7eef6607a` | `Data 1!A4:B885` |

The workbook's exact Sourcekey omits the terminal `W` present in the history URL code. The acquisition script preserves these as separate fields. The [official EIA reuse policy](https://www.eia.gov/about/copyrights_reuse.php) permits reuse/distribution of EIA website data with source and publication-date acknowledgement; protected third-party material and EIA marks are excluded. The workbook release date is **2026-11-25**; its latest observation is **2026-11-20**; files were checked from the official EIA source cache on **2026-11-30**.

## Extraction and reconciliation

- Reproduction entry point: [`acquire_eia_weekly_storage_data.py`](../../scripts/acquire_eia_weekly_storage_data.py), SHA-256 `6872231f7a6560985bca1bd64655f899da64a08560910b43f14be67480b3f643`.
- Normalized output: ignored local file `data/reference/downloads/eia_south_central_weekly_working_gas.csv`, **2,646 rows**, **1,631,164 bytes**, SHA-256 `a140882cd9c5fed454c14f8fed9dac422875b8858636e980a85bc687b088b013`.
- Manifest: ignored local file `data/reference/downloads/eia_south_central_weekly_working_gas.manifest.json`, SHA-256 `2acd644f0663030ed0b6a4ab0aca7b496dc2be898ee5cfca3303dc9ffd0f4691`.
- Row reconciliation: `data/reference/downloads/eia_south_central_weekly_storage_reconciliation.json`, SHA-256 `c481a04ae03642e4c93f942070a3549da721d8405e7ec6bc882ca3512c057830`; `source_output_matches_every_row=true`, `source_period_keys_equal_all_series=true`, and 2,646 source/output rows reconcile by date, value, workbook row and cell.

Each series has **882** weekly numeric observations from **2010-01-01** through **2026-11-20**, all in **Bcf**. Each has zero dated blanks, duplicate dates or unobserved weekly intervals. First and last values/cells are total 985.0 / 1,256.0, salt 159.0 / 332.0 and nonsalt 826.0 / 924.0; each pair maps to `Data 1!A4:B4` and `Data 1!A885:B885` respectively. The values are regional sample-based estimates; EIA says level changes can include reclassification. The selected files do not contain the sampling-variability series.

## Registry import and readback

- Preflight: [local log](../../data/reference/downloads/iteration11_registry_preflight.log), SHA-256 `3363ff7a9790d4e6826627d3366d2e959ccf5d978556345c270afd2402c8d6d9`. Its line 47 marks the new 2,646-row CSV `READY`; line 73 confirms the preview-only completion state.
- Apply: [local log](../../data/reference/downloads/iteration11_registry_import.log), SHA-256 `f2818d298f17ff6e7d57629d5d369ac7b23b2eed18d2a8851f32a29268e3cdaf`. Lines 73–74 show the new 2,646-row import and `datasets=69 newly_imported=1 accepted_rows=381057 rejected_rows=0`.
- Registry dataset: `f223d72b-a1a8-4305-a356-4d27279da899`; type `energy_market_observation`; rights state `documented`; output SHA matches the normalized CSV. Per-row records retain `source_release_date=2026-11-25` and `latest_data_for=2026-11-20`; dataset-level `data_as_of` is null, so the dated source fields remain on each observation.
- Exact-field API readback: [`iteration11_registry_readback_paginated.json`](../../data/reference/downloads/iteration11_registry_readback_paginated.json), SHA-256 `4bc575f6632a65904272a550608b337e942bb4ab2a3a2588696c5a2aa9a24bb2`. Each exact `series_id` used **four API pages of at most 250 rows** (250/250/250/132), yielding 882 unique source keys. Every row matches source key, series fields, period, value/unit, workbook row/cell, file hash, release/latest dates, source URL, terms and dataset hash. Live Registry totals were **69 datasets / 381,057 records**.
- The current ledger is [`public-data-import-results.csv`](public-data-import-results.csv), SHA-256 `13e9d7f150b8014ec30f78603db4c61a7eca5e39bfb890c7ebbe7f61ffdc8fe4`; its row for the EIA dataset records the Registry ID, 2,646 rows, rights state and output hash.

## Visible Registry searches

The Registry Desk's three [source-specific chip definitions](../../web/src/RegistryDesk.tsx) use exact workbook Sourcekeys. Browser CDP clicked each chip; the page showed the selected filter, matching first row and **882** total. The UI renders 250 result rows at a time and indicates the remaining rows are available by narrowing/searching; the separate API readback retrieved and compared all 882.

| Visible search | Filter value and first source key | Screenshot |
|---|---|---|
| South Central gas storage | `NW2_EPG0_SWO_R33_BCF`; `EIA:NW2_EPG0_SWO_R33_BCF:2010-01-01`; count 882 | ![Registry search for South Central total gas storage](../assets/iteration-11-total-search.jpg) |
| South Central salt storage | `NW2_EPG0_SSO_R33_BCF`; `EIA:NW2_EPG0_SSO_R33_BCF:2010-01-01`; count 882 | ![Registry search for South Central salt storage](../assets/iteration-11-salt-search.jpg) |
| South Central nonsalt storage | `NW2_EPG0_SNO_R33_BCF`; `EIA:NW2_EPG0_SNO_R33_BCF:2010-01-01`; count 882 | ![Registry search for South Central nonsalt storage](../assets/iteration-11-nonsalt-search.jpg) |

The browser's visible DOM readback (filter, count, first row and screenshot hash for all three searches) is stored in [`iteration-11-search-readback.json`](../assets/iteration-11-search-readback.json), SHA-256 `712643617b6c991046133a76d6d16210d46a3fddeddb1a690370e6cfb1742de8`.

## Scope boundary

This dataset improves regional gas-market context alongside field-level capacity and price sources. It is not a Texas state inventory, field/facility allocation, site-specific supply, measured injection/withdrawal, capacity, deliverability, asset value or forecast. Do not sum total with salt/nonsalt components. It does not establish Enverus product parity or close any full-plan gate; RRC source-specific rights, the matched human pilot, hosted current-tree CI and independent acceptance remain open.
