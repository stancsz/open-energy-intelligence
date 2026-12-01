from __future__ import annotations

import asyncio
import csv
import hashlib
import io
from uuid import uuid4

import pytest

mcp = pytest.importorskip("mcp")
from mcp import Client

from backend.app import mcp_server


def test_read_only_tools_return_provenance_and_bounded_exports(monkeypatch):
    asset_id = str(uuid4())
    dataset_id = str(uuid4())
    record = {
        "id": asset_id,
        "dataset_id": dataset_id,
        "source_key": "SYN-WELL-1",
        "record_type": "well",
        "name": "Synthetic Well One",
        "operator": None,
        "county": "Example",
        "status": None,
        "latitude": 32.0,
        "longitude": -101.0,
        "geometry_type": "POINT",
        "geometry": {"type": "Point", "coordinates": [-101.0, 32.0]},
        "location_datum": None,
        "location_reliability": None,
        "dataset_name": "Synthetic wells",
        "source_url": "https://example.invalid/source",
        "data_as_of": "2026-01-01",
        "rights_state": "synthetic",
        "terms_label": "fabricated fixture",
        "sha256": "a" * 64,
        "dataset_retrieved_at": "2026-01-01T00:00:00+00:00",
        "location_granularity": "synthetic point",
        "attributes": {"test": True},
    }
    match_count = [1]
    monkeypatch.setattr(
        mcp_server.api,
        "assets",
        lambda **kwargs: {"count": match_count[0], "limit": kwargs["limit"], "offset": kwargs["offset"], "items": [record]},
    )
    monkeypatch.setattr(mcp_server.api, "asset_detail", lambda record_id: record)

    csv_body = io.StringIO(newline="")
    writer = csv.DictWriter(csv_body, fieldnames=["source_key", "dataset_name", "sha256"])
    writer.writeheader()
    writer.writerow({"source_key": record["source_key"], "dataset_name": record["dataset_name"], "sha256": record["sha256"]})
    payload = csv_body.getvalue().encode("utf-8")

    class FakeResponse:
        media_type = "text/csv; charset=utf-8"
        body = payload

    monkeypatch.setattr(mcp_server.api, "export_assets", lambda **kwargs: FakeResponse())

    async def exercise():
        async with Client(mcp_server.server) as client:
            listed = await client.list_tools()
            assert {tool.name for tool in listed.tools} == {"search_assets", "inspect_asset", "export_shortlist"}
            assert all(tool.output_schema for tool in listed.tools)
            search_schema = next(tool.input_schema for tool in listed.tools if tool.name == "search_assets")
            assert search_schema["properties"]["limit"]["minimum"] == 1
            assert search_schema["properties"]["limit"]["maximum"] == 1000

            searched = await client.call_tool("search_assets", {"bbox": "-102,31,-100,33", "limit": 10})
            assert not searched.is_error
            assert searched.structured_content["count"] == 1
            assert searched.structured_content["items"][0]["sha256"] == "a" * 64

            inspected = await client.call_tool("inspect_asset", {"asset_id": asset_id})
            assert inspected.structured_content["source_key"] == "SYN-WELL-1"
            assert inspected.structured_content["rights_state"] == "synthetic"

            exported = await client.call_tool("export_shortlist", {"county": "Example", "format": "csv"})
            assert exported.structured_content["record_count"] == 1
            assert exported.structured_content["sha256"] == hashlib.sha256(payload).hexdigest()
            assert "SYN-WELL-1" in exported.structured_content["content"]

            empty = await client.call_tool("export_shortlist", {})
            assert empty.is_error
            unbounded_type = await client.call_tool("export_shortlist", {"record_type": "all"})
            assert unbounded_type.is_error

            match_count[0] = 2
            oversized = await client.call_tool("export_shortlist", {"county": "Example", "max_rows": 1})
            assert oversized.is_error

    asyncio.run(exercise())
