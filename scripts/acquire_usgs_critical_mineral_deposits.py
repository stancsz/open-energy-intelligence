"""Acquire the current USGS critical-mineral deposits layer from its service.

The release is marked CC0 1.0. Exact service metadata, count, and paged JSON
responses plus the normalized GeoJSON/manifest stay in ignored downloads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
SOURCE_PAGE = "https://www.usgs.gov/data/critical-mineral-deposits-united-states-ver-30-september-2026"
SOURCE_NEWS = "https://www.usgs.gov/news/national-news-release/usgs-updates-us-critical-mineral-deposits"
SERVICE_URL = "https://energy.usgs.gov/arcgis/rest/services/Hosted/Critical_mineral_deposits_of_the_United_States/FeatureServer"
LAYER_ID = 0
ITEM_ID = "4da3689850f648129531b01c497d6da6"
OUTPUT_NAME = "usgs_critical_mineral_deposits_v3_2026.geojson"
PAGE_SIZE = 1000
MAX_RESPONSE_BYTES = 30 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (USGS critical mineral deposits)"


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def fetch(url: str, cache: Path, refresh: bool) -> tuple[bytes, str]:
    if cache.is_file() and not refresh:
        content = cache.read_bytes()
        retrieval = "used cached official USGS ArcGIS response"
    else:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=90) as response:
            content = response.read(MAX_RESPONSE_BYTES + 1)
        if not content or len(content) > MAX_RESPONSE_BYTES:
            raise ValueError(f"USGS response has invalid size: {len(content)} bytes")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(content)
        retrieval = "downloaded official USGS ArcGIS response"
    if not content or len(content) > MAX_RESPONSE_BYTES:
        raise ValueError(f"cached USGS response has invalid size: {len(content)} bytes")
    return content, retrieval


def request_url(path: str, params: dict[str, Any]) -> str:
    return path + "?" + urllib.parse.urlencode(params)


def parse_json(content: bytes, description: str) -> dict[str, Any]:
    try:
        document = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid JSON for {description}: {exc}") from None
    if not isinstance(document, dict):
        raise ValueError(f"USGS {description} response must be a JSON object")
    if document.get("error"):
        raise ValueError(f"USGS {description} API error: {document['error']}")
    return document


def acquire(*, refresh: bool) -> tuple[bytes, dict[str, Any], list[dict[str, Any]], list[tuple[str, bytes, str]]]:
    layer_url = f"{SERVICE_URL}/{LAYER_ID}"
    metadata_path = DOWNLOADS / "usgs_critical_mineral_deposits_v3_layer_metadata.json"
    count_path = DOWNLOADS / "usgs_critical_mineral_deposits_v3_count.json"
    metadata_bytes, _ = fetch(request_url(layer_url, {"f": "json"}), metadata_path, refresh)
    metadata = parse_json(metadata_bytes, "layer metadata")
    if metadata.get("name") != "Critical mineral deposits of the United States":
        raise ValueError(f"unexpected USGS layer name: {metadata.get('name')!r}")
    if metadata.get("objectIdField") != "fid":
        raise ValueError(f"expected fid source key, got {metadata.get('objectIdField')!r}")
    properties = {field.get("name") for field in metadata.get("fields", [])}
    expected = {"fid", "deposit_na", "state", "critmin", "rank", "references_", "resources1", "lat_wgs84", "long_wgs84"}
    if not expected.issubset(properties):
        raise ValueError(f"USGS layer schema changed; missing {sorted(expected - properties)}")

    query_url = f"{layer_url}/query"
    count_params = {"where": "1=1", "returnCountOnly": "true", "f": "json"}
    count_bytes, _ = fetch(request_url(query_url, count_params), count_path, refresh)
    count_document = parse_json(count_bytes, "feature count")
    expected_count = count_document.get("count")
    if not isinstance(expected_count, int) or expected_count <= 0:
        raise ValueError(f"invalid USGS feature count: {expected_count!r}")
    if expected_count != 1271:
        raise ValueError(f"release count changed from the documented v3 total: expected 1271, got {expected_count}")

    pages: list[tuple[str, bytes, str]] = []
    features: list[dict[str, Any]] = []
    for offset in range(0, expected_count, PAGE_SIZE):
        page_params = {
            "where": "1=1",
            "outFields": "*",
            "orderByFields": "fid ASC",
            "resultOffset": offset,
            "resultRecordCount": PAGE_SIZE,
            "outSR": 4326,
            "returnGeometry": "true",
            "f": "json",
        }
        page_name = f"usgs_critical_mineral_deposits_v3_page_{offset:06d}.json"
        page_path = DOWNLOADS / page_name
        page_bytes, _ = fetch(request_url(query_url, page_params), page_path, refresh)
        document = parse_json(page_bytes, f"page at offset {offset}")
        page_features = document.get("features")
        if not isinstance(page_features, list) or not page_features:
            raise ValueError(f"empty or invalid USGS page at offset {offset}")
        if document.get("spatialReference", {}).get("wkid") != 4326 and document.get("spatialReference", {}).get("latestWkid") != 4326:
            raise ValueError("USGS query did not return the requested WGS84 spatial reference")
        if len(page_features) > PAGE_SIZE:
            raise ValueError(f"USGS page exceeds requested row limit at offset {offset}")
        pages.append((page_name, page_bytes, digest(page_bytes)))
        features.extend(page_features)

    if len(features) != expected_count:
        raise ValueError(f"USGS query returned {len(features)} features, expected {expected_count}")

    seen: set[str] = set()
    output_features: list[dict[str, Any]] = []
    for feature in features:
        attrs = feature.get("attributes")
        geometry = feature.get("geometry")
        if not isinstance(attrs, dict) or not isinstance(geometry, dict):
            raise ValueError("USGS feature is missing attributes or point geometry")
        source_key = str(attrs.get("fid") or "").strip()
        if not source_key or source_key in seen:
            raise ValueError(f"missing or duplicate USGS fid: {source_key!r}")
        seen.add(source_key)
        x, y = geometry.get("x"), geometry.get("y")
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            raise ValueError(f"USGS feature {source_key} has invalid point geometry")
        output_features.append({
            "type": "Feature",
            "id": source_key,
            "geometry": {"type": "Point", "coordinates": [x, y]},
            "properties": attrs,
        })

    document = {"type": "FeatureCollection", "features": output_features}
    output = (json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    return output, metadata, pages, [(metadata_path.name, metadata_bytes, digest(metadata_bytes)), (count_path.name, count_bytes, digest(count_bytes))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="fetch source metadata/count/pages again")
    parser.add_argument("--force", action="store_true", help="replace generated GeoJSON and manifest")
    args = parser.parse_args()

    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the reference-cache boundary check")
    output, metadata, pages, metadata_and_count = acquire(refresh=args.refresh)
    output_path = DOWNLOADS / OUTPUT_NAME
    manifest_path = output_path.with_suffix(".manifest.json")
    if not args.force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite existing output; pass --force")

    all_responses = [*metadata_and_count, *pages]
    manifest = {
        "family": "usgs_critical_mineral_deposits",
        "dataset": "USGS Critical Mineral Deposits of the United States v3, 2026 layer snapshot",
        "registry_name": "USGS Critical Mineral Deposits v3, 2026",
        "publisher": "U.S. Geological Survey",
        "license": "CC0 1.0 Universal, as marked on the USGS data release.",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "attribution": "Source: Hammarstrom, Woodruff, Dicken, and Zach, USGS data release, https://doi.org/10.5066/P9K1HBNT.",
        "source_url": SOURCE_PAGE,
        "source_page": SOURCE_PAGE,
        "source_file_url": SERVICE_URL,
        "source_api_url": f"{SERVICE_URL}/{LAYER_ID}",
        "service_item_id": ITEM_ID,
        "service_layer_name": metadata.get("name"),
        "source_copyright_text": metadata.get("copyrightText"),
        "source_metadata_sha256": metadata_and_count[0][2],
        "source_count_response_sha256": metadata_and_count[1][2],
        "source_query_responses": [
            {"file": name, "sha256": file_sha, "bytes": len(content)}
            for name, content, file_sha in all_responses
        ],
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_version": "3.0, September 2026",
        "source_count": len(json.loads(output)["features"]),
        "source_fields": [field.get("name") for field in metadata.get("fields", []) if field.get("name") != "fid"],
        "source_key_basis": "USGS ArcGIS source object ID field fid, unique within the complete v3 service layer.",
        "coordinate_reference_system": "EPSG:4326; requested from the official ArcGIS FeatureServer.",
        "scope": "All features from the official national USGS v3 critical-mineral-deposits layer, including point geometry and all published attributes.",
        "record_count": len(json.loads(output)["features"]),
        "output_file": f"downloads/{OUTPUT_NAME}",
        "output_sha256": digest(output),
        "output_bytes": len(output),
        "registry_import": {
            "entity_type": "critical_mineral_deposit",
            "source_key_field": "fid",
            "name_field": "deposit_na",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            "This is a USGS compilation of documented deposits, mines, and resource occurrences with published classification and cited production/resource information; a point is not a parcel boundary, exploration target, independent assay, reserve certification or development permit.",
            "Resource, reserve, production, status and rank fields summarize sources cited by USGS. Review the included source references, links, release date and definitions before investment, land or permitting decisions.",
            "Absence from this national compilation does not establish absence of a mineral occurrence or resource.",
        ],
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)
    manifest_path.write_bytes(manifest_bytes)

    tracked_bytes = sum(
        path.stat().st_size for path in REFERENCE.rglob("*")
        if path.is_file() and DOWNLOADS.resolve() not in path.resolve().parents
    )
    if tracked_bytes > 50 * 1024 * 1024:
        raise RuntimeError(f"tracked reference data exceed the 50 MiB cap: {tracked_bytes} bytes")
    print(f"output={output_path.relative_to(ROOT).as_posix()} rows={manifest['record_count']} bytes={len(output)} sha256={digest(output)}")
    print(f"layer={metadata.get('name')} item={ITEM_ID} source_responses={len(all_responses)}")
    print(f"tracked_reference_bytes={tracked_bytes}/{50 * 1024 * 1024}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
