from __future__ import annotations

import csv
import hashlib
import io
import json
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from urllib.parse import urlparse
from typing import Any, Literal
from uuid import UUID, uuid4

import psycopg
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from psycopg.rows import dict_row
from pyproj import CRS

from backend.app.catalog import load_catalog
from backend.app.config import CATALOG_PATH, DATABASE_URL, MAX_UPLOAD_BYTES, SAMPLE_PATH, SCHEMA_PATH
from backend.app.evidence import EvidenceFormatError, extract_document_pages, locate_quote
from backend.app.importer import ImportFormatError, RowValidationError, iter_input_rows, normalize_asset
from backend.app.jib_csv import MAX_JIB_CSV_BYTES, JibCsvImportError, normalize_jib_csv
from backend.app.registry import (
    RegistryFormatError,
    build_exact_match_candidates,
    iter_registry_rows,
    validate_entity_type,
)
from backend.app.workflows.engine import ENGINE_VERSION, WORKFLOWS, canonical_json, digest_json, validate_and_run


RIGHTS_STATES = {"documented", "public-record-terms-unverified", "user-provided", "synthetic"}
ALLOWED_EXPORTS = {"csv", "geojson"}
MAX_WORKFLOW_BODY_BYTES = 1_000_000
MAX_EVIDENCE_UPLOAD_BYTES = 15_000_000
MAX_ENTITY_MATCH_ROWS_PER_DATASET = 10_000
MAX_ENTITY_MATCH_CANDIDATES = 500
DOCUMENT_TYPES = {"title", "deal", "permit", "contract", "invoice", "research", "other"}
EVIDENCE_CATEGORIES = {"ownership", "interest", "obligation", "financial", "permit", "risk", "research", "other"}


class WorkflowExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: str = Field(min_length=1, max_length=100)
    inputs: dict[str, Any]
    source_refs: list[str] = Field(default_factory=list, max_length=100)


class WorkflowReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(pattern="^(approved|rejected)$")
    reviewer: str = Field(default="local user", min_length=1, max_length=120)
    note: str = Field(default="", max_length=2000)


class EntityLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_record_id: UUID
    to_record_id: UUID
    link_type: str = Field(min_length=1, max_length=80, pattern="^[a-z][a-z0-9_-]*$")
    confidence: float = Field(default=1, ge=0, le=1)
    method: str = Field(min_length=1, max_length=120)
    evidence_note: str = Field(default="", max_length=2000)


class EntityLinkReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["confirmed", "rejected"]
    reviewer: str = Field(default="local user", min_length=1, max_length=120)
    note: str = Field(default="", max_length=2000)


class SpatialAssetLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_asset_id: UUID
    to_asset_id: UUID


class SpatialAssetLinkReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["confirmed", "rejected"]
    reviewer: str = Field(default="local user", min_length=1, max_length=120)
    note: str = Field(min_length=3, max_length=2000)


class EntityMatchCandidatesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    left_dataset_id: UUID
    right_dataset_id: UUID
    entity_type: str = Field(min_length=1, max_length=50)
    left_field: str = Field(min_length=1, max_length=120)
    right_field: str = Field(min_length=1, max_length=120)
    limit: int = Field(default=200, ge=1, le=MAX_ENTITY_MATCH_CANDIDATES)


class EvidenceAnnotationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_number: int = Field(ge=1, le=500)
    quote: str = Field(min_length=1, max_length=8000)
    start_offset: int | None = Field(default=None, ge=0)
    category: Literal["ownership", "interest", "obligation", "financial", "permit", "risk", "research", "other"]
    note: str = Field(default="", max_length=2000)
    entity_record_id: UUID | None = None


class EvidenceReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected"]
    reviewer: str = Field(default="local user", min_length=1, max_length=120)
    note: str = Field(default="", max_length=2000)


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
    description="Local, provenance-first energy records, evidence documents, deterministic workflows and open product catalog.",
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


@app.get("/api/v1/registry/entities")
def registry_entities(
    entity_type: str | None = None,
    q: str | None = None,
    dataset_id: UUID | None = None,
    attribute_field: str | None = Query(None, min_length=1, max_length=120),
    attribute_value: str | None = Query(None, min_length=1, max_length=500),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []
    if entity_type:
        try:
            clauses.append("e.entity_type = %s")
            params.append(validate_entity_type(entity_type))
        except RegistryFormatError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
    if q and q.strip():
        term = f"%{q.strip()}%"
        clauses.append("(e.source_key ILIKE %s OR coalesce(e.name, '') ILIKE %s OR e.attributes::text ILIKE %s)")
        params.extend([term, term, term])
    if dataset_id:
        clauses.append("e.dataset_id = %s")
        params.append(dataset_id)
    attribute_field = attribute_field.strip() if attribute_field else None
    attribute_value = attribute_value.strip() if attribute_value else None
    if bool(attribute_field) != bool(attribute_value):
        raise HTTPException(status_code=422, detail="attribute_field and attribute_value must be supplied together")
    if attribute_field and attribute_value:
        clauses.append("lower(btrim(coalesce(e.attributes ->> %s, ''))) = lower(btrim(%s))")
        params.extend([attribute_field.strip(), attribute_value.strip()])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with db_connection() as conn:
        total = conn.execute("SELECT count(*)::int AS count FROM entity_records e" + where, params).fetchone()["count"]
        rows = conn.execute(
            """SELECT e.id::text AS id, e.dataset_id::text AS dataset_id, e.entity_type, e.source_key,
                      e.name, e.attributes, e.created_at::text AS created_at, d.name AS dataset_name,
                      d.source_url, d.data_as_of::text AS data_as_of, d.rights_state, d.terms_label, d.sha256
               FROM entity_records e JOIN datasets d ON d.id = e.dataset_id""" + where +
            " ORDER BY e.entity_type, e.name NULLS LAST, e.source_key LIMIT %s OFFSET %s",
            [*params, limit, offset],
        ).fetchall()
    return {"count": total, "limit": limit, "offset": offset, "items": rows}


@app.get("/api/v1/registry/datasets")
def registry_datasets() -> dict[str, Any]:
    with db_connection() as conn:
        rows = conn.execute(
            """SELECT d.id::text AS dataset_id, d.name, d.source_url,
                      d.data_as_of::text AS data_as_of, d.rights_state, d.terms_label, d.sha256,
                      count(e.id)::int AS entity_count,
                      array_agg(DISTINCT e.entity_type ORDER BY e.entity_type) AS entity_types
               FROM datasets d JOIN entity_records e ON e.dataset_id = d.id
               GROUP BY d.id ORDER BY d.name, d.id"""
        ).fetchall()
    return {"count": len(rows), "items": rows}


@app.post("/api/v1/registry/match-candidates")
def registry_match_candidates(request: EntityMatchCandidatesRequest) -> dict[str, Any]:
    if request.left_dataset_id == request.right_dataset_id:
        raise HTTPException(status_code=422, detail="choose two different datasets")
    try:
        entity_type = validate_entity_type(request.entity_type)
    except RegistryFormatError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    dataset_ids = [request.left_dataset_id, request.right_dataset_id]
    with db_connection() as conn:
        datasets = conn.execute(
            """SELECT id::text AS dataset_id, name, source_url, data_as_of::text AS data_as_of,
                      rights_state, terms_label, sha256
               FROM datasets WHERE id = ANY(%s)""",
            [dataset_ids],
        ).fetchall()
        if len(datasets) != 2:
            raise HTTPException(status_code=404, detail="both selected datasets must exist")

        row_counts = conn.execute(
            """SELECT dataset_id::text AS dataset_id, count(*)::int AS entity_count
               FROM entity_records WHERE dataset_id = ANY(%s) AND entity_type = %s
               GROUP BY dataset_id""",
            [dataset_ids, entity_type],
        ).fetchall()
        oversized = [row for row in row_counts if row["entity_count"] > MAX_ENTITY_MATCH_ROWS_PER_DATASET]
        if oversized:
            raise HTTPException(
                status_code=413,
                detail=(f"exact matching is bounded to {MAX_ENTITY_MATCH_ROWS_PER_DATASET} "
                        "records per selected dataset and entity type; split the source into smaller datasets"),
            )

        records = conn.execute(
            """SELECT e.id::text AS id, e.dataset_id::text AS dataset_id, e.entity_type,
                      e.source_key, e.name, e.attributes, d.name AS dataset_name, d.source_url,
                      d.data_as_of::text AS data_as_of, d.rights_state, d.terms_label, d.sha256
               FROM entity_records e JOIN datasets d ON d.id = e.dataset_id
               WHERE e.dataset_id = ANY(%s) AND e.entity_type = %s
               ORDER BY e.dataset_id, e.source_key, e.id""",
            [dataset_ids, entity_type],
        ).fetchall()

    left_records = [row for row in records if row["dataset_id"] == str(request.left_dataset_id)]
    right_records = [row for row in records if row["dataset_id"] == str(request.right_dataset_id)]
    result = build_exact_match_candidates(
        left_records,
        right_records,
        left_field=request.left_field,
        right_field=request.right_field,
        limit=request.limit,
    )
    dataset_by_id = {row["dataset_id"]: row for row in datasets}
    return {
        "entity_type": entity_type,
        "left_dataset": dataset_by_id[str(request.left_dataset_id)],
        "right_dataset": dataset_by_id[str(request.right_dataset_id)],
        "left_field": request.left_field,
        "right_field": request.right_field,
        "normalization": "Unicode NFKC, trim surrounding whitespace, then casefold; exact equality only",
        "matching_method": "exact-normalized-field-equality",
        **result,
    }


@app.get("/api/v1/registry/entities/{record_id}")
def registry_entity_detail(record_id: UUID) -> dict[str, Any]:
    with db_connection() as conn:
        row = conn.execute(
            """SELECT e.id::text AS id, e.dataset_id::text AS dataset_id, e.entity_type, e.source_key,
                      e.name, e.attributes, e.created_at::text AS created_at, d.name AS dataset_name,
                      d.source_url, d.data_as_of::text AS data_as_of, d.rights_state, d.terms_label, d.sha256
               FROM entity_records e JOIN datasets d ON d.id = e.dataset_id WHERE e.id = %s""", [record_id],
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="registry entity not found")
        links = conn.execute(
            """SELECT l.id::text AS id, l.link_type, l.confidence::float8 AS confidence, l.method, l.state,
                      l.evidence_note, l.created_at::text AS created_at,
                      f.id::text AS from_record_id, f.entity_type AS from_entity_type, f.source_key AS from_source_key, f.name AS from_name,
                      t.id::text AS to_record_id, t.entity_type AS to_entity_type, t.source_key AS to_source_key, t.name AS to_name
               FROM entity_links l JOIN entity_records f ON f.id = l.from_record_id
               JOIN entity_records t ON t.id = l.to_record_id
               WHERE l.from_record_id = %s OR l.to_record_id = %s ORDER BY l.created_at DESC LIMIT 100""",
            [record_id, record_id],
        ).fetchall()
    return {**row, "links": links}


@app.post("/api/v1/registry/import")
async def registry_import(
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=160),
    entity_type: str = Form(..., min_length=1, max_length=50),
    source_key_field: str = Form("id", min_length=1, max_length=120),
    name_field: str = Form("", max_length=120),
    source_url: str = Form("", max_length=1000),
    data_as_of: date | None = Form(None),
    rights_state: str = Form(...),
    terms_label: str = Form(..., min_length=1, max_length=240),
) -> dict[str, Any]:
    if rights_state not in RIGHTS_STATES:
        raise HTTPException(status_code=422, detail=f"rights_state must be one of: {', '.join(sorted(RIGHTS_STATES))}")
    if not name.strip() or not terms_label.strip():
        raise HTTPException(status_code=422, detail="dataset name and terms label are required")
    try:
        entity_type = validate_entity_type(entity_type)
    except RegistryFormatError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if not source_key_field.strip():
        raise HTTPException(status_code=422, detail="source_key_field is required")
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

    filename = file.filename or "registry-upload"
    try:
        rows = iter_registry_rows(filename, content, source_key_field.strip(), name_field.strip() or None)
        with db_connection() as conn:
            with conn.transaction():
                dataset_id, run_id = _register_run(
                    conn, name=name.strip(), source_url=source_url.strip(), data_as_of=data_as_of,
                    rights_state=rights_state, terms_label=terms_label.strip(),
                    sha256=hashlib.sha256(content).hexdigest(), filename=filename,
                )
                total = accepted = rejected = 0
                seen: set[str] = set()
                preview: list[dict[str, Any]] = []
                for row in rows:
                    total += 1
                    reason = row.parse_error
                    if row.source_key and row.source_key in seen:
                        reason = "duplicate source identifier in this file"
                    elif row.source_key:
                        seen.add(row.source_key)
                    if reason:
                        rejected += 1
                        conn.execute(
                            "INSERT INTO import_issues (import_run_id, row_number, source_key, reason, raw_record) VALUES (%s, %s, %s, %s, %s::jsonb)",
                            [run_id, row.row_number, row.source_key, reason, _json_safe(row.attributes)],
                        )
                        if len(preview) < 25:
                            preview.append({"row_number": row.row_number, "source_key": row.source_key, "reason": reason})
                        continue
                    conn.execute(
                        """INSERT INTO entity_records (id, dataset_id, entity_type, source_key, name, attributes)
                           VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                           ON CONFLICT (dataset_id, entity_type, source_key) DO UPDATE SET
                             name = EXCLUDED.name, attributes = EXCLUDED.attributes""",
                        [uuid4(), dataset_id, entity_type, row.source_key, row.name, _json_safe(row.attributes)],
                    )
                    accepted += 1
                conn.execute(
                    "UPDATE import_runs SET total_rows = %s, accepted_rows = %s, rejected_rows = %s WHERE id = %s",
                    [total, accepted, rejected, run_id],
                )
        return {
            "import_id": str(run_id), "dataset_id": dataset_id, "filename": filename,
            "entity_type": entity_type, "source_key_field": source_key_field.strip(),
            "sha256": hashlib.sha256(content).hexdigest(), "total_rows": total,
            "accepted_rows": accepted, "rejected_rows": rejected, "issues_preview": preview,
            "rights_state": rights_state, "terms_label": terms_label.strip(),
        }
    except RegistryFormatError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@app.post("/api/v1/registry/links")
def propose_entity_link(request: EntityLinkRequest) -> dict[str, Any]:
    if request.from_record_id == request.to_record_id:
        raise HTTPException(status_code=422, detail="an entity cannot be linked to itself")
    link_id = uuid4()
    with db_connection() as conn:
        exists = conn.execute(
            "SELECT count(*)::int AS count FROM entity_records WHERE id = ANY(%s)",
            [[request.from_record_id, request.to_record_id]],
        ).fetchone()["count"]
        if exists != 2:
            raise HTTPException(status_code=404, detail="both registry entities must exist")
        try:
            conn.execute(
                """INSERT INTO entity_links
                   (id, from_record_id, to_record_id, link_type, confidence, method, state, evidence_note)
                   VALUES (%s, %s, %s, %s, %s, %s, 'proposed', %s)""",
                [link_id, request.from_record_id, request.to_record_id, request.link_type,
                 request.confidence, request.method.strip(), request.evidence_note.strip()],
            )
        except psycopg.errors.UniqueViolation:
            raise HTTPException(status_code=409, detail="this link has already been proposed") from None
    return {"id": str(link_id), "state": "proposed", "link_type": request.link_type, "confidence": request.confidence}


@app.get("/api/v1/registry/links")
def registry_links(record_id: UUID | None = None, state: str | None = None, limit: int = Query(100, ge=1, le=1000)) -> dict[str, Any]:
    if state and state not in {"proposed", "confirmed", "rejected"}:
        raise HTTPException(status_code=422, detail="state must be proposed, confirmed, or rejected")
    clauses: list[str] = []
    params: list[Any] = []
    if record_id:
        clauses.append("(l.from_record_id = %s OR l.to_record_id = %s)")
        params.extend([record_id, record_id])
    if state:
        clauses.append("l.state = %s")
        params.append(state)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with db_connection() as conn:
        rows = conn.execute(
            """SELECT l.id::text AS id, l.link_type, l.confidence::float8 AS confidence, l.method, l.state,
                      l.evidence_note, l.created_at::text AS created_at, l.reviewed_at::text AS reviewed_at,
                      f.id::text AS from_record_id, f.entity_type AS from_entity_type, f.source_key AS from_source_key, f.name AS from_name,
                      t.id::text AS to_record_id, t.entity_type AS to_entity_type, t.source_key AS to_source_key, t.name AS to_name
               FROM entity_links l JOIN entity_records f ON f.id = l.from_record_id
               JOIN entity_records t ON t.id = l.to_record_id""" + where + " ORDER BY l.created_at DESC LIMIT %s",
            [*params, limit],
        ).fetchall()
    return {"count": len(rows), "items": rows}


@app.post("/api/v1/registry/links/{link_id}/review")
def review_entity_link(link_id: UUID, request: EntityLinkReviewRequest) -> dict[str, Any]:
    with db_connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT id FROM entity_links WHERE id = %s FOR UPDATE", [link_id]).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="entity link not found")
            conn.execute("UPDATE entity_links SET state = %s, reviewed_at = now() WHERE id = %s", [request.decision, link_id])
            conn.execute(
                "INSERT INTO entity_link_reviews (entity_link_id, decision, reviewer, note) VALUES (%s, %s, %s, %s)",
                [link_id, request.decision, request.reviewer.strip(), request.note.strip()],
            )
    return {"id": str(link_id), "state": request.decision, "reviewer": request.reviewer.strip()}


@app.post("/api/v1/evidence-documents")
async def create_evidence_document(
    file: UploadFile = File(...),
    title: str = Form("", max_length=200),
    document_type: str = Form(...),
    source_url: str = Form("", max_length=1000),
    data_as_of: date | None = Form(None),
    rights_state: str = Form(...),
    terms_label: str = Form(..., min_length=1, max_length=240),
    entity_record_id: str = Form("", max_length=36),
) -> dict[str, Any]:
    filename = (file.filename or "document").replace("\\", "/").split("/")[-1]
    if document_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=422, detail=f"document_type must be one of: {', '.join(sorted(DOCUMENT_TYPES))}")
    if rights_state not in RIGHTS_STATES:
        raise HTTPException(status_code=422, detail=f"rights_state must be one of: {', '.join(sorted(RIGHTS_STATES))}")
    if not terms_label.strip():
        raise HTTPException(status_code=422, detail="terms_label is required")
    parsed_source_url = urlparse(source_url.strip()) if source_url.strip() else None
    if parsed_source_url and parsed_source_url.scheme not in {"http", "https"}:
        raise HTTPException(status_code=422, detail="source_url must use http or https")
    if parsed_source_url and (not parsed_source_url.netloc or parsed_source_url.username or parsed_source_url.password or parsed_source_url.query or parsed_source_url.fragment):
        raise HTTPException(status_code=422, detail="source_url must be a public landing page without credentials, query tokens, or fragments")
    linked_entity_id = None
    if entity_record_id.strip():
        try:
            linked_entity_id = UUID(entity_record_id.strip())
        except ValueError:
            raise HTTPException(status_code=422, detail="entity_record_id must be a registry entity UUID") from None
    content = await file.read(MAX_EVIDENCE_UPLOAD_BYTES + 1)
    if len(content) > MAX_EVIDENCE_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="evidence upload exceeds 15 MB")
    try:
        media_type, pages = extract_document_pages(filename, content)
    except EvidenceFormatError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    sha256 = hashlib.sha256(content).hexdigest()
    document_id = uuid4()
    title_value = title.strip() or filename.rsplit(".", 1)[0]
    with db_connection() as conn:
        if linked_entity_id and not conn.execute("SELECT id FROM entity_records WHERE id = %s", [linked_entity_id]).fetchone():
            raise HTTPException(status_code=404, detail="linked registry entity not found")
        conn.execute(
            """INSERT INTO evidence_documents
               (id, title, document_type, original_filename, media_type, source_url, data_as_of,
                rights_state, terms_label, sha256, extracted_pages, extracted_chars, entity_record_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)""",
            [document_id, title_value, document_type, filename, media_type, source_url.strip(), data_as_of,
             rights_state, terms_label.strip(), sha256, json.dumps(pages, ensure_ascii=False), sum(map(len, pages)), linked_entity_id],
        )
    return {
        "document_id": str(document_id), "title": title_value, "document_type": document_type,
        "original_filename": filename, "media_type": media_type, "page_count": len(pages),
        "extracted_chars": sum(map(len, pages)), "sha256": sha256,
        "rights_state": rights_state, "entity_record_id": str(linked_entity_id) if linked_entity_id else None,
    }


@app.get("/api/v1/evidence-documents")
def evidence_documents(
    q: str | None = None,
    document_type: str | None = None,
    limit: int = Query(100, ge=1, le=500),
) -> dict[str, Any]:
    if document_type and document_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=422, detail=f"document_type must be one of: {', '.join(sorted(DOCUMENT_TYPES))}")
    clauses: list[str] = []
    params: list[Any] = []
    if q and q.strip():
        term = f"%{q.strip()}%"
        clauses.append("(d.title ILIKE %s OR d.original_filename ILIKE %s OR d.extracted_pages::text ILIKE %s)")
        params.extend([term, term, term])
    if document_type:
        clauses.append("d.document_type = %s")
        params.append(document_type)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with db_connection() as conn:
        rows = conn.execute(
            """SELECT d.id::text AS document_id, d.title, d.document_type, d.original_filename,
                      d.media_type, d.source_url, d.data_as_of::text AS data_as_of, d.rights_state,
                      d.terms_label, d.sha256, jsonb_array_length(d.extracted_pages)::int AS page_count,
                      d.extracted_chars, d.created_at::text AS created_at, d.entity_record_id::text AS entity_record_id,
                      e.name AS entity_name
               FROM evidence_documents d LEFT JOIN entity_records e ON e.id = d.entity_record_id""" + where +
               " ORDER BY d.created_at DESC LIMIT %s", [*params, limit],
        ).fetchall()
    return {"count": len(rows), "items": rows}


@app.get("/api/v1/evidence-documents/{document_id}")
def evidence_document_detail(document_id: UUID) -> dict[str, Any]:
    with db_connection() as conn:
        document = conn.execute(
            """SELECT d.id::text AS document_id, d.title, d.document_type, d.original_filename,
                      d.media_type, d.source_url, d.data_as_of::text AS data_as_of, d.rights_state,
                      d.terms_label, d.sha256, d.extracted_pages, d.extracted_chars,
                      d.created_at::text AS created_at, d.entity_record_id::text AS entity_record_id,
                      e.name AS entity_name
               FROM evidence_documents d LEFT JOIN entity_records e ON e.id = d.entity_record_id
               WHERE d.id = %s""", [document_id],
        ).fetchone()
        if not document:
            raise HTTPException(status_code=404, detail="evidence document not found")
        annotations = conn.execute(
            """SELECT a.id::text AS annotation_id, a.page_number, a.start_offset, a.end_offset,
                      a.quote, a.category, a.note, a.entity_record_id::text AS entity_record_id,
                      e.name AS entity_name, a.source_sha256, a.state, a.created_at::text AS created_at,
                      a.reviewed_at::text AS reviewed_at,
                      COALESCE(jsonb_agg(jsonb_build_object('decision', r.decision, 'reviewer', r.reviewer,
                        'note', r.note, 'created_at', r.created_at::text)) FILTER (WHERE r.id IS NOT NULL), '[]'::jsonb) AS reviews
               FROM evidence_annotations a
               LEFT JOIN entity_records e ON e.id = a.entity_record_id
               LEFT JOIN evidence_annotation_reviews r ON r.annotation_id = a.id
               WHERE a.document_id = %s
               GROUP BY a.id, e.name ORDER BY a.page_number, a.start_offset""", [document_id],
        ).fetchall()
    return {**document, "annotations": annotations}


@app.post("/api/v1/evidence-documents/{document_id}/annotations")
def create_evidence_annotation(document_id: UUID, request: EvidenceAnnotationRequest) -> dict[str, Any]:
    with db_connection() as conn:
        with conn.transaction():
            document = conn.execute(
                "SELECT id, extracted_pages, sha256, entity_record_id FROM evidence_documents WHERE id = %s FOR SHARE",
                [document_id],
            ).fetchone()
            if not document:
                raise HTTPException(status_code=404, detail="evidence document not found")
            pages = document["extracted_pages"]
            if request.page_number > len(pages):
                raise HTTPException(status_code=422, detail="page_number is outside this document")
            entity_id = request.entity_record_id or document["entity_record_id"]
            if entity_id and not conn.execute("SELECT id FROM entity_records WHERE id = %s", [entity_id]).fetchone():
                raise HTTPException(status_code=404, detail="linked registry entity not found")
            try:
                start_offset, end_offset = locate_quote(pages[request.page_number - 1], request.quote, request.start_offset)
            except EvidenceFormatError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from None
            annotation_id = uuid4()
            conn.execute(
                """INSERT INTO evidence_annotations
                   (id, document_id, page_number, start_offset, end_offset, quote, category, note,
                    entity_record_id, source_sha256, state)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending_review')""",
                [annotation_id, document_id, request.page_number, start_offset, end_offset,
                 request.quote, request.category, request.note.strip(), entity_id, document["sha256"]],
            )
    return {"annotation_id": str(annotation_id), "document_id": str(document_id), "page_number": request.page_number,
            "start_offset": start_offset, "end_offset": end_offset, "quote": request.quote,
            "category": request.category, "state": "pending_review", "source_sha256": document["sha256"]}


@app.post("/api/v1/evidence-annotations/{annotation_id}/review")
def review_evidence_annotation(annotation_id: UUID, request: EvidenceReviewRequest) -> dict[str, Any]:
    with db_connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT id FROM evidence_annotations WHERE id = %s FOR UPDATE", [annotation_id]).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="evidence annotation not found")
            conn.execute("UPDATE evidence_annotations SET state = %s, reviewed_at = now() WHERE id = %s", [request.decision, annotation_id])
            conn.execute(
                "INSERT INTO evidence_annotation_reviews (annotation_id, decision, reviewer, note) VALUES (%s, %s, %s, %s)",
                [annotation_id, request.decision, request.reviewer.strip(), request.note.strip()],
            )
    return {"annotation_id": str(annotation_id), "state": request.decision, "reviewer": request.reviewer.strip()}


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
       a.name, a.operator, a.county, a.status,
       CASE WHEN GeometryType(a.geom) = 'POINT' THEN ST_Y(a.geom)::float8 END AS latitude,
       CASE WHEN GeometryType(a.geom) = 'POINT' THEN ST_X(a.geom)::float8 END AS longitude,
       GeometryType(a.geom) AS geometry_type, ST_AsGeoJSON(a.geom, 15, 0)::jsonb AS geometry,
       a.location_datum, a.location_reliability,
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


SPATIAL_LINK_TYPE = "incident_source_license_to_pipeline_license"


@app.get("/api/v1/assets/{asset_id}/link-candidates")
def spatial_asset_link_candidates(asset_id: UUID) -> dict[str, Any]:
    with db_connection() as conn:
        incident = conn.execute(
            """SELECT a.id::text AS id, a.record_type, a.source_key, a.attributes,
                      d.source_url, d.sha256, d.rights_state, d.terms_label
               FROM assets a JOIN datasets d ON d.id = a.dataset_id WHERE a.id = %s""", [asset_id]
        ).fetchone()
        if not incident:
            raise HTTPException(status_code=404, detail="asset not found")
        if incident["record_type"] != "reported_incident":
            raise HTTPException(status_code=422, detail="candidate links are currently supported for reported incidents")
        license_number = str((incident["attributes"] or {}).get("SOURCELICENCENUMBER") or "").strip()
        if not license_number:
            return {
                "source_asset_id": str(asset_id), "source_key": incident["source_key"],
                "match_value": None, "candidate_count": 0, "ambiguous": False,
                "automatic_link_created": False, "reason": "The incident source does not supply a source pipeline licence number.",
                "items": [],
            }
        candidates = conn.execute(
            ASSET_SELECT + " WHERE a.record_type = 'pipeline' AND btrim(a.attributes->>'LICENCENUMBER') = %s "
            "ORDER BY a.source_key LIMIT 201", [license_number],
        ).fetchall()
        if len(candidates) > 200:
            raise HTTPException(status_code=413, detail="source licence match exceeds 200 pipeline segments")
        link_rows = conn.execute(
            """SELECT id::text AS link_id, to_asset_id::text AS to_asset_id, state, reviewer,
                      review_note, evidence_note, reviewed_at::text AS reviewed_at
               FROM spatial_asset_links WHERE from_asset_id = %s AND link_type = %s""",
            [asset_id, SPATIAL_LINK_TYPE],
        ).fetchall()
    links_by_asset = {row["to_asset_id"]: row for row in link_rows}
    items = []
    for candidate in candidates:
        link = links_by_asset.get(str(candidate["id"]))
        items.append({**candidate, "link": link})
    return {
        "source_asset_id": str(asset_id), "source_key": incident["source_key"],
        "match_value": license_number, "from_field": "SOURCELICENCENUMBER",
        "to_field": "LICENCENUMBER", "method": "exact equality of publisher-reported licence fields",
        "candidate_count": len(items), "ambiguous": len(items) > 1,
        "automatic_link_created": False,
        "reason": "Matching licence values produce candidates only; segment-level attribution requires source review.",
        "items": items,
    }


@app.post("/api/v1/assets/links")
def propose_spatial_asset_link(request: SpatialAssetLinkRequest) -> dict[str, Any]:
    if request.from_asset_id == request.to_asset_id:
        raise HTTPException(status_code=422, detail="an asset cannot be linked to itself")
    with db_connection() as conn:
        rows = conn.execute(
            """SELECT id::text AS id, record_type, source_key, attributes
               FROM assets WHERE id = ANY(%s)""", [[request.from_asset_id, request.to_asset_id]],
        ).fetchall()
        if len(rows) != 2:
            raise HTTPException(status_code=404, detail="both spatial records must exist")
        by_id = {str(row["id"]): row for row in rows}
        incident = by_id.get(str(request.from_asset_id))
        pipeline = by_id.get(str(request.to_asset_id))
        if not incident or incident["record_type"] != "reported_incident" or not pipeline or pipeline["record_type"] != "pipeline":
            raise HTTPException(status_code=422, detail="links must run from a reported incident to a pipeline segment")
        match_value = str((incident["attributes"] or {}).get("SOURCELICENCENUMBER") or "").strip()
        pipeline_license = str((pipeline["attributes"] or {}).get("LICENCENUMBER") or "").strip()
        if not match_value or match_value != pipeline_license:
            raise HTTPException(status_code=422, detail="source licence fields do not match exactly; proximity is not accepted as link evidence")
        link_id = uuid4()
        evidence_note = (
            f"Reported source field SOURCELICENCENUMBER={match_value} exactly equals pipeline source field LICENCENUMBER={pipeline_license}. "
            "This supports a reviewable candidate only and does not establish incident causation or segment-level attribution."
        )
        try:
            conn.execute(
                """INSERT INTO spatial_asset_links
                   (id, from_asset_id, to_asset_id, link_type, match_value, from_field, to_field, method, evidence_note, state)
                   VALUES (%s, %s, %s, %s, %s, 'SOURCELICENCENUMBER', 'LICENCENUMBER',
                           'exact source-field equality', %s, 'proposed')""",
                [link_id, request.from_asset_id, request.to_asset_id, SPATIAL_LINK_TYPE, match_value, evidence_note],
            )
        except psycopg.errors.UniqueViolation:
            raise HTTPException(status_code=409, detail="this candidate link has already been proposed") from None
    return {"id": str(link_id), "state": "proposed", "link_type": SPATIAL_LINK_TYPE,
            "match_value": match_value, "evidence_note": evidence_note}


@app.post("/api/v1/assets/links/{link_id}/review")
def review_spatial_asset_link(link_id: UUID, request: SpatialAssetLinkReviewRequest) -> dict[str, Any]:
    reviewer = request.reviewer.strip()
    note = request.note.strip()
    with db_connection() as conn:
        with conn.transaction():
            link = conn.execute(
                "SELECT id FROM spatial_asset_links WHERE id = %s FOR UPDATE", [link_id]
            ).fetchone()
            if not link:
                raise HTTPException(status_code=404, detail="spatial candidate link not found")
            conn.execute(
                """UPDATE spatial_asset_links SET state = %s, reviewer = %s, review_note = %s, reviewed_at = now()
                   WHERE id = %s""", [request.decision, reviewer, note, link_id],
            )
            conn.execute(
                """INSERT INTO spatial_asset_link_reviews
                   (spatial_asset_link_id, decision, reviewer, note) VALUES (%s, %s, %s, %s)""",
                [link_id, request.decision, reviewer, note],
            )
    return {"id": str(link_id), "state": request.decision, "reviewer": reviewer, "note": note}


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
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s),4326), %s, %s, %s, %s::jsonb)
                               ON CONFLICT (dataset_id, source_key) DO UPDATE SET record_type = EXCLUDED.record_type,
                                 name = EXCLUDED.name, operator = EXCLUDED.operator, county = EXCLUDED.county,
                                 status = EXCLUDED.status, geom = EXCLUDED.geom, location_datum = EXCLUDED.location_datum,
                                 location_reliability = EXCLUDED.location_reliability,
                                 location_granularity = EXCLUDED.location_granularity, attributes = EXCLUDED.attributes""",
                            [str(uuid4()), dataset_id, parsed.source_key, parsed.record_type, parsed.name,
                             parsed.operator, parsed.county, parsed.status, _json_safe(parsed.geometry),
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
        source_url="https://github.com/stancsz/open-energy-intelligence/blob/main/data/sample/texas-synthetic-assets.geojson",
        data_as_of=None, rights_state="synthetic",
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
                 bbox: str | None, dataset_id: UUID | None = None, limit: int = 50_000):
    where, params = _filters(q, county, operator, record_type, bbox, dataset_id)
    with db_connection() as conn:
        return conn.execute(ASSET_SELECT + where + " ORDER BY a.county NULLS LAST, a.name NULLS LAST, a.source_key LIMIT %s", [*params, limit + 1]).fetchall()


@app.get("/api/v1/export")
def export_assets(format: str = "csv", q: str | None = None, county: str | None = None,
                  operator: str | None = None, record_type: str | None = None, bbox: str | None = None,
                  dataset_id: UUID | None = None, max_rows: int = 50_000):
    if format not in ALLOWED_EXPORTS:
        raise HTTPException(status_code=422, detail="format must be csv or geojson")
    if not 1 <= max_rows <= 50_000:
        raise HTTPException(status_code=422, detail="max_rows must be between 1 and 50000")
    rows = _export_rows(q, county, operator, record_type, bbox, dataset_id, max_rows)
    if len(rows) > max_rows:
        raise HTTPException(status_code=413, detail=f"export exceeds {max_rows} rows; narrow the filters")
    if format == "geojson":
        features = []
        for row in rows:
            props = {key: row[key] for key in row.keys() if key not in ("id", "latitude", "longitude", "geometry", "geometry_type")}
            features.append({"type": "Feature", "id": row["id"], "geometry": row["geometry"], "properties": props})
        payload = json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, default=str)
        return Response(payload, media_type="application/geo+json", headers={"Content-Disposition": "attachment; filename=openenergy-export.geojson"})
    fields = ["id", "dataset_id", "source_key", "record_type", "name", "operator", "county", "status", "geometry_type", "latitude", "longitude", "geometry", "location_datum", "location_reliability", "location_granularity", "dataset_name", "source_url", "data_as_of", "rights_state", "terms_label", "sha256", "attributes"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, "geometry": json.dumps(row["geometry"], ensure_ascii=False, default=str),
                         "attributes": json.dumps(row["attributes"], ensure_ascii=False, default=str)})
    return Response(stream.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=openenergy-export.csv"})


@app.get("/api/v1/cases/export")
def export_case_bundle(
    q: str | None = None,
    county: str | None = None,
    operator: str | None = None,
    record_type: str | None = None,
    bbox: str | None = None,
    dataset_id: UUID | None = None,
    source_keys: list[str] = Query(default=[], max_length=1000),
) -> Response:
    """Export a GeoJSON case bundle with the exact selection and provenance receipt."""
    where, params = _filters(q, county, operator, record_type, bbox, dataset_id)
    selected_keys = sorted(set(key.strip() for key in source_keys if key.strip()))
    if source_keys and not selected_keys:
        raise HTTPException(status_code=422, detail="source_keys must contain at least one non-empty key")
    if selected_keys:
        where += (" AND " if where else " WHERE ") + "a.source_key = ANY(%s)"
        params.append(selected_keys)

    with db_connection() as conn:
        rows = conn.execute(
            ASSET_SELECT + where + " ORDER BY a.dataset_id, a.source_key LIMIT 50001", params
        ).fetchall()
        if len(rows) > 50_000:
            raise HTTPException(status_code=413, detail="case selection exceeds 50,000 rows; narrow the filters")
        selected_asset_ids = [UUID(str(row["id"])) for row in rows]
        spatial_links = conn.execute(
            """SELECT l.id::text AS id, l.link_type, l.match_value, l.from_field, l.to_field,
                      l.method, l.evidence_note, l.state, l.reviewer, l.review_note,
                      l.created_at::text AS created_at, l.reviewed_at::text AS reviewed_at,
                      f.id::text AS from_asset_id, f.source_key AS from_source_key,
                      fd.name AS from_dataset_name, fd.source_url AS from_source_url, fd.sha256 AS from_sha256,
                      t.id::text AS to_asset_id, t.source_key AS to_source_key,
                      td.name AS to_dataset_name, td.source_url AS to_source_url, td.sha256 AS to_sha256
               FROM spatial_asset_links l
               JOIN assets f ON f.id = l.from_asset_id JOIN datasets fd ON fd.id = f.dataset_id
               JOIN assets t ON t.id = l.to_asset_id JOIN datasets td ON td.id = t.dataset_id
               WHERE l.from_asset_id = ANY(%s) AND l.to_asset_id = ANY(%s)
               ORDER BY l.created_at, l.id""",
            [selected_asset_ids, selected_asset_ids],
        ).fetchall() if selected_asset_ids else []
        review_rows = conn.execute(
            """SELECT spatial_asset_link_id::text AS link_id, decision, reviewer, note,
                      created_at::text AS created_at
               FROM spatial_asset_link_reviews WHERE spatial_asset_link_id = ANY(%s) ORDER BY id""",
            [[UUID(row["id"]) for row in spatial_links]],
        ).fetchall() if spatial_links else []
    if not rows:
        raise HTTPException(status_code=404, detail="case selection has no matching records")

    geometry_counts: dict[str, int] = {}
    sources: dict[str, dict[str, Any]] = {}
    quality_notes: set[str] = set()
    unverified_sources: set[str] = set()
    features: list[dict[str, Any]] = []
    selected_records: list[dict[str, str]] = []
    for row in rows:
        geometry_type = str(row["geometry_type"])
        geometry_counts[geometry_type] = geometry_counts.get(geometry_type, 0) + 1
        dataset_key = str(row["dataset_id"])
        source = sources.setdefault(dataset_key, {
            "dataset_id": dataset_key,
            "dataset_name": row["dataset_name"],
            "source_url": row["source_url"],
            "data_as_of": row["data_as_of"],
            "rights_state": row["rights_state"],
            "terms_label": row["terms_label"],
            "sha256": row["sha256"],
            "record_count": 0,
            "geometry_types": {},
        })
        source["record_count"] += 1
        source["geometry_types"][geometry_type] = source["geometry_types"].get(geometry_type, 0) + 1
        if row["location_granularity"]:
            quality_notes.add(str(row["location_granularity"]))
        if row["rights_state"] != "documented":
            unverified_sources.add(dataset_key)
        selected_records.append({"dataset_id": dataset_key, "source_key": row["source_key"]})
        properties = {key: row[key] for key in row.keys() if key not in ("id", "latitude", "longitude", "geometry", "geometry_type")}
        features.append({"type": "Feature", "id": row["id"], "geometry": row["geometry"], "properties": properties})

    filter_receipt: dict[str, Any] = {}
    for key, value in (("q", q), ("county", county), ("operator", operator), ("record_type", record_type), ("dataset_id", str(dataset_id) if dataset_id else None)):
        if value:
            filter_receipt[key] = value
    if bbox:
        filter_receipt["bbox_wgs84"] = [float(value.strip()) for value in bbox.split(",")]
    if selected_keys:
        filter_receipt["requested_source_keys"] = selected_keys

    reviews_by_link: dict[str, list[dict[str, str]]] = {}
    for review in review_rows:
        reviews_by_link.setdefault(review["link_id"], []).append({
            "decision": review["decision"], "reviewer": review["reviewer"],
            "note": review["note"], "created_at": review["created_at"],
        })
    link_state_counts: dict[str, int] = {}
    for link in spatial_links:
        link_state_counts[link["state"]] = link_state_counts.get(link["state"], 0) + 1
        link["reviews"] = reviews_by_link.get(link["id"], [])

    case_manifest = {
        "schema_version": "openenergy.case/v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "selection": {
            "filters": filter_receipt,
            "matched_record_count": len(rows),
            "source_records": selected_records,
            "geometry_counts": dict(sorted(geometry_counts.items())),
            "truncated": False,
        },
        "sources": sorted(sources.values(), key=lambda item: item["dataset_id"]),
        "relationships": {
            "count": len(spatial_links),
            "state_counts": dict(sorted(link_state_counts.items())),
            "items": spatial_links,
            "selection_rule": "Only links whose two endpoint records are both in this exact case selection are included.",
        },
        "quality_report": {
            "location_notes": sorted(quality_notes),
            "rights_not_documented_dataset_ids": sorted(unverified_sources),
            "interpretation": "Spatial coincidence and proximity are not verified entity relationships. Source-field matches remain proposed until human review. Review source terms, dates, location notes, and original records before relying on a case.",
        },
    }
    payload = json.dumps({"type": "FeatureCollection", "openenergy_case": case_manifest, "features": features}, ensure_ascii=False, default=str)
    return Response(payload, media_type="application/geo+json", headers={"Content-Disposition": "attachment; filename=openenergy-case-bundle.geojson"})


def _create_workflow_run(request: WorkflowExecutionRequest, replay_of: UUID | None = None) -> dict[str, Any]:
    try:
        if len(canonical_json(request.model_dump(mode="json"))) > MAX_WORKFLOW_BODY_BYTES:
            raise HTTPException(status_code=413, detail="workflow request exceeds 1 MB limit")
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="workflow request must contain finite JSON values") from None
    try:
        definition, normalized_inputs, output = validate_and_run(request.workflow_id, request.inputs)
    except KeyError:
        raise HTTPException(status_code=404, detail="workflow not found") from None
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail={"message": "workflow input validation failed", "errors": json.loads(exc.json(include_url=False))}) from None
    except (ValueError, ZeroDivisionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except OverflowError:
        raise HTTPException(status_code=422, detail="workflow inputs exceed the supported numeric range") from None

    run_id = uuid4()
    source_refs = [value.strip() for value in request.source_refs if value.strip()]
    input_sha256 = digest_json({"inputs": normalized_inputs, "source_refs": source_refs})
    envelope = {
        "workflow_id": definition.workflow_id,
        "workflow_version": definition.version,
        "engine_version": ENGINE_VERSION,
        "source_refs": source_refs,
        "input_sha256": input_sha256,
        "source_refs_missing": not bool(source_refs),
        "review_required": True,
        "limitations": output.get("limitations", []),
    }
    output_sha256 = digest_json({"output": output, "envelope": envelope})
    with db_connection() as conn:
        conn.execute(
            """INSERT INTO workflow_runs
               (id, workflow_id, workflow_version, engine_version, state, inputs, output, source_refs,
                input_sha256, output_sha256, replay_of)
               VALUES (%s, %s, %s, %s, 'pending_review', %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s)""",
            [run_id, definition.workflow_id, definition.version, ENGINE_VERSION,
             _json_safe(normalized_inputs), _json_safe(output), _json_safe(source_refs),
             input_sha256, output_sha256, replay_of],
        )
    return {
        "run_id": str(run_id), "workflow_id": definition.workflow_id, "workflow_title": definition.title,
        "workflow_version": definition.version, "engine_version": ENGINE_VERSION, "state": "pending_review",
        "inputs": normalized_inputs, "output": output, "source_refs": source_refs,
        "source_refs_missing": not bool(source_refs), "input_sha256": input_sha256,
        "output_sha256": output_sha256, "replay_of": str(replay_of) if replay_of else None,
    }


@app.get("/api/v1/workflows")
def workflows() -> dict[str, Any]:
    items = [definition.public() for definition in WORKFLOWS.values()]
    return {"count": len(items), "engine_version": ENGINE_VERSION, "items": items}


@app.post("/api/v1/workflows/jib-statement-reconciliation/import-csv")
async def import_jib_statement_csv(
    file: UploadFile = File(...),
    column_map: str = Form(..., max_length=4000),
    statement_id: str = Form(..., min_length=1, max_length=120),
    partner_id: str = Form(..., min_length=1, max_length=120),
    period: str = Form(..., min_length=7, max_length=7),
    currency_code: str = Form(..., min_length=3, max_length=3),
    statement_total: str = Form(..., min_length=1, max_length=40),
    absolute_tolerance: str = Form("0.01", min_length=1, max_length=40),
) -> dict[str, Any]:
    try:
        mapping = json.loads(column_map)
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="column_map must be a JSON object") from None
    content = await file.read(MAX_JIB_CSV_BYTES + 1)
    if len(content) > MAX_JIB_CSV_BYTES:
        raise HTTPException(status_code=413, detail=f"CSV exceeds the {MAX_JIB_CSV_BYTES // 1_000_000} MB limit")
    filename = file.filename or "statement.csv"
    try:
        return normalize_jib_csv(
            content,
            filename=filename,
            column_map=mapping,
            statement={
                "statement_id": statement_id,
                "partner_id": partner_id,
                "period": period,
                "currency_code": currency_code,
                "statement_total": statement_total,
                "absolute_tolerance": absolute_tolerance,
            },
        )
    except JibCsvImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@app.post("/api/v1/workflow-runs")
def create_workflow_run(request: WorkflowExecutionRequest) -> dict[str, Any]:
    return _create_workflow_run(request)


@app.get("/api/v1/workflow-runs")
def workflow_runs(workflow_id: str | None = None, state: str | None = None, limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
    if state and state not in {"pending_review", "approved", "rejected"}:
        raise HTTPException(status_code=422, detail="state must be pending_review, approved, or rejected")
    clauses = []
    params: list[Any] = []
    if workflow_id:
        clauses.append("workflow_id = %s")
        params.append(workflow_id)
    if state:
        clauses.append("state = %s")
        params.append(state)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with db_connection() as conn:
        rows = conn.execute(
            """SELECT id::text AS run_id, workflow_id, workflow_version, engine_version, state,
                      source_refs, input_sha256, output_sha256, replay_of::text AS replay_of,
                      created_at::text AS created_at, reviewed_at::text AS reviewed_at
               FROM workflow_runs""" + where + " ORDER BY created_at DESC LIMIT %s",
            [*params, limit],
        ).fetchall()
    return {"count": len(rows), "items": rows}


@app.get("/api/v1/workflow-runs/{run_id}")
def workflow_run_detail(run_id: UUID) -> dict[str, Any]:
    with db_connection() as conn:
        row = conn.execute(
            """SELECT id::text AS run_id, workflow_id, workflow_version, engine_version, state,
                      inputs, output, source_refs, input_sha256, output_sha256,
                      replay_of::text AS replay_of, created_at::text AS created_at, reviewed_at::text AS reviewed_at
               FROM workflow_runs WHERE id = %s""", [run_id],
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="workflow run not found")
        reviews = conn.execute(
            """SELECT decision, reviewer, note, created_at::text AS created_at
               FROM workflow_reviews WHERE workflow_run_id = %s ORDER BY id""", [run_id],
        ).fetchall()
    return {**row, "reviews": reviews}


@app.post("/api/v1/workflow-runs/{run_id}/review")
def review_workflow_run(run_id: UUID, request: WorkflowReviewRequest) -> dict[str, Any]:
    with db_connection() as conn:
        with conn.transaction():
            row = conn.execute("SELECT id FROM workflow_runs WHERE id = %s FOR UPDATE", [run_id]).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="workflow run not found")
            conn.execute(
                "UPDATE workflow_runs SET state = %s, reviewed_at = now() WHERE id = %s",
                [request.decision, run_id],
            )
            conn.execute(
                "INSERT INTO workflow_reviews (workflow_run_id, decision, reviewer, note) VALUES (%s, %s, %s, %s)",
                [run_id, request.decision, request.reviewer.strip(), request.note.strip()],
            )
    return {"run_id": str(run_id), "state": request.decision, "reviewer": request.reviewer.strip()}


@app.post("/api/v1/workflow-runs/{run_id}/replay")
def replay_workflow_run(run_id: UUID) -> dict[str, Any]:
    with db_connection() as conn:
        row = conn.execute(
            "SELECT workflow_id, inputs, source_refs FROM workflow_runs WHERE id = %s", [run_id],
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="workflow run not found")
    request = WorkflowExecutionRequest(workflow_id=row["workflow_id"], inputs=row["inputs"], source_refs=row["source_refs"])
    return _create_workflow_run(request, replay_of=run_id)
