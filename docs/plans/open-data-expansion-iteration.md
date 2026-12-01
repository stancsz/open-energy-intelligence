# Open-energy public-data expansion iteration

**Status:** Acquisition complete for this iteration; follow-on work is tracked in [iteration 2](open-data-expansion-iteration-2.md).
**Checked:** 2026-11-29
**Scope:** Add real, freely reusable Canadian reference data that supports the existing clean-room energy workflows.

## Research question

Which officially published Canadian data sources can fill the repository's current upstream, land/tenure, midstream, and supply-context gaps while keeping source terms, vintage, keys, and limitations inspectable?

## Baseline

The current catalog contains real EIA, EPA, LBNL, OpenEI, and USGS references, including a 27-record CC0 orphan-well snapshot. The openly reusable tracked datasets are predominantly United States focused. The project has no rights-cleared Canadian geology, petroleum-tenure, pipeline-throughput, or regional oil-supply extract. Texas RRC fixed-width well/permit/production data remain excluded because source-specific reuse rights and the planned human pilot are unresolved.

## Candidate sources and target workflows

| Official source | Intended workflow | Known boundary to validate |
|---|---|---|
| Canada Energy Regulator (CER) Formation Tops | Well/formation context for frontier subsurface screening | Only non-confidential wells under CER federal jurisdiction; not a complete Canadian or Alberta well inventory |
| CER Estimated Crude Oil Production by Province | Supply trend and market-context scenarios | Estimated provincial aggregates; not asset/operator production or a price forecast |
| CER Pipeline Throughput and Capacity | Midstream capacity and flow context; pipeline/netback scenario inputs | System-level time series and reporting units vary by pipeline; not parcel-level capacity or live nominations |
| CER OGOA Current Operating Licence Holders | Company/operator reference for frontier regulatory screening | Annual northern operating licences; not a global operator master or proof of current activity outside the license year |
| Crown-Indigenous Relations and Northern Affairs Canada (CIRNAC) Oil and Gas Rights | Northern petroleum tenure and rights screening | Northern Canada rights boundaries only; not a Canada-wide or Alberta ownership layer |
| Government of Alberta Petroleum and Natural Gas Agreements | Land/tenure screening and reviewed entity linking | Agreement-case polygons and status fields; not a legal title opinion or surface-rights layer |
| Government of Alberta Non-Crown Mineral Ownership | Mineral-rights context for land screening | Non-Crown holdings only, including federal areas; does not identify every underlying owner or replace land-title research |
| Government of Alberta Oil Production by Municipality | Regional activity and market context | Annual municipal aggregates; not well- or lease-level production |
| Statistics Canada Installed Plants, Annual Generating Capacity by Type | Provincial power supply and generation-capacity context | Aggregated capacity series; not a geocoded plant or interconnection inventory |

The table is the original candidate set; the acquisition state and actual outputs are recorded in the completion note below. Sources not present in the tracked artifacts remain research leads.

## Prediction, measurements, and budget

The highest-fit candidates will be retrievable without a paid subscription and carry an explicit Open Government Licence (Canada or Alberta). Each acquired asset will have an official source URL, licence/attribution, retrieval and source dates, exact query or resource name, input/output SHA-256, field/key summary, row or feature count, coordinate reference where spatial, and workflow-specific limitations.

Use the current reference-data inventory as the baseline. Measure new source coverage by distinct workflow family with a usable, license-cleared file/API artifact, not by download count. Limit this iteration to eight dataset families, bounded spatial subsets where full boundaries are not practical, no paid services, and no more than 50 MiB of tracked data. Original downloads may remain in the existing Git-ignored `data/reference/downloads/` path.

## Decision rule and failure handling

Acquire and track a source only when (1) an official Canadian government catalog or data page names the publisher and an explicit open licence, (2) the published resource or service can be downloaded without a paid account, and (3) its schema and scope support a named existing workflow. If an item lacks an explicit licence, cannot be fetched reliably, or does not expose enough metadata to validate the payload, record it as a research lead and do not redistribute its rows. Preserve every source row in a small bounded sample or a source-faithful full CSV; do not infer asset, permit, operator, ownership, production, or geometry attributes absent from the source.

Success means at least three newly acquired, distinct Canadian data families pass the rule and have reproducible manifests plus an import note. Fewer is acceptable if rights or reliable access fail; do not lower the rule to hit the count. This iteration does not close the RRC rights/join gate, the 12+4 human pilot, hosted CI, independent QA, or any product-parity claim.

## Completion evidence

The iteration acquired 26 CSV/GeoJSON assets across eight source families: CER formation tops, crude and gas production, and pipeline throughput/attributes; British Columbia active tenure tables and a BC well-application snapshot; Ontario petroleum wells; Alberta petroleum agreements; and Statistics Canada installed generating capacity. Seven families have reconciled open-licence evidence. The BC well-application sample stays conditional because the public catalogue and ArcGIS item description carry different access statements.

Every acquired table has a derived, unique `source_key` and per-file Registry import metadata. An offline Registry parser pass accepted 32 Canada/U.S. assets across the original iteration and its follow-on source refresh, with zero missing keys, row parse rejects, or duplicate source keys. The combined tracked-reference tree was 51,885,964 bytes (49.49 MiB), below the 52,428,800-byte cap. No data were imported into the app database. See [`data/reference/README.md`](../../data/reference/README.md), the [import guide](../research/open-data-import-guide.md), and [iteration 2](open-data-expansion-iteration-2.md).

## Verification plan

- Re-read each official record and licence on the acquisition date; distinguish source-page access from reuse rights.
- Check every source file hash, output hash, row/feature count, stable-key uniqueness where a key exists, and source-vintage fields against its sidecar manifest.
- For geographic samples, retain the exact query, request and output digests, request and report the stated CRS, and validate coordinate ranges after reprojection.
- Use the existing Data Registry import contract or an existing workflow adapter; do not create speculative relationships between Canadian and US records.
- Update the data catalog, reference-data README, product/workflow map, and plan acceptance audit with acquired versus researched status.
- Re-run the affected data extraction/validation checks and current local quality gates after material edits. Keep local checks separate from hosted CI and nonauthor review.

## Source links

- [CER Formation Tops](https://open.canada.ca/data/en/dataset/9573c76f-3987-4ef7-afda-b7f8a45d96ed)
- [CER Pipeline Throughput and Capacity Data](https://open.canada.ca/data/en/dataset/dc343c43-a592-4a27-8ee7-c77df56afb34)
- [CER Estimated Crude Oil Production by Province](https://open.canada.ca/data/en/dataset/f83f252c-bb16-439d-8441-5a4157b924fd)
- [CER OGOA Current Operating Licence Holders](https://open.canada.ca/data/en/dataset/f4428d3b-39dd-4a9c-9c23-e6e41bc15bf5)
- [Alberta Petroleum and Natural Gas Agreement](https://open.canada.ca/data/en/dataset/0cd8aae3-f499-4227-90bb-a26fe377ea88)
- [Alberta Non-Crown Mineral Ownership](https://open.canada.ca/data/en/dataset/7cab5302-83df-4469-9f83-08928cd1a145)
- [Alberta Oil Production by Municipality](https://open.canada.ca/data/en/dataset/12f0f376-4289-4d4e-b30a-f48a91927128)
- [CIRNAC Oil and Gas Rights](https://open.canada.ca/data/en/dataset/208ddd6d-dea8-4d1c-bf62-5b49e8983a51)
- [Statistics Canada Installed Plants, Annual Generating Capacity by Type](https://open.canada.ca/data/en/dataset/342954dc-cacd-4ee9-9cc2-96d389050ad9)
