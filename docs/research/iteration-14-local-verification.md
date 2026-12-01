# Iteration 14 — local verification receipt

**Run date:** 2026-11-30  
**Checkout:** existing `open-energy-intelligence` workspace with prior uncommitted work preserved  
**Scope:** geometry importer and preflight, PostGIS migration, Saskatchewan public-data snapshot, auditable case export, local API/UI, and first-run demo workflow.

## Checks run

| Check | Result | Evidence and limits |
|---|---|---|
| Focused importer, API filter/export, and corridor tests | Passed: 28 tests | Included Point/LineString/MultiLineString normalization, malformed and out-of-range coordinates, exact AOI line-crossing logic, ArcGIS point/polyline conversion, stable-key requirements, rights-text matching, and CSV/GeoJSON geometry export. |
| Full backend suite | Passed: 125 tests | `.venv/Scripts/python.exe -m pytest backend/tests -q`. Includes case-bundle manifests, pre-import snapshot hash/AOI/key checks, exact source-key candidate matching, ambiguity, refusal of proximity-only links, reviewer-note history, and relationship export. The system Python 3.14 environment lacks `pyproj` and `pyshp`; the repository virtual environment has the project dependencies. |
| Frontend production build | Passed | `cd web; npm run build`; TypeScript passed and Vite built 1,573 modules. |
| Python syntax | Passed | `python -m py_compile scripts/import_saskatchewan_corridor.py backend/app/importer.py backend/app/main.py`. |
| Whitespace | Passed | `git diff --check`; Git reported existing LF/CRLF working-copy notices only. |
| Primary Compose rebuild | Passed | `docker compose up -d --build api web` kept the existing `openenergy_db` volume; API reported healthy, DB healthy, and web running. No `down -v` was run on the primary workspace. |
| API health | Passed | `/api/v1/health` returned `status=ok`, `database=ok`. |
| Bounded AOI API read | Passed | `bbox=-108.5,52,-107.5,53` returned 97: 44 `LINESTRING`, 53 `POINT`. Workspace summary returned 109 total assets (12 prior synthetic + 97 pilot) and 3 asset datasets. |
| Import receipts | Passed | Pipeline import accepted 44/44, incident import 53/53, with 0 rejected rows for either. |
| GeoJSON export | Passed | Bbox-filtered endpoint returned 97 features and preserved geometry and source provenance fields. |
| CSV export | Passed | Bbox-filtered CSV parsed to 97 rows with non-empty geometry JSON and `geometry_type`. |
| Case GeoJSON export | Passed | `/api/v1/cases/export` returned a valid FeatureCollection plus `openenergy_case`: the exact WGS84 bbox, 97 dataset/source-key pairs, geometry counts, per-dataset rights/terms/source URLs/hashes, location-quality and unverified-rights notes. A separate isolated acceptance run also verified endpoint keys, candidate state, evidence note, and append-only review event in the case relationship manifest. Empty and over-limit cases fail explicitly. |
| Empty-volume one-command run | Passed: 6/6 task checks | `.venv/Scripts/python.exe scripts/demo_saskatchewan_corridor.py --project oe-corridor-final --web-port 4175 --db-port 15434 --no-browser` created the isolated `oe-corridor-final` stack with a fresh empty database, preflighted pinned hashes before import, checked provenance, AOI counts, CSV/GeoJSON/case key equality, source-license candidates, and a versioned production-forecast calculation. Receipt: ignored `data/reference/downloads/saskatchewan-corridor-demo/local-benchmark.json`. The verified Field Desk remains at `http://127.0.0.1:4175/?demo=saskatchewan-corridor`; this stack uses its own volume and does not reuse the primary DB volume. |
| Spatial candidate lifecycle | Passed: isolated live API | On the fresh demo DB, exact source fields for incident `51767|Current` and pipeline segment `PL-17022|SK PS 00106113|1` returned one candidate with `automatic_link_created=false`; the API persisted a proposal, recorded a human rejection with reason, and the case export retained its source keys and review event. Evidence: ignored `spatial-link-review-acceptance.json` and `saskatchewan-corridor-case-with-link-review.geojson`. This intentionally demonstrates rejection of an unsupported segment attribution, not a confirmed relationship. |
| Browser map and source-key review | Passed | Deep link `/?demo=saskatchewan-corridor` opened 97 pilot records in the exact bbox. The register labels pipeline rows “Best-fit line”; selecting incident `51767|Current` showed its source field, one matching pipeline candidate, the no-auto-link caveat, and the saved rejection reason. Case control was visible and enabled. |
| Keyboard/no-data path | Implemented; build checked | SVG points and lines expose keyboard button semantics and Enter/Space selection. Filtered zero-result state gives a clear-filters action; manual keyboard and mobile usability checks remain open. |

## Source snapshot evidence

The exact source layers, retrieval time, candidate-versus-accepted count, raw and normalized digests, and import IDs are recorded in [`iteration-14-saskatchewan-corridor.md`](iteration-14-saskatchewan-corridor.md) and the ignored local manifest at `data/reference/downloads/saskatchewan-corridor/manifest.json`.

## Not established by these checks

- No second reviewer scored the current tree or the 22-product peer cohort.
- No external user completed the frozen field tasks; no time-to-value or willingness-to-use result exists.
- No top-5% rank is established. The project plan requires rank one in a minimum 21-product scored set, a score of at least 90/100, two reviewers, and user task evidence.
- This snapshot does not demonstrate complete incident reporting, engineering-grade pipeline location, confirmed incident-to-segment attribution, RRC well-to-permit joins, or commercial vendor parity. The live source-key acceptance intentionally rejected the candidate because the shared licence alone does not identify a segment.
- The actual public GitHub CI has not run on these uncommitted changes. Local tests/builds are not hosted CI evidence.
- The six-task harness only evaluates this project's pinned demo path. It does not score the 22 external peer repositories, obtain blind independent reviewers, or substitute for the three-user target-customer pilot.
