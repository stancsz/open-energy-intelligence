# Iteration 12 delivery evidence

**User instruction:** “获取数据之后搜索多一点我们这种应用场景的数据。然后继续我们的go。”
**Continuation phrase:** “然后继续我们的go。”

**Checked:** 2026-11-30 UTC  
**Accepted plan baseline:** SHA-256 `688cecbfbafe9ab328c43960e89fa81e73206b33a78281eb3fa52213e8039a66`  
**Application-fit scan:** [`iteration-12-application-fit-scan.md`](iteration-12-application-fit-scan.md), SHA-256 `ba030ec318622f531f7d28f628bc060486790562b2bd277708f0d84f4b723d8b`  
**Source inspection:** [`iteration-12-source-inspection.json`](iteration-12-source-inspection.json), SHA-256 `58c5573b53c46b2cbcd54b7f61a6195942a7a3fb52b3fb5a36144cd21c336cf1`

## Acquisition and application search

The official USGS Energy Geochemistry Database v2 CSV and data-dictionary archives were acquired and checked before the application-fit follow-up scan. The scan records scenario fit, source access and reuse evidence separately; it identifies already-imported EIA pipeline project and LNG capacity data so they are not duplicated. Its next new subsurface candidate is the CC0 USGS Permian Woodford/Barnett assessment, DOI `10.5066/P13P5ZGT`. Baker Hughes, NOAA and EIA tables whose provenance includes restricted third-party inputs remain rights-gated. See the full [application-fit scan](iteration-12-application-fit-scan.md).

## Extraction and Registry import

The reproducible extractor, archive digests/CRC outcomes, source-versus-page count differences, mixed UTF-8/CP1252 handling, exact Texas filter, sample-to-analysis join and physical/logical row provenance are documented in the [Registry readback evidence](iteration-12-registry-readback.md). The two outputs contain 6,164 Texas samples and 114,320 analyses; 6,129 samples have results, 35 remain without results, and all selected analyses link to exactly one Texas sample. The import accepted 120,484 rows across the two datasets with zero rejected rows.

The local Registry now has 71 documented-rights datasets and 501,541 records. Each new dataset has its own ID, import run, source URL, CC0 label and output hash in the [import ledger](public-data-import-results.csv). Generated outputs and the machine readback report stay in the ignored `data/reference/downloads/` cache because the tracked-data budget has only 2,747 bytes remaining.

## Independent API and visible UI checks

The independent verifier made two full, paginated API passes over each dataset: 7 pages per sample pass and 115 pages per analysis pass. Across all four passes, every row's complete attributes hash and source key matched the local output; each dataset's ordered key/hash digest was identical between passes. Registry metadata, import IDs, accepted/rejected counts, rights, date, source URL and file SHA-256 also matched. The ignored JSON report SHA-256 is `7c60f40eaecc1362006a651453ad7d10c9ca4583edb22ac3a891edb5535be8b`.

The web production build succeeded, the local Compose `web` service was rebuilt, and the Registry Desk was opened in the existing Chrome session. Its `USGS EGDB Texas samples` starter returned 6,164 rows with `STATE/Province=Texas`; opening the first result exposed source key `USGS-EGDB-v2-SAMPLE:["04040","04040001"]`, logical row 4,020, record ordinal 4,019 and physical end line 4,063. Its `USGS EGDB Texas analyses` starter returned 114,320 rows with `joined_sample_state=Texas`; opening the first result exposed source key `USGS-EGDB-v2-ANALYSIS:EnergyGeoChemDB-CSV Files/Analysis_OrderIDs 00003-99043.csv:10925`, sample key `USGS-EGDB-v2-SAMPLE:["01003","01003001"]`, logical row 10,925 and physical end line 10,925. These UI checks supplement, and do not replace, the complete API reconciliation.

## Limits and next work

The imported EGDB rows are historic research evidence. Lab methods and result codes vary, coordinates can be quarter-mile cell centers, and this work does not assert current production, reserves, ownership or a validated join to current wells, leases, permits or operating assets. RRC rights, a Texas well-to-permit join, the human pilot, hosted current-revision CI and wider product-coverage gates remain open.

The follow-up dataset candidate is the [USGS Permian assessment](https://www.usgs.gov/data/usgs-national-and-global-oil-and-gas-assessment-project-permian-basin-province-texas-and-new). It must be scoped and reviewed separately before another acquisition/import. This iteration-12 delivery evidence does not claim the wider OpenEnergy/Enverus plan is complete.
