# AI tool contract — local asset screening

**Status:** Asset search/inspect/export and one local MCP calculation workflow implemented; Iteration 15 synthetic matched evaluation passed; analyst/user value remains unmeasured
**Snapshot:** 2026-12-01

## Scope

The AI-facing contract covers two groups of actions:

### Asset tools over already-imported records

1. `search_assets` filters records by text, county, operator, record type, dataset, or WGS84 bounding box. Results include matching count, stable record keys, source URL, data date, rights label, dataset digest and location granularity.
2. `inspect_asset` returns one record and its original fields with dataset provenance.
3. `export_shortlist` returns filtered CSV or GeoJSON inline with a record count and SHA-256 digest. At least one filter is required; a response is limited to 1,000 records and 1 MB. The request fails with a narrowing hint when it exceeds either cap.

The three asset tools are read-only. They do not fetch external data, write imports, perform identity matching, decide legal/title rights, or claim the source is complete. An AI client must report the returned dataset scope and missing fields. A blank or vague geographic request should be clarified by the client before calling `search_assets`.

### Deterministic production history backtest

The MCP server exposes `list_workflows`, `describe_workflow`, and `run_workflow` for `production-history-backtest` only. The tool reuses the strict existing workflow schema and deterministic engine. It accepts caller-supplied monthly actuals, central forecasts, low/high bounds, and source-reference strings; it returns normalized inputs, descriptive error/interval metrics, unit basis, method, limitations, workflow/engine versions, preserved refs, and canonical SHA-256 digests.

This MCP calculation path runs in-process and does not call `POST /api/v1/workflow-runs`, write to the database, call external services, or require human approval. It returns a JSON envelope that the host can save only if its file-write policy allows it; the current Codex host returned the result but blocked receipt writes, so agent-side persistence has not passed. Source-reference strings are not fetched or verified; low/high bounds do not imply probability calibration; the metrics do not establish customer value, forecast quality on real data, or financial return. The HTTP workflow endpoint remains available and continues to store runs in `pending_review` as the direct API baseline.

## MCP (stdio)

The optional MCP server uses the official Python SDK and standard stdio transport. It is kept out of the API's required dependencies; direct REST and the local web application work without installing MCP. The backtest tools do not require Docker or a database; the three asset tools do require the local imported-record database.

From the repository root, install the optional dependency. Start Compose and set `DATABASE_URL` only when using the asset tools:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-mcp.txt
$env:DATABASE_URL = "postgresql://openenergy:openenergy-dev-only@127.0.0.1:15432/openenergy"
.\.venv\Scripts\python.exe -m backend.app.mcp_server
```

The process speaks MCP on standard input/output and writes no startup banner to stdout. A client configuration can launch the same command as a local stdio server. Keep the database URL local and use the host/port matching the user's Compose settings.

The SDK publishes input and output JSON Schemas through MCP. The checked-in in-memory SDK tests cover tool listing, strict backtest schema discovery, structured calculation output, replay digests, malformed-input recovery, asset provenance, required export filters and row caps. These checks verify the protocol adapter. A separate Codex CLI run exercises the production-history backtest through the actual local stdio MCP server. The agent returns a valid result without the API's `pending_review` state, but the current host rejects the agent's receipt write; the supervisor-saved result and independent check are recorded in [`iteration-15-evaluation.md`](iteration-15-evaluation.md).

## Direct HTTP

The same local API remains available at:

- `GET /api/v1/assets`: filtered rows and count, with pagination.
- `GET /api/v1/assets/{id}`: one record and its provenance.
- `GET /api/v1/export?format=csv|geojson`: filtered downloadable export.
- `GET /api/v1/openapi.json`: the HTTP contract for generic API clients.

The OpenAPI API remains available for generic clients. MCP is an optional adapter for MCP-compatible hosts. Asset MCP tools call the existing read functions; the backtest MCP tool invokes the existing deterministic workflow engine without using the API's database persistence path.

## Acceptance state

| Check | State | Evidence / remaining work |
|---|---|---|
| Asset tool definitions and input/output schemas | Implemented | `backend/app/mcp_server.py`; SDK tests list the tools and verify structured outputs. |
| Backtest MCP schema discovery, strict validation, structured results and replay digests | Implemented | `list_workflows`, `describe_workflow`, `run_workflow`; SDK tests and the Iteration 15 evaluator. |
| Same agent task through Codex, with receipt persistence | Partial: MCP execution passed; agent write blocked | The current Codex host completed the three MCP calls and returned a correct result without `pending_review`. Its sandbox rejected the requested file write; a supervisor-saved copy passed independent verification. See the exact run and artifact digests in [`iteration-15-evaluation.md`](iteration-15-evaluation.md). |
| Matched API/MCP correctness on synthetic development/holdout cases | Passed, synthetic and in-process | Eight development plus four holdout cases, two invalid controls and three repeats; independent Decimal calculator; see [`iteration-15-evaluation.md`](iteration-15-evaluation.md). |
| Local database read and source provenance | Runtime checked | A live MCP client smoke against local Compose data is recorded in `implementation-status.md`. |
| Same fixed task in two distinct AI clients | Synthetic smoke passed | Claude Code used a temporary strict MCP config; the Codex session used a temporary official-SDK stdio bridge. Both searched, inspected and exported `SYN-TX-001`. The source URL was repaired between runs; see `mcp-client-smoke.md` for the exact metadata and digest delta. |
| Target-user task value versus today's workflow | Pending | Test with target analysts using user-owned or rights-cleared inputs. Measure task completion, corrections, handoffs, time and whether coverage or workflow execution is the blocking need. Synthetic tool checks do not establish user value. |
| Cost/time savings versus analyst baseline | Pending | Use a matched human task and include review, corrections, exceptions and progress checks. Do not infer from API-vs-MCP execution time or synthetic calculations. |
| MCP remote deployment | Out of scope | The current adapter is local stdio and requires the host to have local access to the database. No network-accessible MCP endpoint or multi-user authorization is enabled. |

## SDK basis

Implementation follows the [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) and its guidance for [tool schemas and structured output](https://py.sdk.modelcontextprotocol.io/v2/servers/structured-output/) and [stdio/Streamable HTTP transports](https://py.sdk.modelcontextprotocol.io/v2/run/). The SDK dependency is optional and version-bounded in `backend/requirements-mcp.txt`.
