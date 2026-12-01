# Open-data expansion — iteration 12: USGS Energy Geochemistry

**Status:** Implemented and locally verified; the scoped review is tracked in the iteration-12 review record  
**Checked:** 2026-11-30 UTC  
**Scope:** One high-fit, CC0 subsurface-research dataset for the upstream screening and evidence workflows.

## Decision and question

Can we create and expose a reproducible Texas-only subset of the USGS Energy Geochemistry Database (EGDB) while preserving the source's sample-to-analysis relationship, original keys, dictionaries, row references and data-quality limits?

**User task:** inspect source-rock, rock, oil and gas sample analyses as historical subsurface evidence for basin/prospect research. The task is research context; it does not estimate current production, reserves, well condition or asset value.

**Baseline:** the local Registry and downloaded-source cache have no EGDB records. The catalog and earlier scan identify the release as a strong but deferred candidate because its actual relational files and joins had not yet been verified. We already have operational and market datasets, including EIA-860M generator status and EIA-191 / weekly gas-storage context; this increment should add subsurface laboratory evidence rather than repeat those measures.

**Prediction:** the official CSV package and codebook will support an exact Texas sample/analysis join using the documented composite key `(OrderID, SampleNumber)`. Accept the extract only if every selected analysis row links to a Texas sample, every selected Texas sample remains represented, and source member/row references make each output reproducible.

**Decision rule:** proceed with a Texas-only relational extract if the package's actual rows reconcile under the documented key and all included results can be accounted for. If the join, source version or rights cannot be resolved, retain the official-source scan and do not import the subset. Report any difference between landing-page summary counts and downloaded-file counts as an explicit source-version discrepancy; never adjust counts to match the summary.

## Candidate scan and selection

| Candidate | Product/workflow fit | Access and rights evidence | Decision |
|---|---|---|---|
| [USGS Energy Geochemistry Database v2](https://www.usgs.gov/data/energy-geochemistry-database-ver-20-september-2026) | Samples, geologic context and lab measurements for basin/source-rock research; distinct from operating production and permits. | USGS release metadata marks it **CC0 1.0**. Official ScienceBase item offers a 34,886,565-byte CSV package and a 34,358-byte CSV data-dictionary package. | Select for exact Texas subset after the plan review. |
| [BOEM/BSEE Data Center](https://www.data.boem.gov/) | Offshore leases, wells, platforms, pipelines, production and ownership could extend asset and infrastructure screening. | Public online queries and ASCII downloads are available, but Data.gov points to a privacy/disclaimer URL as its license and the Data Center disclaimer does not grant redistribution rights. Public access alone is insufficient. | Keep as research-only; do not bundle until reuse is explicit for the selected files/layers. |
| [EIA-860M monthly generator inventory](https://www.eia.gov/electricity/data/eia860m/) | Generator operating, planned, retired and canceled status for power pipeline analysis. | EIA public-domain reuse with source/date attribution. | Already acquired and imported: 3,733 October 2026 Texas rows. Do not duplicate. |
| [USGS national rock, sediment, soil and mineral geochemistry](https://www.usgs.gov/data/geochemical-data-rock-sediment-soil-and-mineral-samples-united-states-and-territories-1962) | Critical-mineral and land screening chemistry. | USGS marks this release CC0 1.0. | Defer: broad mineral-geochemistry scope overlaps existing USGS critical-mineral and mine-waste data; EGDB has stronger immediate fit to the upstream research gap. |

The scan keeps open reuse terms separate from public availability. No BOEM/BSEE records are acquired in this iteration.

## User-directed sequence and project continuation

The EGDB CSV and dictionary archives were acquired, CRC-checked and hashed before the follow-up scan. After acquisition, the application-specific search was expanded and recorded in [`iteration-12-application-fit-scan.md`](../research/iteration-12-application-fit-scan.md). EIA pipeline-project and LNG project-capacity snapshots were already imported in earlier work (43 and 20 Texas-including rows respectively); the scan avoids duplicating them and identifies the unrepresented CC0 USGS Permian assessment as the next subsurface candidate. Other candidates remain subject to the source-specific rights and provenance gates in that scan.

The current delivery order is: use the acquired EGDB package for the exact, bounded Texas extract; finish the separate Registry import and verify row-level readback; then continue the existing OpenEnergy/Enverus project described in [`enverus-open-source-plan.md`](enverus-open-source-plan.md), with the USGS Permian assessment as the next unrepresented subsurface candidate under the same fit, rights, provenance and acceptance rules. In this repository, “继续我们的go” means continue that project objective. This iteration does not claim the wider plan is finished.

## Source evidence and observed package

- Official USGS release: `https://www.usgs.gov/data/energy-geochemistry-database-ver-20-september-2026`; DOI `10.5066/P1WNUHWO`; release v2 revision history says revised April 2026 and republished September 2026.
- USGS Science Data Catalog identifies the release as public, publishes the DOI and records the public-domain 1.0 label. The official release description says the source is relational: `Samples`, `Analysis`, `OrdersComments` and data-dictionary tables.
- Source package used for local inspection: `https://www.sciencebase.gov/catalog/file/get/68a8a28fd4be026335793f26?f=__disk__83%2F29%2Fa4%2F8329a4f84ca481ddada4204568a2cfcd138034b6`; SHA-256 `cf07eeede8d8fed82088950bb762ff236f27a83cfd7659492a6e5c5e8d4aeb29`.
- Data-dictionary package: `https://www.sciencebase.gov/catalog/file/get/68a8a28fd4be026335793f26?f=__disk__40%2F53%2Ff6%2F4053f60dc6ad96975f9b2af653956a333af5be49`; SHA-256 `2e069ee0b43f2a24f6fe9fdb8426ada1ea18b48b412702e1b4dc57636f84753f`.
- ZIP CRC inspection succeeded. The CSV archive contains `Samples.csv`, five `Analysis_OrderIDs ... .csv` partitions and a README. The README identifies `(OrderID, SampleNumber)` as the primary link. The dictionary package contains seven field/value dictionaries.
- The inspection record [`iteration-12-source-inspection.json`](../research/iteration-12-source-inspection.json) pins the official v2 release, the two downloaded package hashes, actual CSV counts and selection results. The USGS landing-page summary says **111,791 samples / 3,619,149 analyses**; the source package contains **116,777 sample-member rows, including one entirely empty logical CSV row 109,559 (header-inclusive), ending at physical line 109,604 because earlier quoted fields contain embedded newlines**, hence 116,776 populated keyed samples, and **3,771,996 analysis rows**. The revision notes document added samples and corrections but do not explain these precise count deltas. Preserve both counts and the discrepancy; do not treat the blank row as a sample or alter totals to match the page.
- The Samples CSV has 116,776 unique, populated `(OrderID, SampleNumber)` pairs and no partial keys or row-width anomalies. The Analysis partitions have no blank keys or row-width anomalies. There are **1,122 distinct Analysis keys absent from Samples** nationally; these are unassignable by this join and must not be classified as non-Texas.
- Select Texas only where `Samples.STATE/Province.strip().casefold() == "texas"`: **6,164** unique sample rows. Exact join on `(OrderID, SampleNumber)` finds analysis for **6,129** samples, leaves **35** samples without analysis, and selects **114,320** analysis rows; every selected analysis row matches exactly one Texas sample.
- The Analysis CSVs are mostly UTF-8 with **551 CP1252 bytes in 382 rows** that must be decoded without replacement: 0x93/0x94 (curly quotes), 0xB0 (degree), 0xB5 (micro) and 0xC5 (Å). **23** of the selected Texas analysis rows contain 46 such bytes. Read valid UTF-8, decode only invalid bytes via CP1252, then write UTF-8. Reject an invalid byte with no CP1252 mapping; do not emit U+FFFD or silently discard fields.

## Implemented scope

1. **Completed:** [`acquire_usgs_energy_geochemistry_texas.py`](../../scripts/acquire_usgs_energy_geochemistry_texas.py) acquires the official CSV and dictionary archives, checks SHA-256 and ZIP CRC, filters only the observed all-empty logical row, rejects other key/width defects, and emits deterministic UTF-8 extracts plus provenance and seven decoded dictionaries into the ignored cache.
2. **Completed:** Samples and Analysis remain separate. Both preserve original fields, composite keys, source member, one-based logical CSV row including the header, data-record ordinal and physical end line. Analysis has a unique source key and `sample_source_key`; no lab results were flattened onto samples.
3. **Completed:** The output includes all 6,164 Texas samples, including 35 with no analysis, and exactly 114,320 analyses joined to the Texas sample keys. The seven official dictionary tables are retained with the local extracts.
4. **Completed:** Both tables are separate `rights_state=documented` Registry datasets, labelled CC0 1.0 with DOI, release/version, source URL, as-of date, retrieval date, hashes and import-run provenance. The two visible search starters were added after full readback.
5. **Completed:** The catalog, application-fit scan, source inventory, import ledger, Registry guide, implementation status and both READMEs describe the new datasets and caveats. They distinguish historic research data from current operations and avoid claiming reserves, ownership or validated spatial joins.

## Delivery result

The two datasets imported **120,484 rows with zero rejects**. The independent verifier completed two full paginated API readbacks per dataset; all rows, keys, attributes, metadata and ordered key/hash digests matched. The local Registry now contains **71 datasets / 501,541 rows**. The visible `USGS EGDB Texas samples` search returned 6,164 rows with `STATE/Province=Texas`; `USGS EGDB Texas analyses` returned 114,320 rows with `joined_sample_state=Texas`. Opening one record from each result exposed the source key and row lineage in the Registry Desk. Details and report hashes are in [`iteration-12-registry-readback.md`](../research/iteration-12-registry-readback.md) and the ignored machine report at `data/reference/downloads/usgs_egdb_v2_registry_readback.json`.

The production frontend build passed and the local Compose web service was rebuilt and opened at `http://127.0.0.1:4173`. Generated data remain in Git-ignored `data/reference/downloads/`; tracked data were not expanded. This completes only the bounded iteration, not the wider project or its rights and human-pilot gates.

## Acceptance checks

- The exact official ZIP and codebook hashes, access URLs, release version and CC0 evidence are recorded.
- The reproducer reports source counts independently: 116,777 sample-member CSV records, one all-empty logical row (109,559 including the header; physical end line 109,604), 116,776 populated keyed samples and 3,771,996 analysis rows. It records the conflicting landing-page counts without substituting them for file counts.
- The source inspection reproduces 1,122 distinct national analysis keys without a Samples row. It labels them unassignable by this join. It does not infer that they are outside Texas.
- The Texas outputs contain 6,164 sample rows and 114,320 analysis rows. Every sample composite key is unique; every selected analysis `(OrderID, SampleNumber)` exists in the Texas sample table; exactly 35 sample rows have zero matching analyses.
- Every output row retains original fields and deterministic source member, logical CSV row, data-record ordinal and physical end-line provenance. The seven dictionary tables remain available with the extract. All 551 CP1252 fallback bytes are decoded, including 46 bytes in the Texas output; there are no replacement characters or dropped columns.
- Stop and do not import if any source archive digest/CRC changes, the blank logical-row or physical-end-line evidence differs, a partially blank/duplicate key or malformed-width row appears, a selected analysis fails the exact composite-key join, or the decoder encounters an unmapped byte.
- Registry preflight/import accepts exactly 120,484 records across two datasets with zero rejected rows; paginated API readback matches every output row/hash/key. If the readback cannot be independently completed, do not mark the increment accepted.
- Visible sample and analysis searches return the expected records and reveal the source key/lineage. Browser display limits do not substitute for the full API readback.
- `git diff --check` and changed-document local-link checks pass. Do not run the general test suite as part of this data-only increment.

## Budget, risks and stop conditions

- Data payload budget: two official ZIPs only; the current CSV archive is 34.9 MB and the field/value dictionary archive is 34 KB. Small official landing-page/catalog metadata requests are used for evidence; no 998 MB Access database or 6.5 MB method archive is needed for this subset.
- Tracked-data budget: keep the sample/analysis CSVs and codebook within the repository's 50 MiB tracked-data cap. If the Texas output exceeds it, retain the exact outputs in the local ignored cache and expose reproducible download/extraction instructions; do not truncate rows or silently publish only selected analytes.
- Main risks: official summary counts lag the actual v2 files; some nationwide analysis keys lack sample rows; older measurements and coordinate qualifiers vary; most sample rows are not a current well inventory. These limits are acceptance evidence, not reasons to infer values or relationships.
- No commercial, confidential, or third-party source is intentionally acquired. The analysis output may include citations to previously published sources; preserve those source strings and the CC0 release attribution without implying that the cited publications are included or licensed by this extract.

## Decision record

The accepted plan baseline is SHA-256 `688cecbfbafe9ab328c43960e89fa81e73206b33a78281eb3fa52213e8039a66`. The first review returned NEEDS_EVIDENCE (consultation `6a784f8d5b2f4f24bad512df0d746bc7`) for exact selection/rejection rules and a digest-bound parse record; the revised baseline then received Advisor ACCEPT (consultation `af6b08a9ea7e4908a44238fa93de122a`). That approval covered the plan decision only. Implementation evidence is recorded above; the revision-bound delivery review and its disposition are tracked separately in [`iteration-12-plan-review-record.md`](../research/iteration-12-plan-review-record.md). This scoped review does not close the wider project or its open rights and human-pilot gates.
