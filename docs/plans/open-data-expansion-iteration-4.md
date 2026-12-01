# Open-data expansion iteration 4

**Status:** Completed for EIA pipeline-project and LNG capacity acquisition, local Registry import, and follow-on source research.  
**Checked:** 2026-11-30 UTC  
**Question:** Can clearly reusable public data add near-term Texas midstream and LNG project context to the open energy-intelligence workflow without exceeding the repository's 50 MiB reference-data cap?

## Baseline and decision rule

At the start of this iteration, 39 documented-rights datasets covering 287,568 records were staged from 16 previously reviewed source families and earlier public snapshots. The local Registry appeared empty because the API container did not publish host port 8000. A health check through the web proxy at `127.0.0.1:4173` reached the API and confirmed the database was healthy. Tracked reference files occupied 52,368,947 bytes of the 52,428,800-byte cap, leaving 59,853 bytes.

Select a dataset only when an official source provides the downloadable data, the source-level reuse rule is explicit, the records match an existing energy workflow, and the extracted CSV plus manifest fit the cap. Accept the iteration only if every selected file has a source/output hash, a frozen filter and key contract, the Registry parser reports zero rejects/missing keys/duplicates, API imports report zero rejected rows, and live Registry counts and hashes agree with the local artifacts. Keep access-only sources with uncertain reuse terms in the research inventory; they are not acquisition candidates for this iteration.

## Selected data and use

The U.S. Energy Information Administration (EIA) documents its U.S. government information products as public domain with source/date attribution. EIA's data pages describe downloadable liquids pipeline projects, natural-gas pipeline projects, and quarterly U.S. LNG liquefaction capacity.

| Artifact | Scope | Records | Registry type | Application fit |
|---|---|---:|---|---|
| [`eia_liquids_pipeline_projects_texas_active_october_2026.csv`](../../data/reference/us/eia_liquids_pipeline_projects_texas_active_october_2026.csv) | Texas-including liquids projects, with completed rows filtered out of the Oct 2026 tracker | 22 | `liquid_pipeline_project` | Midstream project status, product/capacity context, and screening against production or facility records |
| [`eia_natural_gas_pipeline_projects_texas_october_2026.csv`](../../data/reference/us/eia_natural_gas_pipeline_projects_texas_october_2026.csv) | All Texas-including rows/statuses in the Oct 2026 natural-gas tracker | 43 | `natural_gas_pipeline_project` | Project lifecycle, capacities, FERC docket references, project dependencies, and Gulf Coast takeaway context |
| [`eia_lng_liquefaction_capacity_texas_2026_q3.csv`](../../data/reference/us/eia_lng_liquefaction_capacity_texas_2026_q3.csv) | Texas train rows in Existing & Under Construction plus Texas rows in Approved, 3Q 2026 | 20 | `lng_project_capacity_record` | Terminal/train capacity, operator, status, expected service timing, DOE/FERC-authorized quantities and dockets |

The pipeline-project and liquefaction files add 85 rows. The outputs preserve source fields or normalized source columns, use snapshot-stable keys, and carry EIA attribution, source workbook URLs, source/output SHA-256 digests, explicit geographic/status filters and limitations in their sidecars. Original workbooks remain in the ignored `data/reference/downloads/` cache.

## Execution and evidence

- `scripts/acquire_eia_pipeline_project_data.py` downloads or reuses the three official XLSX workbooks, filters Texas records, emits CSVs/manifests, and enforces the 50 MiB tracked-reference limit.
- `scripts/import_public_reference_data.py` defaults to a read-only preflight. `--apply` posts only files with documented reuse terms and explicit Registry mappings. It deliberately excludes the BCER well-application file because its ArcGIS item restriction note conflicts with the open catalogue/licence.
- Preflight covered 42 selected datasets and 287,653 records. Across all files: zero output hash/count mismatch, parser rejects, missing keys, or duplicate keys. The held BCER file remains one additional excluded artifact.
- The local Registry API returned healthy through `http://127.0.0.1:4173`; all 42 datasets imported with 287,653 accepted rows and zero rejected rows. The public Registry list returned 42 distinct hashes and the same total record count. Three newly acquired EIA entities were queryable at counts 22 liquids, 43 natural-gas pipeline, and 20 LNG capacity records.
- Final tracked reference data occupied 52,423,230 bytes of 52,428,800 bytes before the README update; do not acquire more tracked data until the remaining budget is recalculated.

Detailed source discovery and rights classification are in [`open-data-opportunities-2026.md`](../research/open-data-opportunities-2026.md). API dataset IDs, counts, URLs and hashes are in [`public-data-import-results.csv`](../research/public-data-import-results.csv); import procedure is in [`open-data-import-guide.md`](../research/open-data-import-guide.md).

## Limits and next acquisition order

These EIA records are project summaries, not pipeline centerlines, facility geometries, proof of construction progress, in-service observations, ownership/title, capacity nominations, or real-time flows. State/region strings are screening context only; no project geometry was supplied. Public data are not automatically verified against developer filings by this project.

Do not use these samples to claim RRC permit/well integration, source-system equivalence or human time savings. The BCER application snapshot remains on hold. At the time of this iteration, next priorities were EIA field-level gas storage, FERC pipeline financial/operating filings and BOEM/BSEE offshore asset records. EIA storage was researched and acquired under [iteration 5](open-data-expansion-iteration-5.md); FERC and BOEM/BSEE remain research candidates. AER and New Mexico OCD are useful source leads, but their downloadable data need item-specific open reuse terms verified before ingestion. Texas RRC fixed-width records remain outside the data plan until the current item-specific rights conflict is resolved.

This iteration adds data context; it does not close plan gate 76 (human pilot value) or the remaining release and rights gates.
