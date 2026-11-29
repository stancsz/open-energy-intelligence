"""Small, user-directed snapshots from the Texas RRC public well map layer.

The query is intentionally limited to a small WGS84 bounding box. The RRC
publishes free downloads too, but this path avoids copying vendor or regulator
data into the repository and is not a bulk export tool.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
RRC_MAP_LAYER = (
    "https://gis.rrc.texas.gov/server/rest/services/rrc_public/"
    "RRC_Public_Viewer_Srvs/MapServer/1/query"
)
RRC_VIEWER_URL = "https://www.rrc.texas.gov/resource-center/research/gis-viewer/"
MAX_WIDTH_DEGREES = 0.1
MAX_HEIGHT_DEGREES = 0.1
MAX_FEATURES = 1000
MAX_RESPONSE_BYTES = 50 * 1024 * 1024
OUT_FIELDS = "UNIQID,OBJECTID,API,GIS_WELL_NUMBER,RELIAB,GIS_LAT83,GIS_LONG83"


def validate_bbox(bbox: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    if len(bbox) != 4 or any(not math.isfinite(value) for value in bbox):
        raise ValueError("bbox must be four finite WGS84 numbers: west,south,east,north")
    west, south, east, north = bbox
    if not (-107 <= west < east <= -93 and 25 <= south < north <= 37):
        raise ValueError("bbox must be inside the Texas RRC map extent")
    if east - west > MAX_WIDTH_DEGREES or north - south > MAX_HEIGHT_DEGREES:
        raise ValueError("bbox exceeds the 0.1 degree per side limit; use a smaller map area")
    return bbox


def build_query_url(bbox: tuple[float, float, float, float]) -> str:
    west, south, east, north = validate_bbox(bbox)
    params = {
        "where": "1=1",
        "geometry": f"{west:.8f},{south:.8f},{east:.8f},{north:.8f}",
        "geometryType": "esriGeometryEnvelope",
        "spatialRel": "esriSpatialRelIntersects",
        "inSR": "4326",
        "outSR": "4326",
        "outFields": OUT_FIELDS,
        "returnGeometry": "true",
        "resultRecordCount": str(MAX_FEATURES),
        "f": "geojson",
    }
    return f"{RRC_MAP_LAYER}?{urlencode(params)}"


def decode_feature_collection(content: bytes) -> dict:
    try:
        payload = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"RRC response was not valid JSON: {exc}") from None
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        detail = payload.get("error") if isinstance(payload, dict) else None
        raise ValueError(f"RRC response was not a GeoJSON FeatureCollection: {detail or 'unexpected response'}")
    if payload.get("exceededTransferLimit") is True:
        raise ValueError("RRC returned a transfer-limited result; reduce the bounding box")
    features = payload.get("features")
    if not isinstance(features, list):
        raise ValueError("RRC FeatureCollection has no feature array")
    if len(features) > MAX_FEATURES:
        raise ValueError("RRC result exceeded the configured feature limit")
    return payload


def fetch_snapshot(bbox: tuple[float, float, float, float]) -> tuple[bytes, str, dict]:
    query_url = build_query_url(bbox)
    request = Request(
        query_url,
        headers={
            "Accept": "application/geo+json, application/json",
            "User-Agent": "OpenEnergy Intelligence limited-area public-data request",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            content = response.read(MAX_RESPONSE_BYTES + 1)
    except Exception as exc:
        raise RuntimeError(f"RRC map query failed: {type(exc).__name__}: {exc}") from None
    if len(content) > MAX_RESPONSE_BYTES:
        raise ValueError("RRC response exceeded the 50 MB safety limit")
    collection = decode_feature_collection(content)
    digest = hashlib.sha256(content).hexdigest()
    return content, query_url, {"feature_count": len(collection["features"]), "sha256": digest}


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch one small-area snapshot from the RRC public well map.")
    parser.add_argument("--bbox", required=True, help="WGS84 west,south,east,north; maximum 0.1 degree per side")
    parser.add_argument("--output", required=True, type=Path, help="GeoJSON output path outside this repository")
    parser.add_argument("--force", action="store_true", help="replace an existing GeoJSON and manifest")
    args = parser.parse_args(argv)
    try:
        parts = tuple(float(value.strip()) for value in args.bbox.split(","))
        if len(parts) != 4:
            raise ValueError
        args.bbox = validate_bbox(parts)
    except ValueError as exc:
        parser.error(str(exc) or "bbox must be west,south,east,north")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    output = args.output.expanduser().resolve()
    try:
        output.relative_to(REPOSITORY_ROOT)
    except ValueError:
        pass
    else:
        raise SystemExit("Refusing to save RRC data inside the repository; use a temp or external data directory.")
    if output.suffix.casefold() not in {".geojson", ".json"}:
        raise SystemExit("Output must use a .geojson or .json extension.")
    manifest_path = output.with_suffix(".manifest.json")
    if not args.force and (output.exists() or manifest_path.exists()):
        raise SystemExit("Output or manifest already exists; choose a new name or pass --force.")

    content, query_url, result = fetch_snapshot(args.bbox)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(content)
    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest = {
        "source_page": RRC_VIEWER_URL,
        "query_url": query_url,
        "retrieved_at_utc": retrieved_at,
        "bbox_wgs84": list(args.bbox),
        **result,
        "rights_state": "public-record-terms-unverified",
        "terms_note": "Temporary user-directed public-map query. Redistribution terms not verified.",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"geojson": str(output), "manifest": str(manifest_path), **manifest}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
