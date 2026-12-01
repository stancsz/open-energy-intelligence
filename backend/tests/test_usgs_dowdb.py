from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from backend.app.usgs_dowdb import (
    API_ENDPOINT,
    REPOSITORY_ROOT,
    build_page_url,
    create_snapshot,
    records_to_geojson,
    validate_bbox,
    write_snapshot,
)


def sample_record(record_key: int, *, longitude: float = -97.75, latitude: float = 32.75) -> dict:
    return {
        "record_key": record_key,
        "primary_identifier_type": "API",
        "primary_identifier": "42001000010000",
        "secondary_identifier": None,
        "state": "Texas",
        "county": "Example",
        "well_name": f"SYNTHETIC DOW WELL {record_key}",
        "well_number": "1",
        "type": "Gas",
        "status": "Abandoned",
        "latitude": latitude,
        "longitude": longitude,
        "source": "Synthetic test fixture",
        "data_file_date": "2025-07-31",
        "surface_owner_fed_dept": None,
        "surface_fed_agency": None,
        "subsurface_owner_fed": None,
        "subsurface_fed_rights": None,
    }


class FakeResponse:
    def __init__(self, content: bytes):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size: int = -1) -> bytes:
        return self.content if size < 0 else self.content[:size]


def fake_opener_for(rows: list[dict]):
    def fake_opener(request, timeout: int):
        assert timeout == 30
        assert request.get_header("Accept") == "application/json"
        query = parse_qs(urlsplit(request.full_url).query)
        assert urlsplit(request.full_url).scheme == "https"
        assert urlsplit(request.full_url).netloc == "energy.usgs.gov"
        offset = int(query["offset"][0])
        limit = int(query["limit"][0])
        return FakeResponse(json.dumps(rows[offset:offset + limit]).encode("utf-8"))

    return fake_opener


def test_query_is_state_and_bbox_scoped_and_paged():
    url = build_page_url((-97.8, 32.7, -97.7, 32.8), "Texas", offset=250, limit=100)
    query = parse_qs(urlsplit(url).query)
    assert url.startswith(API_ENDPOINT + "?")
    assert query["state"] == ["eq.Texas"]
    assert query["longitude"] == ["gte.-97.80000000", "lte.-97.70000000"]
    assert query["latitude"] == ["gte.32.70000000", "lte.32.80000000"]
    assert query["offset"] == ["250"]
    assert query["limit"] == ["100"]
    assert query["order"] == ["record_key.asc"]


@pytest.mark.parametrize(
    "bbox",
    [
        (-98.0, 32.0, -97.0, 32.1),
        (10.0, 10.0, 9.99, 10.1),
        (float("nan"), 32.0, -97.9, 32.1),
        (-181.0, 32.0, -180.9, 32.1),
    ],
)
def test_rejects_invalid_or_oversized_bounds(bbox):
    with pytest.raises(ValueError):
        validate_bbox(bbox)


def test_snapshot_paginates_and_preserves_source_fields():
    rows = [sample_record(1001), sample_record(1002, longitude=-97.74)]
    content, manifest = create_snapshot(
        (-97.8, 32.7, -97.7, 32.8),
        "Texas",
        max_records=2,
        page_size=1,
        opener=fake_opener_for(rows),
    )
    result = json.loads(content)
    assert len(result["features"]) == 2
    first = result["features"][0]
    assert first["id"] == "1001"
    assert first["geometry"]["coordinates"] == [-97.75, 32.75]
    assert first["properties"]["source_key"] == "1001"
    assert first["properties"]["record_type"] == "documented_orphan_well"
    assert first["properties"]["type"] == "Gas"
    assert first["properties"]["well_name"] == "SYNTHETIC DOW WELL 1001"
    assert "operator" not in first["properties"]
    assert manifest["record_count"] == 2
    assert manifest["rights_state"] == "documented"
    assert manifest["terms_label"] == "CC0 1.0 Universal (USGS DOWDB 2026)"
    assert len(manifest["response_pages"]) == 3  # includes the empty cap probe
    assert [page["offset"] for page in manifest["response_pages"]] == [0, 1, 2]
    assert manifest["geojson_sha256"]
    assert manifest["source_response_sha256"]


def test_snapshot_fails_closed_when_query_exceeds_record_cap():
    rows = [sample_record(1001), sample_record(1002)]
    with pytest.raises(ValueError, match="exceeds the 1-record limit"):
        create_snapshot(
            (-97.8, 32.7, -97.7, 32.8),
            "Texas",
            max_records=1,
            page_size=1,
            opener=fake_opener_for(rows),
        )


def test_geojson_rejects_invalid_source_coordinates():
    with pytest.raises(ValueError, match="coordinates outside WGS84 bounds"):
        records_to_geojson([sample_record(1001, latitude=float("nan"))])


def test_snapshot_output_stays_outside_repository(tmp_path: Path):
    output = REPOSITORY_ROOT / "data" / "must-not-be-written.geojson"
    with pytest.raises(ValueError, match="outside data/reference/public_snapshots"):
        write_snapshot(output, b"{}", {})


def test_snapshot_public_repository_output_requires_explicit_flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    repo = tmp_path / "repo"
    tracked_public_data = repo / "data" / "reference" / "public_snapshots"
    monkeypatch.setattr("backend.app.usgs_dowdb.REPOSITORY_ROOT", repo)
    monkeypatch.setattr("backend.app.usgs_dowdb.TRACKED_PUBLIC_DATA_DIR", tracked_public_data)
    output = tracked_public_data / "snapshot.geojson"

    with pytest.raises(ValueError, match="require --allow-tracked-public-data"):
        write_snapshot(output, b"{}", {})

    with pytest.raises(ValueError, match="documented CC0 1.0 Universal"):
        write_snapshot(output, b"{}", {"rights_state": "unverified", "terms_label": "Unknown"}, allow_tracked_public_data=True)

    manifest = {
        "record_count": 0,
        "rights_state": "documented",
        "terms_label": "CC0 1.0 Universal (USGS DOWDB 2026)",
    }
    sidecar = write_snapshot(output, b"{}", manifest, allow_tracked_public_data=True)
    assert output.exists()
    assert sidecar.exists()


def test_tracked_public_data_flag_does_not_allow_other_repository_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    repo = tmp_path / "repo"
    monkeypatch.setattr("backend.app.usgs_dowdb.REPOSITORY_ROOT", repo)
    monkeypatch.setattr("backend.app.usgs_dowdb.TRACKED_PUBLIC_DATA_DIR", repo / "data" / "reference" / "public_snapshots")
    output = repo / "data" / "reference" / "downloads" / "snapshot.geojson"
    with pytest.raises(ValueError, match="outside data/reference/public_snapshots"):
        write_snapshot(output, b"{}", {}, allow_tracked_public_data=True)


def test_snapshot_writes_geojson_and_manifest_to_external_directory(tmp_path: Path):
    output = tmp_path / "dowdb-snapshot.geojson"
    manifest = {"record_count": 0}
    sidecar = write_snapshot(output, b'{"type":"FeatureCollection","features":[]}\n', manifest)
    assert output.exists()
    assert sidecar.exists()
    assert json.loads(sidecar.read_text(encoding="utf-8")) == manifest
    with pytest.raises(FileExistsError, match="already exists"):
        write_snapshot(output, b"{}", manifest)
