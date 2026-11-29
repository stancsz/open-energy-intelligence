# Implementation status

Checked locally on 2026-11-29. This file separates shipped source code from behavior requiring a live or human acceptance run.

## Review snapshot

- Portfolio and clean-room: 95 unique names on selected official pages are source-linked; no Enverus code, private data or RRC records are bundled. This is not full portfolio parity.
- Build and import handling: 20 local backend tests cover malformed and rejected inputs; Python compile, frontend build, npm audit (0 findings), local Compose health and hosted GitHub Actions pass. All Markdown links resolve and git diff check is clean.
- RRC rights: the site-wide noncommercial copying policy and GIS FAQ leave transformed-record use unresolved; source files remain outside Git.
- Human value gate: the run sheet, results template and rights-request draft are ready. No rights-cleared task snapshot or real operator measurements exist. README makes no time-saving, full-coverage or parity claim.
- Delivery decision: keep the gate open until rights-cleared source evidence and the matched human pilot meet the plan criteria.

| Area | Status | Evidence / remaining check |
|---|---|---|
| Public product, workflow and support-name inventory | Implemented as a documented public-name snapshot | `product-catalog.csv`; 95 unique rows with source URL, row locator, status basis, rights dependency, confidence and open capability. Not a definitive active SKU or entitlement list; the third-party data-provider variants in the Data Catalog are licensing dependencies, not owned Enverus software products. |
| Local provenance model | Implemented | PostGIS schema retains dataset terms label, data-as-of date, SHA-256, retrieval time, source fields, location datum/reliability and row-level import issues. |
| CSV / GeoJSON / point Shapefile intake | Implemented and exercised | Unit tests cover CSV, GeoJSON, point Shapefile/NAD83 and permit number plus sequence handling. Live CSV multipart import accepted valid well and permit rows, retained the composite permit key, and recorded two invalid coordinate rows with distinct reasons. |
| Filter, map selection, record detail, catalog search, export | Implemented; API and UI checked | Compose runtime returned synthetic and source datasets; the UI has a source-dataset selector and accepts exact `west,south,east,north` WGS84 bounds as well as map dragging. A browser UI run applied one exact task box and returned the expected 3 records; invalid bounds produced a clear error and preserved the prior result. Dataset-scoped API filters and CSV/GeoJSON exports were checked against twelve boxes from one exact RRC snapshot. Map outline is illustrative and for screening only. |
| Synthetic demo | Implemented | `data/sample/texas-synthetic-assets.geojson`; 12 fabricated points, clearly labelled as synthetic. |
| Bounded RRC public-map reader | Implemented and live-import checked | `backend/app/rrc_source.py` limits requests to a Texas WGS84 box up to 0.1 degrees per side, 1,000 features and 50 MB; it writes a manifest/digest and refuses repository output paths. One 27-feature RRC map-layer snapshot imported with 27 accepted, 0 rejected; source keys, API values, OBJECTIDs, reliability and geometries matched 27/27. The file stayed in the system temp folder and was not committed. |
| Twelve-box source-to-filter/export technical check | Passed for tested map layer | Using exact snapshot SHA-256 `23a7d95f1f4d2975f7a745e16fda695f1da099b36eaa3ecf21f4b620ac2a7567`, all 12 box queries matched the source `UNIQID` set in the dataset-scoped asset API, CSV export and GeoJSON export; 69/69 task-selected records matched source fields and point geometries. The full 167-feature snapshot imported without rejects. Task bounds and aggregate results are in `rrc-map-pilot-tasks.json` and `rrc-map-technical-results.csv`. This is not a user benchmark or a blind holdout. |
| Exact spatial-edge behavior | Known limitation recorded | The RRC service returned 27 features for the tested box; one returned coordinate was about 0.3 m outside the eastern boundary. The app's exact WGS84 bbox filter returned 26. Avoid edge-adjacent cases in benchmark tasks or score them by returned geometry. |
| RRC county ZIP / statewide API / daily permit archive | Binary files not acquired; source listing verified | The current RRC download page lists no-charge county well ZIPs, statewide API data and daily permit files and says the downloads have moved to HTTPS. A shell request to the linked MFT host still fails TLS in this environment. The bounded map service only covers well-location points and does not provide operator, county, permit or production attributes. |
| RRC fixed-width permit import | Not implemented | Convert an authorized file to CSV or GeoJSON; do not infer an undocumented parser mapping. |
| RRC reuse / redistribution terms | Unresolved after policy review | The RRC site policy permits noncommercial copying subject to unaltered/non-misleading use unless an individual item says otherwise; its GIS FAQ says digital map data are for RRC internal use. No clear permission to transform or redistribute this dataset was found. Source label remains public-record-terms-unverified; no RRC file is in Git. |
| 12 matched public-portal tasks | Human pilot not run | No rights-cleared operator/county/permit snapshot, human timing data or prospective holdout result exists. The map exactness check does not satisfy this gate. A run sheet and blank results template are ready; no speed, complete coverage or commercial parity claim is supported. |
| Public source repository / hosted application | Source published; app not hosted | Public code repository: https://github.com/stancsz/open-energy-intelligence. Hosted quality-gates passed on commit 34a583e (run 46289805893) with checkout/setup-node v7 and no Node 20 runtime warning. The local app is not deployed. No RRC source data are included. |

## Verification log

Update this table only with observed command output. A source build is not a Compose runtime proof; the human pilot is a separate value gate.

| Check | Result |
|---|---|
| Catalog CSV parsing | 95 unique product/support/workflow rows parsed after the evidence and rights columns were added. |
| Import failure paths and hosted CI | Local backend tests include invalid coordinates, duplicate source keys, malformed GeoJSON, non-point features and rejected RRC responses. The workflow passed backend tests, npm audit and frontend build on commit 34a583e (run 46289805893); the app itself is not deployed. |
| Backend unit tests | `.venv\\Scripts\\python.exe -m pytest backend\\tests -q` passed: 20 tests, including small-area query limits, transfer-limit rejection, RRC unique-key handling and dataset-scoped filtering. |
| RRC bounded-reader live smoke | `python -m backend.app.rrc_source --bbox=-101.95,32.01,-101.94,32.02 --output <outside-repo>.geojson` retrieved 27 features. GeoJSON SHA-256 `591e88dac1da9cbd41aebbc3cf7704f51db524682b2ac7e9723ed8f62d1f6b96`; manifest recorded UTC retrieval time and query parameters. |
| Real RRC source mapping audit | Passed only for the bounded GIS well-location layer: 27/27 source IDs and retained fields/coordinates matched. County download and permit/API file mappings remain unverified. |
| Frontend build | `npm run build` passed after dataset scoping and exact WGS84 bounds entry were added. |
| Final Compose rebuild and runtime health | `docker compose up -d --build` completed after exact-bounds UI changes; API `/api/v1/health` returned `{"status":"ok","database":"ok","version":"0.1.0"}`; dataset list and dataset-scoped filters were exercised. |
| Browser UI exact-bounds check | `RRC-MAP-01` accepted exact WGS84 bounds and rendered 3 expected points; invalid zero-width bounds showed a validation error and kept the prior result. |
| 12-box technical exactness check | 12/12 boxes matched the source snapshot in the asset API and both exports; 69/69 selected-record checks matched the captured source fields and point geometries. |
| 12-task human baseline / holdout | Pending; not inferred from importer tests or API response time. |
