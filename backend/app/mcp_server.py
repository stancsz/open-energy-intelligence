"""Optional read-only MCP tools for area screening and evidence inspection.

Install ``backend/requirements-mcp.txt`` to use this module. The REST API is
the source of truth and remains available independently of this MCP adapter.
"""

from __future__ import annotations

import hashlib
from typing import Annotated, Any, Literal, TypedDict
from uuid import UUID

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field, ValidationError

from backend.app import main as api
from backend.app.workflows.contracts import ProductionBacktestInput
from backend.app.workflows.engine import ENGINE_VERSION, WORKFLOWS, canonical_json, digest_json, validate_and_run


server = MCPServer(
    "OpenEnergy Intelligence",
    instructions=(
        "Tools for local energy analysis. Asset tools only read already-imported "
        "records. The production-history-backtest tool runs a deterministic "
        "calculation on caller-supplied inputs and does not fetch data, write to "
        "a database, or require human approval. Preserve source and unit limits "
        "from its result; submitted source references are not independently verified."
    ),
)


class AssetRecord(TypedDict):
    id: str
    dataset_id: str
    source_key: str
    record_type: str
    name: str | None
    operator: str | None
    county: str | None
    status: str | None
    latitude: float | None
    longitude: float | None
    geometry_type: str
    geometry: dict[str, Any]
    location_datum: str | None
    location_reliability: str | None
    location_granularity: str | None
    attributes: dict[str, Any]
    dataset_name: str
    source_url: str | None
    data_as_of: str | None
    rights_state: str
    terms_label: str
    sha256: str
    dataset_retrieved_at: str | None


class AssetSearchOutput(TypedDict):
    count: int
    limit: int
    offset: int
    items: list[AssetRecord]


class AssetDetailOutput(AssetRecord):
    pass


class ShortlistExportOutput(TypedDict):
    format: str
    media_type: str
    record_count: int
    sha256: str
    content: str
    truncated: bool


class WorkflowCatalogOutput(TypedDict):
    count: int
    engine_version: str
    items: list[dict[str, Any]]


class WorkflowRunOutput(TypedDict):
    workflow_id: str
    workflow_version: str
    engine_version: str
    inputs: dict[str, Any]
    output: dict[str, Any]
    source_refs: list[str]
    source_refs_verified: bool
    input_sha256: str
    output_sha256: str


BACKTEST_WORKFLOW_ID = "production-history-backtest"
SAFE_LOCAL_TOOL = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)


def _source_refs(inputs: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for observation in inputs["observations"]:
        refs.extend((observation["actual_source_ref"].strip(), observation["forecast_source_ref"].strip()))
    return refs


@server.tool(annotations=SAFE_LOCAL_TOOL)
def list_workflows() -> WorkflowCatalogOutput:
    """List the agent-executable deterministic workflow currently available over MCP."""
    definition = WORKFLOWS[BACKTEST_WORKFLOW_ID]
    return {
        "count": 1,
        "engine_version": ENGINE_VERSION,
        "items": [definition.public()],
    }


@server.tool(annotations=SAFE_LOCAL_TOOL)
def describe_workflow(
    workflow_id: Literal["production-history-backtest"],
) -> dict[str, Any]:
    """Return the workflow's strict input schema, example, versions, units and limitations."""
    return WORKFLOWS[workflow_id].public()


@server.tool(annotations=SAFE_LOCAL_TOOL)
def run_workflow(
    workflow_id: Literal["production-history-backtest"],
    inputs: ProductionBacktestInput,
) -> WorkflowRunOutput:
    """Run the deterministic production history backtest without persisting to the API database.

    The agent or its caller may save the returned envelope as a local replay receipt.
    Source references are user-provided strings and are not fetched or verified.
    """
    raw_inputs = inputs.model_dump(mode="json")
    try:
        if len(canonical_json(raw_inputs)) > 1_000_000:
            raise ValueError("inputs exceed the 1 MB workflow limit; reduce observations or reference lengths")
        definition, normalized_inputs, output = validate_and_run(workflow_id, raw_inputs)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or 'inputs'}: {error['msg']}"
            for error in exc.errors(include_url=False)
        )
        raise ValueError(f"workflow input validation failed: {details}. Correct the indicated field or period and retry.") from None
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(str(exc)) from None
    except OverflowError:
        raise ValueError("inputs exceed the supported numeric range; reduce volume magnitudes and retry") from None

    source_refs = _source_refs(normalized_inputs)
    return {
        "workflow_id": definition.workflow_id,
        "workflow_version": definition.version,
        "engine_version": ENGINE_VERSION,
        "inputs": normalized_inputs,
        "output": output,
        "source_refs": source_refs,
        "source_refs_verified": False,
        "input_sha256": digest_json({"inputs": normalized_inputs, "source_refs": source_refs}),
        "output_sha256": digest_json({"output": output}),
    }


def _uuid(value: str | None) -> UUID | None:
    if value is None:
        return None
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        raise ValueError("dataset_id must be a UUID") from None


@server.tool(annotations=SAFE_LOCAL_TOOL)
def search_assets(
    q: str | None = None,
    county: str | None = None,
    operator: str | None = None,
    record_type: str | None = None,
    bbox: str | None = None,
    dataset_id: str | None = None,
    limit: Annotated[int, Field(ge=1, le=1000)] = 100,
    offset: Annotated[int, Field(ge=0)] = 0,
) -> AssetSearchOutput:
    """Search locally imported records using text, fields, dataset, or WGS84 bounds.

    Point records and line features intersecting the bounds are returned with
    GeoJSON geometry, source, data date, rights label, dataset digest, and
    location granularity. The count is the full match count; limit and offset
    bound rows.
    """
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    if offset < 0:
        raise ValueError("offset must be non-negative")
    return api.assets(
        q=q,
        county=county,
        operator=operator,
        record_type=record_type,
        bbox=bbox,
        dataset_id=_uuid(dataset_id),
        limit=limit,
        offset=offset,
    )


@server.tool(annotations=SAFE_LOCAL_TOOL)
def inspect_asset(asset_id: str) -> AssetDetailOutput:
    """Read one imported record and its dataset provenance by local asset UUID."""
    try:
        record_id = UUID(asset_id)
    except (ValueError, AttributeError):
        raise ValueError("asset_id must be a UUID") from None
    return api.asset_detail(record_id)


@server.tool(annotations=SAFE_LOCAL_TOOL)
def export_shortlist(
    format: Literal["csv", "geojson"] = "csv",
    q: str | None = None,
    county: str | None = None,
    operator: str | None = None,
    record_type: str | None = None,
    bbox: str | None = None,
    dataset_id: str | None = None,
    max_rows: Annotated[int, Field(ge=1, le=1000)] = 250,
) -> ShortlistExportOutput:
    """Export a filtered, provenance-bearing shortlist as inline CSV or GeoJSON.

    At least one filter is required. Exports are capped at 1,000 rows and 1 MB;
    narrow the filters if the shortlist exceeds either limit. This tool reads
    existing records and does not import or modify data.
    """
    filters = {
        "q": q,
        "county": county,
        "operator": operator,
        "record_type": record_type,
        "bbox": bbox,
        "dataset_id": _uuid(dataset_id),
    }
    has_filter = any(
        value is not None
        and (not isinstance(value, str) or value.strip())
        and not (name == "record_type" and isinstance(value, str) and value.casefold() == "all")
        for name, value in filters.items()
    )
    if not has_filter:
        raise ValueError("at least one non-empty filter is required for shortlist export")
    if not 1 <= max_rows <= 1000:
        raise ValueError("max_rows must be between 1 and 1000")

    matches = api.assets(**filters, limit=max_rows, offset=0)
    if matches["count"] > max_rows:
        raise ValueError(
            f"{matches['count']} records match; narrow filters to {max_rows} rows or fewer"
        )
    response = api.export_assets(format=format, **filters)
    content = response.body
    if len(content) > 1_000_000:
        raise ValueError("export exceeds the 1 MB tool response limit; use fewer rows")
    return {
        "format": format,
        "media_type": response.media_type,
        "record_count": matches["count"],
        "sha256": hashlib.sha256(content).hexdigest(),
        "content": content.decode("utf-8"),
        "truncated": False,
    }


def main() -> None:
    """Run the standard-input/output MCP transport for local clients."""
    server.run()


if __name__ == "__main__":
    main()
