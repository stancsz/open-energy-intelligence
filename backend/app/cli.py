"""Agent-facing, read-only CLI for bounded local asset screening.

Run from the repository root with the local ``DATABASE_URL`` configured:

    python -m backend.app.cli assets screen --bbox=-108.5,52,-107.5,53 \
        --record-type=reported_incident --output=incidents.csv --receipt=incidents.json

Success is a JSON receipt on stdout. Errors are a JSON envelope on stderr and
use a non-zero exit status so calling agents can branch on ``code``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from uuid import UUID

import psycopg
from fastapi import HTTPException

from backend.app import main as api


RECEIPT_SCHEMA = "openenergy.asset-screen/v1"
MAX_CLI_ROWS = 1_000
MAX_ARTIFACT_BYTES = 1_000_000


class CliFailure(Exception):
    def __init__(self, code: str, message: str, next_action: str):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_action = next_action


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CliFailure(
            "INVALID_FILTER",
            message,
            "Check the command syntax and use --help to see accepted arguments.",
        )


def _build_parser() -> JsonArgumentParser:
    parser = JsonArgumentParser(prog="python -m backend.app.cli", description=__doc__)
    groups = parser.add_subparsers(dest="resource", required=True, parser_class=JsonArgumentParser)
    assets_parser = groups.add_parser("assets", help="query locally imported map assets")
    actions = assets_parser.add_subparsers(dest="action", required=True, parser_class=JsonArgumentParser)
    screen = actions.add_parser("screen", help="export a bounded, provenance-bearing asset shortlist")
    screen.add_argument("--q", help="case-insensitive text match")
    screen.add_argument("--county", help="county name")
    screen.add_argument("--operator", help="operator name or fragment")
    screen.add_argument("--record-type", help="asset record type (for example reported_incident)")
    screen.add_argument("--bbox", help="WGS84 west,south,east,north bounds")
    screen.add_argument("--dataset-id", help="dataset UUID")
    screen.add_argument("--format", choices=("csv", "geojson"), default="csv")
    screen.add_argument("--max-rows", type=int, default=MAX_CLI_ROWS, help=f"maximum result rows (1-{MAX_CLI_ROWS})")
    screen.add_argument("--output", required=True, help="new CSV or GeoJSON output path; existing files are refused")
    screen.add_argument("--receipt", required=True, help="new JSON receipt path; existing files are refused")
    return parser


def _normalize_filters(args: argparse.Namespace) -> dict[str, Any]:
    filters: dict[str, Any] = {
        "q": args.q.strip() if args.q is not None else None,
        "county": args.county.strip() if args.county is not None else None,
        "operator": args.operator.strip() if args.operator is not None else None,
        "record_type": args.record_type.strip() if args.record_type is not None else None,
        "bbox": args.bbox.strip() if args.bbox is not None else None,
        "dataset_id": None,
    }
    if args.dataset_id is not None:
        try:
            filters["dataset_id"] = UUID(args.dataset_id)
        except (ValueError, AttributeError):
            raise CliFailure("INVALID_FILTER", "dataset_id must be a UUID", "Copy a dataset UUID from the local API or omit --dataset-id.") from None

    if not 1 <= args.max_rows <= MAX_CLI_ROWS:
        raise CliFailure("INVALID_FILTER", f"max_rows must be between 1 and {MAX_CLI_ROWS}", "Choose a smaller --max-rows value within the documented range.")

    # Delegate bbox syntax and WGS84 range checks to the same validator used by
    # the API, before making any database call.
    try:
        api._filters(
            filters["q"], filters["county"], filters["operator"],
            filters["record_type"], filters["bbox"], filters["dataset_id"],
        )
    except HTTPException as exc:
        raise CliFailure("INVALID_FILTER", str(exc.detail), "Correct the supplied filters and retry.") from None

    has_filter = any(
        value is not None
        and (not isinstance(value, str) or bool(value))
        and not (name == "record_type" and isinstance(value, str) and value.casefold() == "all")
        for name, value in filters.items()
    )
    if not has_filter:
        raise CliFailure("FILTER_REQUIRED", "At least one non-empty filter is required.", "Add --bbox, --county, --operator, --q, --record-type, or --dataset-id.")
    if filters["record_type"] is not None and filters["record_type"].casefold() == "all":
        filters["record_type"] = None
    return filters


def _paths(args: argparse.Namespace) -> tuple[Path, Path]:
    output_path = Path(args.output).expanduser().resolve()
    receipt_path = Path(args.receipt).expanduser().resolve()
    if os.path.normcase(str(output_path)) == os.path.normcase(str(receipt_path)):
        raise CliFailure("INVALID_FILTER", "output and receipt must be different paths", "Choose separate artifact and receipt paths.")
    if output_path.exists() or receipt_path.exists():
        existing = output_path if output_path.exists() else receipt_path
        raise CliFailure("OUTPUT_EXISTS", f"refusing to overwrite existing path: {existing}", "Choose new output and receipt paths or move the existing files yourself.")
    return output_path, receipt_path


def _filter_args(filters: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in filters.items() if value is not None}


def _artifact_keys(body: bytes, file_format: str) -> list[tuple[str, str]]:
    try:
        if file_format == "csv":
            rows = csv.DictReader(io.StringIO(body.decode("utf-8"), newline=""))
            return [(str(row["dataset_id"]), str(row["source_key"])) for row in rows]
        document = json.loads(body.decode("utf-8"))
        if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
            raise ValueError("GeoJSON export is not a FeatureCollection")
        return [
            (str(feature["properties"]["dataset_id"]), str(feature["properties"]["source_key"]))
            for feature in document["features"]
        ]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise CliFailure("SCREENING_FAILED", f"could not verify exported {file_format} keys ({type(exc).__name__})", "Check the local API export implementation and rerun after fixing the export.") from None


def _metadata(rows: Sequence[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any], list[str], list[dict[str, Any]]]:
    source_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    geometry_counts: Counter[str] = Counter()
    location_rows: dict[tuple[Any, Any, Any, Any], int] = Counter()
    for row in rows:
        source_rows[str(row["dataset_id"])].append(row)
        geometry_counts[str(row.get("geometry_type") or "unknown")] += 1
        location_key = (
            row.get("location_datum"), row.get("location_reliability"),
            row.get("location_granularity"), row.get("geometry_type"),
        )
        location_rows[location_key] += 1

    sources: list[dict[str, Any]] = []
    for dataset_id, dataset_records in sorted(source_rows.items()):
        representative = dataset_records[0]
        sources.append({
            "dataset_id": dataset_id,
            "dataset_name": representative.get("dataset_name"),
            "source_url": representative.get("source_url"),
            "data_as_of": representative.get("data_as_of"),
            "rights_state": representative.get("rights_state"),
            "terms_label": representative.get("terms_label"),
            "sha256": representative.get("sha256"),
            "record_count": len(dataset_records),
        })

    location_metadata = [
        {
            "datum": datum,
            "reliability": reliability,
            "granularity": granularity,
            "geometry_type": geometry_type,
            "record_count": count,
        }
        for (datum, reliability, granularity, geometry_type), count in sorted(
            location_rows.items(), key=lambda item: (str(item[0]), item[1])
        )
    ]
    representative_location = max(location_metadata, key=lambda entry: (entry["record_count"], str(entry))) if location_metadata else None

    warnings = ["Rights and terms fields are source metadata labels, not an independent legal determination."]
    observed_notes = {str(row.get("location_granularity") or "").strip() for row in rows}
    observed_notes.discard("")
    if any("centroid" in note.casefold() for note in observed_notes):
        warnings.append("At least one incident location is described as a legal-subdivision centroid; proximity does not prove an incident-to-pipeline relationship.")
    if any("best-fit" in note.casefold() for note in observed_notes):
        warnings.append("At least one pipeline geometry is described as a best-fit map line and should be treated as screening context.")
    if any(source.get("rights_state") != "documented" for source in sources):
        warnings.append("At least one selected dataset does not carry the documented rights state; review its source terms before reuse.")

    return sources, {
        "geometry_counts": dict(sorted(geometry_counts.items())),
        "representative": representative_location,
        "observed": location_metadata,
    }, warnings, location_metadata


def _representative_records(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    selected: dict[str, dict[str, Any]] = {}
    for row in rows:
        selected.setdefault(str(row["dataset_id"]), row)
    examples: list[dict[str, Any]] = []
    for dataset_id, row in sorted(selected.items()):
        try:
            detail = api.asset_detail(UUID(str(row["id"])))
        except HTTPException as exc:
            if exc.status_code == 404:
                raise CliFailure("RESULT_CHANGED", "a representative record disappeared during screening", "Rerun the screening against a stable local dataset snapshot.") from None
            raise
        if (str(detail.get("dataset_id")), str(detail.get("source_key"))) != (dataset_id, str(row["source_key"])):
            raise CliFailure("RESULT_CHANGED", "a representative record changed during screening", "Rerun the screening against a stable local dataset snapshot.")
        examples.append({
            "dataset_id": dataset_id,
            "source_key": row["source_key"],
            "record_type": row["record_type"],
            "geometry_type": detail.get("geometry_type"),
            "location_datum": detail.get("location_datum"),
            "location_reliability": detail.get("location_reliability"),
            "location_granularity": detail.get("location_granularity"),
            "source_url": detail.get("source_url"),
            "rights_state": detail.get("rights_state"),
            "sha256": detail.get("sha256"),
        })
    return examples


def _write_exclusive(path: Path, content: bytes, created: list[Path]) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    descriptor = os.open(path, flags, 0o666)
    created.append(path)
    with os.fdopen(descriptor, "wb") as target:
        target.write(content)
        target.flush()
        os.fsync(target.fileno())


def _write_pair(output_path: Path, artifact: bytes, receipt_path: Path, receipt: bytes) -> None:
    created: list[Path] = []
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        _write_exclusive(output_path, artifact, created)
        _write_exclusive(receipt_path, receipt, created)
    except FileExistsError as exc:
        for path in reversed(created):
            try:
                path.unlink()
            except OSError:
                pass
        raise CliFailure("OUTPUT_EXISTS", f"refusing to overwrite existing path: {exc.filename or 'requested output'}", "Choose new output and receipt paths or move the existing files yourself.") from None
    except OSError as exc:
        for path in reversed(created):
            try:
                path.unlink()
            except OSError:
                pass
        raise CliFailure("OUTPUT_WRITE_FAILED", f"could not write output files ({exc.strerror or type(exc).__name__})", "Check the destination directory permissions and free space, then retry with new paths.") from None


def _screen(args: argparse.Namespace) -> dict[str, Any]:
    filters = _normalize_filters(args)
    output_path, receipt_path = _paths(args)
    query_filters = _filter_args(filters)

    matches = api.assets(**query_filters, limit=args.max_rows, offset=0)
    record_count = int(matches["count"])
    rows = list(matches["items"])
    if record_count > args.max_rows:
        raise CliFailure("LIMIT_EXCEEDED", f"{record_count} records match; the configured maximum is {args.max_rows}.", "Narrow the filters or raise --max-rows up to 1000.")
    if len(rows) != record_count:
        raise CliFailure("RESULT_CHANGED", "the matching count and returned rows differ", "Rerun the screening against a stable local dataset snapshot.")

    representatives = _representative_records(rows)
    response = api.export_assets(format=args.format, max_rows=args.max_rows, **query_filters)
    artifact = response.body
    if len(artifact) > MAX_ARTIFACT_BYTES:
        raise CliFailure("EXPORT_TOO_LARGE", f"the export is {len(artifact)} bytes; the limit is {MAX_ARTIFACT_BYTES} bytes.", "Narrow the filters or request fewer columns using a future purpose-built export format.")
    artifact_keys = _artifact_keys(artifact, args.format)
    result_keys = [(str(row["dataset_id"]), str(row["source_key"])) for row in rows]
    if sorted(artifact_keys) != sorted(result_keys):
        raise CliFailure("RESULT_CHANGED", "the exported artifact does not match the screened record keys", "Rerun the screening against a stable local dataset snapshot.")

    sources, location, warnings, _ = _metadata(rows)
    receipt: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "filters": {
            key: (str(value) if isinstance(value, UUID) else value)
            for key, value in filters.items() if value is not None
        },
        "record_count": record_count,
        "artifact": {
            "path": str(output_path),
            "format": args.format,
            "bytes": len(artifact),
            "sha256": hashlib.sha256(artifact).hexdigest(),
        },
        "sources": sources,
        "location": location,
        "representative_records": representatives,
        "warnings": warnings,
        "receipt_path": str(receipt_path),
    }
    receipt_bytes = (json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    _write_pair(output_path, artifact, receipt_path, receipt_bytes)
    return receipt


def _error_payload(failure: CliFailure) -> dict[str, str]:
    return {
        "schema": RECEIPT_SCHEMA,
        "status": "error",
        "code": failure.code,
        "message": failure.message,
        "next_action": failure.next_action,
    }


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = _build_parser().parse_args(argv)
        result = _screen(args)
    except CliFailure as exc:
        print(json.dumps(_error_payload(exc), ensure_ascii=False), file=sys.stderr)
        return 2
    except HTTPException as exc:
        if exc.status_code == 413:
            failure = CliFailure("LIMIT_EXCEEDED", str(exc.detail), "Narrow the filters or set --max-rows within the supported range.")
        elif exc.status_code == 422:
            failure = CliFailure("INVALID_FILTER", str(exc.detail), "Correct the supplied filters and retry.")
        else:
            failure = CliFailure("SCREENING_FAILED", f"local API returned HTTP {exc.status_code}", "Inspect the local API response and retry after resolving the reported issue.")
        print(json.dumps(_error_payload(failure), ensure_ascii=False), file=sys.stderr)
        return 2
    except psycopg.Error:
        failure = CliFailure("DATABASE_UNAVAILABLE", "the local screening database could not complete the query", "Start the local API/database and check DATABASE_URL; then retry.")
        print(json.dumps(_error_payload(failure), ensure_ascii=False), file=sys.stderr)
        return 2
    except Exception as exc:  # keep traceback and connection details out of machine-readable output
        failure = CliFailure("SCREENING_FAILED", f"screening failed ({type(exc).__name__})", "Inspect the local API and CLI logs, then retry after resolving the error.")
        print(json.dumps(_error_payload(failure), ensure_ascii=False), file=sys.stderr)
        return 2

    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
