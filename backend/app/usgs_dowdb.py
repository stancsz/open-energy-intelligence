"""Fetch small, source-traceable snapshots from the USGS DOWDB API.

This adapter is for a separately scoped documented-orphan-well workflow. It
does not fetch vendor data and does not satisfy the Texas RRC pilot gate.
Snapshots and manifests are written outside the repository by default.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode
from urllib.request import Request, urlopen


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
TRACKED_PUBLIC_DATA_DIR = (REPOSITORY_ROOT / "data" / "reference" / "public_snapshots").resolve()
API_ENDPOINT = "https://energy.usgs.gov/api/dowdb/v1/wells"
DATA_RELEASE_URL = "https://www.usgs.gov/data/united-states-documented-orphaned-well-database-2026"
API_DOCUMENTATION_URL = "https://energy.usgs.gov/dowdb/api-doc/"
RIGHTS_LABEL = "CC0 1.0 Universal (USGS DOWDB 2026)"
MAX_BBOX_WIDTH_DEGREES = 0.1
MAX_BBOX_HEIGHT_DEGREES = 0.1
MAX_RECORDS = 1000
MAX_PAGE_SIZE = 250
MAX_PAGE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024
SOURCE_FIELDS = (
    "record_key",
    "primary_identifier_type",
    "primary_identifier",
    "secondary_identifier",
    "state",
    "county",
    "well_name",
    "well_number",
    "type",
    "status",
    "latitude",
    "longitude",
    "source",
    "data_file_date",
    "surface_owner_fed_dept",
    "surface_fed_agency",
    "subsurface_owner_fed",
    "subsurface_fed_rights",
)
USER_AGENT = "OpenEnergyIntelligence/0.1 (bounded public USGS DOWDB query)"


def validate_bbox(bbox: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    if len(bbox) != 4 or any(not math.isfinite(value) for value in bbox):
        raise ValueError("bbox must be four finite WGS84 numbers: west,south,east,north")
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("bbox must be ordered WGS84 bounds within longitude/latitude limits")
    if east - west > MAX_BBOX_WIDTH_DEGREES or north - south > MAX_BBOX_HEIGHT_DEGREES:
        raise ValueError("bbox exceeds the 0.1 degree per side limit; use a smaller area")
    return bbox


def validate_query(
    bbox: tuple[float, float, float, float], state: str, max_records: int, page_size: int
) -> tuple[float, float, float, float]:
    bbox = validate_bbox(bbox)
    if not state.strip() or len(state.strip()) > 80:
        raise ValueError("state must be a non-empty state name no longer than 80 characters")
    if not 1 <= max_records <= MAX_RECORDS:
        raise ValueError(f"max_records must be from 1 through {MAX_RECORDS}")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f"page_size must be from 1 through {MAX_PAGE_SIZE}")
    return bbox


def build_page_url(
    bbox: tuple[float, float, float, float], state: str, offset: int, limit: int
) -> str:
    west, south, east, north = validate_bbox(bbox)
    params = [
        ("state", f"eq.{state.strip()}"),
        ("longitude", f"gte.{west:.8f}"),
        ("longitude", f"lte.{east:.8f}"),
        ("latitude", f"gte.{south:.8f}"),
        ("latitude", f"lte.{north:.8f}"),
        ("select", ",".join(SOURCE_FIELDS)),
        ("order", "record_key.asc"),
        ("limit", str(limit)),
        ("offset", str(offset)),
    ]
    return f"{API_ENDPOINT}?{urlencode(params)}"


def _fetch_page(
    bbox: tuple[float, float, float, float],
    state: str,
    offset: int,
    limit: int,
    opener: Callable[..., Any],
) -> tuple[list[dict[str, Any]], bytes, str]:
    url = build_page_url(bbox, state, offset, limit)
    request = Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    try:
        with opener(request, timeout=30) as response:
            content = response.read(MAX_PAGE_BYTES + 1)
    except Exception as exc:
        raise RuntimeError(f"USGS DOWDB API request failed: {type(exc).__name__}: {exc}") from None
    if len(content) > MAX_PAGE_BYTES:
        raise ValueError("USGS DOWDB page exceeded the 10 MB safety limit")
    try:
        payload = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"USGS DOWDB returned invalid JSON: {exc}") from None
    if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
        raise ValueError("USGS DOWDB response must be a JSON array of record objects")
    if len(payload) > limit:
        raise ValueError("USGS DOWDB returned more records than the requested page limit")
    return payload, content, url


def fetch_records(
    bbox: tuple[float, float, float, float],
    state: str,
    *,
    max_records: int = MAX_RECORDS,
    page_size: int = MAX_PAGE_SIZE,
    opener: Callable[..., Any] = urlopen,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Fetch an ordered, bounded result and retain per-page response digests."""
    bbox = validate_query(bbox, state, max_records, page_size)
    records: list[dict[str, Any]] = []
    page_manifest: list[dict[str, Any]] = []
    response_hasher = hashlib.sha256()
    total_bytes = 0
    offset = 0

    while True:
        remaining_plus_probe = max_records + 1 - len(records)
        limit = min(page_size, remaining_plus_probe)
        page, content, url = _fetch_page(bbox, state, offset, limit, opener)
        if len(records) + len(page) > max_records:
            raise ValueError(f"USGS query exceeds the {max_records}-record limit; reduce the bounding box")
        total_bytes += len(content)
        if total_bytes > MAX_TOTAL_BYTES:
            raise ValueError("USGS query exceeded the 50 MB total-response limit")

        page_hasher = hashlib.sha256(content)
        response_hasher.update(len(content).to_bytes(8, "big"))
        response_hasher.update(content)
        page_manifest.append({
            "offset": offset,
            "requested_limit": limit,
            "returned_records": len(page),
            "response_bytes": len(content),
            "response_sha256": page_hasher.hexdigest(),
            "request_url": url,
        })
        records.extend(page)
        if len(page) < limit:
            break
        offset += len(page)

    return records, page_manifest, response_hasher.hexdigest()


def records_to_geojson(records: list[dict[str, Any]]) -> tuple[bytes, int]:
    features: list[dict[str, Any]] = []
    located = 0
    for index, record in enumerate(records, start=1):
        raw = {field: record.get(field) for field in SOURCE_FIELDS}
        if raw["record_key"] in (None, ""):
            raise ValueError(f"record {index} has no USGS record_key")
        try:
            latitude = float(raw["latitude"])
            longitude = float(raw["longitude"])
        except (TypeError, ValueError):
            raise ValueError(f"record {raw['record_key']} has invalid coordinates") from None
        if not (math.isfinite(latitude) and math.isfinite(longitude) and -90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError(f"record {raw['record_key']} has coordinates outside WGS84 bounds")

        properties = {
            **raw,
            "source_key": str(raw["record_key"]),
            "record_type": "documented_orphan_well",
            "name": raw["well_name"] or raw["well_number"] or str(raw["record_key"]),
            "location_datum": "EPSG:4326",
            "location_reliability": "USGS-reported or converted; accuracy not independently verified",
            "location_granularity": "record_point",
        }
        features.append({
            "type": "Feature",
            "id": str(raw["record_key"]),
            "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
            "properties": properties,
        })
        located += 1

    collection = {"type": "FeatureCollection", "features": features}
    content = (json.dumps(collection, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")
    return content, located


def create_snapshot(
    bbox: tuple[float, float, float, float],
    state: str,
    *,
    max_records: int = MAX_RECORDS,
    page_size: int = MAX_PAGE_SIZE,
    opener: Callable[..., Any] = urlopen,
) -> tuple[bytes, dict[str, Any]]:
    bbox = validate_query(bbox, state, max_records, page_size)
    records, pages, source_digest = fetch_records(
        bbox, state, max_records=max_records, page_size=page_size, opener=opener
    )
    content, located_count = records_to_geojson(records)
    dates = sorted({str(row.get("data_file_date")) for row in records if row.get("data_file_date")})
    manifest = {
        "source_page": DATA_RELEASE_URL,
        "api_documentation": API_DOCUMENTATION_URL,
        "api_endpoint": API_ENDPOINT,
        "release_doi": "10.5066/P13FHBYG",
        "rights_state": "documented",
        "terms_label": RIGHTS_LABEL,
        "terms_note": "USGS DOWDB 2026 release metadata marks this work CC0 1.0 Universal; original row fields are retained.",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "query": {"state": state.strip(), "bbox_wgs84": list(bbox), "max_records": max_records},
        "record_count": len(records),
        "features_with_point_geometry": located_count,
        "source_data_file_dates": dates,
        "source_response_sha256": source_digest,
        "geojson_sha256": hashlib.sha256(content).hexdigest(),
        "response_pages": pages,
        "important_limit": "This documented-orphan-well population and task do not represent the Texas RRC 12+4 pilot; no distinct operator or permit field is provided by the documented API schema.",
    }
    return content, manifest


def write_snapshot(
    output_path: Path,
    content: bytes,
    manifest: dict[str, Any],
    *,
    force: bool = False,
    allow_tracked_public_data: bool = False,
) -> Path:
    output = output_path.expanduser().resolve()
    try:
        output.relative_to(REPOSITORY_ROOT)
    except ValueError:
        pass
    else:
        try:
            output.relative_to(TRACKED_PUBLIC_DATA_DIR)
        except ValueError:
            raise ValueError("Refusing to save USGS records inside the repository outside data/reference/public_snapshots") from None
        if not allow_tracked_public_data:
            raise ValueError("Tracked repository snapshots require --allow-tracked-public-data")
        if manifest.get("rights_state") != "documented" or "CC0 1.0 Universal" not in str(manifest.get("terms_label", "")):
            raise ValueError("Tracked repository snapshots require a documented CC0 1.0 Universal terms label")
    if output.suffix.casefold() not in {".geojson", ".json"}:
        raise ValueError("output must use a .geojson or .json extension")
    manifest_path = output.with_suffix(".manifest.json")
    if not force and (output.exists() or manifest_path.exists()):
        raise FileExistsError("output or manifest already exists; choose another path or pass --force")

    output.parent.mkdir(parents=True, exist_ok=True)
    manifest_content = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    temp_geojson: Path | None = None
    temp_manifest: Path | None = None
    try:
        for destination, payload in ((output, content), (manifest_path, manifest_content)):
            temp_path = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
            temp_path.write_bytes(payload)
            if destination == output:
                temp_geojson = temp_path
            else:
                temp_manifest = temp_path
        os.replace(temp_geojson, output)
        os.replace(temp_manifest, manifest_path)
    except Exception:
        for temp_path in (temp_geojson, temp_manifest):
            if temp_path and temp_path.exists():
                temp_path.unlink()
        raise
    return manifest_path


def _parse_bbox(value: str) -> tuple[float, float, float, float]:
    try:
        parts = tuple(float(part.strip()) for part in value.split(","))
    except ValueError:
        raise ValueError("bbox must be west,south,east,north") from None
    if len(parts) != 4:
        raise ValueError("bbox must be west,south,east,north")
    return validate_bbox(parts)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch a bounded USGS DOWDB orphan-well snapshot as GeoJSON.")
    parser.add_argument("--state", required=True, help="State name exactly as used by DOWDB, such as Texas")
    parser.add_argument("--bbox", required=True, help="WGS84 west,south,east,north; maximum 0.1 degree per side")
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="GeoJSON output path outside this repository unless tracked public data is explicitly allowed",
    )
    parser.add_argument("--max-records", type=int, default=MAX_RECORDS, help=f"record cap (1-{MAX_RECORDS}; default {MAX_RECORDS})")
    parser.add_argument("--page-size", type=int, default=MAX_PAGE_SIZE, help=f"page size (1-{MAX_PAGE_SIZE}; default {MAX_PAGE_SIZE})")
    parser.add_argument(
        "--allow-tracked-public-data",
        action="store_true",
        help="allow a CC0 snapshot only under data/reference/public_snapshots/",
    )
    parser.add_argument("--force", action="store_true", help="replace an existing GeoJSON and manifest")
    args = parser.parse_args(argv)
    try:
        args.bbox = _parse_bbox(args.bbox)
        validate_query(args.bbox, args.state, args.max_records, args.page_size)
    except ValueError as exc:
        parser.error(str(exc))
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        content, manifest = create_snapshot(
            args.bbox, args.state, max_records=args.max_records, page_size=args.page_size
        )
        manifest_path = write_snapshot(
            args.output,
            content,
            manifest,
            force=args.force,
            allow_tracked_public_data=args.allow_tracked_public_data,
        )
    except Exception as exc:
        print(f"USGS DOWDB snapshot failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"geojson": str(args.output.expanduser().resolve()), "manifest": str(manifest_path), **manifest}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
