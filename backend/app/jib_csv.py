"""User-mapped, source-agnostic CSV normalization for JIB statements."""

from __future__ import annotations

import csv
import hashlib
import io
from typing import Any

from pydantic import ValidationError

from backend.app.workflows.contracts import JibChargeLine, JibReconciliationInput


MAX_JIB_CSV_BYTES = 15_000_000
MAX_JIB_CSV_LINES = 10_000
LINE_COLUMNS = {
    "line_id",
    "asset_id",
    "cost_category",
    "gross_charge_amount",
    "participating_interest",
    "reported_partner_amount",
}


class JibCsvImportError(ValueError):
    """Raised when a user-mapped CSV cannot be normalized safely."""


def _validation_fields(error: ValidationError) -> str:
    fields = sorted({str(item["loc"][0]) for item in error.errors() if item.get("loc")})
    return ", ".join(fields) if fields else "statement fields"


def normalize_jib_csv(
    content: bytes,
    *,
    filename: str,
    column_map: dict[str, str],
    statement: dict[str, Any],
) -> dict[str, Any]:
    """Convert user-selected CSV columns to the canonical JIB workflow input.

    The source bytes are not stored. Each row reference includes the content
    digest and one-based CSV line number so normalized values remain traceable
    to the file the user supplied.
    """
    if not content:
        raise JibCsvImportError("uploaded CSV is empty")
    if len(content) > MAX_JIB_CSV_BYTES:
        raise JibCsvImportError(f"CSV exceeds the {MAX_JIB_CSV_BYTES // 1_000_000} MB limit")
    if not filename.casefold().endswith(".csv"):
        raise JibCsvImportError("file must have a .csv extension")
    if not isinstance(column_map, dict) or set(column_map) != LINE_COLUMNS:
        raise JibCsvImportError(f"column_map must map exactly: {', '.join(sorted(LINE_COLUMNS))}")
    if any(not isinstance(source, str) or not source.strip() for source in column_map.values()):
        raise JibCsvImportError("column_map values must be non-empty CSV header names")
    mapped_headers = [source.strip() for source in column_map.values()]
    if len(mapped_headers) != len(set(mapped_headers)):
        raise JibCsvImportError("each canonical JIB field must map to a different CSV column")

    try:
        decoded = content.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        raise JibCsvImportError("CSV must be UTF-8 encoded") from None

    digest = hashlib.sha256(content).hexdigest()
    try:
        reader = csv.DictReader(io.StringIO(decoded, newline=""), strict=True)
        if not reader.fieldnames:
            raise JibCsvImportError("CSV must contain a header row")
        headers = [header.strip() if header else "" for header in reader.fieldnames]
        if any(not header for header in headers):
            raise JibCsvImportError("CSV header names must not be empty")
        if len(headers) != len(set(headers)):
            raise JibCsvImportError("CSV contains duplicate header names")
        reader.fieldnames = headers
        missing = sorted(set(mapped_headers) - set(headers))
        if missing:
            raise JibCsvImportError(f"mapped CSV columns are missing: {', '.join(missing)}")

        lines: list[dict[str, Any]] = []
        for row_number, row in enumerate(reader, start=2):
            if row is None or all(value is None or not str(value).strip() for value in row.values()):
                continue
            if len(lines) >= MAX_JIB_CSV_LINES:
                raise JibCsvImportError(f"CSV exceeds the {MAX_JIB_CSV_LINES} line-item limit")
            if None in row:
                raise JibCsvImportError(f"CSV row {row_number} has more values than the header")
            missing_values = [header for header in mapped_headers if row.get(header) is None]
            if missing_values:
                raise JibCsvImportError(f"CSV row {row_number} is missing values in mapped columns: {', '.join(missing_values)}")
            item = {canonical: str(row[source.strip()]).strip() for canonical, source in column_map.items()}
            item["source_ref"] = f"user-upload:sha256:{digest}:row:{row_number}"
            try:
                lines.append(JibChargeLine.model_validate(item).model_dump(mode="python"))
            except ValidationError as exc:
                raise JibCsvImportError(f"CSV row {row_number} has invalid JIB fields: {_validation_fields(exc)}") from None
            except ValueError:
                raise JibCsvImportError(f"CSV row {row_number} has an invalid decimal value") from None
    except csv.Error as exc:
        raise JibCsvImportError(f"invalid CSV syntax: {exc}") from None

    if not lines:
        raise JibCsvImportError("CSV contains no JIB line items")

    try:
        normalized = JibReconciliationInput.model_validate({**statement, "lines": lines})
    except ValidationError as exc:
        raise JibCsvImportError(f"invalid JIB statement fields: {_validation_fields(exc)}") from None

    source_ref = f"user-upload:sha256:{digest}"
    safe_filename = filename.replace("\\", "/").split("/")[-1]
    return {
        "filename": safe_filename,
        "source_sha256": digest,
        "line_count": len(lines),
        "source_refs": [source_ref],
        "normalized_inputs": normalized.model_dump(mode="json"),
    }
