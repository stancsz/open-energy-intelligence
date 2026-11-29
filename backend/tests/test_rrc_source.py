import json

import pytest

from backend.app.rrc_source import build_query_url, decode_feature_collection, validate_bbox


def test_rrc_query_is_limited_to_a_user_selected_small_area():
    bbox = (-101.95, 32.01, -101.94, 32.02)
    url = build_query_url(bbox)
    assert "MapServer/1/query" in url
    assert "outFields=UNIQID%2COBJECTID%2CAPI" in url
    assert "resultRecordCount=1000" in url
    assert validate_bbox(bbox) == bbox


@pytest.mark.parametrize(
    "bbox",
    [
        (-108, 32, -107, 33),
        (-101.9, 32, -101.7, 32.1),
        (-101.9, 32, -101.8, 32.2),
        (-101.8, 32, -101.9, 32.1),
        (-101.9, 32, -101.8, float("nan")),
    ],
)
def test_rrc_query_rejects_invalid_or_oversized_areas(bbox):
    with pytest.raises(ValueError):
        validate_bbox(bbox)


def test_rrc_geojson_limit_and_error_responses_fail_closed():
    valid = {"type": "FeatureCollection", "features": []}
    assert decode_feature_collection(json.dumps(valid).encode()) == valid
    limited = {**valid, "exceededTransferLimit": True}
    with pytest.raises(ValueError, match="transfer-limited"):
        decode_feature_collection(json.dumps(limited).encode())
    with pytest.raises(ValueError, match="not a GeoJSON"):
        decode_feature_collection(b'{"error":{"message":"request rejected"}}')
