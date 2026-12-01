# USGS DOWDB bounded orphan-well workflow

**Status:** Optional public-source adapter implemented; small-area API query checked on 2026-11-29  
**Source release:** [United States Documented Orphaned Well Database 2026](https://www.usgs.gov/data/united-states-documented-orphaned-well-database-2026), DOI [10.5066/P13FHBYG](https://doi.org/10.5066/P13FHBYG)  
**API:** [USGS DOWDB API documentation](https://energy.usgs.gov/dowdb/api-doc/)  
**Terms:** The USGS release metadata marks the work **CC0 1.0 Universal**. The adapter records that source label and preserves the published source fields.

## Purpose and boundary

This optional adapter makes a small, real, rights-documented orphan-well dataset available to the existing GeoJSON import and provenance flow. It supports county, state, status, type, location, source and source-date screening for the DOWDB population. The 2026 release describes 130,121 documented orphan wells in 28 states; its source population and state-specific orphan definitions can change across releases.

DOWDB is a separate demonstrator. Its population, task and baseline do not represent the Texas Railroad Commission portal pilot and receive **no credit** toward the RRC 12-task baseline or four human holdouts. The documented API schema has no distinct operator or permit field. A well name can contain operator-like text, but the adapter does not parse or promote it to an operator field.

The repository includes one small USGS CC0 snapshot: 27 points returned for an 0.08-degree box in Andrews County, Texas. It is a Data Registry example, not the whole Texas inventory. A normal download writes a GeoJSON file and sidecar manifest outside the repository. Keep the sidecar with the GeoJSON: it records the query, retrieval time, output digest, per-page source-response digests and each row's published `data_file_date` values.

## Bounded download

From the repository root, select one state and a small WGS84 bounding box. Each side must be no longer than 0.1 degrees, the record cap is at most 1,000, each response page is capped at 10 MB and the total response is capped at 50 MB.

```powershell
.venv\Scripts\python.exe -m backend.app.usgs_dowdb `
  --state Alabama `
  --bbox=-88.02,30.22,-88.01,30.24 `
  --output "$env:TEMP\dowdb-alabama.geojson" `
  --max-records 1000
```

The adapter uses documented GET filters (`state`, longitude and latitude ranges), pages in stable `record_key` order and probes one extra row when the record cap is reached. If more records exist than the selected cap, it fails with a request to narrow the area instead of returning a partial snapshot as complete. Use `--force` only when intentionally replacing both output files.

To refresh the tracked public CC0 example, use the dedicated `data/reference/public_snapshots/` folder and the explicit `--allow-tracked-public-data` flag. The flag is rejected for every other in-repository output path. The repo includes only the 27-row Andrews sample; it does not bundle a statewide download.

Upload the resulting GeoJSON through **Add data** or `POST /api/v1/imports`, using the official USGS release page as the source URL, `documented` as the rights state, and the CC0 label above as the terms label. The normal importer stores the GeoJSON digest and source fields. Its dataset-level digest is for the transformed GeoJSON; the sidecar's page digests identify the exact API responses used to create it.

## Mapping and caveats

| DOWDB field | Local asset field | Handling |
| --- | --- | --- |
| `record_key` | `source_key` | Stable source-row key for this release; retained as an integer field and string import key. |
| `well_name`, `well_number` | `name` | Name is displayed as supplied; no operator parsing is attempted. |
| `county` | `county` | Preserved from the USGS record. |
| `status` | `status` | Preserved from the USGS record; the source's status definition is not normalized. |
| `type` | `attributes.type` | Kept as the source's well type. `record_type` is set separately to `documented_orphan_well`. |
| `longitude`, `latitude` | Point geometry | Stored in WGS84 axis order as `[longitude, latitude]`. |
| All documented API columns | `attributes` | Original values remain available on the imported asset. `source`, identifiers, federal-owner fields and per-row date are not discarded. |

USGS describes some coordinates as converted from source records and states that well-level federal ownership estimates are not official. Coordinate accuracy is not independently verified here. Orphan definitions differ by state, and current responsibility or well status must be confirmed with the appropriate agency before a remediation, legal, engineering or investment decision. The dataset is not an operator/permit cross-reference and does not demonstrate the field coverage or end-to-end correctness of a commercial energy-intelligence product.

## Verification

- Offline tests cover bounds, state and pagination parameters, source-field preservation, coordinate checks, over-cap refusal, sidecar digests and repository-path refusal.
- A live, small Alabama-area CLI download returned one record and produced one page-digest entry. The GeoJSON digest matched its sidecar; the existing import API accepted the row and preserved its USGS key, county, status and rights/source provenance. A later Texas Andrews query returned 27 records and was checked into `data/reference/public_snapshots/` with source-response and output hashes. No statewide bulk export was requested. See `implementation-status.md`.
- Repository output remains denied by default. The opt-in flag is limited to `data/reference/public_snapshots/`; it cannot be used to write into raw downloads or arbitrary repository paths.
- The USGS adapter has no RRC dependencies and does not change the RRC rights or human-pilot gate.
