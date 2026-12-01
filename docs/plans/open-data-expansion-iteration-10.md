# Application-focused open-data expansion — iteration 10

**Checked:** 2026-11-30 UTC  
**Status:** Official EIA files acquired to the ignored cache; parsing, per-series reconciliation, and Registry acceptance in progress. The selected source route is the official six-month CSV export because the public API demo quota returned rate-limit responses.  
**Scope:** Three Registry datasets carrying five published series: ERCOT EIA-930 `DF`, `NG`, `TI`; EIA Cushing WTI `RWTC`; and EIA Henry Hub `RNGWHHD`.

## Decision

Acquire a bounded public-data context layer for the application's power-position, production-forecast, midstream-netback, and asset-valuation workflows. The chosen series add ERCOT-wide forecast/supply/flow context and two established commodity benchmarks, while preserving the difference between aggregate or benchmark observations and a specific asset's output, basis, tariff, realized sale price, nodal price, or forecast.

This is an acquisition/data-contract experiment, not an accuracy study or a claim of parity with Enverus. The selection is capped at three new Registry datasets. It does not authorize the Texas RRC files, third-party compiled data without reuse terms, or bulk redistribution of unreviewed document collections.

## Research question and prior-work baseline

**Question:** Which additional datasets with explicit reuse terms close documented scenario-input gaps for energy workflows without presenting public access as a reuse licence or an aggregate as asset-level evidence?

This plan follows the installed `rd-workflow` sequence (baseline → bounded source selection → reproducible acquisition → data-contract checks → decision) and `rd-standards` requirements for rights evidence, source lineage, explicit gate status, and reproducible acceptance. The baseline is revision-linked to [iteration 9](open-data-expansion-iteration-9.md), the [application-focused public-data inventory](../research/open-data-expansion-inventory.md), the [open-data opportunity scan](../research/open-data-opportunities-2026.md), and the [plan-acceptance audit](../research/plan-acceptance-audit.md).

- The local Registry reports **65 documented-rights datasets / 336,842 records**. Its current EIA-930 ERCOT 2025 import has 8,760 reported demand observations (`D`); it lacks the separate day-ahead forecast (`DF`), net generation (`NG`), and total interchange (`TI`) series.
- The product has 16 deterministic workflows. Production Forecast, Midstream Netback, Asset Valuation Scenarios, and Power Position Scenarios accept user-provided values but currently lack these published daily benchmark-price histories and the three selected ERCOT operating series.
- EIA's reuse page permits use and distribution of EIA information products with an acknowledgement including publication date, subject to protected third-party material and mark exclusions. This supports the selected EIA-origin data only; it does not grant rights in other sources or products.
- Tracked reference files occupy 52,426,053 of the 52,428,800-byte cap (2,747 bytes free). All new raw responses, extracts, and manifests stay in ignored `data/reference/downloads/`; this iteration does not change that budget.
- The existing Registry preflight/import path stores source IDs, original fields, source/output hashes, row totals, and rights notes. Acceptance must also verify source-period keys and representative live exact-field queries.

## Dated application-fit and source-rights comparison

Source comparison checked on **2026-11-30 UTC** against official source pages and the repository inventory. “Public access” is not counted as reuse permission. Selection balances a concrete workflow gap with a documented reuse basis and a bounded, inspectable extract.

| Candidate and official source | Application fit and evidence gap | Rights/package status | Decision |
|---|---|---|---|
| EIA-930 ERCOT `DF`, `NG`, `TI` — [method, data and time-basis notes](https://www.eia.gov/electricity/930-content/about.html) and [official API browser](https://www.eia.gov/opendata/browser/electricity/rto/region-data) | Completes the currently imported `D` demand context for Power Position Scenarios. EIA documents demand forecast, net generation, and total net interchange as distinct hourly elements. | EIA-origin data are reusable with source/date acknowledgement, subject to EIA exclusions. BAs report integrated hourly values on local hour-ending labels; EIA warns of reporting errors, revisions, missing/duplicate DST labels, and imputation in some aggregations. | **Acquire** `respondent=ERCO`, types separately for 2025 only. Preserve the BA's published labels; do not claim node or plant detail. |
| EIA Cushing WTI spot `RWTC` — [series table](https://www.eia.gov/dnav/pet/hist/rwtcd.htm) and [official daily XLS](https://www.eia.gov/dnav/pet/hist_xls/RWTCd.xls) | Adds a reproducible public benchmark input to Production Forecast, Midstream Netback, and Asset Valuation Scenarios. | EIA reuse with acknowledgement. Series unit observed in the API sample: dollars per barrel (`$/BBL`). | **Acquire** all nonblank daily observations present in the frozen official source snapshot, preserving the exact published date/value and original series ID. It is a Cushing benchmark, not a local crude differential or realized well price. |
| EIA Henry Hub spot `RNGWHHD` — [series table](https://www.eia.gov/dnav/ng/hist/rngwhhdD.htm) and [official daily XLS](https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls) | Adds a gas benchmark input for gas-production, LNG/midstream netback, and asset-valuation scenarios. | EIA reuse with acknowledgement. Series unit observed in the API sample: dollars per million British thermal units (`$/MMBtu`). | **Acquire** all nonblank daily observations present in the frozen official source snapshot. It is a Henry Hub benchmark, not a Texas wellhead/basis price or an asset's realized value. |
| USGS Texas historical well/geophysical logs v2.1 — [release record](https://www.usgs.gov/data/a-dataset-scanned-historical-well-and-geophysical-logs-229-counties-texas-1918-2020-ver-21) | High fit to subsurface screening and document-evidence workflows; 15,475 indexed logs in 229 counties. | Release is CC0 1.0, but this scan has not verified the complete current package, relational key fields, geolocation quality, file hashes, or feasible bounded document package. | **Defer** as next subsurface integration until the package and joins are inspected. It offers stronger Texas well context but cannot safely be described as an acquired relational source today. |
| USGS Energy Geochemistry Database v2 — [catalog](https://data.usgs.gov/datacatalog/data/USGS%3A68a8a28fd4be026335793f26) | High fit to source-rock, basin, and hydrocarbon-generation screening; millions of analyses. | Catalog carries a public-domain label; the current four-table data package, dictionaries, join keys, and reproducible Texas/basin subset have not been verified here. | **Defer** until actual source package and relational joins are audited. |
| FERC Form 2/2A — [download/viewer instructions](https://ferc.gov/industries-data/natural-gas/overview/general-information/natural-gas-industry-forms/viewer) | Strong pipeline-company financial and cost-of-service fit for Midstream Netback and Capital workflows. | Official public database is downloadable, but source-specific redistribution terms, current package, and a reproducible extraction path were not established in this scan; historic Access/Viewer packaging is a format risk. | **Defer** pending exact reuse review and reproducible package inspection. |
| BSEE offshore well/platform/production and BOEM lease/GIS products — [BSEE data centre](https://www.data.bsee.gov/) / [BOEM mapping catalogue](https://www.boem.gov/oil-gas-energy/mapping-and-data) | Strong offshore asset and infrastructure context. | Public services/downloads were identified, but a layer-specific open redistribution rule and snapshot lineage were not verified. | **Defer** pending item-level terms and a named, bounded service layer. |
| Alberta AER pipelines/facilities and New Mexico OCD wells/production — [AER spatial products](https://www.aer.ca/data-and-performance-reports/activity-and-data/spatial-data) / [NM OCD statistics](https://www.emnrd.nm.gov/ocd/ocd-data/statistics/) | Strong additions for Canadian pipeline and New Mexico upstream workflows. | Public downloads/query routes exist, but the reviewed source pages did not establish general open redistribution terms for transformed rows; some AER packages are too large for a bounded first sample. | **Defer** until the exact item licence, size, and sample route are documented. |
| Texas RRC well/permit/production fixed-width files — [download catalogue](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/) | **Highest immediate Texas well-to-permit application fit** and central to the unresolved pilot gate. | Existing project-specific rights audit remains unresolved: site terms and GIS notices conflict with planned transformation, display, and export. Public retrieval alone is insufficient. | **Exclude and keep closed**; do not download or process. Continue the separate rights request and 12-matched-task + 4-holdout gate without substituting EIA/USGS context data. |

### Why these three datasets now

The selection uses immediate workflow coverage, documented reuse terms, and bounded acquisition feasibility as joint criteria. The ERCOT series complete three missing dimensions next to already imported demand. The two EIA price series directly fill the user-supplied benchmark-history gap in hydrocarbon and midstream scenarios. The high-value alternatives either have unresolved reuse rights (RRC, BSEE, FERC, AER, NM OCD) or require package/schema/large-document validation before an honest bounded import (USGS logs and geochemistry). Previously acquired EIA, USGS Produced Waters, LBNL queue, and Canadian context datasets remain available; this iteration adds complementary scenario inputs rather than duplicating them.

## Acquisition windows and source contract

### ERCOT hourly operations

- Source request: EIA's official six-month balance CSVs `EIA930_BALANCE_2025_Jan_Jun.csv` and `EIA930_BALANCE_2025_Jul_Dec.csv`, listed in `EIA930_File_List_Meta.csv`; filter `Balancing Authority=ERCO`, calendar **2025-01-01 through 2025-12-31**, and extract the published `Demand Forecast (MW)`, `Net Generation (MW)`, and `Total Interchange (MW)` columns as three separate source series. The API demo quota returned rate-limit responses, so use the official six-month files advertised by EIA rather than repeat API calls. Preserve the exact metadata list and both complete CSV source files, URLs, retrieval time, source counts, and hashes.
- Retain EIA's source `Data Date`, `Hour Number`, `Local Time at End of Hour`, and `UTC Time at End of Hour` fields. The downloadable CSV includes both published local and UTC hour-ending labels; use those published values and do not infer an offset. Include both local and UTC labels in the derived source key, so repeated fall-back local hours remain distinguishable.
- Preserve the file's explicit megawatt (`MW`) column units for each series; do not substitute the API sample's `megawatthours` label or convert values. Extract only the three specified raw columns, not the separate imputed or adjusted columns. Do not replace blanks with EIA's imputed/adjusted values.
- Reconcile source and extracted counts independently per type. Report first/last local and UTC period, total observations, distinct `Data Date`/hour labels, blank values, duplicate `(BA, type, UTC hour-ending)` keys, repeated local labels, missing UTC hours, and nominal expected coverage of 8,760 UTC hour-ending positions. Use EIA's local-time/DST and revision caveats to interpret source gaps. If the key or totals cannot be reconciled without dropping/inventing observations, do not import that series.
- Retain blank or unavailable values in a per-type gap manifest; do not interpolate. Preserve the frozen 2026-11-30 source snapshot and disclose that BA submissions can be revised and differ from EIA-923 plant/month statistics.

### Daily benchmark prices

- Sources: official EIA daily XLS workbooks for `RWTC` and `RNGWHHD` (the API demo quota is rate-limited). Acquire all published history in each workbook as captured on **2026-11-30 UTC**. Determine and record each exact first/last observation date from the acquired workbook, not from a parent-table date range.
- Preserve each workbook byte-for-byte, its official URL, download time, sheet name, source headings, and hash before extracting. Never mix API and workbook rows in one unlabelled snapshot.
- Store one source observation per nonblank published date with `period` as a date, source series ID and numeric value exactly represented from the workbook cell. Preserve `$/BBL` for `RWTC` and `$/MMBtu` for `RNGWHHD`. The sidecar calendar report records weekends, dated blank-value rows, and weekdays absent from the workbook; do not label a missing weekday as an official holiday unless EIA identifies it as such. Do not fill weekends, interpolate dates, or convert units.

## RD method, evidence, and decision rule

The acquisition unit is a source observation keyed by the source series/respondent and published period. The independent variable in this iteration is the source artifact/snapshot; the measured outcome is whether its documented source rows can be reproduced and queried under the existing Registry contract. No user-value or forecast-skill improvement is claimed.

Adopt an individual series only if all relevant conditions pass:

1. Its exact official source, identifier, units, time basis and reuse terms are recorded, including the required source/date attribution and any exclusion.
2. Every raw response or workbook is preserved in the ignored cache with retrieval metadata and SHA-256; every output row is reproducible from those exact bytes.
3. For the hourly series, the API-reported total matches the parsed source total **per type**; first/last periods, local time basis, observed/expected hour labels, blanks, duplicates and units are reported per type. A 26,160 all-types total alone is not completeness evidence.
4. For each daily series, the artifact's row count, date range, nonblank values, duplicate dates, units, and blank/non-reporting dates reconcile independently. Weekends/holidays are not manufactured.
5. Registry preflight reports zero rejected rows, missing required keys, unresolved duplicate keys, count differences, or digest differences. Import reports the same output count and digest as preflight.
6. A live exact-field Registry query retrieves at least one representative record per selected series, and the displayed evidence retains the source ID, published period, raw unit/value, source attribution and hash link.

Stop an individual series if the source's explicit reuse basis is absent, a source/API schema or total is unstable, key collisions cannot be resolved from the source, or row/hash accounting cannot reconcile. Record and skip that series while proceeding with any other eligible series. Never transform a published aggregate into an asset claim.

## Budget and product change

- Maximum **three new Registry datasets / five source series**: one ERCO hourly extract and two daily price extracts.
- Preserve the full official six-month EIA-930 source files (HEAD sizes approximately 47.6 MB and 48.3 MB) and the source file-list metadata; keep each downloaded source file below 60 MiB, each Registry output below 100 MiB, and all new artifacts under the ignored downloads cache. Price workbooks are below 1 MiB each. If the API becomes usable in a later refresh, use at most 5,000 rows/page and a 12 MiB/page cap.
- New source responses, XLS files, CSV extracts, and manifests stay under ignored `data/reference/downloads/`. The tracked 50 MiB cap is unchanged.
- Add searchable context for the three EIA-930 types and both price series. Each scenario result must label its published geography/benchmark, source ID, period, raw value, unit, attribution and limitations; these are discoverability inputs, not automatic model assumptions or forecasts.

## Iteration acceptance and separation from full-plan gates

Close this iteration only when selected series have source-level and output-level ledgers, pass their applicable rights/key/unit/coverage/hash checks, import successfully, and return live exact-field Registry results; update the catalog, import ledger, limitations, and acceptance audit with the actual per-series counts and period ranges. A failed candidate is recorded as deferred rather than represented as acquired.

This iteration cannot close full-plan gate 76 (Texas RRC reuse rights, the actual well-to-permit join, 12 matched human tasks and 4 holdouts) or gate 77 (hosted current-revision CI and independent acceptance). Full completion still requires a fresh Advisor **PASS** on the complete candidate revision, after all gates are evidenced.

## Official references

- [EIA-930 data elements, local-hour basis, DST caveats and quality notes](https://www.eia.gov/electricity/930-content/about.html)
- [EIA-930 API data browser](https://www.eia.gov/opendata/browser/electricity/rto/region-data)
- [EIA-930 official six-month CSV directory](https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_File_List_Meta.csv)
- [EIA public-domain reuse policy and exclusions](https://www.eia.gov/about/copyrights_reuse.php)
- [EIA Cushing WTI series](https://www.eia.gov/dnav/pet/hist/rwtcd.htm) / [daily workbook](https://www.eia.gov/dnav/pet/hist_xls/RWTCd.xls)
- [EIA Henry Hub series](https://www.eia.gov/dnav/ng/hist/rngwhhdD.htm) / [daily workbook](https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls)
- [USGS Texas historical logs release (CC0 1.0)](https://www.usgs.gov/data/a-dataset-scanned-historical-well-and-geophysical-logs-229-counties-texas-1918-2020-ver-21)
- [USGS Energy Geochemistry Database catalog](https://data.usgs.gov/datacatalog/data/USGS%3A68a8a28fd4be026335793f26)
- [FERC Form 2/2A download/viewer guidance](https://ferc.gov/industries-data/natural-gas/overview/general-information/natural-gas-industry-forms/viewer)
- [BSEE data center](https://www.data.bsee.gov/) and [BOEM mapping catalogue](https://www.boem.gov/oil-gas-energy/mapping-and-data)
- [Alberta AER spatial data](https://www.aer.ca/data-and-performance-reports/activity-and-data/spatial-data) and [New Mexico OCD statistics](https://www.emnrd.nm.gov/ocd/ocd-data/statistics/)
- [Texas RRC source download catalogue](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/) and [existing rights audit](../research/rrc-rights-request-draft.md)
