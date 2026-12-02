from __future__ import annotations

import asyncio
import copy
import csv
import hashlib
import io
from uuid import uuid4

import pytest

mcp = pytest.importorskip("mcp")
from mcp import Client

from backend.app import mcp_server
from backend.app.workflows.contracts import EXAMPLES
from backend.app.workflows.engine import ENGINE_VERSION, digest_json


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
            assert {tool.name for tool in listed.tools} == {
                "search_assets", "inspect_asset", "export_shortlist",
                "list_workflows", "describe_workflow", "run_workflow",
            }
            assert all(tool.output_schema for tool in listed.tools)
            assert all(tool.annotations.read_only_hint is True for tool in listed.tools)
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


def test_workflow_mcp_path_is_versioned_reproducible_and_does_not_write_database(monkeypatch):
    def forbidden_db_connection():
        raise AssertionError("MCP workflow execution must not write to the API database")

    monkeypatch.setattr(mcp_server.api, "db_connection", forbidden_db_connection)

    async def exercise():
        async with Client(mcp_server.server) as client:
            listed = await client.call_tool("list_workflows", {})
            assert not listed.is_error
            catalog = listed.structured_content
            assert catalog["count"] == 1
            assert catalog["engine_version"] == ENGINE_VERSION
            assert catalog["items"][0]["workflow_id"] == "production-history-backtest"

            described = await client.call_tool("describe_workflow", {"workflow_id": "production-history-backtest"})
            assert not described.is_error
            contract = described.structured_content
            assert contract["input_schema"]["properties"]["observations"]["minItems"] == 3
            assert contract["example"] == EXAMPLES["production-history-backtest"]

            args = {"workflow_id": "production-history-backtest", "inputs": EXAMPLES["production-history-backtest"]}
            result = await client.call_tool("run_workflow", args)
            assert not result.is_error
            receipt = result.structured_content
            assert receipt["workflow_version"] == "1.1.0"
            assert receipt["engine_version"] == ENGINE_VERSION
            assert receipt["source_refs_verified"] is False
            assert receipt["output"]["mean_absolute_error"] == "10"
            assert receipt["output"]["root_mean_squared_error"] == "12.909944"
            assert receipt["output"]["low_high_interval_coverage_pct"] == "100.00"
            assert receipt["input_sha256"] == digest_json({
                "inputs": receipt["inputs"],
                "source_refs": receipt["source_refs"],
            })
            assert receipt["output_sha256"] == digest_json({"output": receipt["output"]})
            replay = await client.call_tool("run_workflow", args)
            assert replay.structured_content["input_sha256"] == receipt["input_sha256"]
            assert replay.structured_content["output_sha256"] == receipt["output_sha256"]

            invalid = copy.deepcopy(EXAMPLES["production-history-backtest"])
            invalid["observations"][1]["period"] = "2026-03"
            failed = await client.call_tool("run_workflow", {"workflow_id": "production-history-backtest", "inputs": invalid})
            assert failed.is_error
            error_text = " ".join(block.text for block in failed.content if getattr(block, "text", None))
            assert "consecutive months" in error_text

    asyncio.run(exercise())
