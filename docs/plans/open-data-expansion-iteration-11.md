# Application-focused open-data expansion — iteration 11

**Checked:** 2026-11-30 UTC  
**Status:** Acquisition, importer preflight, live import/readback and all three visible search chips are verified for this bounded increment; full-plan acceptance remains open.  
**Scope:** One Registry dataset with three EIA weekly natural-gas storage series: South Central total working gas, salt-cavern working gas, and nonsalt working gas.

## Decision and research question

Continue the open-data work with market-operational context that complements the project's field-level Texas gas-storage capacity snapshots. The selected product is the EIA's weekly South Central working-gas inventory series, split into total, salt, and nonsalt. Use it to support a bounded regional gas-market context search beside the existing EIA-191 asset-capacity records, WTI/Henry Hub price history, and deterministic Midstream Netback workflow.

**Research question:** Can the published South Central weekly stocks be acquired and imported as a reproducible, rights-documented, three-series context dataset without implying that a regional survey estimate is a Texas field inventory, a measured injection/withdrawal, or a deliverability forecast?

This is an acquisition and data-contract check, not a forecast-accuracy study or an Enverus-equivalence claim. The choice is based on an observed gap: the Registry already has Texas EIA-191 field capacity/status records, but those records do not provide actual inventory time series; the 2025 Registry baseline also has Henry Hub daily spot prices, not gas-in-storage measures. Weekly stocks add a distinct, directly relevant market variable.

## Baseline and R&D decision rule

- **Prior-work baseline:** Iteration 10 imported three EIA scenario datasets (ERCOT EIA-930 `DF`/`NG`/`TI`, daily Cushing WTI, daily Henry Hub). Its live baseline is **68 documented-rights datasets / 378,411 Registry records**. The project has 16 deterministic workflows, including Midstream Netback, Production Forecast and Asset Valuation Scenarios.
- **Storage baseline:** EIA-191 has 38 Texas annual field/reservoir capacity records (2024) and 312 monthly Texas field-capacity/status records (Jan–Aug 2026); neither table is an inventory or injection/withdrawal history. The new weekly series are regional context and must not be joined to a named facility.
- **Prediction:** At most one new Registry dataset will be added. Its three series will retain source IDs and units, with zero invented periods, zero unresolved duplicate date keys, and exact source/output row and digest reconciliation. An exact-field Registry query will find each series; one searchable scenario starter will expose the regional inventory without converting it to an asset-level claim.
- **Decision threshold:** Acquire/import only if all three source IDs and workbook headings match the EIA series, terms and source lineage are recorded, every valid source date/value is reconciled, blank/missing observations are accounted for separately, duplicate keys are zero, import rejects are zero, and live API/UI readbacks retain the official period, region, value, unit and source evidence. Otherwise defer the failing series and record why; do not publish partial counts as complete.
- **Budget:** One Registry dataset / three series; three official XLS workbooks, each capped at 5 MiB; generated outputs together capped at 10 MiB. Keep source, output and check files in the ignored `data/reference/downloads/` cache, leaving the 50 MiB tracked-data cap unchanged. Do not add another large dependency; `xlrd` is already installed and pinned by `requirements-data.txt` from iteration 10.
- **Evidence boundary:** This iteration cannot close Texas RRC rights, an actual well-to-permit join, the 12 matched human tasks/four holdouts, hosted current-tree CI, or independent acceptance (full-plan gates 76/77). It does not establish site-specific supply, capacity, access, asset value, price forecasts, or Enverus parity.

## Scenario-fit scan and candidate decision

The following sources were rechecked on 2026-11-30 against their official data pages. A public URL is not treated as a general right to redistribute data; EIA's dated attribution/reuse terms apply to the selected EIA publications, while each other source retains its own rights gate.

| Candidate | Product scenario supported | Evidence and fit | Decision for this increment |
|---|---|---|---|
| EIA Weekly Working Gas in Underground Storage, South Central total/salt/nonsalt | Midstream netback and gas-storage market context | Official table publishes weekly working-gas stocks in Bcf and histories from 2010–2026. EIA says reported levels are generally working gas as of the report date; level changes also include reclassification, and the estimate is sample-based. EIA provides separate region, salt, and nonsalt series and downloadable XLS histories. | **Select.** Directly complements EIA-191 capacity, provides storage-specific frequency, and has EIA public-domain reuse terms with attribution. Keep geography/uncertainty explicit. |
| EIA Texas gross withdrawals / marketed production by state | Production forecast context and basin/state screening | The current Registry already contains Texas monthly marketed-gas production (452 observations through August 2026) and crude-oil production. Gross withdrawals is a different measure; post-2021 values are estimated and have final-data/revision timing. | **No duplicate import.** Defer only a separate gross-withdrawals comparison after verifying distinct series definitions and current revision semantics. |
| EIA Weekly Petroleum Status Report, Table 4 (crude stocks by PAD District) | Oil-market and liquids-midstream context | Weekly current-release CSV/XLS is listed by EIA. PADD 3 is a multi-state district, not a Texas tank/facility measure; a reproducible historical vintage/issue ledger needs its own retrieval check. | Defer. Candidate for a later liquids-market increment after confirming stable historical issue retrieval and per-period revision semantics. |
| EIA Texas Citygate and industrial gas prices | Commercial gas-market context | EIA shows monthly Texas citygate/industrial prices in nominal dollars per thousand cubic feet. Citygate is a delivered-market price, not a wellhead sale price, basis differential, realized asset price or netback. | Research-only follow-up; preserve price type and nominal-dollar basis if acquired. |
| NOAA GHCNh hourly station observations | Weather-aware power load, operations, and outage context | NCEI describes a current hourly/synoptic station dataset with year/location bulk download in PSV/Parquet and CC0 metadata. A useful extract needs a station selection, timezone, observation flags and station-to-asset distance rule. | Defer for a separate weather covariate design; do not use weather as an asset-operation fact without station/time matching. |
| FERC Form 552 market transactions | Gas-trading and price-index analysis | FERC's data portal exposes public-use annual aggregated transactional data and identifies master/detail tables. The source is highly relevant, but current downloads, schema coverage, suppression/aggregation and redistribution terms need a separate file-level review. | Publicly accessible research candidate; do not import until data-use terms and current file/schema are checked. |
| PHMSA NPMS pipelines, LNG plants and incidents | Midstream infrastructure and safety risk | The Public Viewer is queryable at restricted scales; the official viewer says data cannot be downloaded there, while GIS access is controlled by the NPMS Data Access Policy. Coverage excludes gathering and distribution lines. | **Do not scrape/import.** Use only an authorized data-request path; viewer access is not a redistribution grant. |
| BOEM/BSEE leases, platforms, pipelines, wells and reserves | Offshore asset map, leases and production context | BOEM offers downloadable Gulf GIS data and data-center products. Its metadata warns that map services are for display/overlay and not official/legal use; geological/geophysical access follows specified regulatory/proprietary terms. | Defer until individual layer vintage, field-level terms, CRS and official-record limitations are reviewed. |
| USGS Energy Geochemistry Database | Subsurface samples and basin-potential research | USGS describes a 3.6-million-analysis relational release with sample/geology tables and marks the release CC0. It is a geochemical sample database, not production, reserves or current well status; scope and joins need careful design. | Keep as a distinct subsurface research track; do not flatten or merge it into operational production records. |
| EIA drilling/production-rate reports | Production supply and well productivity context | EIA's public guidance says the well-by-production-rate report was discontinued in October 2026 and points users to other latest drilling, rig and production series. | Avoid a new import against the discontinued report; investigate the currently maintained replacement series before use. |

The EIA source states that its website data, files and databases may be used/distributed with a source acknowledgement that includes publication date; protected third-party material and EIA marks remain excluded. Record attribution and the exact published series, not an assumed license for non-EIA sources.

## Selected data contract

| Registry field | Contract |
|---|---|
| Dataset | EIA South Central weekly natural-gas working-gas inventory, 2010 through the latest source observation at acquisition time |
| Entity type | `energy_market_observation` |
| Workbook `Sourcekey` / Registry `series_id` | `NW2_EPG0_SWO_R33_BCF` (South Central total), `NW2_EPG0_SSO_R33_BCF` (salt), `NW2_EPG0_SNO_R33_BCF` (nonsalt). These are the exact values in each official workbook's `Data 1` row 2, column 2. |
| Weekly history page code | Retain the corresponding URL code `NW2_EPG0_SWO_R33_BCFW`, `NW2_EPG0_SSO_R33_BCFW`, or `NW2_EPG0_SNO_R33_BCFW` as `series_page_code`. The trailing `W` appears in the weekly history URL but not in the workbook `Sourcekey`; do not conflate the two. |
| Geographic scope | EIA South Central storage region; preserve as published; no state/field inference |
| Period key | Published end date from each workbook, ISO `YYYY-MM-DD`; source key `EIA:<series_id>:<period>` |
| Value | Workbook numeric value unchanged at source precision; unit `Bcf` |
| Missingness | Retain dated blank cells in a separate audit artifact; absent calendar weeks are not interpolated or manufactured |
| Source | Official EIA weekly summary and per-series history XLS; record exact workbook URLs, retrieval time, byte counts and SHA-256 digests |
| Rights/attribution | `documented`; EIA as publisher; acknowledge each product and report/release date; preserve protected-material/marks exclusions |
| Product use | Context for regional gas-market/storage search only; do not assign observations to a facility, sum total with the salt/nonsalt components, infer injections/withdrawals from level changes, or pass the estimates into workflows as asset capacity/deliverability/forecast. The selected XLS files do not include EIA's separate sampling-variability series. |

## Reproducible procedure and checks

1. Fetch the three history workbooks from the official EIA download links; record the EIA series ID, title, retrieval time, content length and source digest. Keep each source below 5 MiB.
2. Parse each workbook with a format-aware XLS reader. Require its exact workbook `Sourcekey`, title and source page code, one source date and numeric/blank value per data row, unique dates and a parseable release/latest-data stamp. Save source row numbers and a blank-date ledger.
3. Produce a normalized long CSV with one record per dated nonblank value. Do not calculate changes, fill missing weeks, derive facility estimates, or convert the regional sample to a Texas asset claim. Save a manifest with source and output hashes, source/parsed/nonblank/blank row counts, bounds, units, source IDs and rights metadata.
4. Run the existing Registry importer in preview mode. Require one dataset, three series, no parse rejects/missing keys/duplicate source keys, and exact manifest/output counts and digests. Apply only after preview passes.
5. Query the live Registry on the exact workbook `series_id` for all three series, compare per-series counts and representative source dates/values against the normalized CSV, and confirm source page, series page code, rights label and file SHA remain attached.
6. Add a Registry Desk starter search for each series or one grouped entry with exact `series_id` filters; build the web bundle and verify visible chip behavior against the live Registry.
7. Update the source catalog, candidate scan, import ledger, iteration plan and gate audit with measured results and limitations. Record the exact plan and evidence hashes for subsequent Advisor review.

## Measured outcome and local acceptance

- The acquisition script is [`acquire_eia_weekly_storage_data.py`](../../scripts/acquire_eia_weekly_storage_data.py). It parsed the three cached official EIA XLS workbooks, verified each exact workbook Sourcekey/title and release metadata, and wrote the normalized CSV plus missingness and reconciliation ledgers under the ignored cache.
- Each series contains **882** numeric weekly rows from **2010-01-01** through **2026-11-20**, in **Bcf**; all three date sets are identical. There are **2,646** source/output rows total, zero dated blank values, zero duplicate dates and zero unobserved weekly intervals. Every source date/value and source worksheet row/cell matches its output row. Representative values: total 985.0 → 1,256.0; salt 159.0 → 332.0; nonsalt 826.0 → 924.0. These are examples of regional sample estimates and must not be summed across components.
- Normalized output SHA-256: `a140882cd9c5fed454c14f8fed9dac422875b8858636e980a85bc687b088b013`. Manifest SHA-256: `2acd644f0663030ed0b6a4ab0aca7b496dc2be898ee5cfca3303dc9ffd0f4691`. Row-level reconciliation SHA-256: `c481a04ae03642e4c93f942070a3549da721d8405e7ec6bc882ca3512c057830`.
- Import preflight found one new dataset and 2,646 rows ready; exactly one unrelated BCER dataset remained held out for its existing rights conflict. The applied import reported 69 datasets, 381,057 rows, 2,646 newly imported rows and zero rejected rows. Registry dataset ID: `f223d72b-a1a8-4305-a356-4d27279da899`; entity type: `energy_market_observation`; rights state: `documented`.
- Live exact-field API queries returned 882 records for each exact workbook Sourcekey. Browser CDP visibly clicked each of the three starter chips; each search displayed **882** and its corresponding first source key: `NW2_EPG0_SWO_R33_BCF`, `NW2_EPG0_SSO_R33_BCF`, or `NW2_EPG0_SNO_R33_BCF`. The first and latest periods/values and all row-level source references were separately checked against the source workbooks.
- The [iteration 11 evidence index](../research/iteration-11-evidence-index.md) ties the plan revision to source artifacts, importer logs, all-row Registry readback, and saved screenshots for each visible search.
- EIA published the workbook release on **2026-11-25**, with latest observation **2026-11-20**. Its reuse policy requires source/date acknowledgement and excludes protected third-party material and marks. EIA describes estimates as sample-based and says reported level changes can include reclassification. The selected source files omit sampling-variability measures; no field/facility allocation, injection/withdrawal inference, capacity/deliverability, flow, value or forecast is supported.
- The measured local outcome supports this bounded increment. Advisor review for the iteration returned **ACTION**, not PASS. It does not change master-plan gates 76/77: RRC source-specific rights, matched human pilot, hosted current-tree CI and independent acceptance remain open.

## Official references

- [EIA weekly working-gas inventory table](https://www.eia.gov/dnav/ng/ng_stor_wkly_s1_w.htm)
- [South Central total weekly history and XLS](https://www.eia.gov/dnav/ng/hist/nw2_epg0_swo_r33_bcfw.htm)
- [South Central salt weekly history and XLS](https://www.eia.gov/dnav/ng/hist/nw2_epg0_sso_r33_bcfw.htm)
- [South Central nonsalt weekly history and XLS](https://www.eia.gov/dnav/ng/hist/nw2_epg0_sno_r33_bcfw.htm)
- [EIA storage definitions, sampling and explanatory notes](https://www.eia.gov/dnav/ng/tbldefs/ng_stor_wkly_tbldef2.asp)
- [EIA public-domain reuse policy](https://www.eia.gov/about/copyrights_reuse.php)
- [EIA Texas production series](https://www.eia.gov/dnav/ng/NG_PROD_SUM_DC_STX_MMCFPD_M.htm) and [Natural Gas Monthly](https://www.eia.gov/naturalgas/monthly/)
- [EIA Weekly Petroleum Status Report](https://www.eia.gov/petroleum/supply/weekly/)
- [EIA Texas Natural Gas Summary](https://www.eia.gov/dnav/ng/ng_sum_lsum_dcu_stx_m.htm)
- [NOAA GHCNh](https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly) and [GHCNh metadata / CC0 rights](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc%3AC01688)
- [FERC Form 552 download portal](https://data.ferc.gov/form-no.-552-download-data)
- [PHMSA NPMS public viewer limits](https://www.npms.phmsa.dot.gov/AboutPublicViewer.aspx)
- [BOEM GOAR GIS downloads](https://www.boem.gov/oil-gas-energy/mapping-and-data/goar-geographic-information-system-gis-data-and-maps)
- [USGS Energy Geochemistry Database and CC0 terms](https://www.usgs.gov/data/energy-geochemistry-database)
