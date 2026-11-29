# OpenEnergy Intelligence

[English](README.md) · [简体中文](README.zh-CN.md)

Small upstream teams lose time reconciling public records, operator activity and map views before they can screen an area. OpenEnergy Intelligence is a local first field desk that brings user supplied energy records into one searchable map and keeps the source trail attached.

This is an independent clean room project inspired by public descriptions of energy data workflows. It is not affiliated with Enverus or the Texas Railroad Commission (RRC). It does not contain vendor source code, private product data, restricted credentials, or redistributed regulator files. **The included map records are fabricated synthetic examples and must not be used for operational decisions.**

## Start the local workspace

Requirements: Docker Desktop or Docker Engine with Compose.

```powershell
docker compose up --build
```

Open [http://localhost:4173](http://localhost:4173). If the workspace is empty, choose **Load synthetic demo** to see the map, source inspector and exports. Import your own CSV, GeoJSON, or ZIP containing a point Shapefile with **Add data**. Both the web app and optional database development port are bound to loopback; they are not exposed to the LAN.

The API and its interactive documentation are available through the local web service:

- [http://localhost:4173/api/v1/health](http://localhost:4173/api/v1/health)
- [http://localhost:4173/api/docs](http://localhost:4173/api/docs)
- [Product catalog JSON](http://localhost:4173/api/v1/products)

To stop the services while preserving the local database, run `docker compose down`. `docker compose down -v` also removes the imported local database volume.

## What is implemented

- A public evidence-backed catalog of 95 named offerings, AI workflows, applications and support aliases. Search by product, portfolio, workflow, public status, rights dependency and candidate open capability. It is a public-name inventory, not a definitive active SKU or entitlement list.
- Local PostgreSQL/PostGIS storage for imported points, dataset provenance and row-level import issues.
- CSV, GeoJSON `Point`, and zipped point Shapefile imports. Select a CRS for CSV coordinates; `LAT83` / `LONG83` columns are recognized as NAD83. GeoJSON is WGS84. Shapefile coordinates use the `.prj` declaration, with NAD83 `LAT83` / `LONG83` attributes preferred when present.
- Field aliases for common API/well/permit identifiers, operator, county, status and coordinate fields. Permit number plus sequence form a composite key where available. Invalid coordinates, non-point features, missing CRS and duplicate source keys are retained as rejected-row issues.
- Filters for text, record type, county, operator, source dataset and a drawn or precisely entered WGS84 map extent; record inspection with original attributes, reliability, datum, dataset terms, source URL and file digest.
- Filtered CSV and GeoJSON export. Export includes source dataset, rights state, original attributes and provenance fields.
- A responsive local map with a hand-drawn illustrative Texas outline; it uses no external tile service, geocoder or telemetry.

## Import notes and rights

The form records the dataset name, optional public source landing page, data-as-of date, a rights state and a terms note. Source URLs must not contain credentials, query tokens or fragments. The selected rights state is a provenance label supplied by the user; it is **not** a legal determination or permission to redistribute the uploaded data. Files are processed by the local API, and the app has no upload service or external map dependency. Each upload is limited to 100 MB by default. Rejected rows and their original values remain inspectable in the local database.

The [RRC free downloads page](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/) lists no-charge data such as county well layers, statewide API data, drilling permit files and production downloads. No RRC file is bundled here. A no-charge download does not by itself establish redistribution rights. The RRC's [digital map guide](https://www.rrc.texas.gov/media/kmld3uzj/digital-map-information-user-guide.pdf) warns of missing historical identifiers and location limitations; retain its reliability field and check individual source records. The [Public GIS Viewer disclaimer](https://www.rrc.texas.gov/resource-center/research/gis-viewer/) says map data are informational, non-authoritative and may not be suitable for legal, engineering or surveying use. Treat map coordinates as approximate screening points and verify important records with authoritative source documents. The app does not currently parse RRC fixed-width drilling-permit files automatically. Prepare an authorized CSV or GeoJSON file first.

The RRC [website copying policy](https://www.rrc.texas.gov/site-policies/railroad-commission-of-texas-site-policies/) generally permits noncommercial copying when content remains unaltered and is not presented misleadingly, unless an individual item says otherwise. Its [GIS data FAQ](https://www.rrc.texas.gov/about-us/faqs/general-faq/digital-map-information-gis-data/) says digital map data are intended solely for RRC internal use. Those statements do not clearly authorize transforming or redistributing these records, so this project leaves RRC reuse terms unresolved and does not bundle RRC records. A local [rights-request draft](docs/research/rrc-rights-request-draft.md) is ready but unsent. Obtain source-specific permission before using them as a cleared pilot dataset or distributing transformed records.

For a small, user-selected well-map area, the repository includes a bounded reader for the RRC Public GIS Viewer. It sends only the requested WGS84 bounding box to the official map service, saves the GeoJSON and a digest manifest outside the repository, and limits each side to 0.1 degrees and each response to 1,000 points:

```powershell
python -m backend.app.rrc_source --bbox=-101.95,32.01,-101.94,32.02 --output "$env:TEMP\openenergy-rrc\wells.geojson"
```

Import the resulting GeoJSON through **Add data**. Use the RRC viewer page as the source URL, select **Public record · terms unverified**, and retain the generated SHA-256 manifest. The reader uses the map's well-location layer, which supplies a source row ID, API value, well number, reliability code and point geometry. It does not provide operator, county, permit, production or ownership fields. It is not a bulk-download tool; reduce the area if a result hits the transfer limit. Terms remain unverified and data must not be redistributed from this repository.

Texas production data is reported by lease, is revised and has a reporting lag. It is not imported by the current MVP and must never be described as well-level production. See the [RRC production FAQ](https://www.rrc.texas.gov/about-us/faqs/oil-gas-faq/production-data-query-system-faqs/) and the source notes in [`docs/research/source-audit.md`](docs/research/source-audit.md).

The code is licensed under Apache-2.0. Dataset, basemap and documentation rights remain separate. Only fabricated demo features and public-source product references are checked in.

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

The app reads the catalog from `docs/research/product-catalog.csv`. Its API also exposes `/api/v1/assets`, `/api/v1/assets/{id}`, `/api/v1/imports`, `/api/v1/imports/{id}`, `/api/v1/counties`, `/api/v1/datasets`, `/api/v1/summary`, `/api/v1/products`, and `/api/v1/export`. Use `dataset_id` with the asset and export endpoints to scope queries to one imported source snapshot. The map filter accepts `west,south,east,north` WGS84 bounds for exact replay, as well as drag selection.

## Research boundary and validation status

The project plan, product evidence inventory, source audit and area-screening benchmark protocol are under [docs/](docs/). The [human pilot run sheet](docs/research/human-pilot-run-sheet.md) and [blank results template](docs/research/benchmark-results-template.csv) are ready for a rights-cleared source and real operator. A bounded live RRC map-layer import was checked against its exact source snapshot. Twelve technical boxes match source IDs and fields in dataset-scoped filters and CSV/GeoJSON exports; an exact box was also entered through the browser UI and returned the expected points. This is not the human timing pilot, and no time-saving claim is made. The map-layer import does not establish permit, operator, county or production coverage.

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the clean-room contribution rules and local checks.

Next data-source gate: verify the RRC data-use terms, acquire and map suitable county well/API and daily permit files, then run the human timing pilot using the frozen task protocol and a prospective holdout.
