# OpenEnergy Intelligence

[English](README.md) · [简体中文](README.zh-CN.md)

An agent may finish a production backtest but still leave an analyst without a saved receipt when its host blocks file writes. OpenEnergy gives agents local CLI and MCP workflows for backtesting and asset screening, with results they can independently verify.

This is an independent clean-room project inspired by public descriptions of energy data workflows. It is not affiliated with Enverus or the Texas Railroad Commission (RRC). It contains no vendor source code, private product data, restricted credentials, or redistributed regulator files. **The bundled map fixture is synthetic and must not be used for operational decisions.**

## Quickstart: ask Codex to screen public incidents

This example prepares an isolated local database from a hash-pinned Saskatchewan public snapshot. Docker Compose and network access are needed for this one-time snapshot preparation; the screening CLI itself is local and makes no network requests. Use a new Compose project and output directory if these paths already exist.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\Activate.ps1
python scripts\demo_saskatchewan_corridor.py --project oe-agent-cli-screen --web-port 4181 --db-port 15436 --output-dir data\reference\downloads\agent-cli-screen-demo --no-browser
$env:DATABASE_URL = "postgresql://openenergy:openenergy-dev-only@127.0.0.1:15436/openenergy"
```

**Caller and request:** Open this repository in Codex and ask: “Use only the local OpenEnergy CLI; do not use the website or fetch data. Screen reported incidents in the WGS84 bounds `-108.5,52,-107.5,53`; save a CSV and JSON receipt. Independently verify 53 rows, unique `(dataset_id,source_key)` keys, bbox/type, the artifact SHA-256, source rights, and the centroid location warning. Do not infer incident-to-pipeline attribution. Return the receipt and artifact paths.”

**Invocation:**

```powershell
$env:DATABASE_URL = "postgresql://openenergy:openenergy-dev-only@127.0.0.1:15436/openenergy"
.\.venv\Scripts\python.exe -m backend.app.cli assets screen --bbox=-108.5,52,-107.5,53 --record-type=reported_incident --output=data/reference/downloads/agent-cli-screen/incidents.csv --receipt=data/reference/downloads/agent-cli-screen/incidents.json
```

**Expected result:** exit `0` with an `openenergy.asset-screen/v1` receipt, `record_count: 53`, and both files at the requested paths. Codex independently checks rows/keys, bbox/type and SHA, then reports source/location caveats. Zero matches succeed; errors return JSON `code` and `next_action` on stderr. See the [agent CLI contract](docs/research/agent-cli-screen-contract.md) for fields, limits and recovery actions.

## Quickstart: run a production-history backtest through Codex MCP

This calculation uses only the inputs in the request. It does not need Docker, a database, internet access, vendor credentials, or human approval. Install the optional MCP SDK, then register the local stdio server from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-mcp.txt
codex mcp add openenergy -- .\.venv\Scripts\python.exe -m backend.app.mcp_server
```

Restart Codex after adding the server. **Caller and request:** ask Codex: “Use the OpenEnergy MCP server only. List the available workflow, describe `production-history-backtest`, then run the three-month example below. Save the complete returned envelope as `data/reference/downloads/iteration15/production-history-backtest.json` if your host allows writes to that path; otherwise return the full envelope and say the receipt was not saved. Independently recompute MAE, RMSE, WAPE, bias, MAPE and interval coverage from the inputs. Report the source-reference and calibration limitations. Do not call an HTTP API or wait for human approval.”

**Invocation:** call `list_workflows`, `describe_workflow` with `workflow_id: "production-history-backtest"`, then `run_workflow` with:

```json
{
  "workflow_id": "production-history-backtest",
  "inputs": {
    "series_name": "Synthetic producing well backtest",
    "product": "oil",
    "observations": [
      {"period":"2026-01","actual_volume":"1500","low_forecast_volume":"1400","central_forecast_volume":"1500","high_forecast_volume":"1600","actual_source_ref":"synthetic:actual-2026-01","forecast_source_ref":"synthetic:forecast-2026-01"},
      {"period":"2026-02","actual_volume":"1400","low_forecast_volume":"1300","central_forecast_volume":"1380","high_forecast_volume":"1450","actual_source_ref":"synthetic:actual-2026-02","forecast_source_ref":"synthetic:forecast-2026-02"},
      {"period":"2026-03","actual_volume":"1290","low_forecast_volume":"1200","central_forecast_volume":"1300","high_forecast_volume":"1400","actual_source_ref":"synthetic:actual-2026-03","forecast_source_ref":"synthetic:forecast-2026-03"}
    ]
  }
}
```

**Expected result:** a complete JSON result with normalized inputs, calculated metrics, units, method, limitations, preserved source references, workflow/engine versions, and input/output SHA-256 digests. Check MAE `10`, RMSE `12.909944`, WAPE `0.72%`, bias `-0.24%`, MAPE `0.73%`, and inclusive low/high coverage `100.00%`. Recompute the metrics independently before accepting the result. Ask Codex to save the envelope as a receipt only when its host allows writes to that path; if writing is blocked, it must return the full envelope and explicitly report that no receipt was saved. Source references are caller-supplied labels, not verified documents; low/high bounds are not probability intervals. Validation errors name the offending field or period and provide a recovery hint. See the [workflow engine evidence and limitations](docs/research/workflow-engine.md#agent-mcp-execution).

The agent receives and checks the result directly. A saved receipt is optional and depends on the host's file-write policy:

```mermaid
flowchart TD
    agent["Codex agent"] -->|stdio MCP| server["OpenEnergy MCP"]
    server --> engine["Decimal engine"]
    engine -->|result| agent
    agent --> verify["Independent check"]
    agent -.->|"if host allows writes"| receipt["JSON receipt"]
```

For a human to inspect the completed sample, open [the local evidence viewer](http://127.0.0.1:4181/?demo=saskatchewan-corridor) after the agent run. It is optional and is not part of the agent task. Pipeline lines are publisher-described best-fit mapping geometry; some legacy incidents use a legal-subdivision centroid. These records do not establish incident-to-pipeline attribution.

Recoverable CLI error codes:

| Code | Caller action |
|---|---|
| `FILTER_REQUIRED`, `INVALID_FILTER` | Add a non-empty filter or correct the bounds, UUID, or CLI syntax. |
| `DATABASE_UNAVAILABLE`, `SCREENING_FAILED` | Start/check the local database, or inspect the API/CLI error and logs. |
| `LIMIT_EXCEEDED`, `EXPORT_TOO_LARGE` | Narrow filters; raise `--max-rows` up to 1,000 for the row cap. |
| `OUTPUT_EXISTS`, `OUTPUT_WRITE_FAILED` | Choose new paths; check permissions and free space after write errors. |
| `RESULT_CHANGED` | Rerun against a stable local snapshot. |

The demo stack is isolated and remains available for review. Stop its containers with `docker compose -p oe-agent-cli-screen down`; this preserves its database volume.

The next direction after this bounded backtest is not preselected: expand to another agent-executable workflow only after the held-out checks pass and target users confirm workflow execution is valuable relative to lawful data coverage. The present synthetic evaluation does not establish user value or time/cost savings. No 90% automation claim is made without a matched manual baseline.

Report bugs or data coverage gaps through [GitHub Issues](https://github.com/stancsz/open-energy-intelligence/issues). Include the version, error `code`, and reproducible steps using synthetic or shareable data.

## Optional post-run human review workspace

The full workspace is for a person who wants to inspect local records, provenance, evidence, or calculation results. It does not replace the Codex CLI task above.

Requirements: Docker Desktop or Docker Engine with Compose.

```powershell
docker compose up --build
```

Open [http://localhost:4173](http://localhost:4173). If the workspace is empty, choose **Load synthetic demo** to see the map, source inspector and exports. Import points using **Add data**. Choose **Workflow lab** for 16 cross-portfolio calculation workflows, including a user-supplied production-history backtest and JIB reconciliation, **Data registry** for non-spatial CSV/JSON/GeoJSON records, exact-match candidates and human-reviewed cross-source links, or **Evidence desk** to extract searchable PDFs and text locally and attach reviewed notes to exact source spans. A generic, explicitly mapped JIB CSV adapter is also available through the API. Both the web app and optional database development port are bound to loopback; they are not exposed to the LAN.

The API and its interactive documentation are available through the local web service:

- [http://localhost:4173/api/v1/health](http://localhost:4173/api/v1/health)
- [http://localhost:4173/api/docs](http://localhost:4173/api/docs)
- [Product catalog JSON](http://localhost:4173/api/v1/products)

To stop the services while preserving the local database, run `docker compose down`. `docker compose down -v` also removes the imported local database volume.

## What is implemented

- A public evidence-backed catalog of 134 named offerings, AI workflows, applications, modules and support aliases from selected official pages. Search by product, portfolio, workflow, public status, rights dependency and candidate open capability. It is a public-name inventory, not a definitive active SKU or entitlement list.
- Local PostgreSQL/PostGIS storage for imported points, dataset provenance and row-level import issues.
- CSV, GeoJSON `Point` / `LineString` / `MultiLineString`, and zipped point Shapefile imports. Select a CRS for CSV coordinates; `LAT83` / `LONG83` columns are recognized as NAD83. GeoJSON is WGS84. Shapefile coordinates use the `.prj` declaration, with NAD83 `LAT83` / `LONG83` attributes preferred when present.
- Field aliases for common API/well/permit identifiers, operator, county, status and coordinate fields. Permit number plus sequence form a composite key where available. Invalid coordinates, unsupported geometry, missing CRS and duplicate source keys are retained as rejected-row issues.
- Filters for text, record type, county, operator, source dataset and a drawn or precisely entered WGS84 map extent; record inspection with original attributes, reliability, datum, dataset terms, source URL and file digest.
- Filtered CSV and GeoJSON export. Export includes source dataset, rights state, original attributes and provenance fields.
- A responsive local map that renders point records and pipeline line geometries with an illustrative Texas outline for the synthetic demo; it uses no external tile service, geocoder or telemetry.
- An optional stdio MCP server with structured asset search/inspect/export tools and local deterministic production-history backtest discovery/execution. The backtest returns a versioned, hash-bearing receipt without a database write or human approval. See the [AI tool contract](docs/research/ai-tool-contract.md) and [Iteration 15 evaluation](docs/research/iteration-15-evaluation.md).
- A separate non-spatial entity registry for company, project, market, land, invoice or user-defined records. It preserves each source key and all submitted fields with dataset provenance; coordinates are not required.
- Caller-selected exact-match candidates across two registry datasets, with visible ambiguity and source provenance. Candidate generation does not create links or establish identity. Submitted cross-dataset links remain proposed until a person confirms or rejects them; no fuzzy matching is performed.
- Sixteen clean-room workflow modules: Arps production forecast, production-history backtest, field development schedule, mineral cashflow, land portfolio triage, midstream netback, OFS activity ranking, power site screening, interconnection queue triage, power-position scenarios, capital asset valuation, invoice exception audit, mineral check-stub reconciliation, mineral owner-decimal reconciliation, JIB statement reconciliation and emissions scenarios.
- A generic JIB CSV normalizer accepts an explicit six-column mapping, returns the canonical input contract with file-digest and row-number references, and does not retain the uploaded file or assume a vendor-specific format. See the [workflow engine notes](docs/research/workflow-engine.md).
- Strict workflow input schemas with unknown-field rejection, synthetic examples, explicit calculation methods and limitations. Each saved run stores normalized inputs/results, user-entered source reference strings, engine and workflow versions, canonical SHA-256 digests, replay linkage and append-only human approve/reject events.
- A local evidence desk for UTF-8 text, Markdown and searchable PDFs. It stores extracted pages, hashes the original bytes without retaining them, and records verbatim page/character spans, optional registry links, reviewer decisions and an append-only review history. It does not OCR, interpret title, validate legal conclusions or send documents to a remote service.
- A product-by-product coverage ledger for all 134 selected public catalog entries. It distinguishes implemented clean-room proxies from shared infrastructure and research-only entries and names a remaining gap for each product. These modules are independent capabilities, not implementations or parity claims for Enverus products.

### Importable public reference data

- [EIA-860 2025 Texas plant registry](data/reference/eia860_2025_texas_plant_registry.csv): 1,533 real Texas plant records for the **Data Registry** (`power_plant`, key `plant_code`, display field `plant_name`). Source latitude/longitude remain raw fields because the Plant sheet does not report their coordinate datum; this extract does not create map points.
- [EPA eGRID2023 subregion rates](data/reference/egrid2023_subregion_emissions.csv): 27 annual regional rows with source-field mapping and SHA-256 manifests. Convert the CO2e output rate from lb/MWh to kg/MWh by multiplying by `0.45359237`. These are annual 2023 averages, not real-time or marginal rates.
- [EPA GHGRP 2023 energy-facility registry](data/reference/epa_ghgrp_2023_energy_facilities.csv): 7,428 source rows from four reported emissions worksheets, ready for **Data Registry** (`ghgrp_facility`, key `source_key`, display `facility_name`). Rows retain their sheet scope; raw reported coordinates are not turned into map geometry.
- [OpenEI URDB approved-rate index](data/reference/openei_urdb_approved_rate_index.csv): 58,920 rate lookup rows for **Data Registry** (`utility_rate`, key `source_key`, display `rate_name`). This index omits the full tariff schedules and has no verified utility service-territory location, so it does not calculate bills or map rates.
- [USGS mine-waste v2 polygons](data/reference/usgs_national_mine_waste_v2_polygons.geojson): 764 CC0 polygon features with a source-hash manifest. The GeoJSON can be imported to the **Data Registry** by `Ftr_ID`; registry import stores geometry as source evidence and does not render a mine-waste map layer.
- [USGS DOWDB 2026 Andrews County snapshot](data/reference/public_snapshots/usgs_dowdb_2026_andrews_texas_orphan_wells.geojson): 27 CC0 orphan-well points with a source-response hash manifest. This small example can be imported to the **Data Registry**; it is not a full Texas inventory and has no distinct operator or permit field.
- [Saskatchewan public corridor importer](scripts/import_saskatchewan_corridor.py): fetches the official pipeline and reported-incident ArcGIS layers for a bounded WGS84 area, checks each source's stated Government of Saskatchewan Standard Unrestricted Use Data License (Version 2.0), records raw-page and normalized GeoJSON hashes, and locally imports both layers. The 2026-11-30 pilot retained 44 pipeline lines and 53 incident points; one ArcGIS ID candidate per layer was outside the exact AOI and excluded. The raw snapshot is Git-ignored and is not bundled. Run it with the API available at `http://127.0.0.1:4173`:

  ```powershell
  docker compose up -d --build
  python scripts/import_saskatchewan_corridor.py
  ```

  Then choose **Show Saskatchewan pilot area** in the map. Pipeline geometries are publisher-described best-fit mapping lines and can change; legacy incidents may be placed at a legal-subdivision centroid. This is an area-screening demonstration, not an engineering or incident-investigation record. See the [source and verification receipt](docs/research/iteration-14-saskatchewan-corridor.md).
- For a one-command isolated first run, use `python scripts/demo_saskatchewan_corridor.py`. It builds a separate Compose project on loopback ports 4174/15433, verifies a newly created database starts empty, fetches and hash-checks the pinned snapshot **before importing any rows**, checks the six documented local tasks, writes a source-preserving case bundle and benchmark receipt under the Git-ignored download cache, then opens the AOI in the browser. It leaves the named demo volume running for inspection; stop it with `docker compose -p oe-corridor-demo down`. If those ports are occupied, pass `--web-port` and `--db-port`. Snapshot hash changes fail closed until reviewed and deliberately re-pinned.
- The local **Data Registry** currently holds 71 documented-rights datasets / 501,541 records. Ignored snapshots include Texas production, plant generation, ERCOT and market series, weekly gas storage, LBNL queues, NLR ATB, produced-water samples, EIA-861 utility context, USGS mineral records, and USGS EGDB v2 Texas subsurface samples (6,164) plus joined analyses (114,320). Eighteen source-specific starter searches cover power, upstream, subsurface chemistry, prices, storage, queues and minerals, with a separate county-context view. These are dated research snapshots, not live feeds or validated facility joins; see the [latest data expansion](docs/plans/open-data-expansion-iteration-12.md).
- Registry Desk also has a Texas county power-context view: it matches EIA-861 utility rows by reported utility number and lists same-county queue requests as separate context. It does not assert address-level power service or assign queue projects to utilities.
- The [open energy data catalog](docs/research/open-energy-data-catalog.md) covers additional EIA and LBNL sources, USGS produced-water, geochemistry, well-log and orphan-well data, NLR ATB and reuse boundaries for public-access-only PHMSA/RRC sources. Original bulk source downloads stay in a local ignored directory.

## Import notes and rights

The map import form records the dataset name, optional public source landing page, data-as-of date, a rights state and a terms note. The Data registry accepts CSV, JSON record arrays and GeoJSON FeatureCollections, with a caller-selected entity type and source-key field. The Evidence desk accepts UTF-8 `.txt`/`.md` and text-searchable `.pdf` files up to 15 MB, preserves extracted text by page and lets the user attach exact quoted spans to registry entities. Original document bytes are not retained; extracted text and annotations remain in the local database. Scanned PDFs without extractable text need a separate OCR process, and table layout may not survive text extraction. Source URLs must not contain credentials, query tokens or fragments. The selected rights state is a provenance label supplied by the user; it is **not** a legal determination or permission to redistribute uploaded data. Files are processed by the local API, and the app has no remote upload service or external map dependency. Map and registry uploads are limited to 100 MB by default. Rejected rows and their original values remain inspectable in the local database. See [evidence-document notes](docs/research/evidence-documents.md).

The [RRC free downloads page](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/) lists no-charge data such as county well layers, statewide API data, drilling permit files and production downloads. No RRC file is bundled here. A no-charge download does not by itself establish redistribution rights. The RRC's [digital map guide](https://www.rrc.texas.gov/media/kmld3uzj/digital-map-information-user-guide.pdf) warns of missing historical identifiers and location limitations; retain its reliability field and check individual source records. The [Public GIS Viewer disclaimer](https://www.rrc.texas.gov/resource-center/research/gis-viewer/) says map data are informational, non-authoritative and may not be suitable for legal, engineering or surveying use. Treat map coordinates as approximate screening points and verify important records with authoritative source documents. The app does not automatically parse RRC fixed-width drilling-permit files. A separate [MAF016 reader](docs/research/rrc-maf016-workflow.md) parses the 240-character ASCII statewide API layout and reports candidate API-key links to point data. A guarded OGA049M CLI writes selected permit fields and source-hashed metadata outside the repository after an explicit rights-state assertion. Both readers have synthetic-only verification; neither proves current-file compatibility or a real well-to-permit join. Run them only when the exact source terms permit the planned local transformation.

For a separate CC0 orphan-well demonstrator, the bounded [USGS DOWDB adapter](docs/research/usgs-dowdb-workflow.md) fetches a small state-and-area query to GeoJSON with a digest manifest. It does not supply distinct operator or permit fields and does not count toward the RRC human pilot.

The RRC [website copying policy](https://www.rrc.texas.gov/site-policies/railroad-commission-of-texas-site-policies/) generally permits noncommercial copying when content remains unaltered and is not presented misleadingly, unless an individual item says otherwise. Its [GIS data FAQ](https://www.rrc.texas.gov/about-us/faqs/general-faq/digital-map-information-gis-data/) says digital map data are intended solely for RRC internal use. Those statements do not clearly authorize transforming or redistributing these records, so this project leaves RRC reuse terms unresolved and does not bundle RRC records. A local [rights-request draft](docs/research/rrc-rights-request-draft.md) is ready but unsent. Obtain source-specific permission before using them as a cleared pilot dataset or distributing transformed records.

For a small, user-selected well-map area, the repository includes a bounded reader for the RRC Public GIS Viewer. It sends only the requested WGS84 bounding box to the official map service, saves the GeoJSON and a digest manifest outside the repository, and limits each side to 0.1 degrees and each response to 1,000 points:

```powershell
python -m backend.app.rrc_source --bbox=-101.95,32.01,-101.94,32.02 --output "$env:TEMP\openenergy-rrc\wells.geojson"
```

Import the resulting GeoJSON through **Add data**. Use the RRC viewer page as the source URL, select **Public record · terms unverified**, and retain the generated SHA-256 manifest. The reader uses the map's well-location layer, which supplies a source row ID, API value, well number, reliability code and point geometry. It does not provide operator, county, permit, production or ownership fields. It is not a bulk-download tool; reduce the area if a result hits the transfer limit. Terms remain unverified and data must not be redistributed from this repository.

Texas production data is reported by lease, is revised and has a reporting lag. It is not imported by the current field desk and must never be described as well-level production. The production-forecast workflow is a user-input Arps calculation, not an RRC data import or validated vendor-style forecast. See the [RRC production FAQ](https://www.rrc.texas.gov/about-us/faqs/oil-gas-faq/production-data-query-system-faqs/) and the source notes in [`docs/research/source-audit.md`](docs/research/source-audit.md).

The code is licensed under Apache-2.0. Dataset, basemap and documentation rights remain separate. The repository contains synthetic demo features plus separately attributed EIA and EPA public-domain reference extracts. Raw workbooks and RRC records are not checked in.

## Development

### Frontend

```powershell
cd web
npm ci
npm run dev
```

Vite proxies `/api` to `http://localhost:8000`.

### API and database

Run the database with `docker compose up -d db`, then create a Python environment and install `backend/requirements.txt`. Set `DATABASE_URL` to the local Compose database (`postgresql://openenergy:openenergy-dev-only@localhost:15432/openenergy`) and run `uvicorn backend.app.main:app --reload --port 8000` from the repository root. The API creates the PostGIS schema at startup. In a separate shell, use the frontend instructions above.

The app reads the catalog from `docs/research/product-catalog.csv`. The registry endpoints include `/api/v1/registry/import`, `/api/v1/registry/datasets`, `/api/v1/registry/entities`, `/api/v1/registry/entities/{id}`, `/api/v1/registry/match-candidates`, `/api/v1/registry/links`, and `/api/v1/registry/links/{id}/review`. Exact-match candidates compare caller-selected scalar fields between two datasets of the same entity type; Unicode normalization, ambiguity caps and human review are documented in the [registry notes](docs/research/data-registry.md). Evidence endpoints are `POST /api/v1/evidence-documents`, `GET /api/v1/evidence-documents`, `GET /api/v1/evidence-documents/{id}`, `POST /api/v1/evidence-documents/{id}/annotations`, and `POST /api/v1/evidence-annotations/{id}/review`. Workflow endpoints include `/api/v1/workflows`, `/api/v1/workflow-runs`, `/api/v1/workflow-runs/{id}`, `/api/v1/workflow-runs/{id}/replay`, `/api/v1/workflow-runs/{id}/review`, and the generic `/api/v1/workflows/jib-statement-reconciliation/import-csv` adapter. Asset, import, dataset, catalog and export endpoints are also available. Use `dataset_id` to scope point queries to one imported source snapshot. The map filter accepts `west,south,east,north` WGS84 bounds for exact replay, as well as drag selection.

## Research boundary and validation status

The [public capability map](docs/research/enverus-capability-map.md), [per-product coverage ledger](docs/research/product-implementation-coverage.csv), data-registry notes, workflow method notes, source audit and area-screening protocol are under [docs/](docs/). The current [top-5% roadmap](docs/plans/iteration-14-top-5-percent-roadmap.md) defines a 100-point quality bar and a 22-repository [GitHub peer cohort](docs/research/github-peer-benchmark-2026-11-30.md); it explicitly does not claim a top-5% rank before independent scoring and user trials. Workflow calculations have synthetic formula tests and are not empirical forecasts or customer value measurements. The [human pilot run sheet](docs/research/human-pilot-run-sheet.md) and [blank results template](docs/research/benchmark-results-template.csv) are ready for a rights-cleared RRC source and real operator. A bounded live RRC map-layer import and twelve technical boxes were checked against one exact source snapshot; this does not establish human timing or broad permit, operator, county or production coverage. The [USGS source decision](docs/research/source-alternative-decision.md) keeps its CC0 orphan-well dataset separate from the original Texas RRC pilot.

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the clean-room contribution rules and local checks.

Next data-source gate: verify the RRC data-use terms, acquire and map suitable county well/API and daily permit files, then run the human timing pilot using the frozen task protocol and a prospective holdout.
