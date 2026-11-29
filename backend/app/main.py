from __future__ import annotations

import csv
import hashlib
import io
import json
import time
from contextlib import asynccontextmanager
from datetime import date
from urllib.parse import urlparse
from typing import Any
from uuid import UUID, uuid4

import psycopg
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from psycopg.rows import dict_row
from pyproj import CRS

from backend.app.catalog import load_catalog
from backend.app.config import CATALOG_PATH, DATABASE_URL, MAX_UPLOAD_BYTES, SAMPLE_PATH, SCHEMA_PATH
from backend.app.importer import ImportFormatError, RowValidationError, iter_input_rows, normalize_asset


RIGHTS_STATES = {"documented", "public-record-terms-unverified", "user-provided", "synthetic"}
ALLOWED_EXPORTS = {"csv", "geojson"}


def db_connection():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def initialize_database() -> None:
    last_error: Exception | None = None
    for _ in range(30):
        try:
            with db_connection() as conn:
                conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
            return
        except Exception as exc:  # wait for the Compose database health check/startup
            last_error = exc
            time.sleep(2)
    raise RuntimeError(f"database did not become ready ({type(last_error).__name__ if last_error else 'unknown error'})")


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="OpenEnergy Intelligence API",
    version="0.1.0",
    description="Local, provenance-first energy asset screening and open product catalog.",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4173", "http://127.0.0.1:4173", "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    try:
        with db_connection() as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from None
    return {"status": "ok", "database": "ok", "version": app.version}


@app.get("/api/v1/products")
def products(q: str | None = None, portfolio: str | None = None) -> dict[str, Any]:
    if not CATALOG_PATH.exists():
        raise HTTPException(status_code=500, detail="product catalog file is missing")
    rows = load_catalog(CATALOG_PATH, query=q, portfolio=portfolio)
    return {"count": len(rows), "items": rows}


@app.get("/api/v1/summary")
def summary() -> dict[str, Any]:
    with db_connection() as conn:
        row = conn.execute(
            """SELECT count(*)::int AS asset_count,
                      count(DISTINCT dataset_id)::int AS dataset_count,
                      count(*) FILTER (WHERE record_type ILIKE 'well%')::int AS well_count,
                      count(*) FILTER (WHERE record_type ILIKE 'permit%')::int AS permit_count
               FROM assets"""
        ).fetchone()
    return row or {"asset_count": 0, "dataset_count": 0, "well_count": 0, "permit_count": 0}


@app.get("/api/v1/counties")
def counties() -> dict[str, Any]:
    with db_connection() as conn:
        rows = conn.execute("SELECT DISTINCT county FROM assets WHERE county IS NOT NULL ORDER BY county").fetchall()
    return {"items": [row["county"] for row in rows]}


@app.get("/api/v1/datasets")
def datasets() -> dict[str, Any]:
    with db_connection() as conn:
        rows = conn.execute(
            """SELECT d.id::text AS dataset_id, d.name, d.source_url, d.data_as_of::text AS data_as_of,
                      d.rights_state, d.terms_label, d.sha256,
                      count(DISTINCT a.id)::int AS asset_count,
                      max(r.retrieved_at)::text AS last_imported_at
               FROM datasets d
               LEFT JOIN assets a ON a.dataset_id = d.id
               LEFT JOIN import_runs r ON r.dataset_id = d.id
               GROUP BY d.id
               ORDER BY max(r.retrieved_at) DESC NULLS LAST, d.name"""
        ).fetchall()
    return {"items": rows}


def _filters(q: str | None, county: str | None, operator: str | None, record_type: str | None,
             bbox: str | None, dataset_id: UUID | None = None):
    clauses: list[str] = []
    params: list[Any] = []
    if q and q.strip():
        clauses.append("(a.source_key ILIKE %s OR coalesce(a.name, '') ILIKE %s OR coalesce(a.operator, '') ILIKE %s OR coalesce(a.county, '') ILIKE %s)")
        term = f"%{q.strip()}%"
        params.extend([term] * 4)
    if county and county.strip():
        clauses.append("a.county ILIKE %s")
        params.append(county.strip())
    if operator and operator.strip():
        clauses.append("a.operator ILIKE %s")
        params.append(f"%{operator.strip()}%")
    if record_type and record_type.strip() and record_type.casefold() != "all":
        clauses.append("a.record_type ILIKE %s")
        params.append(record_type.strip())
    if dataset_id:
        clauses.append("a.dataset_id = %s")
        params.append(dataset_id)
    if bbox:
        try:
            west, south, east, north = [float(value.strip()) for value in bbox.split(",")]
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="bbox must be west,south,east,north") from None
        if not (-180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= 90 and -90 <= north <= 90 and west < east and south < north):
            raise HTTPException(status_code=422, detail="bbox coordinates must be valid WGS84 bounds with west < east and south < north")
        clauses.append("ST_Intersects(a.geom, ST_MakeEnvelope(%s, %s, %s, %s, 4326))")
        params.extend([west, south, east, north])
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), params


ASSET_SELECT = """SELECT a.id::text AS id, a.dataset_id::text AS dataset_id, a.source_key, a.record_type,
       a.name, a.operator, a.county, a.status, ST_Y(a.geom)::float8 AS latitude,
       ST_X(a.geom)::float8 AS longitude, a.location_datum, a.location_reliability,
       a.location_granularity, a.attributes, d.name AS dataset_name, d.source_url,
       d.data_as_of::text AS data_as_of, d.rights_state, d.terms_label, d.sha256,
       d.first_retrieved_at::text AS dataset_retrieved_at
       FROM assets a JOIN datasets d ON d.id = a.dataset_id"""


@app.get("/api/v1/assets")
def assets(
    q: str | None = None,
    county: str | None = None,
    operator: str | None = None,
    record_type: str | None = None,
    bbox: str | None = None,
    dataset_id: UUID | None = None,
    limit: int = Query(250, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    where, params = _filters(q, county, operator, record_type, bbox, dataset_id)
    with db_connection() as conn:
        total = conn.execute("SELECT count(*)::int AS count FROM assets a" + where, params).fetchone()["count"]
        rows = conn.execute(ASSET_SELECT + where + " ORDER BY a.county NULLS LAST, a.name NULLS LAST, a.source_key LIMIT %s OFFSET %s", [*params, limit, offset]).fetchall()
    return {"count": total, "limit": limit, "offset": offset, "items": rows}


@app.get("/api/v1/assets/{asset_id}")
def asset_detail(asset_id: UUID) -> dict[str, Any]:
    with db_connection() as conn:
        row = conn.execute(ASSET_SELECT + " WHERE a.id = %s", [asset_id]).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="asset not found")
    return row


def _json_safe(values: dict[str, Any]) -> str:
    return json.dumps(values, ensure_ascii=False, default=str, separators=(",", ":"))


def _register_run(conn, *, name: str, source_url: str, data_as_of: date | None, rights_state: str, terms_label: str, sha256: str, filename: str) -> tuple[str, str]:
    dataset_id = str(uuid4())
    run_id = str(uuid4())
    row = conn.execute(
        """INSERT INTO datasets (id, name, source_url, data_as_of, rights_state, terms_label, sha256)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (name, source_url, sha256) DO UPDATE SET
             data_as_of = EXCLUDED.data_as_of, rights_state = EXCLUDED.rights_state,
             terms_label = EXCLUDED.terms_label
           RETURNING id::text AS id""",
        [dataset_id, name, source_url, data_as_of, rights_state, terms_label, sha256],
    ).fetchone()
    dataset_id = row["id"]
    conn.execute("INSERT INTO import_runs (id, dataset_id, filename) VALUES (%s, %s, %s)", [run_id, dataset_id, filename])
    return dataset_id, run_id


def _import_content(
    *, filename: str, content: bytes, name: str, source_url: str, data_as_of: date | None,
    rights_state: str, terms_label: str, coordinate_crs: str,
) -> dict[str, Any]:
    try:
        CRS.from_user_input(coordinate_crs)
    except Exception:
        raise HTTPException(status_code=422, detail="coordinate_crs must be a valid EPSG code or CRS name") from None
    sha256 = hashlib.sha256(content).hexdigest()
    try:
        rows = iter_input_rows(filename, content, coordinate_crs)
        with db_connection() as conn:
            with conn.transaction():
                dataset_id, run_id = _register_run(
                    conn, name=name.strip(), source_url=source_url.strip(), data_as_of=data_as_of,
                    rights_state=rights_state, terms_label=terms_label.strip(), sha256=sha256, filename=filename,
                )
                total = accepted = rejected = 0
                seen: set[str] = set()
                preview: list[dict[str, Any]] = []
                for row in rows:
                    total += 1
                    source_key = None
                    try:
                        if row.values.get("__parse_error"):
                            raise RowValidationError(str(row.values["__parse_error"]))
                        parsed = normalize_asset(row, coordinate_crs)
                        source_key = parsed.source_key
                        if source_key in seen:
                            raise RowValidationError("duplicate source identifier in this file")
                        seen.add(source_key)
                        conn.execute(
                            """INSERT INTO assets (id, dataset_id, source_key, record_type, name, operator, county, status,
                                      geom, location_datum, location_reliability, location_granularity, attributes)
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s),4326), %s, %s, %s, %s::jsonb)
                               ON CONFLICT (dataset_id, source_key) DO UPDATE SET record_type = EXCLUDED.record_type,
                                 name = EXCLUDED.name, operator = EXCLUDED.operator, county = EXCLUDED.county,
                                 status = EXCLUDED.status, geom = EXCLUDED.geom, location_datum = EXCLUDED.location_datum,
                                 location_reliability = EXCLUDED.location_reliability,
                                 location_granularity = EXCLUDED.location_granularity, attributes = EXCLUDED.attributes""",
                            [str(uuid4()), dataset_id, parsed.source_key, parsed.record_type, parsed.name,
                             parsed.operator, parsed.county, parsed.status, parsed.longitude, parsed.latitude,
                             parsed.location_datum, parsed.location_reliability, parsed.location_granularity,
                             _json_safe(parsed.attributes)],
                        )
                        accepted += 1
                    except (RowValidationError, ValueError, TypeError) as exc:
                        rejected += 1
                        reason = str(exc) or "row could not be normalized"
                        conn.execute(
                            "INSERT INTO import_issues (import_run_id, row_number, source_key, reason, raw_record) VALUES (%s, %s, %s, %s, %s::jsonb)",
                            [run_id, row.row_number, source_key, reason, _json_safe(row.values)],
                        )
                        if len(preview) < 25:
                            preview.append({"row_number": row.row_number, "source_key": source_key, "reason": reason})
                conn.execute(
                    "UPDATE import_runs SET total_rows = %s, accepted_rows = %s, rejected_rows = %s WHERE id = %s",
                    [total, accepted, rejected, run_id],
                )
        return {"import_id": run_id, "dataset_id": dataset_id, "filename": filename, "sha256": sha256,
                "total_rows": total, "accepted_rows": accepted, "rejected_rows": rejected, "issues_preview": preview}
    except ImportFormatError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@app.post("/api/v1/imports")
async def create_import(
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=160),
    source_url: str = Form("", max_length=1000),
    data_as_of: date | None = Form(None),
    rights_state: str = Form(...),
    terms_label: str = Form(..., min_length=1, max_length=240),
    coordinate_crs: str = Form("EPSG:4326", max_length=100),
) -> dict[str, Any]:
    if rights_state not in RIGHTS_STATES:
        raise HTTPException(status_code=422, detail=f"rights_state must be one of: {', '.join(sorted(RIGHTS_STATES))}")
    if not name.strip() or not terms_label.strip():
        raise HTTPException(status_code=422, detail="dataset name and terms label are required")
    parsed_source_url = urlparse(source_url.strip()) if source_url.strip() else None
    if parsed_source_url and parsed_source_url.scheme not in {"http", "https"}:
        raise HTTPException(status_code=422, detail="source_url must use http or https")
    if parsed_source_url and (not parsed_source_url.netloc or parsed_source_url.username or parsed_source_url.password or parsed_source_url.query or parsed_source_url.fragment):
        raise HTTPException(status_code=422, detail="source_url must be a public landing page without credentials, query tokens, or fragments")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"upload exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")
    if not content:
        raise HTTPException(status_code=422, detail="uploaded file is empty")
    result = _import_content(filename=file.filename or "upload", content=content, name=name,
                             source_url=source_url, data_as_of=data_as_of, rights_state=rights_state,
                             terms_label=terms_label, coordinate_crs=coordinate_crs)
    return {**result, "dataset_name": name.strip(), "rights_state": rights_state, "terms_label": terms_label.strip()}


@app.post("/api/v1/demo")
def load_demo() -> dict[str, Any]:
    try:
        content = SAMPLE_PATH.read_bytes()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"synthetic sample unavailable: {exc}") from None
    return _import_content(
        filename=SAMPLE_PATH.name, content=content, name="Synthetic Texas screening examples",
        source_url="", data_as_of=None, rights_state="synthetic",
        terms_label="Fabricated demonstration fixture; not operational, regulator, or vendor data.",
        coordinate_crs="EPSG:4326",
    )


@app.get("/api/v1/imports")
def imports(limit: int = Query(30, ge=1, le=100)) -> dict[str, Any]:
    with db_connection() as conn:
        rows = conn.execute(
            """SELECT r.id::text AS import_id, r.filename, r.retrieved_at::text AS retrieved_at,
                      r.total_rows, r.accepted_rows, r.rejected_rows, d.id::text AS dataset_id,
                      d.name AS dataset_name, d.source_url, d.data_as_of::text AS data_as_of,
                      d.rights_state, d.terms_label, d.sha256
               FROM import_runs r JOIN datasets d ON d.id = r.dataset_id
               ORDER BY r.retrieved_at DESC LIMIT %s""", [limit]
        ).fetchall()
    return {"items": rows}


@app.get("/api/v1/imports/{import_id}")
def import_detail(import_id: UUID) -> dict[str, Any]:
    with db_connection() as conn:
        run = conn.execute(
            """SELECT r.id::text AS import_id, r.filename, r.retrieved_at::text AS retrieved_at,
                      r.total_rows, r.accepted_rows, r.rejected_rows, d.id::text AS dataset_id,
                      d.name AS dataset_name, d.source_url, d.data_as_of::text AS data_as_of,
                      d.rights_state, d.terms_label, d.sha256
               FROM import_runs r JOIN datasets d ON d.id = r.dataset_id WHERE r.id = %s""", [import_id]
        ).fetchone()
        if not run:
            raise HTTPException(status_code=404, detail="import run not found")
        issues = conn.execute(
            "SELECT row_number, source_key, reason, raw_record FROM import_issues WHERE import_run_id = %s ORDER BY row_number LIMIT 500",
            [import_id],
        ).fetchall()
    return {**run, "issues": issues, "issues_truncated": run["rejected_rows"] > len(issues)}


def _export_rows(q: str | None, county: str | None, operator: str | None, record_type: str | None,
                 bbox: str | None, dataset_id: UUID | None = None):
    where, params = _filters(q, county, operator, record_type, bbox, dataset_id)
    with db_connection() as conn:
        return conn.execute(ASSET_SELECT + where + " ORDER BY a.county NULLS LAST, a.name NULLS LAST, a.source_key LIMIT 50000", params).fetchall()


@app.get("/api/v1/export")
def export_assets(format: str = "csv", q: str | None = None, county: str | None = None,
                  operator: str | None = None, record_type: str | None = None, bbox: str | None = None,
                  dataset_id: UUID | None = None):
    if format not in ALLOWED_EXPORTS:
        raise HTTPException(status_code=422, detail="format must be csv or geojson")
    rows = _export_rows(q, county, operator, record_type, bbox, dataset_id)
    if format == "geojson":
        features = []
        for row in rows:
            props = {key: row[key] for key in row.keys() if key not in ("id", "latitude", "longitude")}
            features.append({"type": "Feature", "id": row["id"], "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}, "properties": props})
        payload = json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, default=str)
        return Response(payload, media_type="application/geo+json", headers={"Content-Disposition": "attachment; filename=openenergy-export.geojson"})
    fields = ["id", "dataset_id", "source_key", "record_type", "name", "operator", "county", "status", "latitude", "longitude", "location_datum", "location_reliability", "location_granularity", "dataset_name", "source_url", "data_as_of", "rights_state", "terms_label", "sha256", "attributes"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, "attributes": json.dumps(row["attributes"], ensure_ascii=False, default=str)})
    return Response(stream.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=openenergy-export.csv"})
