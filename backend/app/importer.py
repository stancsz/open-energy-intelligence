from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import shapefile
from pyproj import CRS, Transformer


class ImportFormatError(ValueError):
    """The upload cannot be decoded as one of the supported formats."""


class RowValidationError(ValueError):
    """A row is understood but cannot be safely normalized."""


@dataclass(frozen=True)
class ParsedAsset:
    source_key: str
    record_type: str
    name: str | None
    operator: str | None
    county: str | None
    status: str | None
    latitude: float | None
    longitude: float | None
    geometry: dict[str, Any]
    location_datum: str
    location_reliability: str | None
    location_granularity: str
    attributes: dict[str, Any]


@dataclass(frozen=True)
class InputRow:
    row_number: int
    values: dict[str, Any]
    geometry: tuple[float, float] | dict[str, Any] | None = None  # point pair or GeoJSON geometry
    geometry_crs: str | None = None


ALIASES = {
    # Prefer a source row identifier over API when one exists. Public GIS feeds
    # can contain incomplete or repeated API values for historical records.
    # Permit number stays ahead of row IDs because its sequence is part of the
    # domain key and is composed below.
    "source_key": ("source_key", "source_id", "permit_number", "permit_no", "permitnumber", "uniqueid", "uniqid", "objectid", "object_id", "id", "api", "api_no", "api_number", "apinumber"),
    "record_type": ("record_type", "asset_type", "well_type", "type"),
    "name": ("name", "asset_name", "well_name", "gis_well_number", "lease_name", "lease"),
    "operator": ("operator", "operator_name", "company", "operator_id"),
    "county": ("county", "county_name"),
    "status": ("status", "permit_status", "well_status"),
    "permit_sequence": ("permit_sequence", "sequence", "sequence_number", "seq_no", "amendment", "amendment_sequence"),
    "latitude": ("lat83", "latitude83", "latitude", "lat", "lat27"),
    "longitude": ("long83", "longitude83", "longitude", "long", "lon", "lng", "long27"),
    "location_reliability": ("reliability", "reliab", "location_reliability"),
    "location_granularity": ("location_granularity", "granularity"),
}


def _key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def _get(values: dict[str, Any], target: str) -> Any:
    indexed = {_key(k): v for k, v in values.items()}
    for alias in ALIASES[target]:
        value = indexed.get(_key(alias))
        if value not in (None, ""):
            return value
    return None


def _to_float(value: Any, label: str) -> float:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        raise RowValidationError(f"missing or invalid {label}") from None
    if not math.isfinite(number):
        raise RowValidationError(f"invalid {label}: coordinate is not finite")
    return number


def _transform(lon: float, lat: float, source_crs: str) -> tuple[float, float]:
    try:
        crs = CRS.from_user_input(source_crs)
        transformer = Transformer.from_crs(crs, CRS.from_epsg(4326), always_xy=True)
        out_lon, out_lat = transformer.transform(lon, lat, errcheck=True)
    except Exception as exc:
        raise RowValidationError(f"cannot transform coordinates from {source_crs}: {exc}") from None
    if not math.isfinite(out_lon) or not math.isfinite(out_lat) or not (-180 <= out_lon <= 180) or not (-90 <= out_lat <= 90):
        raise RowValidationError("coordinates are outside valid WGS84 bounds")
    return float(out_lon), float(out_lat)


def _position(value: Any, source_crs: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        raise RowValidationError("geometry position must contain longitude and latitude")
    lon, lat = _transform(_to_float(value[0], "longitude"), _to_float(value[1], "latitude"), source_crs)
    dimensions = [_to_float(item, "geometry dimension") for item in value[2:]]
    return [lon, lat, *dimensions]


def _line(value: Any, source_crs: str) -> list[list[float]]:
    if not isinstance(value, list) or len(value) < 2:
        raise RowValidationError("LineString must contain at least two positions")
    return [_position(position, source_crs) for position in value]


def _normalize_geometry(value: dict[str, Any], source_crs: str) -> dict[str, Any]:
    geometry_type = value.get("type")
    coordinates = value.get("coordinates")
    if geometry_type == "Point":
        return {"type": "Point", "coordinates": _position(coordinates, source_crs)}
    if geometry_type == "LineString":
        return {"type": "LineString", "coordinates": _line(coordinates, source_crs)}
    if geometry_type == "MultiLineString":
        if not isinstance(coordinates, list) or not coordinates:
            raise RowValidationError("MultiLineString must contain at least one line")
        return {"type": "MultiLineString", "coordinates": [_line(line, source_crs) for line in coordinates]}
    raise RowValidationError("supported GeoJSON geometry types: Point, LineString, MultiLineString")


def normalize_asset(row: InputRow, csv_crs: str = "EPSG:4326") -> ParsedAsset:
    values = row.values
    if isinstance(row.geometry, dict):
        crs = row.geometry_crs or "EPSG:4326"
        geometry = _normalize_geometry(row.geometry, crs)
        if geometry["type"] == "Point":
            longitude, latitude = geometry["coordinates"][:2]
        else:
            latitude = longitude = None
    elif row.geometry is not None:
        lon, lat = row.geometry
        crs = row.geometry_crs or "EPSG:4326"
        longitude, latitude = _transform(_to_float(lon, "longitude"), _to_float(lat, "latitude"), crs)
        geometry = {"type": "Point", "coordinates": [longitude, latitude]}
    else:
        lat_value, lon_value = _get(values, "latitude"), _get(values, "longitude")
        if lat_value is None or lon_value is None:
            raise RowValidationError("missing latitude/longitude or point geometry")
        lat, lon = _to_float(lat_value, "latitude"), _to_float(lon_value, "longitude")
        has_83 = _key("lat83") in {_key(k) for k in values} and _key("long83") in {_key(k) for k in values}
        crs = "EPSG:4269" if has_83 else csv_crs
        longitude, latitude = _transform(lon, lat, crs)
        geometry = {"type": "Point", "coordinates": [longitude, latitude]}

    key_value = _get(values, "source_key")
    if key_value is None and "__feature_id" in values:
        key_value = values["__feature_id"]
    permit_number_fields = {_key("permit_number"), _key("permit_no")}
    permit_number_value = next((v for k, v in values.items() if _key(k) in permit_number_fields and v not in (None, "")), None)
    has_permit_number = permit_number_value is not None
    record_type_value = _get(values, "record_type")
    if record_type_value is None and has_permit_number:
        record_type_value = "permit"
    sequence = _get(values, "permit_sequence")
    if key_value not in (None, "") and sequence not in (None, "") and (has_permit_number or str(record_type_value or "").casefold().startswith("permit")):
        key_value = f"{key_value}:{str(sequence).strip()}"
    if key_value in (None, ""):
        stable = json.dumps(values, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))
        key_value = f"derived-{hashlib.sha256(stable.encode('utf-8')).hexdigest()[:20]}-{row.row_number}"
    clean_values = {str(k): v for k, v in values.items() if not str(k).startswith("__")}
    return ParsedAsset(
        source_key=str(key_value).strip(),
        record_type=str(record_type_value or "asset").strip()[:80],
        name=_text(_get(values, "name")),
        operator=_text(_get(values, "operator")),
        county=_text(_get(values, "county")),
        status=_text(_get(values, "status")),
        latitude=latitude,
        longitude=longitude,
        geometry=geometry,
        location_datum=str(crs),
        location_reliability=_text(_get(values, "location_reliability")),
        location_granularity=str(_get(values, "location_granularity") or "record_point"),
        attributes=clean_values,
    )


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def iter_input_rows(filename: str, content: bytes, csv_crs: str = "EPSG:4326") -> Iterator[InputRow]:
    suffix = Path(filename).suffix.casefold()
    if suffix == ".csv":
        yield from _csv_rows(content)
    elif suffix in (".geojson", ".json"):
        yield from _geojson_rows(content)
    elif suffix == ".zip":
        yield from _shapefile_rows(content)
    else:
        raise ImportFormatError("supported formats: CSV, GeoJSON, zipped point Shapefile")


def _csv_rows(content: bytes) -> Iterator[InputRow]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = content.decode("cp1252")
        except UnicodeDecodeError:
            raise ImportFormatError("CSV must be UTF-8 or Windows-1252 encoded") from None
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if not reader.fieldnames:
        raise ImportFormatError("CSV has no header row")
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ImportFormatError("CSV header contains duplicate column names")
    try:
        for row_no, values in enumerate(reader, start=2):
            if None in values:
                yield InputRow(row_no, {"__parse_error": "row contains more fields than the CSV header", **{k: v for k, v in values.items() if k is not None}})
            else:
                yield InputRow(row_no, {k: v for k, v in values.items() if k is not None})
    except csv.Error as exc:
        raise ImportFormatError(f"CSV could not be parsed: {exc}") from None


def _geojson_rows(content: bytes) -> Iterator[InputRow]:
    try:
        body = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ImportFormatError(f"invalid GeoJSON: {exc}") from None
    if not isinstance(body, dict):
        raise ImportFormatError("GeoJSON root must be an object")
    if body.get("type") == "FeatureCollection":
        features = body.get("features", [])
        if not isinstance(features, list):
            raise ImportFormatError("GeoJSON FeatureCollection features must be an array")
    elif body.get("type") == "Feature":
        features = [body]
    else:
        raise ImportFormatError("GeoJSON must be a Feature or FeatureCollection")
    for number, feature in enumerate(features, start=1):
        if not isinstance(feature, dict):
            yield InputRow(number, {"__parse_error": "feature must be an object"})
            continue
        properties = feature.get("properties")
        if properties is None:
            properties = {}
        if not isinstance(properties, dict):
            yield InputRow(number, {"__parse_error": "feature properties must be an object"})
            continue
        props = dict(properties)
        if feature.get("id") is not None:
            props["__feature_id"] = feature["id"]
        geometry = feature.get("geometry") or {}
        if not isinstance(geometry, dict):
            yield InputRow(number, {**props, "__parse_error": "feature geometry must be an object or null"})
            continue
        if geometry.get("type") not in {"Point", "LineString", "MultiLineString"}:
            yield InputRow(number, {**props, "__parse_error": "supported GeoJSON geometry types: Point, LineString, MultiLineString"})
            continue
        yield InputRow(number, props, geometry, "EPSG:4326")


def _shapefile_rows(content: bytes) -> Iterator[InputRow]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile:
        raise ImportFormatError("ZIP upload could not be opened") from None
    with archive:
        names = archive.namelist()
        if sum(info.file_size for info in archive.infolist()) > 300 * 1024 * 1024:
            raise ImportFormatError("uncompressed ZIP contents exceed 300 MB")
        shapefiles = [n for n in names if Path(n).suffix.casefold() == ".shp" and "__macosx" not in n.casefold()]
        if not shapefiles:
            raise ImportFormatError("ZIP must contain at least one .shp/.shx/.dbf point layer")
        row_number = 0
        for shp_name in shapefiles:
            stem = str(Path(shp_name).with_suffix(""))
            by_suffix = {Path(n).suffix.casefold(): n for n in names if str(Path(n).with_suffix("")).casefold() == stem.casefold()}
            if not all(ext in by_suffix for ext in (".shp", ".shx", ".dbf")):
                raise ImportFormatError(f"Shapefile layer {Path(shp_name).name} is missing a .shx or .dbf companion")
            try:
                reader = shapefile.Reader(
                    shp=io.BytesIO(archive.read(by_suffix[".shp"])),
                    shx=io.BytesIO(archive.read(by_suffix[".shx"])),
                    dbf=io.BytesIO(archive.read(by_suffix[".dbf"])),
                    encoding="utf-8",
                    encodingErrors="replace",
                )
                fields = [field[0] for field in reader.fields[1:]]
                prj_name = by_suffix.get(".prj")
                prj = archive.read(prj_name).decode("utf-8", errors="replace") if prj_name else None
                crs = CRS.from_wkt(prj).to_string() if prj else None
                for shape_record in reader.iterShapeRecords():
                    row_number += 1
                    attrs = dict(zip(fields, shape_record.record))
                    shape = shape_record.shape
                    if shape.shapeType not in (shapefile.POINT, shapefile.POINTM, shapefile.POINTZ) or not shape.points:
                        yield InputRow(row_number, {**attrs, "__parse_error": "only point Shapefile records are supported"})
                        continue
                    x, y = shape.points[0][:2]
                    has_83 = _get(attrs, "latitude") is not None and _get(attrs, "longitude") is not None and any(_key(k) in ("lat83", "latitude83") for k in attrs) and any(_key(k) in ("long83", "longitude83") for k in attrs)
                    if has_83:
                        try:
                            lon = float(_get(attrs, "longitude"))
                            lat = float(_get(attrs, "latitude"))
                        except (TypeError, ValueError):
                            yield InputRow(row_number, {**attrs, "__parse_error": "NAD83 coordinate fields are blank or invalid"})
                            continue
                        geometry_crs = "EPSG:4269"
                    else:
                        lon, lat, geometry_crs = float(x), float(y), crs
                    if geometry_crs is None:
                        yield InputRow(row_number, {**attrs, "__parse_error": "layer lacks .prj and NAD83 coordinate fields"})
                    else:
                        yield InputRow(row_number, attrs, (lon, lat), geometry_crs)
            except ImportFormatError:
                raise
            except Exception as exc:
                raise ImportFormatError(f"could not read Shapefile layer {Path(shp_name).name}: {exc}") from None
