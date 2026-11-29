# OpenEnergy Intelligence — project plan

**Status:** Local MVP and bounded RRC GIS reader implemented; source-rights and matched-task pilot gates remain open
**Research snapshot:** 2026-11-29
**Repository:** `open-energy-intelligence`
**License:** Apache-2.0 for code; datasets retain their own terms

## Goal

Map Enverus's currently public product portfolio and support-listed aliases, then build a clean-room open-source energy intelligence project in a modular monorepo. The first runnable workflow is local basin and acreage screening for small upstream teams. This is a phased capability project, not a claim of full Enverus feature parity.

Enverus's public portfolio language shifts across industry segments, solutions, and workflow pages. Its November 2026 newsroom describes an alignment across Capital, Hydrocarbons and Power, while current public pages also list market, procurement, minerals, supply-chain and support workflows. The 95-row inventory is a dated snapshot of names on selected official pages, not a claim to cover every product, SKU or entitlement. Names, source locators, status uncertainty and clean-room capability candidates are recorded in `docs/research/product-catalog.csv` and `docs/research/source-audit.md`.

## R&D decision

**Question:** Can free public Texas regulator records support a useful local area-screening task while preserving source coverage and record-level provenance?

**Baseline:** Complete the same 12 screening tasks using the relevant RRC public map, well and permit views/files. Use the same regions, criteria and source snapshot in the application and manual arms. The baseline is the public regulator workflow, not an Enverus account or undocumented behavior.

**Prediction and primary metric:** On four untouched holdout tasks, the local workflow will have a median completion time at or below 50% of the manual baseline, with no reduction in correctness.

**Decision rule:** Continue the area-screening direction only if all four holdout tasks can be completed, the time threshold passes, and correctness is no worse than baseline. Otherwise preserve the evidence, identify the source-linkage or workflow failure, and revise the wedge before expanding product modules.

**Budget:** No fixed calendar estimate and no paid data subscriptions. Progress is controlled by the gates below. If a source requires payment or its use rights cannot be verified, keep it out of the package and use user-supplied data or clearly synthetic fixtures.

## Delivery phases

1. **Portfolio map.** Deduplicate official product names across the current Solutions, Product, Data Catalog and Support pages. Track portfolio, workflow, status evidence, source URL, data rights/dependency, confidence and a candidate open capability. Mark support-listed names whose current sales status is unclear.
2. **Source and rights audit.** Use the RRC no-charge downloads for the initial source adapter: county well layers, statewide API data and drilling-permit files. Retain source URL, retrieval time, file digest, source record ID, location reliability and terms status. Do not redistribute RRC files in this repository. Texas production is optional and lease-granular; never label it as well-level production.
3. **Local MVP.** Ship a Docker Compose app with FastAPI, PostgreSQL/PostGIS and a React/TypeScript client. Support CSV, GeoJSON and zipped point shapefile imports, source metadata, validation/quarantine, spatial and attribute filters, record details, product catalog search, CSV/GeoJSON export and synthetic demo data. The local map uses no third-party basemap or telemetry.
4. **Validation and expansion.** Freeze 12 tasks and the portal baseline, tune on eight and hold four out. Record task time, correctness, missing records, rejected rows and provenance coverage. Only after the gate passes, rank next modules by user value, data rights/availability, dependency and cost. Candidate families are upstream forecasting/subsurface, power and renewables, trading/risk, source-to-pay, minerals and energy transition.

## Interfaces and data flow

- `GET /api/v1/products` returns the evidence-backed product inventory and status labels.
- `POST /api/v1/imports` accepts CSV, GeoJSON or a ZIP containing point shapefiles plus the dataset name, source URL, license/terms label and data-as-of date. It returns accepted/rejected counts and row-level validation issues.
- `GET /api/v1/assets` filters by text, county, operator, record type and optional WGS84 bounding box; `GET /api/v1/assets/{id}` returns the record and its source metadata.
- `GET /api/v1/export` emits the current filtered result as CSV or GeoJSON.
- Normalized records preserve a stable source key, source dataset, retrieval time, data-as-of date, location datum/granularity, licensing state and source attributes. Invalid coordinates and malformed rows are quarantined with reasons; imports never silently drop rows.

## Acceptance gates

- Product catalog: every deduplicated offering from the selected official pages is recorded; status uncertainty is explicit and each row has a source link.
- Source handling: supported RRC field mappings are documented; each displayed row exposes source and location granularity. Every input row is either imported or reported as rejected.
- MVP workflow: a clean Docker Compose start can load the synthetic sample, filter results by map extent and fields, inspect provenance, search the catalog and export CSV/GeoJSON.
- Correctness: a fixed audit sample is compared with its exact source records. Normalization preserves identifiers and source values; mismatches are reported rather than hidden.
- Pilot value: four holdout tasks all complete, median task time is no more than half the manual baseline, and correctness does not regress. This is a pilot result, not evidence of broad market superiority.
- Release: CI/build and import failure paths pass; data and asset rights are audited; README claims distinguish shipped behavior, synthetic examples and unverified benefits.

## Current gate ledger — 2026-11-29

| Gate | State | Evidence / open condition |
|---|---|---|
| Portfolio map and clean-room boundary | Partial pass | `docs/research/product-catalog.csv` has 95 unique names found on selected official pages, with per-row evidence locator, status basis, rights dependency, confidence and candidate open capability. It is not a complete product, SKU or entitlement list. Third-party Data Catalog providers are licensing dependencies, not Enverus-owned software products. |
| Local MVP workflow | Implemented and runtime checked | Compose API/database/web are healthy; synthetic data, RRC snapshot scoping, map filtering, product search and filtered exports were exercised. The UI supports selecting a source dataset and entering exact WGS84 bounds. |
| RRC source parsing and provenance | Partial pass | One bounded public GIS map-layer snapshot imported 27/27 records with exact source ID/field/geometry comparison. No county ZIP, statewide API file, daily permit file or fixed-width permit file was acquired. |
| RRC map source-to-filter/export exactness | Passed for the tested snapshot | Twelve WGS84 boxes over the same 167-feature source snapshot matched source IDs in dataset-scoped API results, CSV and GeoJSON; all 69 records selected by those boxes matched source fields and point geometries. See `docs/research/rrc-map-pilot-tasks.json` and `docs/research/rrc-map-technical-results.csv`. This does not test human task time or broader field coverage. |
| RRC data rights | Open | The RRC site policy gives general noncommercial copying permission with limits; its GIS FAQ says digital map data are intended for RRC internal use. Permission to transform or redistribute this dataset is unresolved. Source files remain outside Git. |
| Twelve matched tasks and four human holdouts | Open | No human portal timing run, matched baseline or prospective holdout result exists. The tested map layer lacks operator, county and permit attributes and its reuse rights are unresolved, so it is not a suitable cleared pilot snapshot. The run sheet and results template are ready, and a rights-request draft is prepared but unsent. |
| Module expansion | Not started by decision rule | Do not claim or implement broad parity modules until the source and pilot gate is answered. |

## Boundaries and reviewed risk

- No Enverus source code, private data, branding, restricted product account, access-control bypass or vendor dataset is used. REA is reserved for public or explicitly authorized artifacts; the product catalog is reconstructed from public evidence.
- Texas RRC production is reported by lease, may be revised and has a reporting lag. Spatial/source coverage and well-to-permit linkage must be demonstrated against portal tasks before the MVP is credited with end-to-end coverage.
- **Independent plan review:** Spot Advisor recommended proceeding with the RRC permit/well map and identified source coverage/linkage as the key evidence gap. Review consultation: `d95a855028f2402c97225c45514a2067`.

## Implementation update — 2026-11-29

- Implemented the first clean-room module in this repository: a 95-entry public product/workflow/support-name catalog; a local FastAPI + PostGIS API; a React field-desk UI; CSV, GeoJSON and point Shapefile intake; source metadata and row-level rejection records; map dragging and exact WGS84 extent entry; attribute filters; record inspection; and filtered CSV/GeoJSON export.
- Added a 12-record synthetic Texas demo fixture, Compose startup, contributor checks and a local Apache-2.0 code license. The interface is an independent product and does not use vendor branding or external map tiles.
- Added a bounded RRC public-map reader that accepts only a small Texas WGS84 box, caps response size/count and writes a digest manifest outside the repository. A 27-record live snapshot imported 27/27 rows and matched all `UNIQID`, API values, object IDs, reliability codes and output coordinates against the exact response.
- Added dataset-scoped map/API/export filtering so multiple imported snapshots can be compared independently. A frozen task manifest defines twelve boxes over one 167-record snapshot; all 12 source-ID sets matched the application filter and both CSV/GeoJSON exports, with 69/69 selected-record source-field and point-geometry checks.
- Recorded the RRC service spatial tolerance: one selected feature was about 0.3 m outside the exact eastern edge, so the local exact-bounds filter returned 26 rather than the 27 service-selected records. Benchmark windows must avoid such edges or score returned geometry explicitly.
- The current RRC download page lists the official free datasets and says files moved to HTTPS, but shell TLS to its MFT host still fails in this environment. The bounded public map layer does not provide operator, county, permit or production fields, so statewide API, permit, fixed-width and county ZIP mappings remain open. The human portal timing/correctness pilot is also unverified; the twelve-box technical check does not substitute for it.
