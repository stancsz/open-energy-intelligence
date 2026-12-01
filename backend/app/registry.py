from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable, Iterator


MAX_REGISTRY_ROWS = 150_000
# Keep per-row payloads bounded while allowing the largest source-preserved
# assessment-unit polygon in the reviewed Iteration 13 snapshot (274,115 B).
MAX_REGISTRY_RECORD_BYTES = 300_000
ENTITY_TYPE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,49}$")


class RegistryFormatError(ValueError):
    pass


class RegistryRowError(ValueError):
    pass


@dataclass(frozen=True)
class RegistryRow:
    row_number: int
    source_key: str | None
    name: str | None
    attributes: dict[str, Any]
    parse_error: str | None = None


def validate_entity_type(value: str) -> str:
    normalized = value.strip().casefold()
    if not ENTITY_TYPE_PATTERN.fullmatch(normalized):
        raise RegistryFormatError("entity_type must start with a letter and contain only lowercase letters, digits, hyphens or underscores")
    return normalized


def normalize_exact_match_value(value: Any) -> str | None:
    """Normalize scalar registry fields for conservative exact-match candidates."""
    if value is None or isinstance(value, (dict, list)):
        return None
    text = unicodedata.normalize("NFKC", str(value)).strip().casefold()
    return text or None


def build_exact_match_candidates(
    left_records: Iterable[dict[str, Any]],
    right_records: Iterable[dict[str, Any]],
    *,
    left_field: str,
    right_field: str,
    limit: int = 200,
    max_pairs_per_value: int = 100,
) -> dict[str, Any]:
    """Return bounded exact-value pairs without creating or confirming links."""
    left_groups: dict[str, list[dict[str, Any]]] = {}
    right_groups: dict[str, list[dict[str, Any]]] = {}

    for record in left_records:
        attributes = record.get("attributes")
        value = attributes.get(left_field) if isinstance(attributes, dict) else None
        normalized = normalize_exact_match_value(value)
        if normalized is not None:
            left_groups.setdefault(normalized, []).append(record)
    for record in right_records:
        attributes = record.get("attributes")
        value = attributes.get(right_field) if isinstance(attributes, dict) else None
        normalized = normalize_exact_match_value(value)
        if normalized is not None:
            right_groups.setdefault(normalized, []).append(record)

    common_values = sorted(left_groups.keys() & right_groups.keys())
    included_counts: dict[str, int] = {}
    excluded_ambiguous_key_count = 0
    total_candidate_pairs = 0
    for normalized in common_values:
        left_matches = left_groups[normalized]
        right_matches = right_groups[normalized]
        pair_count = len(left_matches) * len(right_matches)
        if pair_count > max_pairs_per_value:
            excluded_ambiguous_key_count += 1
            continue
        left_matches.sort(key=lambda record: (str(record.get("source_key", "")), str(record.get("id", ""))))
        right_matches.sort(key=lambda record: (str(record.get("source_key", "")), str(record.get("id", ""))))
        included_counts[normalized] = pair_count
        total_candidate_pairs += pair_count

    candidates: list[dict[str, Any]] = []

    def provenance(record: dict[str, Any]) -> dict[str, Any]:
        return {
            key: record.get(key)
            for key in (
                "id", "dataset_id", "entity_type", "source_key", "name", "dataset_name",
                "source_url", "data_as_of", "rights_state", "terms_label", "sha256",
            )
        }

    for normalized in common_values:
        pair_count = included_counts.get(normalized)
        if pair_count is None:
            continue
        left_matches = left_groups[normalized]
        right_matches = right_groups[normalized]
        for left in left_matches:
            for right in right_matches:
                left_attributes = left.get("attributes")
                right_attributes = right.get("attributes")
                candidates.append({
                    "left": provenance(left),
                    "right": provenance(right),
                    "matched_values": {
                        "left": str(left_attributes[left_field]),
                        "right": str(right_attributes[right_field]),
                    },
                    "ambiguity": {
                        "left_record_count": len(left_matches),
                        "right_record_count": len(right_matches),
                        "pair_count": pair_count,
                    },
                })
                if len(candidates) > limit:
                    break
            if len(candidates) > limit:
                break
        if len(candidates) > limit:
            break

    more_candidates = len(candidates) > limit or total_candidate_pairs > limit
    return {
        "items": candidates[:limit],
        "total_candidate_pairs": total_candidate_pairs,
        "more_candidates": more_candidates,
        "excluded_ambiguous_key_count": excluded_ambiguous_key_count,
    }


def _validate_fields(fields: Any) -> dict[str, Any]:
    if not isinstance(fields, dict) or any(not isinstance(key, str) for key in fields):
        raise RegistryRowError("record must be an object with string field names")
    return fields


def _name_value(fields: dict[str, Any], name_field: str | None) -> str | None:
    value = fields.get(name_field) if name_field else next((fields[key] for key in ("name", "title", "asset_name", "company_name", "well_name") if fields.get(key) is not None), None)
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        raise RegistryRowError("name field must be a scalar value")
    text = str(value).strip()
    return text[:500] if text else None


def _row(row_number: int, fields: dict[str, Any], source_key_field: str, name_field: str | None, *, fallback_id: Any = None) -> RegistryRow:
    try:
        attrs = _validate_fields(fields)
        raw_key = attrs.get(source_key_field, fallback_id)
        source_key = str(raw_key).strip() if raw_key is not None else ""
        if not source_key:
            raise RegistryRowError(f"missing required source key field: {source_key_field}")
        if len(source_key) > 500:
            raise RegistryRowError("source key exceeds 500 characters")
        encoded = json.dumps(attrs, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        if len(encoded) > MAX_REGISTRY_RECORD_BYTES:
            raise RegistryRowError(f"record exceeds {MAX_REGISTRY_RECORD_BYTES} bytes")
        return RegistryRow(row_number, source_key, _name_value(attrs, name_field), attrs)
    except (RegistryRowError, TypeError, ValueError) as exc:
        raw_key = fields.get(source_key_field, fallback_id) if isinstance(fields, dict) else fallback_id
        key = str(raw_key).strip() if raw_key is not None else None
        return RegistryRow(row_number, key[:500] if key else None, None, fields if isinstance(fields, dict) else {}, str(exc))


def iter_registry_rows(filename: str, content: bytes, source_key_field: str = "id", name_field: str | None = None) -> Iterator[RegistryRow]:
    lowered = filename.casefold()
    if lowered.endswith(".csv"):
        try:
            stream = io.TextIOWrapper(io.BytesIO(content), encoding="utf-8-sig", newline="")
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                raise RegistryFormatError("CSV file must contain a header row")
            if len(reader.fieldnames) != len(set(reader.fieldnames)):
                raise RegistryFormatError("CSV field names must be unique")
            if source_key_field not in reader.fieldnames:
                raise RegistryFormatError(f"CSV is missing selected source key field: {source_key_field}")
            for row_number, raw in enumerate(reader, start=2):
                if row_number > MAX_REGISTRY_ROWS + 1:
                    raise RegistryFormatError(f"CSV exceeds {MAX_REGISTRY_ROWS} rows")
                yield _row(row_number, dict(raw), source_key_field, name_field)
        except UnicodeDecodeError:
            raise RegistryFormatError("CSV file must use UTF-8 encoding") from None
        except csv.Error as exc:
            raise RegistryFormatError(f"invalid CSV: {exc}") from None
        return

    if lowered.endswith((".json", ".geojson")):
        try:
            document = json.loads(content.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RegistryFormatError(f"invalid JSON: {exc}") from None
        if isinstance(document, list):
            records = document
        elif isinstance(document, dict) and document.get("type") == "FeatureCollection":
            records = document.get("features")
        elif isinstance(document, dict) and isinstance(document.get("records"), list):
            records = document["records"]
        else:
            raise RegistryFormatError("JSON must be an array of records, contain a records array, or be a GeoJSON FeatureCollection")
        if not isinstance(records, list) or len(records) > MAX_REGISTRY_ROWS:
            raise RegistryFormatError(f"JSON records must be a list with at most {MAX_REGISTRY_ROWS} rows")
        for row_number, item in enumerate(records, start=1):
            if isinstance(item, dict) and item.get("type") == "Feature":
                props = item.get("properties") if isinstance(item.get("properties"), dict) else {}
                attrs = dict(props)
                if "geometry" in item:
                    attrs["_geojson_geometry"] = item["geometry"]
                yield _row(row_number, attrs, source_key_field, name_field, fallback_id=item.get("id"))
            else:
                yield _row(row_number, item, source_key_field, name_field)
        return

    raise RegistryFormatError("registry import accepts CSV, JSON or GeoJSON files")
