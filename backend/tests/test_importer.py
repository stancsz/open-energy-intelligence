import io
import json
import zipfile

import pytest

from backend.app.catalog import load_catalog
from backend.app.importer import InputRow, RowValidationError, iter_input_rows, normalize_asset


def test_csv_normalizes_and_retains_source_fields():
    content = b"API,LEASE_NAME,COUNTY,LAT83,LONG83,RELIAB\n42001345670000,Demo 1,Andrews,31.2,-102.1,2\n"
    row = next(iter_input_rows("wells.csv", content))
    asset = normalize_asset(row)
    assert asset.source_key == "42001345670000"
    assert asset.name == "Demo 1"
    assert asset.county == "Andrews"
    assert asset.location_reliability == "2"
    assert asset.latitude == pytest.approx(31.2)
    assert asset.longitude == pytest.approx(-102.1)
    assert asset.location_datum == "EPSG:4269"
    assert asset.attributes["API"] == "42001345670000"


def test_csv_uses_explicit_source_crs():
    row = next(iter_input_rows("rows.csv", b"id,latitude,longitude\na,31,-102\n"))
    result = normalize_asset(row, "EPSG:4326")
    assert result.location_datum == "EPSG:4326"
    assert result.longitude == pytest.approx(-102)


def test_permit_number_keeps_sequence_as_part_of_source_key():
    row = InputRow(2, {"permit_number": "12345", "sequence_number": "02", "latitude": 31, "longitude": -103})
    asset = normalize_asset(row)
    assert asset.record_type == "permit"
    assert asset.source_key == "12345:02"


def test_rrc_unique_row_id_prevents_duplicate_api_values_from_collapsing():
    row = InputRow(2, {
        "UNIQID": 9182,
        "API": "32901342",
        "GIS_WELL_NUMBER": "A-1",
        "RELIAB": "40",
    }, geometry=(-101.94, 32.019), geometry_crs="EPSG:4326")
    asset = normalize_asset(row)
    assert asset.source_key == "9182"
    assert asset.attributes["API"] == "32901342"
    assert asset.location_reliability == "40"


def test_empty_permit_number_does_not_change_well_identifier():
    row = InputRow(2, {"api": "well-1", "permit_number": "", "sequence_number": "02", "latitude": 31, "longitude": -103})
    asset = normalize_asset(row)
    assert asset.record_type == "asset"
    assert asset.source_key == "well-1"


def test_invalid_rows_fail_with_actionable_reason():
    with pytest.raises(RowValidationError, match="outside valid WGS84"):
        normalize_asset(InputRow(2, {"id": "bad", "latitude": 95, "longitude": 10}))


def test_geojson_point_and_nonpoint_rows():
    data = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": "w-1", "properties": {"county": "Reeves"}, "geometry": {"type": "Point", "coordinates": [-103, 31]}},
        {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": []}},
    ]}
    rows = list(iter_input_rows("points.geojson", json.dumps(data).encode()))
    assert normalize_asset(rows[0]).source_key == "w-1"
    assert rows[1].values["__parse_error"].startswith("supported GeoJSON geometry types")


def test_geojson_line_and_multiline_features_preserve_source_geometry():
    data = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": "pipe-1", "properties": {"record_type": "pipeline"},
         "geometry": {"type": "LineString", "coordinates": [[-108.2, 52.4], [-108.1, 52.5]]}},
        {"type": "Feature", "id": "pipe-2", "properties": {"record_type": "pipeline"},
         "geometry": {"type": "MultiLineString", "coordinates": [[[-108.2, 52.4], [-108.1, 52.5]], [[-108.0, 52.6], [-107.9, 52.7]]] }},
    ]}
    rows = list(iter_input_rows("pipelines.geojson", json.dumps(data).encode()))
    line = normalize_asset(rows[0])
    multiline = normalize_asset(rows[1])

    assert line.source_key == "pipe-1"
    assert line.geometry == {"type": "LineString", "coordinates": [[-108.2, 52.4], [-108.1, 52.5]]}
    assert line.latitude is None and line.longitude is None
    assert multiline.geometry["type"] == "MultiLineString"
    assert multiline.geometry["coordinates"][1][0] == [-108.0, 52.6]


def test_geojson_line_rejects_bad_coordinates_as_row_validation_error():
    data = {"type": "Feature", "id": "bad-line", "properties": {},
            "geometry": {"type": "LineString", "coordinates": [[-108.2, 52.4], ["bad", 52.5]]}}
    row = next(iter_input_rows("bad-line.geojson", json.dumps(data).encode()))
    with pytest.raises(RowValidationError, match="invalid longitude"):
        normalize_asset(row)


def test_malformed_geojson_features_are_reported_as_rows():
    data = {"type": "FeatureCollection", "features": [None, {"type": "Feature", "properties": [], "geometry": {"type": "Point", "coordinates": [1, 2]}}]}
    rows = list(iter_input_rows("broken.geojson", json.dumps(data).encode()))
    assert rows[0].values["__parse_error"] == "feature must be an object"
    assert rows[1].values["__parse_error"] == "feature properties must be an object"


def test_non_point_shapefile_record_is_reported():
    shp = io.BytesIO()
    shx = io.BytesIO()
    dbf = io.BytesIO()
    shape_module = __import__("shapefile")
    writer = shape_module.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shape_module.POLYGON)
    writer.field("API", "C")
    writer.poly([[(0, 0), (0, 1), (1, 1), (0, 0)]])
    writer.record("p1")
    writer.close()
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as archive:
        archive.writestr("area.shp", shp.getvalue())
        archive.writestr("area.shx", shx.getvalue())
        archive.writestr("area.dbf", dbf.getvalue())
    rows = list(iter_input_rows("area.zip", zipped.getvalue()))
    assert rows[0].values["__parse_error"].startswith("only point Shapefile")


def test_point_shapefile_prefers_nad83_attributes():
    import shapefile

    shp, shx, dbf, zipped = io.BytesIO(), io.BytesIO(), io.BytesIO(), io.BytesIO()
    writer = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POINT)
    writer.field("API", "C")
    writer.field("LAT83", "N", decimal=6)
    writer.field("LONG83", "N", decimal=6)
    writer.field("RELIAB", "C")
    writer.point(-102.0, 31.0)
    writer.record("api-1", 31.25, -102.5, "3")
    writer.close()
    with zipfile.ZipFile(zipped, "w") as archive:
        archive.writestr("wells.shp", shp.getvalue())
        archive.writestr("wells.shx", shx.getvalue())
        archive.writestr("wells.dbf", dbf.getvalue())
    row = next(iter_input_rows("wells.zip", zipped.getvalue()))
    asset = normalize_asset(row)
    assert asset.source_key == "api-1"
    assert asset.longitude == pytest.approx(-102.5)
    assert asset.latitude == pytest.approx(31.25)
    assert asset.location_datum == "EPSG:4269"
    assert asset.location_reliability == "3"


def test_catalog_is_searchable_and_rows_are_evidence_backed():
    from backend.app.config import CATALOG_PATH

    rows = load_catalog(CATALOG_PATH, query="OpenInvoice")
    assert rows
    assert all(row["evidence_url"].startswith("https://") for row in rows)
