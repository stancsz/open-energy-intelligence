# Current-tree CI-equivalent results

**Checked:** 2026-11-29  
**Scope:** Repository backend/frontend CI command sequences and the changed public-data extraction path on the current local working tree. This is not a GitHub Actions run or a nonauthor review.

## Runtime and command results

| Job | Runtime | Commands | Result |
|---|---|---|---|
| Backend | Python 3.12 in `python:3.12-slim` | `python -m pip install -r backend/requirements-mcp.txt pytest`; `python -m pytest backend/tests -q` | Dependency installation succeeded; **103 tests passed in 2.32s**. |
| Frontend | Node 22, npm 10 in `node:22-bookworm-slim` | `npm ci`; `npm audit --omit=dev`; `npm run build` | Clean temporary copy of `web/` installed from its lockfile; audit found **0 vulnerabilities**; TypeScript/Vite transformed **1,572 modules** and built successfully. |
| Public reference-data extraction | Host Python 3.14, standard library only | `python scripts/extract_public_reference_data.py --force` | Extraction succeeded for EIA-860 (1,533 Texas plants), eGRID (27 regions), EPA GHGRP (7,428 rows), OpenEI URDB (58,920 rate-index rows) and USGS mine waste (764 polygons). |
| Artifact integrity | Host Python 3.14, standard library only | Verify each output hash and source hash against its sidecar manifest; check row/feature counts and stable-key uniqueness | EPA GHGRP, OpenEI URDB, USGS mine-waste and USGS DOWDB hashes matched their manifests. CSV keys, `Ftr_ID` values and 27 DOWDB source keys were unique; all 27 DOWDB features were in Andrews County and reported source date `2025-06-01`. Raw source downloads remain ignored by Git. |

The backend and frontend command sequences follow `.github/workflows/ci.yml` using Python 3.12 and Node 22. Frontend `npm ci` and build ran in a clean temporary copy so the working tree's `web/node_modules` was left untouched. `git diff --check` and `python -m py_compile scripts/extract_public_reference_data.py` also passed.

These are local checks on the current working tree. The DOWDB tracked-output option is explicit, requires documented CC0 terms and is restricted to `data/reference/public_snapshots/`; default repository writes remain denied. The current revision remains uncommitted, so hosted CI has not run on its exact tree and no independent reviewer has accepted it. Gate 77 therefore remains partial.
