"""Optional read-only MCP tools for area screening and evidence inspection.

Install ``backend/requirements-mcp.txt`` to use this module. The REST API is
the source of truth and remains available independently of this MCP adapter.
"""

from __future__ import annotations

import hashlib
from typing import Annotated, Any, Literal, TypedDict
from uuid import UUID

from mcp.server import MCPServer
from pydantic import Field

from backend.app import main as api


server = MCPServer(
    "OpenEnergy Intelligence",
    instructions=(
        "Read-only tools for searching imported local energy records, including "
        "point records and line features, inspecting "
        "record provenance, and exporting bounded shortlists. Never infer that "
        "missing fields are absent from the underlying world; report dataset "
        "coverage and record-level limitations from the returned data."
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


def _uuid(value: str | None) -> UUID | None:
    if value is None:
        return None
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        raise ValueError("dataset_id must be a UUID") from None


@server.tool()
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


@server.tool()
def inspect_asset(asset_id: str) -> AssetDetailOutput:
    """Read one imported record and its dataset provenance by local asset UUID."""
    try:
        record_id = UUID(asset_id)
    except (ValueError, AttributeError):
        raise ValueError("asset_id must be a UUID") from None
    return api.asset_detail(record_id)


@server.tool()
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
