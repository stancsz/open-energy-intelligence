# Iteration 13 plan review evidence — r3

**Plan revision:** `iter13-plan-r3`  
**Review phase:** before Registry import  
**Preflight:** 2026-11-30 09:19 UTC  
**Decision requested:** identify any concrete rights, grain/key, source-size, duplicate, or cache-budget flaw requiring removal or reduction; otherwise accept this bounded source scope.

**Verified gate:** 20 outputs / 123,008 rows; 16,688,442 / 20,971,520 physical bytes; no imports. The refreshed pre-import check ran at `2026-11-30T09:19:02.933618Z`; exact per-output terms, keys, dates, and hashes are in the gate CSV.

**Overlap audit:** live API baseline snapshot at `2026-11-30T09:19:01.168005Z` has 71 datasets / 501,541 records; 0 exact candidate name/hash matches; 20 unique outputs, 123,008 unique keys, and 0 repeated rows across outputs. CER/StatCan marketable production shares 769 numeric province-months; dividing monthly thousand cubic metres by calendar-month days gives a daily-rate comparison with median absolute relative difference 9.92%; keep separate and do not sum. The fit matrix and gate CSV are revision-pinned.

**Bundle:** `iteration-13-plan-review-bundle.json` sha `05e0c435b62ed7358167acb590ca9eb6b8a61d3d83a8cac50e44240511a3f8c1`; fields `additional_search_outcome`, `application_fit_and_overlap`, 20 `fit_matrix_rows`/`output_gate_rows`, latest `pre_import_status`, and plan steps 7–9.

## Revision-matched artifacts

- Plan: [`open-data-expansion-iteration-13.md`](../plans/open-data-expansion-iteration-13.md)
- Application-fit source scan: [`iteration-13-application-fit-scan.md`](iteration-13-application-fit-scan.md)
- Additional product-scenario sources found after the first 20 data products were acquired: [`iteration-13-additional-application-fit-scan-2026-11-30.md`](iteration-13-additional-application-fit-scan-2026-11-30.md)
- Exact 20-output source/reuse/grain/key/row/size/hash table: [`iteration-13-output-gates.csv`](iteration-13-output-gates.csv)
- Per-output application-scenario and baseline-overlap matrix: [`iteration-13-application-fit-overlap.csv`](iteration-13-application-fit-overlap.csv)
- Live Registry baseline comparison: [`iteration-13-registry-baseline-overlap.json`](iteration-13-registry-baseline-overlap.json)
- Fresh pre-import API/cache check: [`iteration-13-import-status.json`](iteration-13-import-status.json)
- Combined revision-bound packet with matrix rows, gate rows, source search result, current status, hashes, and next plan gates: [`iteration-13-plan-review-bundle.json`](iteration-13-plan-review-bundle.json)
- Deterministic extraction inspection: [`iteration-13-source-inspection.json`](iteration-13-source-inspection.json)
- Ignored acquisition source manifest: `data/reference/downloads/iteration13/iteration13-source-manifest.json`
- Reproducer: `scripts/prepare_iteration13_open_data.py`

The output-gate CSV has exactly one row per intended Registry dataset. For each output it records the exact downloaded file path and direct URL, source publisher and reuse terms, native grain and key, source rows and output rows, source-cache and logical-download bytes counted once, gzip file bytes/hash, decompressed logical bytes/hash, Registry import filename/content type, date/as-of, and limitations. The source manifest records SHA-256 and retrieval details for each of the 33 cached source/document files.

The fit matrix maps each of the 20 outputs to its application scenario and intended use, names related datasets from the live baseline, describes how their coverage differs, and repeats each output's grain, key count, date, source URL, reuse terms, and hash. The refreshed baseline snapshot was fetched from the live Registry API at `2026-11-30T09:19:01.168005Z` and contains all 71 names, source URLs, as-of dates, terms, hashes and record counts. No output has an exact baseline name or logical-file hash match. Across the candidate batch, all 20 names and hashes are unique, all 123,008 native keys are unique within their dataset, and zero complete published-field rows repeat across files (generated `source_key` and `source_file_row` are ignored in this exact-row check).

The refreshed pre-import check GETs the live dataset endpoint at `2026-11-30T09:19:02.933618Z` and compares candidate names and logical hashes against all current Registry entries. It records 71 datasets / 501,541 records, zero candidate matches, zero import requests made by the audit, the `registry_imported: false` inspection flag, and the 16,688,442-byte cache reading with its 20,971,520-byte cap and 4,283,078-byte headroom in `iteration-13-import-status.json`.

## Exact output scope and totals

| Source family | Outputs / rows | Reuse basis | Source grain and import boundary |
|---|---:|---|---|
| USGS Permian Woodford/Barnett assessment | 10 / 81 | USGS CC0 1.0 for this release; attribute USGS and DOI 10.5066/P13P5ZGT | Nine assessment-unit tables and one assessment-unit polygon layer, each kept separate. NAD83 geometry is transformed to EPSG:4326. These are not proved reserves, producing wells, titles, or ownership. |
| EIA monthly gross withdrawals | 1 / 19,724 | EIA public information; acknowledge source/retrieval date and exclude protected material/logos | Source series by month, blank cells retained; the month marker is day 15. |
| EIA state-to-state capacity | 2 / 10,298 | EIA public information; acknowledge source/retrieval date and exclude protected material/logos | 8,607 state-pair/year rows and 1,691 pipeline summary-metric/year rows are separate grains; summary metrics are not edges. |
| CER pipeline throughput and capacity: Foothills, Alliance, TQM | 3 / 45,468 | Open Government Licence – Canada; attribute CER and identify the dataset | Separate reported key-point/date/direction/trade observations; no route geometry, live nominations, parcel access, or owner inference. |
| CER pipeline financial information | 1 / 1,034 | Open Government Licence – Canada; attribute CER and identify the dataset | Pipeline/reporting-year/period/measure. CER methods vary; do not present as comparable general-purpose accounting data. |
| CER TQM toll schedule | 1 / 5,607 | Open Government Licence – Canada; attribute CER and identify the dataset | Published toll row keyed by date and REGDOCS reference; source rows span 2011-01-01–2026-05-08. The portal says resource metadata last updated 2019, so row dates are preserved as the freshness evidence. |
| CER Foothills toll schedule | 1 / 26,348 | Open Government Licence – Canada; attribute CER and identify the dataset | Published toll row keyed by `[Date, Path, Toll, Unit, REGDOCS Download Link]`; 2008-01-01–2026-01-12. Dated schedule, not a customer-specific quote, access guarantee, or negotiated rate. |
| Statistics Canada Table 25-10-0086-01 | 1 / 14,448 | Open Government Licence – Canada; attribute Statistics Canada and identify the table | Selected four monthly supply/disposition measures, retaining source geography, unit, vector, scale, and status fields. No well/field inference. |
| **Total** | **20 / 123,008** | Exact per-output terms are in the linked gate CSV. | **20 unique Registry dataset names and 20 unique output keys; no import has run.** |

The two toll files are official downloadable CER data. The TQM file has 5,607 unique `[Date, REGDOCS Download Link]` keys. The Foothills file has 26,348 unique `[Date, Path, Toll, Unit, REGDOCS Download Link]` keys. The file-level hashes and source-row date ranges are pinned in the source manifest and output inspection. Neither toll source claims to provide a shipper's negotiated charge or a live price.

One thematic overlap is retained and quantified rather than called a duplicate: Statistics Canada marketable production and the existing CER provincial series share 769 numeric province-month observations from 2016-01 through 2026-09. Dividing the Statistics Canada monthly thousand-cubic-metre amount by days in the month gives a daily-rate comparison; the median absolute relative difference is 9.92%. The official [Statistics Canada table notes](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510008601) describe a changed methodology and a new table consolidating four prior tables; prior tables remain available without historical revisions. Keep the source identity and units, use the series for separate cross-source review, and do not sum or silently reconcile them. The Statistics Canada gross-withdrawal, import, and export rows provide distinct supply-balance measures.

## Cache and integrity gate

- 33 retained source/document files: 14,263,222 physical bytes; original logical downloads sum to 20,514,567 bytes (lossless compressed CER throughput files retain both logical and cached hashes).
- 20 deterministic gzip Registry outputs: 2,293,092 physical bytes; decompressed logical outputs sum to 26,528,730 bytes.
- Full physical Iteration 13 cache, including manifests, gates and inspection: **16,688,442 / 20,971,520 bytes**.
- Every generated gzip was decompressed and checked against its recorded logical size and SHA-256. Source archives and the USGS shapefile ZIP had their CRC/member checks recorded. Native keys were checked for blanks and duplicates; outputs retain source row/column lineage where supplied.
- The cached source/output package remains below the 20 MiB physical cap with 4,283,078 bytes of headroom. Tracked reference-data growth is zero.
- The inspection records `key_and_size_gate: pass`, `registry_imported: false`, and exactly 20 output rows.

## Broader application-fit screen

The live local baseline is 71 Registry datasets / 501,541 records. Existing CER Formation Tops, provincial crude-production, Enbridge Mainline and Trans Mountain series, BC tenure data, and several well/pipeline datasets were screened before selecting sources; duplicate products were excluded. The expanded search identified Alberta acreage offering notices/results under OGL Alberta as the strongest next rights/bidding workflow, pending exact-file schema review. CIRNAC Northern rights remain freshness/status-gated; Canada–Nova Scotia offshore activity is historical; AER well production, Pennsylvania DEP, and Wyoming WSGS remain excluded until exact redistribution rights are established. The evidence includes these high-fit leads without calling access an open licence.

## Remaining gate

No Iteration 13 output has been imported. This review is the plan gate only. The immediate “go” after r3 plan acceptance is a local Registry import of these 20 outputs, followed by two full API readbacks per output and Registry Desk search/record checks against the frozen logical artifacts. Any row rejection, rights mismatch, duplicate key, hash mismatch, or cache overflow removes only the failing output and triggers a new revision-bound review before importing that changed scope. After this data increment, the next high-priority public-data workflow is Alberta petroleum-and-natural-gas public offerings and award results under OGL Alberta, subject to exact-file/schema review.


## Local r3 recheck after advisor round 9

The concise per-gate and timestamped pre-import summary is recorded in [iteration-13-r3-local-verification-digest.md](iteration-13-r3-local-verification-digest.md).
