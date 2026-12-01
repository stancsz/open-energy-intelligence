# Agent-First Local Asset Screening

Revision `agent-first-cli-screening-r4`.

## Workflow and value

**Human workflow:** analyst filters assets for an area/type request and exports a sourced shortlist. Codex replaces this task; people judge rights/use. No completeness/link inference.

**Agent:** correct first-pass cases independently checked without handoff; count prompts/decisions/corrections/progress checks per batch. **People:** time matched manual/agent cases including review, exceptions, corrections, checks. No baseline means savings unmeasured; no 90% claim.

## Worked task

**Caller and request:** Codex CLI: “Screen incidents in WGS84 bbox `-108.5,52,-107.5,53`; save CSV/receipt; verify 53 rows, unique keys, SHA, rights, centroid caveat; infer no pipeline link.”

**Invocation:** `python -m backend.app.cli assets screen --bbox=-108.5,52,-107.5,53 --record-type=reported_incident --output=data/reference/downloads/agent-cli-screen/incidents.csv --receipt=data/reference/downloads/agent-cli-screen/incidents.json`

**Expected result:** 53 pinned rows; v1 receipt with count, filters, SHA, sources and location warnings; agent verifies keys and digest.

## Contract

One offline, noninteractive CLI: `python -m backend.app.cli assets screen`; reuse API search/detail/export. MCP unchanged; site is post-run review.

Inputs: text/county/operator/type/bbox/dataset, CSV/GeoJSON, row cap 1-1,000, separate output/receipt. Require a valid filter. JSON receipt/stdout reports status, filters, count, artifact path/format/bytes/SHA, provenance and warnings. Export retains provenance; empty results succeed.

Refuse overwrite, clean partial writes, cap at 1,000 rows/1 MB, fail closed on key drift. Errors: actionable JSON stderr `{code,message,next_action}` and nonzero exit; document stable codes.

## Acceptance and pivot

- Test formats, filters/provenance, empty/invalid/capped cases, collisions/cleanup, DB errors, drift.
- Load isolated public data via `scripts/demo_saskatchewan_corridor.py --no-browser`; use its local DB URL. It checks hashes, rights, counts before import.
- Run real Codex; record prompt/argv/receipt/report/interventions. Independently verify 53 rows, AOI/type, keys/SHA, rights/source, centroid caveat; infer no links.
- EN/ZH README starts with task/setup/prompt/command/result/checks/errors/issue link; site is post-run review.
- Savings await matched human timing incl. review/exceptions. Next `production-forecast` after screening QA; gate on deterministic replay with identical versioned hashes.
- Run backend/docs/build/CI. Spot Advisor ACCEPTs exact final candidate after independent checks; record ID; retest/re-review fixes.
- Commit, rebase, push/open PR; verify remote SHA/CI. No merge/release.

Planning ACCEPT for r4: `gpt-6.1-terra`, request `resp_06565abd0e3f1b12016b0e2a5033f087d0afcad38258d021f7`, consultation `85878e1044d44d1093706c84a54dc79e`.

Final QA ACCEPT for candidate commit `379eefb3e2f821cdddd930b8d662e1f8064816a1` (tree `92ca3ca5f502a719f6aef65ef4d3dd00e564f99f`): Spot Advisor `gpt-6-luna`, high effort; accepted request `resp_07e6ef8573140920016b0e41d9b6c087d0bb0ef14ae249171e`, consultation `b3a0b37da6a543299afe7b1bc3cc6fe3`. The review first requested exact README evidence; checks confirmed lines 21 (prompt), 27 (invocation), and 30 (expected result/check). Its first ACCEPT follow-up named the base SHA in its Do line; a final review corrected that and explicitly accepted commit `379eefb3e2f821cdddd930b8d662e1f8064816a1`. The Advisor runner exposes no Fast-mode setting.

## Implementation status

The r4 CLI and caller-facing documentation are implemented. Local acceptance evidence, including the Codex invocation, returned receipt, independent artifact verification, claims audit, 136 backend tests, frontend production build, and production dependency audit, is recorded in [`agent-cli-screen-qa.md`](../research/agent-cli-screen-qa.md). The machine-readable CLI contract is in [`agent-cli-screen-contract.md`](../research/agent-cli-screen-contract.md). Spot Advisor accepted candidate commit `379eefb3e2f821cdddd930b8d662e1f8064816a1` / tree `92ca3ca5f502a719f6aef65ef4d3dd00e564f99f`. The work is pushed to `origin/feat/agent-first-cli-screening` and submitted as [PR #1](https://github.com/stancsz/open-energy-intelligence/pull/1). Hosted [quality-gates run 46570566233](https://github.com/stancsz/open-energy-intelligence/actions/runs/46570566233) passed both backend and frontend jobs for commit `dc6fdb01741d017dd9d853ef6b8cc433586ca7ee`; the workflow reruns on subsequent PR updates. No merge or release is included.
