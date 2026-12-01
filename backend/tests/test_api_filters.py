import json
from contextlib import nullcontext
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

from backend.app import main
from backend.app.main import _filters


def test_asset_filter_can_scope_results_to_one_dataset():
    dataset_id = UUID("bb52c99e-deb2-4b64-9b90-eadd09a78c66")
    where, params = _filters(None, None, None, None, "-101.95,32.01,-101.94,32.02", dataset_id)
    assert "a.dataset_id = %s" in where
    assert "ST_Intersects(a.geom" in where
    assert params == [dataset_id, -101.95, 32.01, -101.94, 32.02]


def test_no_dataset_filter_leaves_workspace_scope_unchanged():
    where, params = _filters(None, None, None, None, None)
    assert where == ""
    assert params == []


def test_geojson_export_preserves_line_geometry_and_provenance(monkeypatch):
    geometry = {"type": "LineString", "coordinates": [[-108.2, 52.4], [-108.1, 52.5]]}
    row = {
        "id": "asset-1", "dataset_id": "dataset-1", "source_key": "lic-1|segment-1|1",
        "record_type": "pipeline", "name": "Example pipeline", "operator": "Example operator",
        "county": None, "status": "active", "latitude": None, "longitude": None,
        "geometry_type": "LINESTRING", "geometry": geometry, "location_datum": "EPSG:4326",
        "location_reliability": None, "location_granularity": "licensed line geometry",
        "attributes": {"SEGMENTNUMBER": 1}, "dataset_name": "Saskatchewan pipelines",
        "source_url": "https://example.invalid/source", "data_as_of": None,
        "rights_state": "documented", "terms_label": "open licence", "sha256": "a" * 64,
        "dataset_retrieved_at": "2026-11-30T00:00:00+00:00",
    }
    monkeypatch.setattr(main, "_export_rows", lambda *args: [row])

    response = main.export_assets(format="geojson")
    payload = json.loads(response.body)

    assert payload["features"][0]["geometry"] == geometry
    assert payload["features"][0]["properties"]["source_key"] == row["source_key"]
    assert payload["features"][0]["properties"]["sha256"] == "a" * 64


def test_csv_export_includes_geometry_json(monkeypatch):
    row = {
        "id": "asset-1", "dataset_id": "dataset-1", "source_key": "incident-1|1",
        "record_type": "reported_incident", "name": None, "operator": None,
        "county": None, "status": None, "latitude": 52.4, "longitude": -108.2,
        "geometry_type": "POINT", "geometry": {"type": "Point", "coordinates": [-108.2, 52.4]},
        "location_datum": "EPSG:4326", "location_reliability": None,
        "location_granularity": "reported point; legacy records may use LSD centroid",
        "attributes": {}, "dataset_name": "Saskatchewan reported incidents",
        "source_url": "https://example.invalid/source", "data_as_of": None,
        "rights_state": "documented", "terms_label": "open licence", "sha256": "b" * 64,
        "dataset_retrieved_at": "2026-11-30T00:00:00+00:00",
    }
    monkeypatch.setattr(main, "_export_rows", lambda *args: [row])

    response = main.export_assets(format="csv")
    body = response.body.decode("utf-8")

    assert "geometry_type" in body.splitlines()[0]
    assert '"Point"' in body


def test_csv_export_honors_row_bound_for_cli_and_direct_call(monkeypatch):
    monkeypatch.setattr(main, "_export_rows", lambda *args: [{"id": str(index)} for index in range(2)])

    with pytest.raises(HTTPException) as oversized:
        main.export_assets(format="csv", q="incident", max_rows=1)
    assert oversized.value.status_code == 413

    with pytest.raises(HTTPException) as invalid_limit:
        main.export_assets(format="csv", q="incident", max_rows=50_001)
    assert invalid_limit.value.status_code == 422


def test_case_export_contains_filter_keys_source_hashes_and_quality_report(monkeypatch):
    line_id, point_id = str(uuid4()), str(uuid4())
    line = {
        "id": line_id, "dataset_id": "dataset-line", "source_key": "LIC-1|SEG-1|1",
        "record_type": "pipeline", "name": "Best-fit line", "operator": "Operator",
        "county": None, "status": "active", "latitude": None, "longitude": None,
        "geometry_type": "LINESTRING", "geometry": {"type": "LineString", "coordinates": [[-108.2, 52.4], [-108.1, 52.5]]},
        "location_datum": "EPSG:4326", "location_reliability": None,
        "location_granularity": "best-fit map line, may change", "attributes": {},
        "dataset_name": "Pipelines", "source_url": "https://example.invalid/pipelines",
        "data_as_of": None, "rights_state": "documented", "terms_label": "Licence v2",
        "sha256": "a" * 64, "dataset_retrieved_at": "2026-11-30T00:00:00+00:00",
    }
    point = {
        **line, "id": point_id, "dataset_id": "dataset-point", "source_key": "INC-1|Legacy",
        "record_type": "reported_incident", "geometry_type": "POINT",
        "geometry": {"type": "Point", "coordinates": [-108.15, 52.45]},
        "location_granularity": "legacy legal-subdivision centroid", "dataset_name": "Incidents",
        "source_url": "https://example.invalid/incidents", "rights_state": "public-record-terms-unverified",
        "terms_label": "Terms review needed", "sha256": "b" * 64,
    }

    class Result:
        def fetchall(self):
            return [line, point]

    class Connection:
        def execute(self, query, params):
            if "FROM spatial_asset_links l" in query:
                return type("EmptyResult", (), {"fetchall": lambda self: []})()
            assert "ST_Intersects(a.geom" in query
            assert "a.source_key = ANY(%s)" in query
            assert params[-1] == ["INC-1|Legacy"]
            return Result()

    monkeypatch.setattr(main, "db_connection", lambda: nullcontext(Connection()))

    response = main.export_case_bundle(
        bbox="-108.5,52,-107.5,53", source_keys=[" INC-1|Legacy ", "INC-1|Legacy"]
    )
    payload = json.loads(response.body)
    case = payload["openenergy_case"]

    assert response.media_type == "application/geo+json"
    assert case["selection"]["filters"]["bbox_wgs84"] == [-108.5, 52.0, -107.5, 53.0]
    assert case["selection"]["source_records"] == [
        {"dataset_id": "dataset-line", "source_key": "LIC-1|SEG-1|1"},
        {"dataset_id": "dataset-point", "source_key": "INC-1|Legacy"},
    ]
    assert case["selection"]["geometry_counts"] == {"LINESTRING": 1, "POINT": 1}
    assert len(case["sources"]) == 2
    assert case["sources"][0]["sha256"] in {"a" * 64, "b" * 64}
    assert "dataset-point" in case["quality_report"]["rights_not_documented_dataset_ids"]
    assert any("centroid" in note for note in case["quality_report"]["location_notes"])
