import pytest

from scripts.import_saskatchewan_corridor import (
    AcquisitionError,
    _geojson_geometry,
    _has_source_license,
    _geometry_intersects_bbox,
    _load_snapshot_layer,
    _parse_bbox,
    _stable_key,
    LAYERS,
)


def test_parse_bbox_accepts_bounded_saskatchewan_aoi():
    assert _parse_bbox("-108.5,52,-107.5,53") == (-108.5, 52.0, -107.5, 53.0)


@pytest.mark.parametrize("bbox", ["bad", "-108.5,53,-107.5,52", "-181,52,-107,53", "0,0,0,1"])
def test_parse_bbox_rejects_invalid_bounds(bbox):
    with pytest.raises(AcquisitionError):
        _parse_bbox(bbox)


def test_esri_point_conversion_retains_optional_z():
    assert _geojson_geometry({"x": -108.2, "y": 52.4, "z": 510.0}, "esriGeometryPoint") == {
        "type": "Point", "coordinates": [-108.2, 52.4, 510.0]
    }


def test_esri_polyline_conversion_preserves_separate_paths():
    assert _geojson_geometry(
        {"paths": [[[-108.2, 52.4], [-108.1, 52.5]], [[-108.0, 52.6], [-107.9, 52.7]]]},
        "esriGeometryPolyline",
    ) == {
        "type": "MultiLineString",
        "coordinates": [
            [[-108.2, 52.4], [-108.1, 52.5]],
            [[-108.0, 52.6], [-107.9, 52.7]],
        ],
    }


def test_source_key_requires_all_configured_components():
    assert _stable_key({"LICENSE": "A", "SEGMENT": 7}, ("LICENSE", "SEGMENT"), 10) == "A|7"
    with pytest.raises(AcquisitionError, match="stable source-key"):
        _stable_key({"LICENSE": "A"}, ("LICENSE", "SEGMENT"), 10)


def test_source_license_match_accepts_publisher_spelling_and_html_markup():
    page = "<td>Government of Saskatchewan Standard Unrestricted Use Data License (Version 2.0)</td>"
    assert _has_source_license(page)
    assert _has_source_license("Government of Saskatchewan Standard Unrestricted Use Data Licence Version 2.0")
    assert not _has_source_license("Public access; no stated terms")


def test_bbox_filter_keeps_crossing_lines_and_excludes_nonintersecting_candidates():
    bbox = (-108.5, 52.0, -107.5, 53.0)
    assert _geometry_intersects_bbox(
        {"type": "LineString", "coordinates": [[-109.0, 52.5], [-107.0, 52.5]]}, bbox
    )
    assert not _geometry_intersects_bbox(
        {"type": "Point", "coordinates": [-108.6, 52.5]}, bbox
    )
    assert not _geometry_intersects_bbox(
        {"type": "LineString", "coordinates": [[-109.2, 52.4], [-108.6, 52.8]]}, bbox
    )


def test_bbox_filter_handles_multiline_and_inclusive_edges():
    bbox = (-108.5, 52.0, -107.5, 53.0)
    assert _geometry_intersects_bbox(
        {"type": "MultiLineString", "coordinates": [[[0, 0], [1, 1]], [[-109, 52], [-108.5, 52]]]}, bbox
    )
    assert _geometry_intersects_bbox(
        {"type": "Point", "coordinates": [-107.5, 53]}, bbox
    )


def test_snapshot_import_preflight_checks_digest_keys_and_exact_aoi(tmp_path):
    import hashlib
    import json

    configured = LAYERS[0]
    bbox = (-108.5, 52.0, -107.5, 53.0)
    properties = {"LICENCENUMBER": "PL-1", "SEGMENTIDENTIFIER": "SEG-1", "SEGMENTNUMBER": 1,
                  "source_key": "PL-1|SEG-1|1"}
    collection = {"type": "FeatureCollection", "features": [{
        "type": "Feature", "properties": properties,
        "geometry": {"type": "LineString", "coordinates": [[-108.2, 52.4], [-108.1, 52.5]]},
    }]}
    content = json.dumps(collection, separators=(",", ":")).encode()
    (tmp_path / "pipelines.geojson").write_bytes(content)
    recorded = {
        "key": "pipelines", "name": configured["label"], "source_url": configured["source_url"],
        "query_url": configured["query_url"], "rights_state": "documented",
        "terms_label": configured["terms_label"], "bbox_wgs84": list(bbox),
        "rejected_feature_count": 0, "unique_candidate_key_count": 1, "fetched_feature_count": 1,
        "geojson_file": "pipelines.geojson", "geojson_sha256": hashlib.sha256(content).hexdigest(),
        "accepted_key_count": 1,
    }

    validated = _load_snapshot_layer(configured, recorded, tmp_path, bbox)
    assert validated["geojson_sha256"] == recorded["geojson_sha256"]
    assert validated["accepted_key_count"] == 1

    (tmp_path / "pipelines.geojson").write_bytes(content + b" ")
    with pytest.raises(AcquisitionError, match="hash mismatch"):
        _load_snapshot_layer(configured, recorded, tmp_path, bbox)
