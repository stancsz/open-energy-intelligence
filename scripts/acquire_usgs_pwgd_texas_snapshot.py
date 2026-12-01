"""Acquire the Texas subset of USGS Produced Waters Geochemical Database v3.

The authoritative public USGS ArcGIS service is queried in bounded pages.
Exact responses and the derived GeoJSON/manifest stay under the ignored
data/reference/downloads/ directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "data" / "reference" / "downloads"
LAYER_URL = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Produced_Waters_V3/FeatureServer/0"
SERVICE_ITEM_URL = "https://www.arcgis.com/sharing/rest/content/items/896ad5a10de448e7a46213dc9b45fc6c?f=pjson"
SOURCE_PAGE = "https://www.usgs.gov/data/us-geological-survey-national-produced-waters-geochemical-database-ver-30-december-2023"
CATALOG_URL = "https://data.usgs.gov/datacatalog/data/USGS%3A64fa1e71d34ed30c2054ea11"
DOI_URL = "https://doi.org/10.5066/P9DSRCZJ"
RIGHTS_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
STATE = "Texas"
WHERE = "STATE='Texas'"
PAGE_SIZE = 2000
MAX_PAGE_BYTES = 20 * 1024 * 1024
MAX_OUTPUT_BYTES = 95 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (USGS PWGD v3 Texas snapshot)"


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def request_json(url: str, *, refresh: bool, cache_path: Path, params: dict[str, str] | None = None) -> tuple[dict[str, Any], bytes, str]:
    if cache_path.is_file() and not refresh:
        content = cache_path.read_bytes()
        retrieval = "used cached official USGS ArcGIS response"
    else:
        target = url
        if params:
            target += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(target, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                content = response.read(MAX_PAGE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            detail = exc.read(1000).decode("utf-8", errors="replace")
            raise RuntimeError(f"USGS ArcGIS response HTTP {exc.code}: {detail}") from None
        if len(content) > MAX_PAGE_BYTES:
            raise ValueError(f"response exceeds bounded {MAX_PAGE_BYTES}-byte page cache")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(content)
        retrieval = "downloaded official USGS ArcGIS response"
    if len(content) > MAX_PAGE_BYTES:
        raise ValueError(f"cached response exceeds {MAX_PAGE_BYTES}-byte page cache")
    payload = json.loads(content.decode("utf-8"))
    if not isinstance(payload, dict) or "error" in payload:
        raise ValueError(f"USGS ArcGIS returned an error: {payload.get('error') if isinstance(payload, dict) else type(payload).__name__}")
    return payload, content, retrieval


def numeric_count(refresh: bool) -> tuple[int, bytes, str]:
    cache = DOWNLOADS / "usgs_pwgd_v3_texas_count.json"
    payload, content, retrieval = request_json(
        LAYER_URL + "/query",
        refresh=refresh,
        cache_path=cache,
        params={"where": WHERE, "returnCountOnly": "true", "f": "json"},
    )
    count = payload.get("count")
    if not isinstance(count, int) or count <= 0:
        raise ValueError(f"USGS Texas record count is invalid: {count!r}")
    return count, content, retrieval


def source_metadata(refresh: bool) -> tuple[dict[str, Any], bytes, str]:
    cache = DOWNLOADS / "usgs_pwgd_v3_service_item.json"
    payload, content, retrieval = request_json(
        SERVICE_ITEM_URL.split("?", 1)[0],
        refresh=refresh,
        cache_path=cache,
        params={"f": "pjson"},
    )
    if payload.get("title") != "Produced Waters Geochemical Database Version 3.0":
        raise ValueError(f"unexpected ArcGIS item title: {payload.get('title')}")
    license_info = str(payload.get("licenseInfo") or "")
    required = ("free and in the public domain", "no restrictions", DOI_URL)
    if not all(term.casefold() in license_info.casefold() for term in required):
        raise ValueError("USGS service item no longer states the expected public-domain reuse terms and acknowledgment")
    return payload, content, retrieval


def page_response(offset: int, refresh: bool) -> tuple[dict[str, Any], bytes, str]:
    cache = DOWNLOADS / f"usgs_pwgd_v3_texas_offset_{offset}.geojson.json"
    params = {
        "where": WHERE,
        "outFields": "*",
        "returnGeometry": "true",
        "outSR": "4326",
        "orderByFields": "IDUSGS ASC",
        "resultOffset": str(offset),
        "resultRecordCount": str(PAGE_SIZE),
        "f": "geojson",
    }
    return request_json(LAYER_URL + "/query", refresh=refresh, cache_path=cache, params=params)


def point_positions(geometry: Any) -> tuple[float, float]:
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        raise ValueError("USGS sample is missing point geometry")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or len(coordinates) < 2:
        raise ValueError("USGS point geometry is missing coordinates")
    longitude, latitude = float(coordinates[0]), float(coordinates[1])
    if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
        raise ValueError(f"invalid WGS84 point coordinates: {longitude}, {latitude}")
    return longitude, latitude


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="refresh cached count, layer and feature responses")
    parser.add_argument("--force", action="store_true", help="replace the generated snapshot and manifest")
    args = parser.parse_args()

    output_name = "usgs_pwgd_v3_texas_samples_2026-11-30.geojson"
    output_path = DOWNLOADS / output_name
    manifest_path = output_path.with_suffix(".manifest.json")
    if not args.force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite {output_path}; pass --force to replace the generated snapshot")

    count, count_bytes, count_retrieval = numeric_count(args.refresh)
    item, item_bytes, item_retrieval = source_metadata(args.refresh)
    layer_cache = DOWNLOADS / "usgs_pwgd_v3_layer_metadata.json"
    layer, layer_bytes, layer_retrieval = request_json(
        LAYER_URL, refresh=args.refresh, cache_path=layer_cache, params={"f": "pjson"}
    )
    if layer.get("serviceItemId") != item.get("id") or layer.get("name") != "Produced Waters Geochemical Database Version 3.0":
        raise ValueError("USGS feature layer no longer matches the verified USGS service item")
    spatial_ref = layer.get("extent", {}).get("spatialReference", {})
    wkid = spatial_ref.get("latestWkid") or spatial_ref.get("wkid")
    if wkid not in (4269, 4326, 102100, 3857):
        raise ValueError(f"unexpected source spatial reference: {spatial_ref}")

    features: list[dict[str, Any]] = []
    page_manifest: list[dict[str, Any]] = []
    retrieval_labels = {count_retrieval, item_retrieval, layer_retrieval}
    expected_total = count
    for offset in range(0, expected_total, PAGE_SIZE):
        payload, content, retrieval = page_response(offset, args.refresh)
        retrieval_labels.add(retrieval)
        page_features = payload.get("features")
        if not isinstance(page_features, list):
            raise ValueError(f"USGS response at offset {offset} contains no features")
        page_crs = payload.get("crs", {}).get("properties", {}).get("name")
        if page_crs not in ("EPSG:4326", "urn:ogc:def:crs:EPSG::4326"):
            raise ValueError(f"USGS GeoJSON page at offset {offset} is not WGS84 EPSG:4326: {page_crs!r}")
        expected_page_size = min(PAGE_SIZE, expected_total - offset)
        if len(page_features) != expected_page_size:
            raise ValueError(f"USGS page at offset {offset} has {len(page_features)} rows; expected {expected_page_size}")
        page_manifest.append({
            "offset": offset,
            "response_file": f"usgs_pwgd_v3_texas_offset_{offset}.geojson.json",
            "bytes": len(content),
            "sha256": digest(content),
            "retrieval": retrieval,
        })
        features.extend(page_features)

    keys: set[str] = set()
    ids: list[float] = []
    for feature in features:
        properties = feature.get("properties")
        if not isinstance(properties, dict) or properties.get("STATE") != STATE:
            raise ValueError("USGS Texas query returned a record outside the requested state")
        source_id = properties.get("IDUSGS")
        if source_id is None:
            raise ValueError("USGS sample record is missing IDUSGS")
        key = str(source_id)
        if key in keys:
            raise ValueError(f"duplicate USGS sample identifier: {key}")
        keys.add(key)
        point_positions(feature.get("geometry"))
        ids.append(float(source_id))
    if len(features) != expected_total:
        raise ValueError(f"USGS returned {len(features)} records; count endpoint reported {expected_total}")
    if ids != sorted(ids):
        raise ValueError("USGS sample IDs are not ordered as requested")

    geojson = {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4326"}},
        "features": features,
    }
    output_bytes = json.dumps(geojson, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(output_bytes) > MAX_OUTPUT_BYTES:
        raise ValueError(f"Texas GeoJSON exceeds Registry's 100 MiB file limit safety margin: {len(output_bytes)} bytes")

    # Hash exactly the responses in the manifest, including every frozen page in offset order.
    page_bytes = [(DOWNLOADS / page["response_file"]).read_bytes() for page in page_manifest]
    source_bundle = b"\n".join([item_bytes, layer_bytes, count_bytes, *page_bytes])
    source_hashes = {
        "service_item_sha256": digest(item_bytes),
        "layer_metadata_sha256": digest(layer_bytes),
        "state_count_response_sha256": digest(count_bytes),
        "page_bundle_sha256": digest(b"\n".join(page_bytes)),
    }
    manifest = {
        "family": "usgs_produced_waters_geochemical_database_v3",
        "dataset": "USGS National Produced Waters Geochemical Database v3 Texas sample snapshot",
        "registry_name": "USGS Produced Waters Geochemical Database v3, Texas samples, 2026-11-30 snapshot",
        "publisher": "U.S. Geological Survey",
        "license": "CC0 1.0 Universal; USGS service item states public domain and no restrictions; include requested USGS acknowledgment.",
        "license_url": RIGHTS_URL,
        "attribution": "Map services and data are available from the U.S. Geological Survey National Produced Waters Geochemical Database v3.0, provided by the U.S. Geological Survey via https://doi.org/10.5066/P9DSRCZJ.",
        "source_url": SOURCE_PAGE,
        "source_page": CATALOG_URL,
        "source_api_url": LAYER_URL,
        "source_service_item_url": SERVICE_ITEM_URL,
        "source_api_query": {
            "where": WHERE,
            "outFields": "*",
            "returnGeometry": True,
            "outSR": 4326,
            "orderByFields": "IDUSGS ASC",
            "page_size": PAGE_SIZE,
            "count": expected_total,
        },
        "source_pages": page_manifest,
        "source_hashes": source_hashes,
        "source_sha256": digest(source_bundle),
        "source_bytes": sum(len(part) for part in (item_bytes, layer_bytes, count_bytes, *page_bytes)),
        "retrieval_methods_observed": sorted(retrieval_labels),
        "source_item_owner": item.get("owner"),
        "source_item_modified_utc": datetime.fromtimestamp(item["modified"] / 1000, timezone.utc).isoformat(),
        "source_spatial_reference_wkid": wkid,
        "requested_output_spatial_reference": 4326,
        "data_period_end_year": 2022,
        "data_release": "December 2023, version 3.0",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scope": "All sample points whose USGS source attribute STATE equals Texas; source sample observations are not an inventory of currently producing wells.",
        "record_count": len(features),
        "fields": sorted(features[0]["properties"].keys()) if features else [],
        "source_key_basis": "USGS IDUSGS persistent sample identifier; source geometry requested in WGS84 EPSG:4326 and original source fields retained.",
        "output_file": f"downloads/{output_name}",
        "output_sha256": digest(output_bytes),
        "output_bytes": len(output_bytes),
        "registry_import": {
            "entity_type": "produced_water_geochemistry_sample",
            "source_key_field": "IDUSGS",
            "name_field": "FORMSIMPLE",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            "This is a Texas state-filtered sample of the USGS version 3.0 compilation, not a census of Texas wells, production, water volumes or active operators.",
            "The source compilation includes heterogeneous samples, publication vintages, coordinate accuracy, original sources and detection limits; inspect per-record provenance and censoring/value qualifiers before comparing analytes.",
            "Measured chemistry and cited locations do not prove a commercial lithium resource, recoverable volume, water ownership, disposal capacity, title or regulatory compliance.",
            "Sample data end in 2022. The ArcGIS service reports a public-domain/no-restriction use statement and asks users to include the USGS acknowledgment; the DOI release marks the work CC0 1.0.",
            "Coordinates are source sample locations transformed/requested as EPSG:4326 for GeoJSON display, not legal boundaries or survey-grade locations.",
            "The service can change. Re-run with --refresh to freeze a new response vintage; use --force only when intentionally replacing the same snapshot filename.",
        ],
    }
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output_bytes)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"source={LAYER_URL} state={STATE} count={expected_total} source_bytes={manifest['source_bytes']} source_sha256={manifest['source_sha256']}")
    print(f"output={output_path.relative_to(ROOT)} rows={len(features)} bytes={len(output_bytes)} sha256={manifest['output_sha256']}")
    print(f"fields={len(manifest['fields'])} wkid={wkid} unique_IDUSGS={len(keys)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
