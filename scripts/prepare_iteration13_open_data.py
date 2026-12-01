from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import math
import zipfile
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import openpyxl
import shapefile
import xlrd
from pyproj import CRS, Transformer


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "reference" / "downloads" / "iteration13"
SOURCES = CACHE / "sources"
OUTPUTS = CACHE / "generated"
SOURCE_MANIFEST = CACHE / "iteration13-source-manifest.json"
INSPECTION = CACHE / "iteration13-source-inspection.json"
GATES = CACHE / "iteration13-output-gates.csv"
MAX_CACHE_BYTES = 20 * 1024 * 1024

USGS_RELEASE = "https://www.usgs.gov/data/usgs-national-and-global-oil-and-gas-assessment-project-permian-basin-province-texas-and-new"
USGS_ITEM = "https://www.sciencebase.gov/catalog/item/694ab444d4be023a64292c12"
USGS_LICENSE = "USGS CC0 1.0 for this data release; attribute USGS and the DOI."
EIA_GROSS_URL = "https://www.eia.gov/dnav/ng/ng_prod_sum_a_EPG0_FGW_mmcf_m.htm"
EIA_GROSS_FILE_URL = "https://www.eia.gov/dnav/ng/xls/NG_PROD_SUM_A_EPG0_FGW_MMCF_M.xls"
EIA_CAPACITY_URL = "https://www.eia.gov/naturalgas/data.php"
EIA_CAPACITY_FILE_URL = "https://www.eia.gov/naturalgas/pipelines/EIA-StatetoStateCapacity_Jan2026.xlsx"
EIA_LICENSE = "EIA public information product; acknowledge source and retrieval date; omit separately protected material and logos."
CER_CATALOG = "https://open.canada.ca/data/en/dataset/dc343c43-a592-4a27-8ee7-c77df56afb34"
CER_LICENSE = "Open Government Licence - Canada; attribute Canada Energy Regulator and identify the source dataset."
CER_FINANCIAL_CATALOG = "https://open.canada.ca/data/en/dataset/85eaed08-de08-41f5-ac2b-16a046b7158e"
CER_FINANCIAL_FILE_URL = "https://www.cer-rec.gc.ca/open/energy/pipeline-financials.csv"
STATCAN_CATALOG = "https://open.canada.ca/data/en/dataset/88ccb957-f9a5-4865-8d81-c07ecbd6d0be"
STATCAN_FILE_URL = "https://www150.statcan.gc.ca/n1/tbl/csv/25100086-eng.zip"
STATCAN_LICENSE = "Open Government Licence - Canada; attribute Statistics Canada and identify Table 25-10-0086-01."
AS_OF_GROSS = "2026-08-15"
AS_OF_CAPACITY = "2025-12-31"
AS_OF_CER = "2026-09-30"

USGS_TABLES = [
    ("Tbl_AllocEcoSystems.csv", "AssessmentUnitNumber", "AssessmentUnitNumber", "usgs_assessment_allocation"),
    ("Tbl_AllocFederalLands.csv", "AssessmentUnitNumber", "AssessmentUnitNumber", "usgs_assessment_allocation"),
    ("Tbl_AllocLandEntities.csv", "AssessmentUnitNumber", "AssessmentUnitNumber", "usgs_assessment_allocation"),
    ("Tbl_AllocProvinces.csv", "AssessmentUnitNumber", "AssessmentUnitNumber", "usgs_assessment_allocation"),
    ("Tbl_AllocStates.csv", "AssessmentUnitNumber", "AssessmentUnitNumber", "usgs_assessment_allocation"),
    ("Tbl_ConvContInput.csv", "AssessmentUnitNumber", "AssessmentUnitName", "usgs_assessment_input"),
    ("Tbl_FS_Continuous_Input.csv", "AssessmentUnitNumber", "AssessmentUnitName", "usgs_assessment_input"),
    ("Tbl_FS_Conventional_Input.csv", "AssessmentUnitNumber", "AssessmentUnitName", "usgs_assessment_input"),
    ("Tbl_FS_Results.csv", "ASSESSAREACODE", "ASSESSAREANAME", "usgs_assessment_result"),
]
CER_SOURCES = [
    ("cer_foothills_throughput_capacity.csv", "Foothills", "foothills"),
    ("cer_alliance_throughput_capacity.csv", "Alliance", "alliance"),
    ("cer_tqm_throughput_capacity.csv", "Trans Quebec & Maritimes (TQM)", "tqm"),
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_bytes(filename: str) -> bytes:
    raw_path = SOURCES / filename
    if raw_path.exists():
        return raw_path.read_bytes()
    gzip_path = raw_path.with_suffix(raw_path.suffix + ".gz")
    if gzip_path.exists():
        with gzip.open(gzip_path, "rb") as stream:
            return stream.read()
    raise FileNotFoundError(raw_path)


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> tuple[int, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    payload = path.read_bytes()
    return len(payload), sha256(payload)


def as_source_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return repr(value)
    return str(value)


def excel_column(index_1based: int) -> str:
    label = ""
    while index_1based:
        index_1based, remainder = divmod(index_1based - 1, 26)
        label = chr(65 + remainder) + label
    return label


def source_file_record(path: Path, *, url: str, publisher: str, terms: str, role: str, raw_bytes: bytes | None = None) -> dict[str, Any]:
    stored = path.read_bytes()
    logical = raw_bytes if raw_bytes is not None else stored
    return {
        "path": path.relative_to(CACHE).as_posix(),
        "role": role,
        "publisher": publisher,
        "source_url": url,
        "direct_file_url": url,
        "reuse_terms": terms,
        "logical_source_bytes": len(logical),
        "logical_source_sha256": sha256(logical),
        "cache_bytes": len(stored),
        "cache_sha256": sha256(stored),
        "cache_encoding": "gzip" if path.name.endswith(".gz") else "identity",
    }


def orient_ring(ring: list[list[float]], *, ccw: bool) -> list[list[float]]:
    area_twice = 0.0
    for a, b in zip(ring, ring[1:]):
        area_twice += a[0] * b[1] - b[0] * a[1]
    if (area_twice > 0) != ccw:
        return list(reversed(ring))
    return ring


def transform_geometry(geometry: dict[str, Any], transformer: Transformer) -> dict[str, Any]:
    kind = geometry["type"]

    def point(coord: Any) -> list[float]:
        if not isinstance(coord, (list, tuple)) or len(coord) < 2:
            raise ValueError("USGS shapefile contains a malformed coordinate")
        lon, lat = transformer.transform(float(coord[0]), float(coord[1]), errcheck=True)
        if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("transformed USGS coordinate is outside WGS84 bounds")
        return [lon, lat]

    if kind == "Polygon":
        rings = [[point(position) for position in ring] for ring in geometry["coordinates"]]
        for ring in rings:
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("USGS polygon ring is not closed or has fewer than four positions")
        rings = [orient_ring(ring, ccw=(index == 0)) for index, ring in enumerate(rings)]
        return {"type": "Polygon", "coordinates": rings}
    if kind == "MultiPolygon":
        polygons = []
        for polygon in geometry["coordinates"]:
            rings = [[point(position) for position in ring] for ring in polygon]
            for ring in rings:
                if len(ring) < 4 or ring[0] != ring[-1]:
                    raise ValueError("USGS multipolygon ring is not closed or has fewer than four positions")
            polygons.append([orient_ring(ring, ccw=(index == 0)) for index, ring in enumerate(rings)])
        return {"type": "MultiPolygon", "coordinates": polygons}
    raise ValueError(f"unexpected USGS geometry type {kind!r}")


def prepare_usgs() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    outputs: list[dict[str, Any]] = []
    table_inspections = []
    listing = json.loads((SOURCES / "usgs_permian_2026_sciencebase_file_listing.json").read_text(encoding="utf-8-sig"))
    attachments = {item["name"]: item["download_url"] for item in listing["attached_files"]}
    for filename, key_field, name_field, entity_type in USGS_TABLES:
        path = SOURCES / filename
        data = source_bytes(filename)
        text = data.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text, newline=""))
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{filename}: missing or duplicate source headers")
        if key_field not in reader.fieldnames:
            raise ValueError(f"{filename}: key field {key_field!r} is absent")
        source_rows: list[dict[str, str]] = []
        key_values: list[str] = []
        for source_row, row in enumerate(reader, 2):
            if None in row:
                raise ValueError(f"{filename}: row {source_row} has excess columns")
            if any(value is None for value in row.values()):
                raise ValueError(f"{filename}: row {source_row} has missing trailing columns")
            key = row.get(key_field, "").strip()
            if not key:
                raise ValueError(f"{filename}: row {source_row} has a blank {key_field}")
            key_values.append(key)
            source_rows.append({**row, "source_file_row": str(source_row), "source_key": key})
        if not source_rows or len(set(key_values)) != len(key_values):
            raise ValueError(f"{filename}: source key is empty or duplicated")
        output_path = OUTPUTS / "usgs" / f"{Path(filename).stem.lower()}_registry.csv"
        fields = ["source_key", "source_file_row", *reader.fieldnames]
        out_bytes, out_hash = write_csv(output_path, source_rows, fields)
        direct_file_url = attachments[filename]
        entry = {
            "dataset_name": f"USGS Permian Woodford-Barnett 2025 — {Path(filename).stem}",
            "entity_type": entity_type,
            "name_field": name_field,
            "source_file": filename,
            "source_cache_path": path.relative_to(CACHE).as_posix(),
            "source_url": USGS_ITEM,
            "direct_file_url": direct_file_url,
            "publisher": "U.S. Geological Survey",
            "rights": USGS_LICENSE,
            "data_as_of": "2025 assessment; release published 2026-01-14",
            "grain": "one source table row per assessment unit",
            "native_key_fields": [key_field],
            "registry_source_key": "source_key",
            "source_rows": len(source_rows),
            "unique_native_keys": len(set(key_values)),
            "output_file": output_path.relative_to(CACHE).as_posix(),
            "output_rows": len(source_rows),
            "output_bytes": out_bytes,
            "output_sha256": out_hash,
            "limitations": "Assessment inputs/allocations only; not proved reserves, production, ownership, or lease economics.",
        }
        outputs.append(entry)
        table_inspections.append({"file": filename, "rows": len(source_rows), "columns": len(reader.fieldnames), "key_field": key_field, "unique_keys": len(set(key_values)), "headers": reader.fieldnames})

    with TemporaryDirectory(prefix="openenergy-iter13-usgs-") as temporary_directory:
        with zipfile.ZipFile(SOURCES / "WoodfordBarnettAUs.zip") as archive:
            archive.extractall(temporary_directory)
        base = Path(temporary_directory) / "WoodfordBarnettAUs"
        geometry_output, geometry_stats = _prepare_usgs_geometry(base, attachments["WoodfordBarnettAUs.zip"])
    outputs.append(geometry_output)
    return outputs, {"tables": table_inspections, "geometry": geometry_stats}


def _prepare_usgs_geometry(base: Path, direct_file_url: str) -> tuple[dict[str, Any], dict[str, Any]]:
    reader = shapefile.Reader(str(base), encoding="utf-8")
    source_fields = [field[0] for field in reader.fields[1:]]
    source_crs = CRS.from_wkt((base.with_suffix(".prj")).read_text(encoding="ascii"))
    if source_crs.to_epsg() != 4269:
        raise ValueError(f"unexpected USGS source EPSG {source_crs.to_epsg()}")
    transformer = Transformer.from_crs(source_crs, CRS.from_epsg(4326), always_xy=True)
    features = []
    keys = []
    z_values: list[float] = []
    for feature_number, item in enumerate(reader.iterShapeRecords(), 1):
        props = dict(zip(source_fields, list(item.record)))
        key = str(props.get("ASSESSCODE", "")).strip()
        if not key:
            raise ValueError(f"USGS feature {feature_number} has no ASSESSCODE")
        keys.append(key)
        shape = item.shape
        z_values.extend(float(z) for z in (shape.z or []))
        geometry = transform_geometry(shape.__geo_interface__, transformer)
        features.append({
            "type": "Feature",
            "id": key,
            "properties": {"source_key": key, "source_feature_number": feature_number, **props},
            "geometry": geometry,
        })
    if len(features) != 9 or len(set(keys)) != len(keys):
        raise ValueError(f"USGS assessment-unit geometry count/key mismatch: features={len(features)} keys={len(set(keys))}")
    output_path = OUTPUTS / "usgs" / "usgs_permian_2026_assessment_units_epsg4326.geojson"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    geojson = {"type": "FeatureCollection", "features": features}
    out_bytes_raw = (json.dumps(geojson, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    output_path.write_bytes(out_bytes_raw)
    output_info = {
        "dataset_name": "USGS Permian Woodford-Barnett 2025 assessment units",
        "entity_type": "usgs_assessment_unit",
        "name_field": "ASSESSNAME",
        "source_file": "WoodfordBarnettAUs.zip",
        "source_cache_path": (SOURCES / "WoodfordBarnettAUs.zip").relative_to(CACHE).as_posix(),
        "source_url": USGS_ITEM,
        "direct_file_url": direct_file_url,
        "publisher": "U.S. Geological Survey",
        "rights": USGS_LICENSE,
        "data_as_of": "2025 assessment; release published 2026-01-14",
        "grain": "one polygon feature per USGS assessment unit",
        "native_key_fields": ["ASSESSCODE"],
        "registry_source_key": "source_key",
        "source_rows": len(features),
        "unique_native_keys": len(set(keys)),
        "source_crs": f"EPSG:{source_crs.to_epsg()}",
        "output_crs": "EPSG:4326, RFC 7946 GeoJSON; source Z values are all 0 and omitted from 2D GeoJSON",
        "transformer": transformer.description,
        "z_range": [min(z_values), max(z_values)] if z_values else None,
        "output_file": output_path.relative_to(CACHE).as_posix(),
        "output_rows": len(features),
        "output_bytes": len(out_bytes_raw),
        "output_sha256": sha256(out_bytes_raw),
        "limitations": "Assessment-unit geometry is not a lease, well, producing asset, ownership boundary, or reserve map.",
    }
    return output_info, {"features": len(features), "fields": source_fields, "crs": f"EPSG:{source_crs.to_epsg()}", "output_crs": "EPSG:4326", "transformer": transformer.description, "source_z_range": [min(z_values), max(z_values)] if z_values else None, "unique_assesscode": len(set(keys))}


def prepare_eia_gross() -> tuple[dict[str, Any], dict[str, Any]]:
    filename = "eia_natural_gas_gross_withdrawals_monthly.xls"
    raw = source_bytes(filename)
    book = xlrd.open_workbook(file_contents=raw, on_demand=False)
    output_rows: list[dict[str, Any]] = []
    sheet_stats = []
    series_keys: set[tuple[str, str]] = set()
    date_range: list[date] = []
    duplicate_keys = 0
    seen: set[str] = set()
    missing_cells = 0
    valued_cells = 0
    output_fields = ["source_key", "period_date", "series_source_key", "series_label", "source_sheet", "source_cell", "value_raw", "value_unit", "observation_state"]
    for sheet_name in ("Data 1", "Data 2"):
        sheet = book.sheet_by_name(sheet_name)
        source_keys = [as_source_text(value).strip() for value in sheet.row_values(1)[1:]]
        labels = [as_source_text(value).strip() for value in sheet.row_values(2)[1:]]
        if not source_keys or len(source_keys) != len(labels) or any(not value for value in source_keys):
            raise ValueError(f"EIA gross withdrawals {sheet_name}: missing source series key or label")
        if len(set(source_keys)) != len(source_keys):
            raise ValueError(f"EIA gross withdrawals {sheet_name}: duplicate source series keys")
        series_keys.update((sheet_name, value) for value in source_keys)
        seen_dates: set[str] = set()
        sheet_blank = 0
        sheet_values = 0
        first_date = None
        last_date = None
        for row_index in range(3, sheet.nrows):
            serial = sheet.cell_value(row_index, 0)
            if serial in ("", None):
                continue
            d = xlrd.xldate_as_datetime(serial, book.datemode).date()
            if d.day != 15:
                raise ValueError(f"EIA gross withdrawals {sheet_name}: unexpected monthly date marker {d} at row {row_index + 1}; expected day 15")
            period = d.isoformat()
            if period in seen_dates:
                raise ValueError(f"EIA gross withdrawals {sheet_name}: duplicate month {period}")
            seen_dates.add(period)
            date_range.append(d)
            first_date = first_date or period
            last_date = period
            for offset, (series_key, label) in enumerate(zip(source_keys, labels), 1):
                value = sheet.cell_value(row_index, offset)
                value_raw = as_source_text(value)
                state = "blank" if value in ("", None) else ("reported_zero" if isinstance(value, (int, float)) and value == 0 else "reported_value")
                if state == "blank":
                    missing_cells += 1
                    sheet_blank += 1
                else:
                    valued_cells += 1
                    sheet_values += 1
                source_row = row_index + 1
                cell = f"{excel_column(offset + 1)}{source_row}"
                key = f"{sheet_name.replace(' ', '')}:{series_key}:{period}"
                if key in seen:
                    duplicate_keys += 1
                seen.add(key)
                unit = label[label.rfind("(") + 1:label.rfind(")")] if "(" in label and ")" in label else ""
                output_rows.append({
                    "source_key": key,
                    "period_date": period,
                    "series_source_key": series_key,
                    "series_label": label,
                    "source_sheet": sheet_name,
                    "source_cell": cell,
                    "value_raw": value_raw,
                    "value_unit": unit,
                    "observation_state": state,
                })
        sheet_stats.append({"sheet": sheet_name, "row_count": len(seen_dates), "series_count": len(source_keys), "observation_cells": len(seen_dates) * len(source_keys), "reported_values": sheet_values, "blank_cells": sheet_blank, "date_min": first_date, "date_max": last_date})
    if duplicate_keys or len(seen) != len(output_rows):
        raise ValueError("EIA gross withdrawal output keys are not unique")
    output_path = OUTPUTS / "eia" / "eia_gross_withdrawals_monthly_registry.csv"
    out_bytes, out_hash = write_csv(output_path, output_rows, output_fields)
    output = {
        "dataset_name": "EIA Natural Gas Gross Withdrawals and Production — monthly series",
        "entity_type": "gas_production_series_observation",
        "name_field": "series_label",
        "source_file": filename,
        "source_cache_path": (SOURCES / filename).relative_to(CACHE).as_posix(),
        "source_url": EIA_GROSS_URL,
        "direct_file_url": EIA_GROSS_FILE_URL,
        "publisher": "U.S. Energy Information Administration",
        "rights": EIA_LICENSE,
        "data_as_of": AS_OF_GROSS,
        "grain": "one source series by month; blank source cells retained as blank markers",
        "native_key_fields": ["Sourcekey", "Date"],
        "registry_source_key": "source_key",
        "source_rows": len(output_rows),
        "unique_native_keys": len(seen),
        "reported_value_cells": valued_cells,
        "blank_cells": missing_cells,
        "output_file": output_path.relative_to(CACHE).as_posix(),
        "output_rows": len(output_rows),
        "output_bytes": out_bytes,
        "output_sha256": out_hash,
        "limitation": "State/area aggregates; not well-level production. Do not sum U.S., offshore, other-state, and state rollups. 2021-forward state production series are estimated.",
    }
    return output, {"sheets": sheet_stats, "period_min": min(date_range).isoformat(), "period_max": max(date_range).isoformat(), "series_count": len(series_keys), "rows": len(output_rows), "unique_keys": len(seen), "blank_cells": missing_cells, "reported_values": valued_cells}


def major_pipeline_capacity_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    filename = "eia_state_to_state_capacity_jan2026.xlsx"
    raw = source_bytes(filename)
    book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    sheet = book["Major Pipeline Summary"]
    matrix = list(sheet.iter_rows(values_only=True))
    header_index = next((i for i, row in enumerate(matrix) if row and "Pipeline" in row and "Segment" in row and "State From" in row and "State To" in row), None)
    if header_index is None:
        raise ValueError("EIA capacity workbook is missing the published Major Pipeline Summary headers")
    headers = [as_source_text(v).strip() if v is not None else "" for v in matrix[header_index]]
    key_indexes = {name: headers.index(name) for name in ("Pipeline", "Segment", "State From", "State To")}
    years = [int(value) for value in headers if value.isdigit() and 1900 <= int(value) <= 2100]
    if years != list(range(2025, 2006, -1)):
        raise ValueError(f"EIA capacity summary year columns changed: {years}")
    year_indexes = {int(header): headers.index(header) for header in map(str, years)}
    edge_source_rows: list[tuple[int, tuple[str, str, str, str], dict[int, Any]]] = []
    summary_source_rows: list[tuple[int, tuple[str, str, str], dict[int, Any]]] = []
    incomplete_pattern: Counter[str] = Counter()
    empty_rows = 0
    edge_keys: list[tuple[str, str, str, str]] = []
    summary_keys: list[tuple[str, str, str]] = []
    for row_index in range(header_index + 1, len(matrix)):
        row = matrix[row_index]
        if not row or not any(value is not None for value in row):
            empty_rows += 1
            continue
        values = {name: as_source_text(row[index]).strip() if row[index] is not None else "" for name, index in key_indexes.items()}
        if not values["Pipeline"] or not values["Segment"] or not values["State From"]:
            raise ValueError(f"EIA capacity row {row_index + 1}: missing required pipeline/segment/State From label")
        if values["State To"]:
            key = (values["Pipeline"], values["Segment"], values["State From"], values["State To"])
            edge_keys.append(key)
            edge_source_rows.append((row_index + 1, key, {year: row[index] if index < len(row) else None for year, index in year_indexes.items()}))
        else:
            key = (values["Pipeline"], values["Segment"], values["State From"])
            summary_keys.append(key)
            summary_source_rows.append((row_index + 1, key, {year: row[index] if index < len(row) else None for year, index in year_indexes.items()}))
            incomplete_pattern[values["State From"]] += 1
    if len(set(edge_keys)) != len(edge_keys) or len(set(summary_keys)) != len(summary_keys):
        raise ValueError("EIA capacity workbook has duplicate native row keys in the selected worksheet")
    unclassified_metrics = {label for label in incomplete_pattern if not label.startswith("Max Capacity")}
    if len(edge_source_rows) != 453 or len(summary_source_rows) != 89 or unclassified_metrics:
        raise ValueError(f"EIA capacity worksheet grain split changed: edges={len(edge_source_rows)}, summary={len(summary_source_rows)}, labels={dict(incomplete_pattern)}")
    stats = {
        "worksheet": sheet.title,
        "worksheet_data_rows": len(edge_source_rows) + len(summary_source_rows),
        "state_edge_rows": len(edge_source_rows),
        "pipeline_max_capacity_rows": len(summary_source_rows),
        "state_edge_source_key_fields": ["Pipeline", "Segment", "State From", "State To"],
        "summary_source_key_fields": ["Pipeline", "Segment", "State From (published metric label)"],
        "annual_columns": years,
        "summary_metric_labels": dict(incomplete_pattern),
        "empty_worksheet_rows_skipped": empty_rows,
        "unclassified_rows": 0,
    }
    return edge_source_rows, summary_source_rows, stats


def prepare_eia_capacity() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    edge_rows, summary_rows, stats = major_pipeline_capacity_rows()
    filename = "eia_state_to_state_capacity_jan2026.xlsx"
    source_csv = "eia_state_to_state_capacity_jan2026.xlsx"
    years = stats["annual_columns"]
    outputs = []
    files = [
        ("edge", edge_rows, ["source_key", "pipeline", "segment", "state_from", "state_to", "capacity_year", "capacity_mmcf_per_day_raw", "observation_state", "source_sheet", "source_sheet_row", "source_cell"], "eia_state_to_state_capacity_edges_registry.csv"),
        ("maximum_capacity_summary", summary_rows, ["source_key", "pipeline", "segment", "capacity_metric_label", "capacity_year", "capacity_mmcf_per_day_raw", "observation_state", "source_sheet", "source_sheet_row", "source_cell"], "eia_pipeline_max_capacity_summary_registry.csv"),
    ]
    for output_kind, source_rows, fields, output_name in files:
        rows: list[dict[str, Any]] = []
        source_values = 0
        blank_values = 0
        seen_keys = set()
        for source_row, key_parts, values in source_rows:
            for year in years:
                value = values[year]
                raw_value = as_source_text(value)
                if value in (None, ""):
                    observation_state = "blank"
                    blank_values += 1
                else:
                    observation_state = "reported_zero" if isinstance(value, (int, float)) and value == 0 else "reported_value"
                    source_values += 1
                source_key = f"EIA-SS-{output_kind}-{source_row}-{year}"
                if source_key in seen_keys:
                    raise ValueError(f"duplicate EIA capacity source key {source_key}")
                seen_keys.add(source_key)
                base: dict[str, Any] = {
                    "source_key": source_key,
                    "pipeline": key_parts[0],
                    "segment": key_parts[1],
                    "capacity_year": year,
                    "capacity_mmcf_per_day_raw": raw_value,
                    "observation_state": observation_state,
                    "source_sheet": "Major Pipeline Summary",
                    "source_sheet_row": source_row,
                    "source_cell": f"{excel_column(years.index(year) + 6)}{source_row}",
                }
                if output_kind == "edge":
                    base["state_from"] = key_parts[2]
                    base["state_to"] = key_parts[3]
                else:
                    base["capacity_metric_label"] = key_parts[2]
                rows.append(base)
        if len(rows) != len(source_rows) * len(years) or len(seen_keys) != len(rows):
            raise ValueError(f"EIA capacity {output_kind} output count/key mismatch")
        path = OUTPUTS / "eia" / output_name
        out_bytes, out_hash = write_csv(path, rows, fields)
        entity = "pipeline_capacity_edge_observation" if output_kind == "edge" else "pipeline_capacity_summary_observation"
        name_field = "pipeline"
        grain = "one pipeline segment/state pair/year; preserves source blanks" if output_kind == "edge" else "one pipeline segment/source capacity metric/year; no state edge is inferred"
        key_fields = ["Pipeline", "Segment", "State From", "State To", "year"] if output_kind == "edge" else ["Pipeline", "Segment", "State From metric label", "year"]
        outputs.append({
            "dataset_name": f"EIA U.S. natural-gas pipeline capacity — January 2026 — {output_kind}",
            "entity_type": entity,
            "name_field": name_field,
            "source_file": source_csv,
            "source_cache_path": (SOURCES / source_csv).relative_to(CACHE).as_posix(),
            "source_url": EIA_CAPACITY_URL,
            "direct_file_url": EIA_CAPACITY_FILE_URL,
            "publisher": "U.S. Energy Information Administration",
            "rights": EIA_LICENSE,
            "data_as_of": AS_OF_CAPACITY,
            "grain": grain,
            "native_key_fields": key_fields,
            "registry_source_key": "source_key",
            "source_rows": len(rows),
            "unique_native_keys": len(seen_keys),
            "reported_value_cells": source_values,
            "blank_cells": blank_values,
            "output_file": path.relative_to(CACHE).as_posix(),
            "output_rows": len(rows),
            "output_bytes": out_bytes,
            "output_sha256": out_hash,
            "limitations": "Annual EIA capacity data; aggregate pipe capacity, not flow, live availability, ownership, title, or lease-specific access.",
        })
    stats["state_edge_observation_rows"] = len(edge_rows) * len(years)
    stats["pipeline_max_capacity_observation_rows"] = len(summary_rows) * len(years)
    stats["source_file"] = filename
    stats["data_as_of"] = AS_OF_CAPACITY
    return outputs, stats


def prepare_cer() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    outputs = []
    source_stats = []
    key_fields = ["Date", "Key Point", "Direction Of Flow", "Trade Type"]
    for filename, label, slug in CER_SOURCES:
        path = SOURCES / filename
        raw = source_bytes(filename)
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text, newline=""))
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{filename}: missing or duplicate headers")
        missing = sorted(set(key_fields) - set(reader.fieldnames))
        if missing:
            raise ValueError(f"{filename}: missing native key fields {missing}")
        rows = []
        native_keys = set()
        first_date = None
        last_date = None
        blank_key_count = 0
        for source_row_number, source_row in enumerate(reader, 2):
            if None in source_row:
                raise ValueError(f"{filename}: row {source_row_number} has excess columns")
            if any(value is None for value in source_row.values()):
                raise ValueError(f"{filename}: row {source_row_number} has missing trailing columns")
            native_key = tuple(source_row.get(field, "").strip() for field in key_fields)
            if any(not part for part in native_key):
                blank_key_count += 1
            if native_key in native_keys:
                raise ValueError(f"{filename}: duplicate native key at source row {source_row_number}: {native_key}")
            native_keys.add(native_key)
            d = date.fromisoformat(native_key[0])
            first_date = min(d, first_date) if first_date else d
            last_date = max(d, last_date) if last_date else d
            rows.append({**source_row, "source_key": f"CER-{slug}-row-{source_row_number:05d}", "source_file_row": source_row_number})
        if blank_key_count or len(rows) != len(native_keys):
            raise ValueError(f"{filename}: incomplete or duplicate natural keys")
        fields = ["source_key", "source_file_row", *reader.fieldnames]
        output_path = OUTPUTS / "cer" / f"{slug}_throughput_capacity_registry.csv"
        out_bytes, out_hash = write_csv(output_path, rows, fields)
        outputs.append({
            "dataset_name": f"CER Pipeline Throughput and Capacity — {label}",
            "entity_type": "pipeline_flow_observation",
            "name_field": "Pipeline",
            "source_file": filename,
            "source_cache_path": (path.with_suffix(path.suffix + ".gz")).relative_to(CACHE).as_posix(),
            "source_url": CER_CATALOG,
            "direct_file_url": f"https://www.cer-rec.gc.ca/open/energy/throughput-capacity/{slug}-throughput-and-capacity.csv",
            "publisher": "Canada Energy Regulator",
            "rights": CER_LICENSE,
            "data_as_of": AS_OF_CER,
            "grain": "one pipeline key-point/day/direction/trade-type observation",
            "native_key_fields": key_fields,
            "registry_source_key": "source_key",
            "source_rows": len(rows),
            "unique_native_keys": len(native_keys),
            "date_min": first_date.isoformat(),
            "date_max": last_date.isoformat(),
            "output_file": output_path.relative_to(CACHE).as_posix(),
            "output_rows": len(rows),
            "output_bytes": out_bytes,
            "output_sha256": out_hash,
            "limitations": "Preserves system key-point capacities and throughput in source units; not a mapped route, live nomination, tariff, contract capacity, or parcel-level guarantee.",
        })
        source_stats.append({"file": filename, "rows": len(rows), "columns": len(reader.fieldnames), "native_key_fields": key_fields, "unique_native_keys": len(native_keys), "date_min": first_date.isoformat(), "date_max": last_date.isoformat(), "blank_key_rows": blank_key_count})
        del raw, text
    return outputs, source_stats


def prepare_cer_financials() -> tuple[dict[str, Any], dict[str, Any]]:
    filename = "additional/cer_pipeline_financials.csv"
    path = SOURCES / filename
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("CER pipeline financials: missing or duplicate source headers")
    key_fields = ["Pipeline name", "Year", "Temporal period description", "Financial measure"]
    if set(key_fields) - set(reader.fieldnames):
        raise ValueError(f"CER pipeline financials: missing key fields {set(key_fields) - set(reader.fieldnames)}")
    rows = []
    native_keys = set()
    years = []
    for source_row, source_row_data in enumerate(reader, 2):
        if None in source_row_data or any(value is None for value in source_row_data.values()):
            raise ValueError(f"CER pipeline financials: malformed row {source_row}")
        key = tuple(source_row_data[field].strip() for field in key_fields)
        if any(not value for value in key) or key in native_keys:
            raise ValueError(f"CER pipeline financials: blank or duplicate native key at row {source_row}: {key}")
        native_keys.add(key)
        years.append(int(key[1]))
        rows.append({**source_row_data, "source_key": f"CER-FIN-row-{source_row:04d}", "source_file_row": source_row})
    if len(rows) != 1034 or len(native_keys) != len(rows):
        raise ValueError(f"CER pipeline financials row/key count changed: rows={len(rows)} unique_keys={len(native_keys)}")
    output_path = OUTPUTS / "cer" / "cer_pipeline_financials_registry.csv"
    fields = ["source_key", "source_file_row", *reader.fieldnames]
    out_bytes, out_hash = write_csv(output_path, rows, fields)
    output = {
        "dataset_name": "CER Major Canadian Oil and Natural Gas Pipelines — Financial Information",
        "entity_type": "pipeline_financial_observation",
        "name_field": "Pipeline name",
        "source_file": filename,
        "source_cache_path": path.relative_to(CACHE).as_posix(),
        "source_url": CER_FINANCIAL_CATALOG,
        "direct_file_url": CER_FINANCIAL_FILE_URL,
        "publisher": "Canada Energy Regulator",
        "rights": CER_LICENSE,
        "data_as_of": str(max(years)),
        "grain": "one pipeline / reporting year / temporal period / financial measure",
        "native_key_fields": key_fields,
        "registry_source_key": "source_key",
        "source_rows": len(rows),
        "unique_native_keys": len(native_keys),
        "output_file": output_path.relative_to(CACHE).as_posix(),
        "output_rows": len(rows),
        "output_bytes": out_bytes,
        "output_sha256": out_hash,
        "limitations": "CER-curated regulatory figures; the publisher cautions methods differ and financial measures may not be comparable across regulated companies or equivalent to general-purpose accounting statements.",
    }
    stats = {
        "source_file": filename,
        "rows": len(rows),
        "columns": len(reader.fieldnames),
        "native_key_fields": key_fields,
        "unique_native_keys": len(native_keys),
        "pipeline_count": len({key[0] for key in native_keys}),
        "measure_count": len({key[3] for key in native_keys}),
        "year_min": min(years),
        "year_max": max(years),
    }
    return output, stats


def prepare_cer_tolls(
    filename: str,
    pipeline_slug: str,
    pipeline_name: str,
    expected_rows: int,
    key_fields: list[str],
    direct_file_url: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    path = SOURCES / filename
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError(f"CER {pipeline_name} tolls: missing or duplicate source headers")
    if set(key_fields) - set(reader.fieldnames):
        raise ValueError(f"CER {pipeline_name} tolls: missing key fields {set(key_fields) - set(reader.fieldnames)}")
    rows = []
    native_keys = set()
    dates = []
    for source_row, source_row_data in enumerate(reader, 2):
        if None in source_row_data or any(value is None for value in source_row_data.values()):
            raise ValueError(f"CER {pipeline_name} tolls: malformed source row {source_row}")
        key = tuple(source_row_data[field].strip() for field in key_fields)
        if any(not value for value in key) or key in native_keys:
            raise ValueError(f"CER {pipeline_name} tolls: blank or duplicate native key at row {source_row}: {key}")
        native_keys.add(key)
        dates.append(date.fromisoformat(key[0]))
        rows.append({**source_row_data, "source_key": f"CER-{pipeline_slug.upper()}-TOLL-" + "|".join(key), "source_file_row": source_row})
    if len(rows) != expected_rows or len(native_keys) != len(rows):
        raise ValueError(f"CER {pipeline_name} toll row/key count changed: rows={len(rows)} unique_keys={len(native_keys)}")
    output_path = OUTPUTS / "cer" / f"cer_{pipeline_slug}_tolls_registry.csv"
    fields = ["source_key", "source_file_row", *reader.fieldnames]
    out_bytes, out_hash = write_csv(output_path, rows, fields)
    output = {
        "dataset_name": f"CER Major Canadian Natural Gas and Oil Pipeline Tolls — {pipeline_name}",
        "entity_type": "pipeline_toll_observation",
        "name_field": "Pipeline Name",
        "source_file": filename,
        "source_cache_path": path.relative_to(CACHE).as_posix(),
        "source_url": "https://open.canada.ca/data/en/dataset/e00172b8-35c2-4651-a8c5-13ab30bd7236",
        "direct_file_url": direct_file_url,
        "publisher": "Canada Energy Regulator",
        "rights": CER_LICENSE,
        "data_as_of": max(dates).isoformat(),
        "grain": f"one published {pipeline_name} tariff/toll row by effective date, path, service, product, unit, and tariff number",
        "native_key_fields": key_fields,
        "registry_source_key": "source_key",
        "source_rows": len(rows),
        "unique_native_keys": len(native_keys),
        "date_min": min(dates).isoformat(),
        "date_max": max(dates).isoformat(),
        "output_file": output_path.relative_to(CACHE).as_posix(),
        "output_rows": len(rows),
        "output_bytes": out_bytes,
        "output_sha256": out_hash,
        "limitations": f"Published {pipeline_name} toll rows and source-linked REGDOCS references; not a shipper-specific negotiated charge, live quote, or route/parcel guarantee. The data_as_of value is the latest date found in the downloaded source rows.",
    }
    stats = {
        "source_file": filename,
        "rows": len(rows),
        "columns": len(reader.fieldnames),
        "native_key_fields": key_fields,
        "unique_native_keys": len(native_keys),
        "date_min": min(dates).isoformat(),
        "date_max": max(dates).isoformat(),
        "pipeline_names": sorted({row["Pipeline Name"].strip() for row in rows}),
    }
    return output, stats


def prepare_statcan_gas_supply() -> tuple[dict[str, Any], dict[str, Any]]:
    filename = "additional/statcan_table_25100086_gas_supply_disposition_eng.zip"
    path = SOURCES / filename
    metrics = {
        "Gross withdrawals",
        "Marketable production, supply",
        "Total imports, supply",
        "Total exports, disposition",
    }
    with zipfile.ZipFile(path) as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ValueError(f"Statistics Canada Table 25-10-0086 ZIP CRC failed for {bad_member}")
        csv_name = "25100086.csv"
        if csv_name not in archive.namelist() or "25100086_MetaData.csv" not in archive.namelist():
            raise ValueError("Statistics Canada Table 25-10-0086 ZIP is missing its data or metadata CSV")
        csv_text = archive.read(csv_name).decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(csv_text, newline=""))
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("Statistics Canada gas supply table has missing or duplicate headers")
        required = {"REF_DATE", "GEO", "Supply and disposition", "VECTOR", "VALUE", "STATUS"}
        if required - set(reader.fieldnames):
            raise ValueError(f"Statistics Canada gas supply table is missing fields: {required - set(reader.fieldnames)}")
        rows = []
        native_keys = set()
        metric_counts: Counter[str] = Counter()
        status_counts: Counter[str] = Counter()
        selected_dates = []
        total_source_rows = 0
        for source_row, source_row_data in enumerate(reader, 2):
            total_source_rows += 1
            if None in source_row_data or any(value is None for value in source_row_data.values()):
                raise ValueError(f"Statistics Canada gas supply row {source_row} has malformed columns")
            if source_row_data["Supply and disposition"] not in metrics:
                continue
            vector = source_row_data["VECTOR"].strip()
            ref_date = source_row_data["REF_DATE"].strip()
            if not vector or not ref_date:
                raise ValueError(f"Statistics Canada gas supply row {source_row} has a blank vector/date")
            key = (vector, ref_date)
            if key in native_keys:
                raise ValueError(f"Statistics Canada gas supply duplicate source vector/date at row {source_row}: {key}")
            native_keys.add(key)
            selected_dates.append(ref_date)
            metric_counts[source_row_data["Supply and disposition"]] += 1
            status_counts[source_row_data["STATUS"] or "reported"] += 1
            rows.append({**source_row_data, "source_key": f"{vector}:{ref_date}", "source_file_row": source_row})
    if total_source_rows != 108876 or set(metric_counts) != metrics or any(count != 3612 for count in metric_counts.values()):
        raise ValueError(f"Statistics Canada gas supply source/filter counts changed: source={total_source_rows} metrics={dict(metric_counts)}")
    if len(rows) != 14448 or len(native_keys) != len(rows):
        raise ValueError(f"Statistics Canada gas supply output count/key mismatch: rows={len(rows)} keys={len(native_keys)}")
    output_path = OUTPUTS / "statcan" / "statcan_25100086_monthly_gas_supply_disposition_core_registry.csv"
    fields = ["source_key", "source_file_row", *reader.fieldnames]
    out_bytes, out_hash = write_csv(output_path, rows, fields)
    latest_date = max(selected_dates)
    output = {
        "dataset_name": "Statistics Canada Table 25-10-0086-01 — Monthly Canadian Natural Gas Supply and Disposition (core flow measures)",
        "entity_type": "gas_supply_disposition_observation",
        "name_field": "Supply and disposition",
        "source_file": filename,
        "source_cache_path": path.relative_to(CACHE).as_posix(),
        "source_url": STATCAN_CATALOG,
        "direct_file_url": STATCAN_FILE_URL,
        "publisher": "Statistics Canada",
        "rights": STATCAN_LICENSE,
        "data_as_of": latest_date,
        "grain": "one published source vector / month (geography, measure, unit, and scalar remain as supplied)",
        "native_key_fields": ["VECTOR", "REF_DATE"],
        "registry_source_key": "source_key",
        "source_rows": len(rows),
        "source_table_rows": total_source_rows,
        "unique_native_keys": len(native_keys),
        "selected_metrics": sorted(metrics),
        "output_file": output_path.relative_to(CACHE).as_posix(),
        "output_rows": len(rows),
        "output_bytes": out_bytes,
        "output_sha256": out_hash,
        "limitations": "Includes only gross withdrawals, marketable production, total imports, and total exports; table is not a well/field dataset. Preserve source units, scale, status and suppression markers; never sum Canada rollups with provincial rows.",
    }
    stats = {
        "source_file": filename,
        "source_table_csv": csv_name,
        "source_rows": total_source_rows,
        "selected_rows": len(rows),
        "excluded_rows": total_source_rows - len(rows),
        "selected_metrics": sorted(metrics),
        "selected_metric_row_counts": dict(metric_counts),
        "source_unique_keys": len(native_keys),
        "period_min": min(selected_dates),
        "period_max": latest_date,
        "status_markers": dict(status_counts),
        "output_bytes": out_bytes,
    }
    return output, stats


def compress_cer_source_files() -> list[dict[str, Any]]:
    records = []
    for filename, _, _ in CER_SOURCES:
        path = SOURCES / filename
        gz_path = path.with_suffix(path.suffix + ".gz")
        if path.exists():
            raw = path.read_bytes()
            raw_hash = sha256(raw)
            with gz_path.open("wb") as target:
                with gzip.GzipFile(filename="", mode="wb", fileobj=target, compresslevel=9, mtime=0) as compressed:
                    compressed.write(raw)
            with gzip.open(gz_path, "rb") as check:
                restored = check.read()
            if restored != raw or sha256(restored) != raw_hash:
                raise ValueError(f"lossless source compression failed for {filename}")
            path.unlink()
        else:
            with gzip.open(gz_path, "rb") as check:
                raw = check.read()
            raw_hash = sha256(raw)
        compressed = gz_path.read_bytes()
        records.append({
            "original_file_name": filename,
            "source_file_url": f"https://www.cer-rec.gc.ca/open/energy/throughput-capacity/{filename.removeprefix('cer_').removesuffix('_throughput_capacity.csv')}-throughput-and-capacity.csv",
            "path": gz_path.relative_to(CACHE).as_posix(),
            "source_url": CER_CATALOG,
            "direct_file_url": f"https://www.cer-rec.gc.ca/open/energy/throughput-capacity/{filename.removeprefix('cer_').removesuffix('_throughput_capacity.csv')}-throughput-and-capacity.csv",
            "publisher": "Canada Energy Regulator",
            "role": "CER source CSV retained losslessly as deterministic gzip",
            "downloaded_bytes": len(raw),
            "downloaded_sha256": raw_hash,
            "lossless_cache_file": gz_path.relative_to(CACHE).as_posix(),
            "lossless_cache_bytes": len(compressed),
            "lossless_cache_sha256": sha256(compressed),
            "cache_bytes": len(compressed),
            "cache_sha256": sha256(compressed),
            "logical_source_bytes": len(raw),
            "logical_source_sha256": raw_hash,
            "cache_encoding": "gzip",
            "decompressed_sha256_matches_download": True,
            "license": CER_LICENSE,
        })
    return records


def compress_registry_outputs(outputs: list[dict[str, Any]]) -> None:
    for output in outputs:
        logical_path = CACHE / output["output_file"]
        logical_payload = logical_path.read_bytes()
        compressed_path = logical_path.with_suffix(logical_path.suffix + ".gz")
        with compressed_path.open("wb") as target:
            with gzip.GzipFile(filename="", mode="wb", fileobj=target, compresslevel=9, mtime=0) as compressed:
                compressed.write(logical_payload)
        with gzip.open(compressed_path, "rb") as check:
            restored = check.read()
        logical_hash = sha256(logical_payload)
        if restored != logical_payload or sha256(restored) != logical_hash:
            raise ValueError(f"lossless output compression failed for {logical_path.relative_to(CACHE)}")
        compressed_payload = compressed_path.read_bytes()
        logical_name = logical_path.name
        output["logical_output_file"] = logical_path.relative_to(CACHE).as_posix()
        output["logical_output_bytes"] = len(logical_payload)
        output["logical_output_sha256"] = logical_hash
        output["output_file"] = compressed_path.relative_to(CACHE).as_posix()
        output["output_bytes"] = len(compressed_payload)
        output["output_sha256"] = sha256(compressed_payload)
        output["output_encoding"] = "gzip"
        output["import_filename"] = logical_name
        output["import_content_type"] = "application/geo+json" if logical_name.endswith(".geojson") else "text/csv"
        logical_path.unlink()


def collect_files(*, exclude: Path | None = None) -> list[dict[str, Any]]:
    results = []
    for path in sorted(p for p in CACHE.rglob("*") if p.is_file()):
        if exclude is not None and path.resolve() == exclude.resolve():
            continue
        data = path.read_bytes()
        results.append({"path": path.relative_to(CACHE).as_posix(), "bytes": len(data), "sha256": sha256(data)})
    return results


def main() -> int:
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    source_archives = [
        "WoodfordBarnettAUs.zip", "WoodfordBarnettAUs.xml",
        "usgs_permian_2026_original_metadata.xml", "usgs_permian_2026_sciencebase_file_listing.json",
    ]
    for name in source_archives:
        if not (SOURCES / name).is_file():
            raise FileNotFoundError(SOURCES / name)
    with zipfile.ZipFile(SOURCES / "WoodfordBarnettAUs.zip") as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ValueError(f"USGS shapefile ZIP CRC failed for {bad_member}")
        members = archive.infolist()
        if any(Path(member.filename).name != member.filename for member in members):
            raise ValueError("USGS shapefile ZIP contains a path-bearing member")
        required = {"WoodfordBarnettAUs.shp", "WoodfordBarnettAUs.shx", "WoodfordBarnettAUs.dbf", "WoodfordBarnettAUs.prj", "WoodfordBarnettAUs.cpg"}
        if not required.issubset({Path(member.filename).name for member in members}):
            raise ValueError("USGS shapefile ZIP is missing a required sidecar")

    usgs_outputs, usgs_stats = prepare_usgs()
    gross_output, gross_stats = prepare_eia_gross()
    capacity_outputs, capacity_stats = prepare_eia_capacity()
    cer_outputs, cer_stats = prepare_cer()
    financial_output, financial_stats = prepare_cer_financials()
    toll_outputs = [
        prepare_cer_tolls(
            "additional/cer_tqm_tolls.csv",
            "tqm",
            "TQM",
            5607,
            ["Date", "REGDOCS Download Link"],
            "https://www.cer-rec.gc.ca/open/tolls/tqm-tolls.csv",
        ),
        prepare_cer_tolls(
            "additional/cer_foothills_tolls.csv",
            "foothills",
            "Foothills",
            26348,
            ["Date", "Path", "Toll", "Unit", "REGDOCS Download Link"],
            "https://www.cer-rec.gc.ca/open/tolls/foothills-tolls.csv",
        ),
    ]
    statcan_output, statcan_stats = prepare_statcan_gas_supply()
    outputs = [*usgs_outputs, gross_output, *capacity_outputs, *cer_outputs, financial_output, *(item[0] for item in toll_outputs), statcan_output]
    if len(outputs) != 20 or len({item["dataset_name"] for item in outputs}) != 20:
        raise ValueError(f"expected 20 distinct Registry outputs, received {len(outputs)}")
    compress_registry_outputs(outputs)

    cer_compressed = compress_cer_source_files()
    source_records = []
    listing = json.loads((SOURCES / "usgs_permian_2026_sciencebase_file_listing.json").read_text(encoding="utf-8-sig"))
    attachments = {item["name"]: item["download_url"] for item in listing["attached_files"]}
    usgs_data_files = [p for p in sorted(SOURCES.glob("Tbl_*.csv"))]
    if len(usgs_data_files) != 16:
        raise ValueError(f"expected 16 USGS attached CSVs, found {len(usgs_data_files)}")
    for path in usgs_data_files:
        role = "USGS import table" if path.name in {entry[0] for entry in USGS_TABLES} else "USGS field-description table retained as source documentation"
        source_records.append(source_file_record(path, url=attachments[path.name], publisher="U.S. Geological Survey", terms=USGS_LICENSE, role=role))
    for name in source_archives:
        path = SOURCES / name
        source_url = attachments.get(name, USGS_ITEM)
        source_records.append(source_file_record(path, url=source_url, publisher="U.S. Geological Survey", terms=USGS_LICENSE, role="USGS source archive or release metadata"))
    source_records.extend(cer_compressed)
    eia_sources = [
        ("eia_natural_gas_gross_withdrawals_monthly.xls", EIA_GROSS_FILE_URL, "EIA monthly gross withdrawals workbook; data through August 2026"),
        ("eia_state_to_state_capacity_jan2026.xlsx", EIA_CAPACITY_FILE_URL, "EIA state-to-state capacity workbook; 2026-01 release, 2025 latest annual column"),
    ]
    for filename, url, role in eia_sources:
        source_records.append(source_file_record(SOURCES / filename, url=url, publisher="U.S. Energy Information Administration", terms=EIA_LICENSE, role=role))
    additional_sources = [
        ("additional/cer_pipeline_financials.csv", CER_FINANCIAL_FILE_URL, "Canada Energy Regulator", CER_LICENSE, "CER pipeline financial observations"),
        ("additional/cer_pipeline_financials_data_dictionary.csv", "https://www.cer-rec.gc.ca/open/energy/pipeline-financials-data-dictionary.csv", "Canada Energy Regulator", CER_LICENSE, "CER financial source data dictionary"),
        ("additional/statcan_table_25100086_gas_supply_disposition_eng.zip", STATCAN_FILE_URL, "Statistics Canada", STATCAN_LICENSE, "Statistics Canada Table 25-10-0086-01 source archive, includes data and metadata CSVs"),
        ("additional/cer_tqm_tolls.csv", "https://www.cer-rec.gc.ca/open/tolls/tqm-tolls.csv", "Canada Energy Regulator", CER_LICENSE, "Selected CER TQM tariff/toll observations; data dates are checked from source rows through 2026-05-08"),
        ("additional/cer_foothills_tolls.csv", "https://www.cer-rec.gc.ca/open/tolls/foothills-tolls.csv", "Canada Energy Regulator", CER_LICENSE, "Selected CER Foothills tariff/toll observations; data dates are derived from source rows"),
        ("additional/cer_tolls_data_dictionary.csv", "https://www.cer-rec.gc.ca/open/tolls/tolls-data-dictionary.csv", "Canada Energy Regulator", CER_LICENSE, "Review-only candidate source dictionary for CER pipeline tolls"),
        ("additional/cirnac_oil_gas_rights_shp.zip", "https://data.sac-isc.gc.ca/geomatics/rest/directories/arcgisoutput/DonneesOuvertes_OpenData/Droit_petrolier_et_gazier_Oil_and_Gas_Right/Droit_petrolier_et_gazier_Oil_and_Gas_Right_SHP.zip", "Crown-Indigenous Relations and Northern Affairs Canada", "Open Government Licence - Canada; attribute CIRNAC/ISC and identify the source dataset.", "Review-only candidate: northern title status/current validity not established from the downloaded layer"),
        ("additional/cirnac_oil_gas_rights_data_dictionary_shp.csv", "https://data.sac-isc.gc.ca/geomatics/rest/directories/arcgisoutput/DonneesOuvertes_OpenData/Droit_petrolier_et_gazier_Oil_and_Gas_Right/Reference/Oil_and_Gas_Right_Data_Dictionary_SHP.csv", "Crown-Indigenous Relations and Northern Affairs Canada", "Open Government Licence - Canada; attribute CIRNAC/ISC and identify the source dataset.", "Review-only candidate data dictionary for northern oil and gas titles"),
    ]
    for relative_path, url, publisher, terms, role in additional_sources:
        source_records.append(source_file_record(SOURCES / relative_path, url=url, publisher=publisher, terms=terms, role=role))
    source_paths = {record["path"] for record in source_records}
    files_in_source_dir = {
        path.relative_to(CACHE).as_posix()
        for path in SOURCES.rglob("*")
        if path.is_file()
    }
    unmanifested_sources = files_in_source_dir - source_paths
    if unmanifested_sources:
        raise ValueError(f"source cache includes unmanifested files: {sorted(unmanifested_sources)}")
    archive_member_list = [{"name": member.filename, "bytes": member.file_size, "crc32": f"{member.CRC:08x}"} for member in members]
    source_manifest = {
        "schema": "openenergy-iteration13-source-manifest-v1",
        "revision": "iter13-plan-r3",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "usgs_release_url": USGS_RELEASE,
        "usgs_item_url": USGS_ITEM,
        "usgs_doi": "10.5066/P13P5ZGT",
        "usgs_item_listing_retrieved_at_utc": listing.get("retrieved_at_utc"),
        "cer_catalog_url": CER_CATALOG,
        "cer_catalog_modified": "2026-11-26",
        "cer_coverage": "2006-01-01/2026-09-30",
        "cer_financial_catalog_url": CER_FINANCIAL_CATALOG,
        "statcan_catalog_url": STATCAN_CATALOG,
        "candidate_screen": [
            {"dataset": "CIRNAC Oil and Gas Rights", "decision": "not_selected", "reason": "83 northern title polygons; downloaded expiry fields include dates through 2023 and the layer does not establish present validity, so it is not safe for current rights screening."},
        ],
        "files": source_records,
        "retained_source_cache_file_count": len(source_records),
        "retained_source_cache_bytes": sum(int(record.get("cache_bytes", 0)) for record in source_records),
        "logical_download_bytes_before_lossless_compression": sum(int(record.get("logical_source_bytes", record.get("cache_bytes", 0))) for record in source_records),
        "usgs_archive_members": archive_member_list,
        "note": "Selected CER pipeline CSVs are stored in lossless gzip form; downloaded bytes are SHA-256 pinned and decompression was checked byte-for-byte. The USGS shapefile is extracted in a temporary directory for conversion, so the retained ZIP is counted once.",
    }
    SOURCE_MANIFEST.write_text(json.dumps(source_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    output_gates = []
    source_by_path = {record["path"]: record for record in source_records}
    counted_source_paths: set[str] = set()
    for output in outputs:
        src_path = output["source_cache_path"]
        if src_path not in source_by_path:
            raise ValueError(f"output source is missing from the source manifest: {src_path}")
        source_record = source_by_path[src_path]
        first_use = src_path not in counted_source_paths
        cache_once = int(source_record["cache_bytes"]) if first_use else 0
        logical_source_once = int(source_record.get("logical_source_bytes", source_record["cache_bytes"])) if first_use else 0
        counted_source_paths.add(src_path)
        output_gates.append({
            "dataset_name": output["dataset_name"],
            "source_file": src_path,
            "source_file_url": output["direct_file_url"],
            "source_cache_bytes_counted_once": cache_once,
            "source_logical_download_bytes_counted_once": logical_source_once,
            "source_url_or_record": output["source_url"],
            "publisher": output["publisher"],
            "reuse_terms": output["rights"],
            "grain": output["grain"],
            "native_key_fields": json.dumps(output["native_key_fields"], ensure_ascii=False, separators=(",", ":")),
            "registry_key_field": output["registry_source_key"],
            "rows": output["output_rows"],
            "output_file": output["output_file"],
            "output_bytes": output["output_bytes"],
            "output_sha256": output["output_sha256"],
            "output_encoding": output["output_encoding"],
            "logical_output_file": output["logical_output_file"],
            "logical_output_bytes": output["logical_output_bytes"],
            "logical_output_sha256": output["logical_output_sha256"],
            "import_filename": output["import_filename"],
            "import_content_type": output["import_content_type"],
            "data_as_of": output["data_as_of"],
            "limitations": output.get("limitation", output.get("limitations", "")),
        })
    gate_fields = list(output_gates[0])
    with GATES.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=gate_fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(output_gates)

    cache_files_without_inspection = collect_files(exclude=INSPECTION)
    cache_bytes_without_inspection = sum(item["bytes"] for item in cache_files_without_inspection)
    inspection = {
        "schema": "openenergy-iteration13-source-inspection-v1",
        "plan_revision": "iter13-plan-r3",
        "source_manifest_sha256": sha256(SOURCE_MANIFEST.read_bytes()),
        "output_gate_table_sha256": sha256(GATES.read_bytes()),
        "usgs": usgs_stats,
        "eia_gross_withdrawals": gross_stats,
        "eia_state_to_state_capacity": capacity_stats,
        "cer_gas_pipeline_sources": cer_stats,
        "cer_pipeline_financials": financial_stats,
        "cer_pipeline_tolls": [stats for _, stats in toll_outputs],
        "statcan_gas_supply_disposition": statcan_stats,
        "registry_output_count": len(outputs),
        "registry_output_rows": sum(output["output_rows"] for output in outputs),
        "registry_output_files": outputs,
        "source_manifest_file_count": len(source_records),
        "source_manifest_unique_file_bytes": sum(int(record.get("cache_bytes", 0)) for record in source_records),
        "iteration13_cache_bytes_excluding_inspection": cache_bytes_without_inspection,
        "iteration13_cache_limit_bytes": MAX_CACHE_BYTES,
        "iteration13_cache_files_excluding_inspection": cache_files_without_inspection,
        "key_and_size_gate": "pass",
        "registry_imported": False,
    }
    for _ in range(8):
        inspection_bytes = INSPECTION.stat().st_size if INSPECTION.exists() else 0
        final_bytes = cache_bytes_without_inspection + inspection_bytes
        if final_bytes >= MAX_CACHE_BYTES:
            raise ValueError(f"Iteration 13 final cache budget exceeded: {final_bytes} >= {MAX_CACHE_BYTES}")
        inspection["inspection_file_bytes"] = inspection_bytes
        inspection["iteration13_cache_bytes"] = final_bytes
        INSPECTION.write_text(json.dumps(inspection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if INSPECTION.stat().st_size == inspection_bytes:
            break
    final_inspection_bytes = INSPECTION.stat().st_size
    final_bytes = cache_bytes_without_inspection + final_inspection_bytes
    if final_bytes >= MAX_CACHE_BYTES:
        raise ValueError(f"Iteration 13 final cache budget exceeded: {final_bytes} >= {MAX_CACHE_BYTES}")
    if inspection["inspection_file_bytes"] != final_inspection_bytes or inspection["iteration13_cache_bytes"] != final_bytes:
        raise ValueError("Iteration 13 inspection size accounting did not stabilize")
    print(json.dumps({
        "plan_revision": "iter13-plan-r3",
        "registry_output_count": len(outputs),
        "registry_output_rows": inspection["registry_output_rows"],
        "eia_capacity_grains": {"state_edges": capacity_stats["state_edge_rows"], "max_capacity_summaries": capacity_stats["pipeline_max_capacity_rows"]},
        "statcan_supply_rows": statcan_stats["selected_rows"],
        "cer_financial_rows": financial_stats["rows"],
        "cer_pipeline_toll_rows": {stats["pipeline_names"][0]: stats["rows"] for _, stats in toll_outputs},
        "iteration_cache_bytes": final_bytes,
        "iteration_cache_limit_bytes": MAX_CACHE_BYTES,
        "source_manifest": SOURCE_MANIFEST.relative_to(ROOT).as_posix(),
        "inspection": INSPECTION.relative_to(ROOT).as_posix(),
        "output_gates": GATES.relative_to(ROOT).as_posix(),
        "registry_imported": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
