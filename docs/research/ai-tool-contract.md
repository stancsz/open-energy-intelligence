# AI tool contract — local asset screening

**Status:** Read-only HTTP and MCP tools implemented; two-client synthetic smoke passed; analyst benchmark pending  
**Snapshot:** 2026-11-29

## Scope

The first AI-facing contract covers three actions over records already imported into a local OpenEnergy database:

1. `search_assets` filters records by text, county, operator, record type, dataset, or WGS84 bounding box. Results include matching count, stable record keys, source URL, data date, rights label, dataset digest and location granularity.
2. `inspect_asset` returns one record and its original fields with dataset provenance.
3. `export_shortlist` returns filtered CSV or GeoJSON inline with a record count and SHA-256 digest. At least one filter is required; a response is limited to 1,000 records and 1 MB. The request fails with a narrowing hint when it exceeds either cap.

All three tools are read-only. They do not fetch external data, write imports, perform identity matching, decide legal/title rights, or claim the source is complete. An AI client must report the returned dataset scope and missing fields. A blank or vague geographic request should be clarified by the client before calling `search_assets`.

## MCP (stdio)

The optional MCP server uses the official Python SDK and the standard stdio transport. It is kept out of the API's required dependencies; direct REST and the local web application work without installing MCP.

From the repository root, after starting Compose:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-mcp.txt
$env:DATABASE_URL = "postgresql://openenergy:openenergy-dev-only@127.0.0.1:15432/openenergy"
.\.venv\Scripts\python.exe -m backend.app.mcp_server
```

The process speaks MCP on standard input/output and writes no startup banner to stdout. A client configuration can launch the same command as a local stdio server. Keep the database URL local and use the host/port matching the user's Compose settings.

The SDK publishes input and output JSON Schemas through MCP. The checked-in in-memory SDK test covers tool listing, structured search output, record inspection, digest-bearing export, required export filters and row caps. This verifies the protocol adapter, not a task completed in an AI host.

## Direct HTTP

The same local API remains available at:

- `GET /api/v1/assets`: filtered rows and count, with pagination.
- `GET /api/v1/assets/{id}`: one record and its provenance.
- `GET /api/v1/export?format=csv|geojson`: filtered downloadable export.
- `GET /api/v1/openapi.json`: the HTTP contract for generic API clients.

The OpenAPI API remains the stable source of truth; MCP is an optional adapter for MCP-compatible hosts. MCP uses the same read functions and does not create an alternate database or calculation path.

## Acceptance state

| Check | State | Evidence / remaining work |
|---|---|---|
| Tool definitions and strict MCP input/output schemas | Implemented | `backend/app/mcp_server.py`; the SDK in-memory client lists all three tools and receives structured outputs. |
| Local database read and source provenance | Runtime checked | A live MCP client smoke against local Compose data is recorded in `implementation-status.md`. |
| Same fixed task in two distinct AI clients | Synthetic smoke passed | Claude Code used a temporary strict MCP config; the Codex session used a temporary official-SDK stdio bridge. Both searched, inspected and exported `SYN-TX-001`. The source URL was repaired between runs; see `mcp-client-smoke.md` for the exact metadata and digest delta. |
| Correctness and elapsed time versus an analyst baseline | Pending | Run the matched human tasks with the same frozen source, score omissions and traceability, and compare end-to-end times. The one-row smoke does not establish user value. |
| Correctness and time versus analyst baseline | Pending | Use the existing human pilot protocol and prospective holdouts; SDK tests do not count as human task evidence. |
| MCP remote deployment | Out of scope | The current adapter is local stdio and requires the host to have local access to the database. No network-accessible MCP endpoint or multi-user authorization is enabled. |

## SDK basis

Implementation follows the [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) and its guidance for [tool schemas and structured output](https://py.sdk.modelcontextprotocol.io/v2/servers/structured-output/) and [stdio/Streamable HTTP transports](https://py.sdk.modelcontextprotocol.io/v2/run/). The SDK dependency is optional and version-bounded in `backend/requirements-mcp.txt`.
