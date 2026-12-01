# Open-data expansion — iteration 13: upstream, gas markets, and pipeline economics

**Revision:** `iter13-plan-r3`  
**Status:** Expanded source scan and deterministic preflight complete; awaiting Advisor review of this revision. No Iteration 13 Registry imports have run.  
**Checked:** 2026-11-30 UTC  
**User task:** acquire real openly reusable energy data, search for more data matching our Enverus-like application scenarios, and continue implementation.

## Decision and research question

Can the project add current and historically useful evidence for upstream assessment, gas supply, pipeline access, and regulated-pipeline economics using exact public sources with documented reuse terms, while keeping source grain and limitations visible and avoiding inferred wells, owners, leases, routes, or contract access?

The decision is per source and per output. An exact source is eligible only when its reuse terms cover that file, its dates and measurement grain are known, its key is unique at source grain, its transformation is replayable, and the resulting artifact fits the cache and Registry limits.

## Baseline and prediction

- The live local Registry baseline is **71 datasets / 501,541 records**. It already contains CER Formation Tops (14,194 records), CER estimated provincial crude production (12,000 records), Canadian marketable-gas production, BC oil-and-gas tenure tables, and the existing Enbridge Mainline and Trans Mountain pipeline throughput records. Those are not repeated here.
- The tracked reference-data cap is 52,428,800 bytes, with only 2,747 bytes of headroom at the previous check. New raw and derived data stays in the ignored `data/reference/downloads/iteration13/` cache; planned tracked-data growth is zero.
- The acquisition candidates selected below produced **20 distinct Registry-ready outputs / 123,008 records**. Extraction and exact output-size evidence are in [`iteration-13-source-inspection.json`](../research/iteration-13-source-inspection.json) and [`iteration-13-output-gates.csv`](../research/iteration-13-output-gates.csv).
- The retained source cache is 14,263,222 bytes; the deterministic gzip outputs are 2,293,092 bytes. With source manifest, output gates, and inspection, the full physical cache is **16,688,442 bytes**, below the 20,971,520-byte cap. The uncompressed source downloads (20,514,567 bytes) and uncompressed outputs (26,528,730 bytes) are separately recorded. Every source and output gzip was checked by decompression and SHA-256.
- The Iteration 12 delivery review accepted `iter12-bundle3`. That acceptance did not cover this expanded data scope or its Registry imports.

**Prediction:** this increment will add published geological assessment, month-level U.S. and Canadian supply, aggregate pipeline-border capacity, Canadian system key-point flows, and regulatory pipeline financial observations. These are useful market and asset-screening views; they still do not provide complete asset ownership, transaction rights, proved reserves, live nominations, or asset-level economics.

## Selected source and output scope

| Source and outputs | Rows / grain | Application value and boundaries |
|---|---:|---|
| [USGS Permian Woodford/Barnett 2025 assessment, DOI 10.5066/P13P5ZGT](https://www.usgs.gov/data/usgs-national-and-global-oil-and-gas-assessment-project-permian-basin-province-texas-and-new) — nine core CSV tables plus one polygon output | Nine separate tables with 1–9 rows each; one GeoJSON with 9 assessment-unit features; 10 outputs | Provides published allocation, input, result, and assessment-unit context. USGS marks the release CC0 1.0. Original NAD83 source files are retained; geometry is transformed explicitly to EPSG:4326. Assessment estimates are not proved reserves, producing wells, title, or ownership. |
| [EIA monthly Natural Gas Gross Withdrawals and Production](https://www.eia.gov/dnav/ng/ng_prod_sum_a_EPG0_FGW_mmcf_m.htm) | 19,724 series/month cells, including blank source cells; one output | Extends state/area gross-withdrawal context through 2026-08. Preserve EIA workbook dates exactly (the monthly date marker is the 15th), units, series keys, blank versus zero, and source cells. Do not sum national, offshore, other-state, and state roll-ups. |
| [EIA U.S. state-to-state capacity workbook, January 2026](https://www.eia.gov/naturalgas/data.php) | 8,607 state-pair/year observations plus 1,691 maximum-capacity metric/year observations; two outputs | The `Major Pipeline Summary` sheet contains 453 state-pair rows and 89 pipeline-capacity summary rows across 19 years. They are separate grains. Summary labels such as “Max Capacity (Northward)” never become state edges. This is capacity context, not line geometry, measured flow, available capacity, or access rights. |
| [CER Pipeline Throughput and Capacity](https://open.canada.ca/data/en/dataset/dc343c43-a592-4a27-8ee7-c77df56afb34) — Foothills, Alliance, and TQM | 15,156 key-point/day/direction/trade observations per system; three outputs | Open Government Licence – Canada. Adds three gas systems absent from the Registry. Preserve source units and key-point rows; do not infer a line route, live nomination, tariff, owner interest, or parcel access. |
| [CER Major Canadian Oil and Natural Gas Pipelines: Financial Information](https://open.canada.ca/data/en/dataset/85eaed08-de08-41f5-ac2b-16a046b7158e) | 1,034 pipeline/year/reporting-period/measure rows; one output | Open Government Licence – Canada; source data runs 2016–2025 across 24 regulated pipeline names and 28 financial measures. The CER cautions that methods vary and values may not be comparable between companies or equivalent to general-purpose accounting statements. |
| [CER Major Canadian Natural Gas and Oil Pipeline Tolls](https://open.canada.ca/data/en/dataset/e00172b8-35c2-4651-a8c5-13ab30bd7236) — TQM | 5,607 tariff/toll rows; one output | Open Government Licence – Canada. Actual source rows span 2011-01-01–2026-05-08, even though the portal’s resource-level “last updated” metadata says 2019. Use the row date, path, service, product, unit and tariff number; preserve the REGDOCS download link. These are published toll observations, not shipper-specific negotiated costs or live quotes. |
| [CER Major Canadian Natural Gas and Oil Pipeline Tolls](https://open.canada.ca/data/en/dataset/e00172b8-35c2-4651-a8c5-13ab30bd7236) — Foothills | 26,348 tariff/toll rows; one output | Open Government Licence – Canada. The 5,908,744-byte direct CSV has source rows dated 2008-01-01–2026-01-12. Enforce unique `[Date, Path, Toll, Unit, REGDOCS Download Link]` keys and preserve the source-linked REGDOCS reference. It is a dated published schedule, not a current quote, shipper-specific negotiated cost, or access guarantee. |
| [Statistics Canada Table 25-10-0086-01: Natural gas supply and disposition, monthly](https://open.canada.ca/data/en/dataset/88ccb957-f9a5-4865-8d81-c07ecbd6d0be) | 14,448 published vector/month rows from 108,876 source rows; one output | Open Government Licence – Canada. Monthly 2016-01–2026-09. Retain four application measures: gross withdrawals, marketable production, total imports, and total exports, for all published geographies and source units. Preserve scalar, status, suppression, and geography fields; this is not a well/field dataset. |

The full source path, exact direct-file URL, publisher, reuse wording, source-cache bytes counted once, native grain and key, row count, compressed and logical output sizes, and both output hashes are in the 20-row gate table. The gate table is generated from the same inspection JSON as the import package.

The revision-matched pre-import review packet is [`iteration-13-plan-review-evidence.md`](../research/iteration-13-plan-review-evidence.md); it binds the plan decision to the exact gates and cache totals below.

## Broader application-fit research and source boundaries

The expanded scan checked current Registry coverage first, then official federal, state/provincial, and regulator sources. It found several useful datasets that are already covered and other highly relevant sources that should remain gated:

- CER Formation Tops and estimated Canadian crude production by province already exist in the Registry. The exact oil-and-gas entity baseline also includes BC tenure, dormant-well, and permitted-pipeline records; no duplicate import is planned.
- The Government of Alberta lists current petroleum-and-natural-gas public offerings and past sale results under its open-data catalogue. This is a strong follow-on for acreage bidding and bid-outcome research, with a different meaning from present title ownership. The exact notice/result files and structured schema still need a file-level audit before an import.
- CIRNAC’s northern Oil and Gas Rights layer is under the Open Government Licence – Canada and contains 83 polygons, but the file’s `EXPIRYDATE` values include dates through 2023 and its current legal status is not established by the layer alone. Keep it out of current rights screening until a source-side validity check is available.
- Canada–Nova Scotia offshore activity is under the Open Government Licence – Canada, but its own description says there have been no active exploration licences since January 2022, production facilities were removed/decommissioned by November 2020, the well directory was last updated January 2020, and mapped offshore pipelines were abandoned by October 2021. Treat it as historical context, not current asset coverage.
- CER publishes pipeline tolls under the Open Government Licence – Canada. TQM has 5,607 rows spanning 2011-01-01 through 2026-05-08; its OGD resource-level update metadata says 2019, so the gate uses source-row dates and records that discrepancy. Foothills has 26,348 rows spanning 2008-01-01 through 2026-01-12 and is included as a dated published schedule. Larger Alliance and TCPL files (15,971,930 and 17,484,309 bytes before derived outputs) were size-probed but not selected within the remaining cache budget. None of these toll records represents a shipper-specific agreement or live quote.
- Alberta Energy Regulator well-production file documentation says AER retains proprietary rights and prohibits copying an entire file or large portion for resale. Public download availability alone does not authorize an open-data bundle. Pennsylvania DEP and Wyoming WSGS have high-fit production/well/infrastructure records, but the reviewed exact-file pages did not establish redistribution rights.
- EIA’s natural-gas processing-plant location product is displayed with a January 2019 release. It is stale for a current facility inventory until the exact source and completeness are verified. Vendor-derived drilling/rig series also stay rights-gated.

See [`iteration-13-application-fit-scan.md`](../research/iteration-13-application-fit-scan.md) for source dates, exact candidate sizes, existing-data duplicate checks, and official links.

The live 71-dataset comparison and 20-output application fit/overlap matrix are in [`iteration-13-registry-baseline-overlap.json`](../research/iteration-13-registry-baseline-overlap.json) and [`iteration-13-application-fit-overlap.csv`](../research/iteration-13-application-fit-overlap.csv). They record related baseline coverage, exact content-hash checks, native-key counts, intended workflow fit, and partial thematic overlap.

## Per-dataset decision rule

Proceed with each output only if the exact official file is acquired and SHA-256 pinned; its reuse terms cover the file; geography, date, units, and grain are stated; native keys are unique; deterministic decompression reproduces the recorded logical-output SHA-256; and the Registry accepts every row without rejection. Stop only the failing output if rights are unclear, a source key is ambiguous, transformation invents a value or relationship, geometry is invalid, bundled content has separate terms, the cache cap is exceeded, or API readback differs.

## Required work and acceptance gates

1. **Advisor plan review:** review revision `iter13-plan-r3` and its exact source/size gates before any Iteration 13 Registry import.
2. **Source evidence:** keep source landing page, direct URL, release/DOI/OGD record, exact reuse terms, retrieval UTC, byte size, SHA-256, archive CRC, and source vintage in the ignored source manifest. Count each retained source cache path once, even when two outputs use the same workbook.
3. **USGS:** retain all 16 CSVs, both XML metadata files, listing and ZIP; validate ZIP CRC/member list, all nine source table keys, all nine feature IDs, NAD83 CRS, all Z coordinates, transformed WGS84 ranges and geometry validity. Preserve original source bytes and transformation parameters.
4. **EIA:** compare every output value/state to the exact workbook cell. Preserve monthly day-15 date markers, blank/zero distinctions, annual state-edge rows, and the separate maximum-capacity summary grain.
5. **CER and Statistics Canada:** check header/row widths, time ranges, unique source keys, native units, missing/suppression markers and source-lineage columns. Keep each CER system separate. For TQM tolls, preserve the row-date and REGDOCS link key; for Foothills, preserve date, path, toll, unit, and REGDOCS link. Treat both as published schedule observations, not customer-specific access costs. For Statistics Canada, retain only the four named measures and all published geographies/units without rolling up rows.
6. **Storage and reproducibility:** maintain the full source-plus-generated cache below 20,971,520 physical bytes. Preserve both gzip-file hashes and decompressed logical hashes. Tracked reference-data growth stays at zero.
7. **Registry import:** after Advisor plan acceptance, import 20 datasets with documented rights, exact source URL, `data_as_of`, source-key field, name field and terms label. Require unique keys and zero rejected records. The API receives the decompressed CSV/GeoJSON logical artifact; temporary upload expansion does not replace the cached gzip artifact.
8. **Independent API readback:** run two complete independently paginated reads for each dataset. Compare ordered source keys, full record hashes, counts, dataset hash, source URI, rights metadata and as-of date to the frozen logical output. Require zero missing or duplicate keys and zero mismatches.
9. **Application surface:** rebuild/start the local app and inspect Registry Desk searches for USGS assessment units/results, U.S. gross-withdrawal areas/months, state-pair capacity, separate maximum-capacity summaries, each CER gas system, pipeline financials, TQM and Foothills toll observations, and the four Statistics Canada gas-flow measures. Open representative records and verify unit, period, source key, source row/cell, and limitations.
10. **Delivery record:** save exact-revision import/readback evidence, live API/UI observations, `git diff --check`, and changed-document link checks. Do not run the general test suite for this data acquisition increment.

## Budget and controls

- **Iteration cache cap:** 20 MiB (20,971,520 bytes). Preflight cache uses 16,688,442 bytes, including review-only candidate source files and all manifests/gates.
- **Tracked-data budget:** 0 new bytes; current tracked-data headroom is 2,747 bytes.
- **Reuse terms:** USGS CC0 1.0 for the specific assessment release; EIA public information with source/date acknowledgment and protected-content exclusions; CER and Statistics Canada Open Government Licence – Canada. The local `rights_state` records a source review; it does not grant rights.
- **Operations:** public read-only downloads and local Registry imports only. No external publication, push, customer communications, or production deployment.
- **Claim boundary:** never infer well/lease/company relations from assessment polygons, state rows, pipeline nodes, reported balances, or financial categories.

## Deliverable

An Advisor-reviewed r3 plan; an expanded application-fit scan; hash-pinned sources and deterministic gzip outputs; 20 separately registered data products with provenance; two full readbacks per output; visible Registry Desk searches; and revision-bound delivery evidence with final Advisor review. This iteration leaves unresolved exact rights for RRC, Pennsylvania and Wyoming sources; current Northern title validity; other pipeline toll files within the size budget; asset-level joins; the human pilot; hosted CI; and full product-parity claims.
