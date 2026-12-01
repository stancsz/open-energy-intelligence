# Agent CLI screening: final QA evidence

**Candidate:** `agent-first-cli-screening-r4-final`, commit `379eefb3e2f821cdddd930b8d662e1f8064816a1`, tree `92ca3ca5f502a719f6aef65ef4d3dd00e564f99f`
**Acceptance target:** `docs/plans/agent-first-cli-screening.md` (r4)  
**Status:** local acceptance checks passed; Spot Advisor ACCEPT recorded for commit `379eefb3e2f821cdddd930b8d662e1f8064816a1`; [PR #1](https://github.com/stancsz/open-energy-intelligence/pull/1) is open. Hosted [quality-gates run 46570566233](https://github.com/stancsz/open-energy-intelligence/actions/runs/46570566233) passed backend and frontend for commit `dc6fdb01741d017dd9d853ef6b8cc433586ca7ee`; the PR workflow re-runs on later branch updates.

**Spot Advisor final QA:** `ACCEPT` for commit `379eefb3e2f821cdddd930b8d662e1f8064816a1` / tree `92ca3ca5f502a719f6aef65ef4d3dd00e564f99f`, model `gpt-6-luna`, high effort; request `resp_07e6ef8573140920016b0e41d9b6c087d0bb0ef14ae249171e`, consultation `b3a0b37da6a543299afe7b1bc3cc6fe3`. An earlier response asked for exact README evidence; the final reviewed quickstart lines 21, 27, and 30. A follow-up initially named the base SHA, so the final request explicitly corrected and verified the candidate commit/tree. The Advisor runner exposes no Fast-mode setting.

**QA digest:** Codex CLI `0.154.0` / `gpt-5.6-luna` exited `0`; repo `.venv` recovered the missing system `pyproj`. Independent checks passed for 53 unique EPSG:4326 incidents, type/bbox, CSV/receipt hashes, source rights, and the centroid caveat. Gates: 136 backend tests, Vite build, audit zero. Data: 86 tracked files / 49.55 MiB (<50 MiB); disputed BC GeoJSON is absent under `.gitignore:16`; its [tracked rights sidecar](../../data/reference/canada/bc/well_surface_hole_applications.manifest.json) remains held out pending reconciliation. Human baseline unmeasured.

## Tracked release-boundary evidence

The candidate tracks 86 `data/reference/` files totaling 51,955,194 bytes (49.55 MiB), below the 50 MiB cap documented in [`data/reference/README.md`](../../data/reference/README.md). `git ls-files` has no `data/reference/canada/bc/well_surface_hole_applications.geojson`; `git check-ignore -v` resolves it to `.gitignore:16`. The tracked [sidecar manifest](../../data/reference/canada/bc/well_surface_hole_applications.manifest.json) records the catalog/licence versus ArcGIS restriction conflict and prohibits import, publication, and redistribution until reconciliation. The [data inventory](../../data/reference/README.md) also identifies the extract as held out.

## Agent-to-tool run

**Caller:** Codex CLI `0.154.0`, model `gpt-5.6-luna`.  
**Prompt:** “Use only the local OpenEnergy CLI and the running demo database. Do not use the website, network, other tools, or change source files. Screen the 53 reported incidents in WGS84 bbox `-108.5,52,-107.5,53`, save CSV and receipt, then independently verify count, unique `(dataset_id,source_key)`, record type, point bounds, SHA-256/bytes, rights label and centroid caveat. Do not infer incident-to-pipeline attribution. Return the invocation and both artifact paths.”

**Codex invocation:**

```powershell
$env:DATABASE_URL = "postgresql://openenergy:openenergy-dev-only@127.0.0.1:15436/openenergy"
codex exec --ignore-user-config --model gpt-5.6-luna --approve-for-me --cd . $prompt
```

**Successful product invocation:**

```powershell
.\.venv\Scripts\python.exe -m backend.app.cli assets screen --bbox=-108.5,52,-107.5,53 --record-type=reported_incident --output=data/reference/downloads/agent-cli-screen/final/codex-captured/incidents.csv --receipt=data/reference/downloads/agent-cli-screen/final/codex-captured/incidents.json
```

The exact result paths for this run were `data/reference/downloads/agent-cli-screen/final/codex-captured/incidents.csv` and `incidents.json`. The agent first tried system `python` (exit `1`, missing `pyproj`), found the repository `.venv`, reran successfully, and needed no human handoff. The captured Codex transcript records the agent's final report and the automatic MCP-auth startup failure. No MCP tool/result or product CLI network request was used; the host-level Spot Advisor review is a separate QA step.

## Result and independent check

The saved agent report states “No incident-to-pipeline attribution inferred.” A separate Python/stdlib checker reopened the saved CSV and receipt and passed count, unique-key, type, `POINT`, EPSG:4326, inclusive bbox, bytes/SHA, source-rights metadata, centroid warning, and no-attribution checks. CSV: 196,485 bytes, SHA-256 `472d5749609a6c210830919f0f1f85ea48c4d7d0d0f6753541be863462ec6be9`. Receipt: 2,829 bytes, SHA-256 `ce6aeeb2cffe0fa3a1d4c499ac2679d5ca5094bcbd97aac681419f23ba755a66`. The Government of Saskatchewan Standard Unrestricted Use Data License (Version 2.0) is source metadata, not a legal determination. The centroid warning says proximity does not establish incident-to-pipeline attribution.

CSV, receipt, Codex transcript, prompt, exit code and independent-check JSON are under Git-ignored `data/reference/downloads/agent-cli-screen/final/codex-captured/`; only aggregate QA evidence is tracked. The agent handled the interpreter issue without user correction or progress check. Human baseline minutes were not measured, so time saved and effort removed remain unmeasured.

## Local quality gates

| Gate | Result |
|---|---|
| `python -m pytest backend/tests -q` | Passed: 136 tests. |
| `npm run build` in `web/` | Passed: TypeScript build and Vite production bundle. |
| `npm audit --omit=dev` in `web/` | Passed: zero production dependency vulnerabilities. |
| Codex CLI agent run plus independent artifact check | Passed: exit `0`; 53 records. |

## Attribution and savings claim audit

The saved agent report at `data/reference/downloads/agent-cli-screen/final/codex-captured/codex-stderr.txt:1489` says no incident-to-pipeline attribution was inferred. A tracked `git grep` over README/plan/CLI/API found only cautions and source-field review candidates: [`README.md`](../../README.md) disclaims attribution, `backend/app/cli.py` says proximity is not evidence, and `backend/app/main.py` disables automatic links, requires exact source-field equality, and limits matches to reviewable candidates. No causal or automatic incident-to-pipeline attribution is claimed.

The tracked README/plan savings search found only baseline-pending statements: [`README.md`](../../README.md) and [`README.zh-CN.md`](../../README.zh-CN.md) defer measurement, and the plan makes no 90% or saved-minutes claim. No quantified savings claim is made. The agent report also says it did not call Spot Advisor for the CLI-only task; host orchestration owns that separate sign-off. The final host-level QA sign-off is recorded above for the exact candidate commit and tree.

## Next capability gate

The proposed `production-forecast` pivot remains gated on screening acceptance and deterministic replay with identical versioned output hashes. No forecast implementation or human-time savings claim is included in this candidate.
