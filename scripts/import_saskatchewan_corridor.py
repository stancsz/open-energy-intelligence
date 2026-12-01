#!/usr/bin/env python3
"""Fetch a bounded Saskatchewan public-data snapshot and import it locally.

Raw ArcGIS pages, normalized GeoJSON, and the import receipt are written below
data/reference/downloads/, which is ignored by Git. No credentials or user files
are sent to the public source; only the requested WGS84 bounding box is queried.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data/reference/downloads/saskatchewan-corridor"
DEFAULT_BBOX = "-108.5,52,-107.5,53"
LICENSE_TEXT = "Government of Saskatchewan Standard Unrestricted Use Data License (Version 2.0)"
USER_AGENT = "OpenEnergy-Intelligence/0.1 (public-data local import)"

LAYERS = (
    {
        "key": "pipelines",
        "label": "Saskatchewan pipelines (pilot AOI)",
        "query_url": "https://gis.saskatchewan.ca/egis/rest/services/Economy/Pipelines_and_Flowlines/FeatureServer/0/query",
        "source_url": "https://gis.saskatchewan.ca/egis/rest/services/Economy/Pipelines_and_Flowlines/FeatureServer/0/iteminfo",
        "expected_geometry": "esriGeometryPolyline",
        "record_type": "pipeline",
        "key_fields": ("LICENCENUMBER", "SEGMENTIDENTIFIER", "SEGMENTNUMBER"),
        "name_field": "PIPELINENAME",
        "operator_field": "OWNERNAME",
        "status_field": "SEGMENTSTATUS",
        "location_granularity": "Licensed pipeline line; publisher describes geometry as best-fit and subject to updates.",
        "terms_label": f"{LICENSE_TEXT}; publisher describes this as a best-fit mapping representation that may be updated.",
    },
    {
        "key": "incidents",
        "label": "Saskatchewan reported incidents (pilot AOI)",
        "query_url": "https://gis.saskatchewan.ca/egis/rest/services/Economy/Petroleum/FeatureServer/21/query",
        "source_url": "https://gis.saskatchewan.ca/egis/rest/services/Economy/Petroleum/FeatureServer/21/iteminfo",
        "expected_geometry": "esriGeometryPoint",
        "record_type": "reported_incident",
        "key_fields": ("INCIDENTREFID", "INCIDENTVERSION"),
        "name_field": "INCIDENTTYPE",
        "operator_field": "REPORTINGBUSINESSASSOCIATENAME",
        "status_field": "INCIDENTSTATUS",
        "location_granularity": "Reported incident point; pre-IRIS legacy records may use a legal-subdivision centroid.",
        "terms_label": f"{LICENSE_TEXT}; publisher notes version-specific fields and approximate legacy incident locations.",
    },
)


class AcquisitionError(RuntimeError):
    pass


def _read_url(url: str, timeout: int = 45) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/html"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AcquisitionError(f"source request failed for {url}: {exc}") from None


def _request_json(url: str) -> dict[str, Any]:
    try:
        payload = json.loads(_read_url(url).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AcquisitionError(f"source returned invalid JSON: {exc}") from None
    if not isinstance(payload, dict):
        raise AcquisitionError("ArcGIS response root must be an object")
    if payload.get("error"):
        raise AcquisitionError(f"ArcGIS error: {payload['error']}")
    return payload


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


def _parse_bbox(value: str) -> tuple[float, float, float, float]:
    try:
        west, south, east, north = (float(part.strip()) for part in value.split(","))
    except (ValueError, TypeError):
        raise AcquisitionError("bbox must be west,south,east,north") from None
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise AcquisitionError("bbox must be valid WGS84 bounds with west < east and south < north")
    return west, south, east, north


def _query_url(base: str, params: dict[str, str]) -> str:
    return base + "?" + urllib.parse.urlencode(params, safe=",")


def _has_source_license(page: str) -> bool:
    normalize = lambda value: re.sub(r"[^a-z0-9]+", " ", value.casefold().replace("licence", "license")).strip()
    return normalize(LICENSE_TEXT) in normalize(page)


def _source_license(layer: dict[str, Any]) -> None:
    page = _read_url(layer["source_url"]).decode("utf-8", errors="replace")
    if not _has_source_license(page):
        raise AcquisitionError(f"source item page no longer states the documented licence: {layer['source_url']}")


def _stable_key(properties: dict[str, Any], fields: tuple[str, ...], oid: Any) -> str:
    values = [str(properties.get(field, "")).strip() for field in fields]
    if any(not value for value in values):
        raise AcquisitionError(f"row {oid} is missing one of its stable source-key fields {fields}")
    return "|".join(values)


def _geojson_geometry(esri: dict[str, Any], geometry_type: str) -> dict[str, Any]:
    if geometry_type == "esriGeometryPoint":
        if esri.get("x") is None or esri.get("y") is None:
            raise AcquisitionError("point source feature has no x/y geometry")
        coordinates = [float(esri["x"]), float(esri["y"])]
        if esri.get("z") is not None:
            coordinates.append(float(esri["z"]))
        return {"type": "Point", "coordinates": coordinates}
    if geometry_type == "esriGeometryPolyline":
        paths = esri.get("paths")
        if not isinstance(paths, list) or not paths or any(not isinstance(path, list) or len(path) < 2 for path in paths):
            raise AcquisitionError("polyline source feature has no valid paths")
        lines = [[[float(value) for value in position] for position in path] for path in paths]
        if any(len(position) < 2 for line in lines for position in line):
            raise AcquisitionError("polyline position must contain x and y")
        if len(lines) == 1:
            return {"type": "LineString", "coordinates": lines[0]}
        return {"type": "MultiLineString", "coordinates": lines}
    raise AcquisitionError(f"unsupported source geometry type: {geometry_type}")


def _geometry_intersects_bbox(geometry: dict[str, Any], bbox: tuple[float, float, float, float]) -> bool:
    west, south, east, north = bbox

    def inside(position: list[float]) -> bool:
        return west <= position[0] <= east and south <= position[1] <= north

    def segment_intersects(start: list[float], end: list[float]) -> bool:
        x0, y0 = start[:2]
        dx, dy = end[0] - x0, end[1] - y0
        lower, upper = 0.0, 1.0
        for p, q in ((-dx, x0 - west), (dx, east - x0), (-dy, y0 - south), (dy, north - y0)):
            if p == 0:
                if q < 0:
                    return False
                continue
            ratio = q / p
            if p < 0:
                if ratio > upper:
                    return False
                lower = max(lower, ratio)
            else:
                if ratio < lower:
                    return False
                upper = min(upper, ratio)
        return lower <= upper

    if geometry.get("type") == "Point":
        return inside(geometry["coordinates"])
    if geometry.get("type") == "LineString":
        lines = [geometry["coordinates"]]
    elif geometry.get("type") == "MultiLineString":
        lines = geometry["coordinates"]
    else:
        raise AcquisitionError(f"cannot bbox-check unsupported geometry type: {geometry.get('type')}")
    for line in lines:
        if any(inside(position) for position in line):
            return True
        if any(segment_intersects(start, end) for start, end in zip(line, line[1:])):
            return True
    return False


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _fetch_layer(layer: dict[str, Any], bbox: tuple[float, float, float, float], out_dir: Path) -> dict[str, Any]:
    _source_license(layer)
    metadata_url = layer["query_url"].removesuffix("/query") + "?f=json"
    metadata = _request_json(metadata_url)
    if metadata.get("geometryType") != layer["expected_geometry"]:
        raise AcquisitionError(f"unexpected geometry type for {layer['key']}: {metadata.get('geometryType')}")
    oid_field = metadata.get("objectIdField")
    if not isinstance(oid_field, str) or not oid_field:
        raise AcquisitionError(f"{layer['key']} does not publish an object ID field")

    envelope = ",".join(str(value) for value in bbox)
    id_params = {
        "where": "1=1", "geometry": envelope, "geometryType": "esriGeometryEnvelope",
        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "returnIdsOnly": "true", "f": "json",
    }
    id_response = _request_json(_query_url(layer["query_url"], id_params))
    object_ids = id_response.get("objectIds")
    if not isinstance(object_ids, list):
        raise AcquisitionError(f"{layer['key']} ID query did not return objectIds")
    object_ids = sorted(object_ids)
    if len(object_ids) != len(set(object_ids)):
        raise AcquisitionError(f"{layer['key']} ID query returned duplicate object IDs")
    if not object_ids:
        raise AcquisitionError(f"no {layer['key']} features intersect the requested bbox")

    raw_features: list[dict[str, Any]] = []
    raw_pages: list[dict[str, Any]] = []
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for page_number, start in enumerate(range(0, len(object_ids), 500), start=1):
        batch = object_ids[start:start + 500]
        page = _request_json(_query_url(layer["query_url"], {
            "objectIds": ",".join(str(value) for value in batch), "outFields": "*",
            "returnGeometry": "true", "outSR": "4326", "f": "json",
        }))
        features = page.get("features")
        if not isinstance(features, list):
            raise AcquisitionError(f"{layer['key']} page {page_number} has no feature array")
        page_ids = [feature.get("attributes", {}).get(oid_field) for feature in features if isinstance(feature, dict)]
        if set(page_ids) != set(batch) or len(page_ids) != len(batch):
            raise AcquisitionError(f"{layer['key']} page {page_number} did not return every requested object ID")
        raw_bytes = _canonical_json(page)
        raw_filename = f"{layer['key']}-page-{page_number:03}.json"
        _atomic_write(raw_dir / raw_filename, raw_bytes)
        raw_pages.append({
            "file": f"raw/{raw_filename}",
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "feature_count": len(features),
            "object_id_min": min(batch),
            "object_id_max": max(batch),
        })
        raw_features.extend(features)

    if len(raw_features) != len(object_ids):
        raise AcquisitionError(f"{layer['key']} returned {len(raw_features)} features for {len(object_ids)} selected IDs")

    features: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    excluded_outside_bbox = 0
    for feature in raw_features:
        attributes = feature.get("attributes")
        geometry = feature.get("geometry")
        if not isinstance(attributes, dict) or not isinstance(geometry, dict):
            raise AcquisitionError(f"{layer['key']} row has missing attributes or geometry")
        source_key = _stable_key(attributes, layer["key_fields"], attributes.get(oid_field))
        if source_key in seen_keys:
            raise AcquisitionError(f"{layer['key']} composite source key is not unique: {source_key}")
        seen_keys.add(source_key)
        normalized_geometry = _geojson_geometry(geometry, layer["expected_geometry"])
        if not _geometry_intersects_bbox(normalized_geometry, bbox):
            excluded_outside_bbox += 1
            continue
        properties = dict(attributes)
        properties.update({
            "source_key": source_key,
            "record_type": layer["record_type"],
            "name": str(attributes.get(layer["name_field"]) or source_key),
            "operator": attributes.get(layer["operator_field"]),
            "status": attributes.get(layer["status_field"]),
            "location_granularity": layer["location_granularity"],
        })
        features.append({
            "type": "Feature",
            "id": source_key,
            "properties": properties,
            "geometry": normalized_geometry,
        })

    collection = {"type": "FeatureCollection", "features": features}
    content = _canonical_json(collection)
    geojson_path = out_dir / f"{layer['key']}.geojson"
    _atomic_write(geojson_path, content)
    return {
        "key": layer["key"],
        "name": layer["label"],
        "source_url": layer["source_url"],
        "query_url": layer["query_url"],
        "rights_state": "documented",
        "terms_label": layer["terms_label"],
        "source_geometry_type": layer["expected_geometry"],
        "source_object_id_field": oid_field,
        "key_fields": list(layer["key_fields"]),
        "bbox_wgs84": list(bbox),
        "selected_id_count": len(object_ids),
        "fetched_feature_count": len(raw_features),
        "accepted_key_count": len(features),
        "unique_candidate_key_count": len(seen_keys),
        "rejected_feature_count": 0,
        "excluded_outside_bbox_count": excluded_outside_bbox,
        "raw_pages": raw_pages,
        "geometry_types": sorted({feature["geometry"]["type"] for feature in features}),
        "geojson_file": geojson_path.name,
        "geojson_bytes": len(content),
        "geojson_sha256": hashlib.sha256(content).hexdigest(),
    }


def _multipart(fields: dict[str, str], filename: str, content: bytes) -> tuple[bytes, str]:
    boundary = "----OpenEnergy" + uuid4().hex
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
            value.encode("utf-8"), b"\r\n",
        ])
    chunks.extend([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        b"Content-Type: application/geo+json\r\n\r\n", content, b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _upload_local(base_url: str, layer: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise AcquisitionError("imports are restricted to a local HTTP API on localhost, 127.0.0.1, or ::1")
    content = (output_dir / layer["geojson_file"]).read_bytes()
    fields = {
        "name": layer["name"],
        "source_url": layer["source_url"],
        "rights_state": layer["rights_state"],
        "terms_label": layer["terms_label"],
        "coordinate_crs": "EPSG:4326",
    }
    body, content_type = _multipart(fields, layer["geojson_file"], content)
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/v1/imports", data=body,
        headers={"Content-Type": content_type, "User-Agent": USER_AGENT}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise AcquisitionError(f"local import failed with HTTP {exc.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AcquisitionError(f"local API import failed: {exc}") from None
    if payload.get("rejected_rows") != 0 or payload.get("accepted_rows") != layer["accepted_key_count"]:
        raise AcquisitionError(f"local import did not accept every fetched row: {payload}")
    receipt = {
        "import_id": payload.get("import_id"),
        "dataset_id": payload.get("dataset_id"),
        "filename": payload.get("filename"),
        "sha256": payload.get("sha256"),
        "total_rows": payload.get("total_rows"),
        "accepted_rows": payload.get("accepted_rows"),
        "rejected_rows": payload.get("rejected_rows"),
    }
    layer["import_receipt"] = receipt
    return receipt


def _load_snapshot_layer(
    configured: dict[str, Any], recorded: dict[str, Any], output_dir: Path,
    bbox: tuple[float, float, float, float],
) -> dict[str, Any]:
    """Validate a fetched snapshot fully before sending any row to the local API."""
    for field in ("key", "source_url", "query_url", "name"):
        expected = configured["key"] if field == "key" else configured["source_url"] if field == "source_url" else configured["query_url"] if field == "query_url" else configured["label"]
        if recorded.get(field) != expected:
            raise AcquisitionError(f"snapshot metadata mismatch for {configured['key']} ({field})")
    if recorded.get("rights_state") != "documented" or not _has_source_license(str(recorded.get("terms_label", ""))):
        raise AcquisitionError(f"snapshot rights evidence is missing or changed for {configured['key']}")
    if recorded.get("bbox_wgs84") != list(bbox):
        raise AcquisitionError(f"snapshot area does not match the requested bbox for {configured['key']}")
    if recorded.get("rejected_feature_count") != 0 or recorded.get("unique_candidate_key_count") != recorded.get("fetched_feature_count"):
        raise AcquisitionError(f"snapshot row-accounting metadata is inconsistent for {configured['key']}")

    filename = recorded.get("geojson_file")
    if not isinstance(filename, str) or not filename:
        raise AcquisitionError(f"snapshot GeoJSON path is missing for {configured['key']}")
    source_path = (output_dir / filename).resolve()
    if not source_path.is_relative_to(output_dir.resolve()):
        raise AcquisitionError(f"snapshot GeoJSON path escapes the output directory for {configured['key']}")
    try:
        content = source_path.read_bytes()
    except OSError as exc:
        raise AcquisitionError(f"could not read snapshot GeoJSON for {configured['key']}: {exc}") from None
    digest = hashlib.sha256(content).hexdigest()
    if digest != recorded.get("geojson_sha256"):
        raise AcquisitionError(f"snapshot GeoJSON hash mismatch for {configured['key']}")
    try:
        collection = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AcquisitionError(f"snapshot GeoJSON is invalid for {configured['key']}: {exc}") from None
    features = collection.get("features") if isinstance(collection, dict) and collection.get("type") == "FeatureCollection" else None
    if not isinstance(features, list) or len(features) != recorded.get("accepted_key_count"):
        raise AcquisitionError(f"snapshot feature count does not match its manifest for {configured['key']}")

    expected_type = "LineString" if configured["expected_geometry"] == "esriGeometryPolyline" else "Point"
    seen_keys: set[str] = set()
    for feature in features:
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            raise AcquisitionError(f"snapshot feature is malformed for {configured['key']}")
        properties = feature["properties"]
        source_key = _stable_key(properties, configured["key_fields"], None)
        if properties.get("source_key") != source_key or source_key in seen_keys:
            raise AcquisitionError(f"snapshot source key is missing, changed, or duplicated for {configured['key']}")
        seen_keys.add(source_key)
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") not in ({expected_type, "MultiLineString"} if expected_type == "LineString" else {expected_type}):
            raise AcquisitionError(f"snapshot geometry type changed for {configured['key']}")
        if not _geometry_intersects_bbox(geometry, bbox):
            raise AcquisitionError(f"snapshot has a feature outside its exact bbox for {configured['key']}")

    return {
        **recorded,
        "name": configured["label"],
        "record_type": configured["record_type"],
        "key_fields": configured["key_fields"],
    }


def _check_loopback_api(base_url: str) -> None:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise AcquisitionError("the local import API URL must use HTTP on localhost, 127.0.0.1, or ::1")
    try:
        socket.getaddrinfo(parsed.hostname, parsed.port or 80)
    except OSError as exc:
        raise AcquisitionError(f"could not resolve local API host: {exc}") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", default=DEFAULT_BBOX, help="WGS84 west,south,east,north; defaults to a bounded Saskatchewan pilot area")
    parser.add_argument("--api", default="http://127.0.0.1:4173", help="local OpenEnergy web/API address")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT, help="snapshot cache directory (default is Git-ignored)")
    parser.add_argument("--no-import", action="store_true", help="fetch and save the snapshot without importing it")
    parser.add_argument("--import-snapshot", action="store_true", help="validate and import an already fetched, hash-recorded snapshot")
    args = parser.parse_args()

    try:
        if args.no_import and args.import_snapshot:
            raise AcquisitionError("--no-import and --import-snapshot cannot be used together")
        bbox = _parse_bbox(args.bbox)
        if not args.no_import:
            _check_loopback_api(args.api)
        out_dir = args.output_dir.expanduser().resolve()
        if not args.no_import and not out_dir.is_relative_to(ROOT):
            raise AcquisitionError("local import mode requires --output-dir inside this repository")

        if args.import_snapshot:
            if not out_dir.is_relative_to(ROOT):
                raise AcquisitionError("snapshot import requires --output-dir inside this repository")
            manifest_path = out_dir / "manifest.json"
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise AcquisitionError(f"could not read snapshot manifest: {exc}") from None
            if not isinstance(manifest, dict) or manifest.get("bbox_wgs84") != list(bbox):
                raise AcquisitionError("snapshot manifest bbox does not match the requested bbox")
            layers_by_key = {layer.get("key"): layer for layer in manifest.get("layers", []) if isinstance(layer, dict)}
            if set(layers_by_key) != {layer["key"] for layer in LAYERS}:
                raise AcquisitionError("snapshot manifest must contain exactly the configured source layers")
            validated_layers = [
                _load_snapshot_layer(configured, layers_by_key[configured["key"]], out_dir, bbox)
                for configured in LAYERS
            ]
            if sum(layer["accepted_key_count"] for layer in validated_layers) != manifest.get("total_features"):
                raise AcquisitionError("snapshot total feature count does not match its manifest")
            for layer in validated_layers:
                _upload_local(args.api, layer, out_dir)
                layers_by_key[layer["key"]].update({
                    "import_receipt": layer["import_receipt"],
                    "rights_state": layer["rights_state"],
                    "name": layer["name"],
                })
                _atomic_write(manifest_path, _canonical_json(manifest))
            manifest["local_import_api"] = args.api
            _atomic_write(manifest_path, _canonical_json(manifest))
            print(json.dumps(manifest, ensure_ascii=False, indent=2))
            return 0

        results = [_fetch_layer(layer, bbox, out_dir) for layer in LAYERS]
        prior_manifest: dict[str, Any] = {}
        try:
            prior_manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
        manifest: dict[str, Any] = {
            "product": "OpenEnergy Intelligence",
            "snapshot_retrieved_at": datetime.now(timezone.utc).isoformat(),
            "bbox_wgs84": list(bbox),
            "source_count": len(results),
            "total_features": sum(layer["accepted_key_count"] for layer in results),
            "layers": results,
        }
        if args.no_import:
            old_layers = {layer.get("key"): layer for layer in prior_manifest.get("layers", []) if isinstance(layer, dict)}
            for layer in results:
                previous = old_layers.get(layer["key"], {})
                if previous.get("geojson_sha256") == layer["geojson_sha256"] and previous.get("import_receipt"):
                    layer["import_receipt"] = previous["import_receipt"]
            if all(layer.get("import_receipt") for layer in results) and prior_manifest.get("local_import_api"):
                manifest["local_import_api"] = prior_manifest["local_import_api"]
        manifest_path = out_dir / "manifest.json"
        _atomic_write(manifest_path, _canonical_json(manifest))
        if not args.no_import:
            for layer in results:
                _upload_local(args.api, layer, out_dir)
                _atomic_write(manifest_path, _canonical_json(manifest))
            manifest["local_import_api"] = args.api
        _atomic_write(manifest_path, _canonical_json(manifest))
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0
    except AcquisitionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
