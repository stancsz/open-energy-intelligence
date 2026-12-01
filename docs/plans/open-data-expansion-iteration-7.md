# Open-data expansion iteration 7

**Date:** 2026-11-30  
**Question:** Which openly licensed data can connect installed power assets and actual operating context to queued generation projects, without overstating asset status or queue viability?

## Baseline and constraints

- The current local Registry preflight contains 48 documented-rights datasets and 293,283 records; the live API and database report healthy status and the same totals.
- The Registry's reference-data directory has a 50 MiB tracked-data cap. New source archives and reproducible extracts will remain under the ignored `data/reference/downloads/` cache unless a future tracked-data budget review approves otherwise.
- Existing EIA-860M October 2026 data already covers Texas generator status and preliminary capacity. EIA-860 2025 contains a separate Texas plant inventory. This iteration should add current operating observations and interconnection requests, not duplicate those inventories.
- RRC fixed-width transformation rights and the matched human pilot remain separate open plan gates. This data expansion cannot satisfy either gate.
- Do not use Enverus or other restricted vendor data, infer well-level production from state/play estimates, or treat queue capacity as a construction forecast.

## Candidate search and source decision

Search public agency/laboratory catalogs for project status, asset operation, infrastructure and market context. Accept data for import only when the exact file, scope, attribution/reuse terms, schema, revision, and limitations can be recorded and reproduced.

| Candidate | Evidence and fit | Decision |
|---|---|---|
| EIA Form EIA-923 monthly 2026 September workbook | The official survey reports monthly generation and fuel consumption at plant/prime-mover level. EIA publishes the September 2026 file and marks the federal information product as public domain with attribution. A Texas extract can relate plant identity and fuel to measured monthly generation and fuel consumption. | Acquire a Texas-only, month-long output extract from the September 2026 workbook. Preserve the reported fuel and prime-mover categories, original units, missing-value semantics and source vintage. |
| Berkeley Lab / GridTracker Queued Up 2026 | The official workbook contains project-level generation interconnection requests through 2025 across the seven ISOs/RTOs and 50 non-ISO utilities. The official page grants CC BY 4.0 use with attribution to Lawrence Berkeley National Laboratory and GridTracker. Texas rows add project status, technology, requested capacity, county/POI and milestone dates relevant to project/market screening. | Acquire all Texas rows from the complete project-level tab. Retain source queue fields and row identity; label the queue a proposed-project dataset, not a build or supply forecast. |
| BOEM/BSEE offshore pipelines, platforms, leases and production | Official GIS/data-center downloads exist and metadata identifies U.S. government-created records, but dataset-specific disclaimers warn that records are not legal/navigation evidence and do not constitute an explicit open license. Fixed-width OGOR and spatial files also need a separate format and identity audit. | Research and record as a follow-up candidate. Do not import until each exact file's terms, datum, parser and transformation scope are reviewed. |
| EIA STEO drilling productivity / drilling-activity tables | Useful upstream leading indicators, but EIA's methodology notes source data from commercial providers including Enverus, Baker Hughes and FracFocus, with contractual aggregation boundaries. | Keep on hold pending source-specific rights confirmation; do not extract or redistribute source-level records. |

## Implementation and verification budget

- Download at most the official EIA-923 September 2026 archive and the official Queued Up 2026 workbook; source archives are cached and never committed by this iteration.
- Use `openpyxl` (already documented in `requirements-data.txt`) to extract only Texas EIA-923 operating rows and Texas project rows from the LBNL complete-queue tab. Generated CSVs/manifests stay under ignored downloads.
- Do not exceed the Registry's 100 MiB per-upload limit. Preserve stable source keys, source values and terms/source URL. Do not create or infer geometry from counties, points of interconnection or unqualified coordinates.
- Preflight all artifacts, import idempotently, and verify Registry count/hash/row-count readback plus source-specific search results. Compile the acquisition scripts and manually inspect schema, keys, dates, units, empty values and boundary labels. No unrelated data or application files should be removed or rewritten.

## Acceptance criteria

1. Each acquisition script can regenerate a bounded CSV and rights/provenance manifest from the official source; source and output SHA-256, source date, row count, field selection, license/attribution and caveats are recorded.
2. Texas operations have unique source keys by source row/month; the queue extract has unique snapshot row keys, retains the publisher queue ID when present, and never treats requested MW as committed capacity.
3. Registry preflight reports zero missing/duplicate keys, count/hash mismatches, parse rejects or API rejects. A fresh live API readback matches the exact new row counts and hashes; search returns representative Texas operations and queue projects.
4. The data inventory, catalog, import results and implementation status document current totals and the next source candidates. The existing 50 MiB tracked-data cap is measured and preserved.

## Evidence and next-step rule

Record exact dataset IDs, row counts, hashes, source and release URLs, test queries and observed API responses here and in the current data-import evidence. If a source terms boundary or schema assumption fails a check, hold that source and continue with the other independent candidate. After these data checks, continue the original product implementation and acceptance work; this iteration is not full-plan acceptance.
