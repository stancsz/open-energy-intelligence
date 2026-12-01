"""Parse the published RRC MAF016 fixed-width API file and join by Texas API.

The official MAF016 layout is a 240-character ASCII record. This adapter does
not acquire RRC data: callers must supply files whose terms permit local use.
It reports ambiguous and unmatched API values instead of guessing a match.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

from backend.app.importer import ImportFormatError, RowValidationError, iter_input_rows, normalize_asset


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
MAF016_MANUAL_URL = "https://www.rrc.texas.gov/media/bkyl5qvx/well-api-manual.pdf"
MAF016_RECORD_LENGTH = 240
OGA049M_MANUAL_URL = (
    "https://www.rrc.texas.gov/media/zgccdjpi/"
    "drillingpermitmasterpluslatitudesandlongitudes_oga049m_july1.pdf"
)
OGA049M_RECORD_LENGTH = 510
OGA049M_RECORD_TYPES = {f"{value:02d}" for value in range(1, 16)}
RIGHTS_STATES = {"documented", "user-provided", "synthetic"}
API_ALIASES = {
    "api", "apino", "apinumber", "apinumber10digit", "apiwellno", "apiwellnumber",
}


class Maf016FormatError(ValueError):
    """The file does not match the published MAF016 ASCII record layout."""


@dataclass(frozen=True)
class Maf016Record:
    row_number: int
    api_number: str
    survey: str
    block: str
    section: str
    abstract: str
    operator: str
    total_depth: str
    well_number: str
    lease_name: str
    permit_number: str
    rrc_lease_id: str
    field_name: str
    completion_date: str
    plug_date: str
    refer_to_api: str
    on_off_schedule: str
    oil_gas_code: str
    quad_number: str


@dataclass(frozen=True)
class Maf016Issue:
    row_number: int
    reason: str


class Oga049mFormatError(ValueError):
    """The file does not match the published OGA049M fixed-record length."""


@dataclass(frozen=True)
class Oga049mIssue:
    row_number: int
    reason: str
    disposition: str = "rejected"


@dataclass(frozen=True)
class Oga049mPermitRecord:
    row_number: int
    record_type: str
    permit_number: str
    sequence_number: str
    county_code: str
    lease_name: str
    district: str
    well_number: str
    source_key: str

    def as_candidate_row(self) -> dict[str, Any]:
        """Adapt the parsed record to the conservative candidate matcher."""
        return {
            "row_number": self.row_number,
            "source_key": self.source_key,
            "permit_number": self.permit_number,
            "sequence_number": self.sequence_number,
            "attributes": {
                "county_code": self.county_code,
                "lease_name": self.lease_name,
                "district": self.district,
                "well_number": self.well_number,
            },
        }


def _record_chunks(content: bytes) -> list[bytes]:
    if not content:
        raise Maf016FormatError("MAF016 file is empty")

    if b"\n" in content or b"\r" in content:
        chunks = content.splitlines()
    else:
        if len(content) % MAF016_RECORD_LENGTH:
            raise Maf016FormatError(
                f"fixed-block MAF016 size must be a multiple of {MAF016_RECORD_LENGTH} bytes"
            )
        chunks = [content[offset:offset + MAF016_RECORD_LENGTH]
                  for offset in range(0, len(content), MAF016_RECORD_LENGTH)]

    if not chunks:
        raise Maf016FormatError("MAF016 file contains no records")
    for row_number, chunk in enumerate(chunks, start=1):
        if len(chunk) != MAF016_RECORD_LENGTH:
            raise Maf016FormatError(
                f"record {row_number} has {len(chunk)} bytes; expected {MAF016_RECORD_LENGTH}"
            )
    return chunks


def _field(record: str, start: int, end: int) -> str:
    return record[start:end].strip()


def _all_digits_or_blank(value: str) -> bool:
    return not value or value.isdigit()


def parse_maf016(content: bytes) -> tuple[list[Maf016Record], list[Maf016Issue]]:
    """Parse MAF016 ASCII rows, returning accepted records and explicit rejects."""
    chunks = _record_chunks(content)
    accepted: list[Maf016Record] = []
    rejected: list[Maf016Issue] = []

    for row_number, chunk in enumerate(chunks, start=1):
        try:
            row = chunk.decode("ascii")
        except UnicodeDecodeError:
            rejected.append(Maf016Issue(row_number, "record contains non-ASCII bytes"))
            continue

        api_number = _field(row, 7, 15)
        if len(api_number) != 8 or not api_number.isdigit() or api_number == "00000000":
            rejected.append(Maf016Issue(row_number, "API number must be a nonzero 8-digit value"))
            continue

        numeric_fields = {
            "quad_number": _field(row, 0, 7),
            "total_depth": _field(row, 126, 131),
            "permit_number": _field(row, 169, 175),
            "rrc_lease_id": _field(row, 175, 181),
            "completion_date": _field(row, 213, 221),
            "plug_date": _field(row, 221, 229),
            "refer_to_api": _field(row, 229, 237),
        }
        malformed = next((name for name, value in numeric_fields.items()
                          if not _all_digits_or_blank(value)), None)
        if malformed:
            rejected.append(Maf016Issue(row_number, f"{malformed} contains nonnumeric characters"))
            continue

        accepted.append(Maf016Record(
            row_number=row_number,
            api_number=api_number,
            survey=_field(row, 15, 70),
            block=_field(row, 70, 80),
            section=_field(row, 80, 88),
            abstract=_field(row, 88, 94),
            operator=_field(row, 94, 126),
            total_depth=numeric_fields["total_depth"],
            well_number=_field(row, 131, 137),
            lease_name=_field(row, 137, 169),
            permit_number=numeric_fields["permit_number"],
            rrc_lease_id=numeric_fields["rrc_lease_id"],
            field_name=_field(row, 181, 213),
            completion_date=numeric_fields["completion_date"],
            plug_date=numeric_fields["plug_date"],
            refer_to_api=numeric_fields["refer_to_api"],
            on_off_schedule=_field(row, 237, 238),
            oil_gas_code=_field(row, 238, 239),
            quad_number=numeric_fields["quad_number"],
        ))

    return accepted, rejected


def parse_oga049m_permit_records(
    content: bytes,
) -> tuple[list[Oga049mPermitRecord], list[Oga049mIssue]]:
    """Parse OGA049M type-02 permit rows without acquiring or writing data.

    The RRC OGA049M manual specifies 510-byte records. Its II.13 layout shows
    record IDs at one-based positions 1 and 3, then the seven-digit permit
    number at position 5 and two-digit sequence at position 12. The parser
    checks both documented IDs and the key fields; non-02 record types from a
    full master tape are skipped, while malformed type-02 rows are reported.
    """
    if not content:
        raise Oga049mFormatError("OGA049M file is empty")

    if b"\n" in content or b"\r" in content:
        chunks = content.splitlines()
    else:
        if len(content) % OGA049M_RECORD_LENGTH:
            raise Oga049mFormatError(
                f"fixed-block OGA049M size must be a multiple of {OGA049M_RECORD_LENGTH} bytes"
            )
        chunks = [
            content[offset:offset + OGA049M_RECORD_LENGTH]
            for offset in range(0, len(content), OGA049M_RECORD_LENGTH)
        ]

    accepted: list[Oga049mPermitRecord] = []
    rejected: list[Oga049mIssue] = []
    for row_number, chunk in enumerate(chunks, start=1):
        if len(chunk) != OGA049M_RECORD_LENGTH:
            raise Oga049mFormatError(
                f"record {row_number} has {len(chunk)} bytes; expected {OGA049M_RECORD_LENGTH}"
            )
        try:
            row = chunk.decode("ascii")
        except UnicodeDecodeError:
            rejected.append(Oga049mIssue(row_number, "record contains non-ASCII bytes"))
            continue

        record_type = row[0:2]
        if record_type not in OGA049M_RECORD_TYPES:
            rejected.append(Oga049mIssue(row_number, f"unknown record type {record_type!r}"))
            continue
        if record_type != "02":
            rejected.append(Oga049mIssue(
                row_number,
                f"known non-permit record type {record_type!r} skipped",
                disposition="skipped",
            ))
            continue

        embedded_record_type = row[2:4]
        if embedded_record_type != "02":
            rejected.append(Oga049mIssue(
                row_number,
                f"type-02 row has embedded record ID {embedded_record_type!r}; expected '02'",
            ))
            continue

        permit_number = row[4:11]
        sequence_number = row[11:13]
        county_code = row[13:16]
        district = row[48:50]
        numeric_fields = {
            "permit_number": permit_number,
            "sequence_number": sequence_number,
            "county_code": county_code,
            "district": district,
        }
        malformed = next(
            (name for name, value in numeric_fields.items() if not value.isdigit()),
            None,
        )
        if malformed:
            rejected.append(Oga049mIssue(row_number, f"{malformed} contains nonnumeric characters"))
            continue
        if permit_number == "0000000":
            rejected.append(Oga049mIssue(row_number, "permit_number is all zeroes"))
            continue

        accepted.append(Oga049mPermitRecord(
            row_number=row_number,
            record_type=record_type,
            permit_number=permit_number,
            sequence_number=sequence_number,
            county_code=county_code,
            lease_name=row[16:48].strip(),
            district=district,
            well_number=row[50:56].strip(),
            source_key=f"{permit_number}:{sequence_number}",
        ))

    return accepted, rejected


def normalize_texas_api(value: Any) -> str | None:
    """Return the 8-digit Texas county+well-bore key for supported API forms.

    MAF016 stores eight digits. Map layers may store that value directly or a
    state-prefixed 10/14 digit API. Extended API suffixes are discarded only
    for lookup; original field values remain in the output and duplicates are
    reported as ambiguous.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            return None
        text = str(int(value))
    elif isinstance(value, int):
        text = str(value)
    else:
        text = str(value).strip()
        if not text:
            return None
        if not re.fullmatch(r"[0-9\s.\-/]+", text):
            return None

    digits = re.sub(r"\D", "", text)
    if isinstance(value, (int, float)) and len(digits) < 8:
        digits = digits.zfill(8)
    if len(digits) == 8:
        return digits if digits != "00000000" else None
    if len(digits) in (10, 14) and digits.startswith("42"):
        key = digits[2:10]
        return key if key != "00000000" else None
    return None


def _api_value(properties: dict[str, Any]) -> Any:
    for name, value in properties.items():
        normalized = re.sub(r"[^a-z0-9]", "", str(name).casefold())
        if normalized in API_ALIASES and value not in (None, ""):
            return value
    return None


def join_well_features(
    features: Iterable[dict[str, Any]],
    records: Iterable[Maf016Record],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Enrich only one-to-one API matches; classify all other records."""
    input_features = list(features)
    input_records = list(records)
    feature_api: list[str | None] = []
    features_by_api: dict[str, list[int]] = defaultdict(list)
    for index, feature in enumerate(input_features):
        properties = feature.get("properties")
        raw_api = _api_value(properties) if isinstance(properties, dict) else None
        key = normalize_texas_api(raw_api)
        feature_api.append(key)
        if key:
            features_by_api[key].append(index)

    records_by_api: dict[str, list[Maf016Record]] = defaultdict(list)
    for record in input_records:
        key = normalize_texas_api(record.api_number)
        if key:
            records_by_api[key].append(record)

    enriched: list[dict[str, Any]] = []
    matched_feature_count = 0
    no_api_count = 0
    unmatched_feature_count = 0
    ambiguous_feature_count = 0
    for index, feature in enumerate(input_features):
        key = feature_api[index]
        matches = records_by_api.get(key, []) if key else []
        duplicate_map = bool(key and len(features_by_api[key]) > 1)
        if key is None:
            status = "missing_or_unsupported_api"
            no_api_count += 1
        elif not matches:
            status = "no_maf016_match"
            unmatched_feature_count += 1
        elif duplicate_map or len(matches) != 1:
            status = "ambiguous_api_match"
            ambiguous_feature_count += 1
        else:
            status = "matched"
            matched_feature_count += 1

        output_feature = dict(feature)
        properties = dict(feature.get("properties") or {})
        linkage: dict[str, Any] = {
            "status": status,
            "api_wellbore_key": key,
            "relation": "Texas API county+well-bore identity",
        }
        if status == "matched":
            linkage["maf016_row_number"] = matches[0].row_number
            linkage["maf016"] = asdict(matches[0])
        output_feature["properties"] = {**properties, "openenergy_rrc_api_join": linkage}
        enriched.append(output_feature)

    records_with_unique_feature = 0
    unmatched_record_count = 0
    ambiguous_record_count = 0
    for key, keyed_records in records_by_api.items():
        map_candidates = features_by_api.get(key, [])
        if not map_candidates:
            unmatched_record_count += len(keyed_records)
        elif len(map_candidates) != 1 or len(keyed_records) != 1:
            ambiguous_record_count += len(keyed_records)
        else:
            records_with_unique_feature += 1

    counts = {
        "map_features": len(input_features),
        "map_features_with_supported_api": len(feature_api) - no_api_count,
        "map_features_matched_one_to_one": matched_feature_count,
        "map_features_missing_or_unsupported_api": no_api_count,
        "map_features_without_maf016_match": unmatched_feature_count,
        "map_features_ambiguous": ambiguous_feature_count,
        "maf016_records": len(input_records),
        "maf016_records_with_unique_map_match": records_with_unique_feature,
        "maf016_records_without_map_match": unmatched_record_count,
        "maf016_records_ambiguous": ambiguous_record_count,
    }
    return enriched, counts


def match_maf016_permit_candidates(
    wells: Iterable[Maf016Record],
    permit_rows: Iterable[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Generate reviewed candidates from MAF016 permit numbers to permit rows.

    The MAF016 record carries a permit number but not the permit-master
    sequence. Therefore the number is only a candidate key: multiple permit
    rows or sequences remain ambiguous and are never assigned to a well.
    Permit rows are already parsed caller inputs; this function does not parse
    OGA049M files or acquire source data.
    """
    input_wells = list(wells)
    input_permit_rows = list(permit_rows)
    permits_by_number: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rejected_permit_rows: list[dict[str, Any]] = []

    def digits(value: Any) -> str | None:
        if value is None or isinstance(value, bool):
            return None
        text = str(value).strip()
        return text if text and text.isdigit() else None

    for row_number, permit in enumerate(input_permit_rows, start=1):
        source_key = str(permit.get("source_key") or "").strip()
        permit_number = digits(permit.get("permit_number"))
        sequence_number = digits(permit.get("sequence_number"))
        issues: list[str] = []
        if permit_number is None:
            issues.append("missing or nonnumeric permit_number")
        if sequence_number is None:
            issues.append("missing or nonnumeric sequence_number")
        if not source_key:
            issues.append("missing source_key")
        if issues:
            rejected_permit_rows.append({"row_number": permit.get("row_number", row_number), "reason": "; ".join(issues)})
        if permit_number is not None:
            candidate = {
                "source_key": source_key or None,
                "permit_number": permit.get("permit_number"),
                "sequence_number": permit.get("sequence_number"),
                "permit_key": f"{permit_number}:{sequence_number}" if sequence_number is not None and source_key else None,
                "attributes": permit.get("attributes") if isinstance(permit.get("attributes"), dict) else {},
                "row_number": permit.get("row_number", row_number),
                "candidate_key_complete": not issues,
            }
            permits_by_number[permit_number].append(candidate)

    results: list[dict[str, Any]] = []
    counts = {
        "maf016_records": len(input_wells),
        "permit_master_rows": len(input_permit_rows),
        "permit_rows_with_issues": len(rejected_permit_rows),
        "wells_unique_candidates": 0,
        "wells_without_permit_match": 0,
        "wells_with_ambiguous_permit_candidates": 0,
        "wells_missing_permit_number": 0,
        "wells_with_invalid_permit_candidate": 0,
    }

    for well in input_wells:
        permit_number = digits(well.permit_number)
        candidates = permits_by_number.get(permit_number, []) if permit_number is not None else []
        if permit_number is None:
            status = "missing_well_permit_number"
            counts["wells_missing_permit_number"] += 1
        elif not candidates:
            status = "no_permit_candidate"
            counts["wells_without_permit_match"] += 1
        elif len(candidates) > 1:
            status = "ambiguous_permit_candidates"
            counts["wells_with_ambiguous_permit_candidates"] += 1
        elif not candidates[0]["candidate_key_complete"]:
            status = "invalid_permit_candidate"
            counts["wells_with_invalid_permit_candidate"] += 1
        else:
            status = "unique_permit_candidate"
            counts["wells_unique_candidates"] += 1

        results.append({
            "well_row_number": well.row_number,
            "api_number": well.api_number,
            "source_permit_number": well.permit_number,
            "status": status,
            "relation": "MAF016 permit_number candidate to permit-master permit_number; sequence is retained",
            "permit_candidates": [
                {key: value for key, value in candidate.items() if key != "candidate_key_complete"}
                for candidate in candidates
            ],
            "assigned_permit": None,
        })

    counts["rejected_permit_rows"] = rejected_permit_rows
    counts["permit_rows_without_numeric_permit_number"] = sum(
        "permit_number" in row["reason"] for row in rejected_permit_rows
    )
    return results, counts


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _outside_repository(path: Path, label: str) -> Path:
    resolved = path.expanduser().resolve()
    try:
        resolved.relative_to(REPOSITORY_ROOT)
    except ValueError:
        return resolved
    raise SystemExit(f"Refusing to use {label} inside the repository; keep source data and outputs external.")


def _source_url(value: str, label: str) -> str:
    parsed = urlparse(value.strip())
    if (parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
        raise ValueError(f"{label} must be a public HTTP(S) landing page without credentials, query, or fragment")
    return value.strip()


def _load_well_points(filename: str, content: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if Path(filename).suffix.casefold() not in {".json", ".geojson", ".zip"}:
        raise ImportFormatError("well locations must be GeoJSON or a zipped point Shapefile")
    features: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for row in iter_input_rows(filename, content):
        try:
            if row.values.get("__parse_error"):
                raise RowValidationError(str(row.values["__parse_error"]))
            asset = normalize_asset(row)
            features.append({
                "type": "Feature",
                "id": asset.source_key,
                "geometry": {"type": "Point", "coordinates": [asset.longitude, asset.latitude]},
                "properties": asset.attributes,
            })
        except (RowValidationError, ValueError, TypeError) as exc:
            rejected.append({"row_number": row.row_number, "reason": str(exc) or "row could not be normalized"})
    return features, rejected


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Join MAF016 well attributes to a local well-point file by Texas API; no data is downloaded."
    )
    parser.add_argument("--well-points", required=True, type=Path, help="GeoJSON or zipped point Shapefile")
    parser.add_argument("--maf016", required=True, type=Path, help="240-character ASCII MAF016 file")
    parser.add_argument("--well-source-url", required=True, help="public source landing page for well locations")
    parser.add_argument("--api-source-url", required=True, help="public source landing page for MAF016 API records")
    parser.add_argument("--data-as-of", help="source snapshot date in YYYY-MM-DD form")
    parser.add_argument("--rights-state", choices=sorted(RIGHTS_STATES), required=True,
                        help="assertion that the supplied records may be locally transformed")
    parser.add_argument("--terms-note", required=True, help="source-specific terms or user authorization note")
    parser.add_argument("--output", required=True, type=Path, help="joined GeoJSON destination outside this repository")
    parser.add_argument("--force", action="store_true", help="replace an existing output and manifest")
    args = parser.parse_args(argv)
    if not args.terms_note.strip():
        parser.error("--terms-note must not be blank")
    if args.data_as_of:
        try:
            date.fromisoformat(args.data_as_of)
        except ValueError:
            parser.error("--data-as-of must use YYYY-MM-DD")
    try:
        args.well_source_url = _source_url(args.well_source_url, "--well-source-url")
        args.api_source_url = _source_url(args.api_source_url, "--api-source-url")
    except ValueError as exc:
        parser.error(str(exc))
    return args


def _oga049m_parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parse locally supplied OGA049M permit-master records; no RRC data is downloaded."
    )
    parser.add_argument("--permit-master", required=True, type=Path, help="510-byte ASCII OGA049M permit-master file")
    parser.add_argument("--source-url", required=True, help="public source landing page for this supplied file")
    parser.add_argument("--data-as-of", help="source snapshot date in YYYY-MM-DD form")
    parser.add_argument("--rights-state", choices=sorted(RIGHTS_STATES), required=True,
                        help="assertion that the supplied records may be locally transformed")
    parser.add_argument("--terms-note", required=True, help="source-specific terms or user authorization note")
    parser.add_argument("--output", required=True, type=Path, help="selected-record JSON destination outside this repository")
    parser.add_argument("--force", action="store_true", help="replace an existing output and manifest")
    args = parser.parse_args(argv)
    if not args.terms_note.strip():
        parser.error("--terms-note must not be blank")
    if args.data_as_of:
        try:
            date.fromisoformat(args.data_as_of)
        except ValueError:
            parser.error("--data-as-of must use YYYY-MM-DD")
    try:
        args.source_url = _source_url(args.source_url, "--source-url")
    except ValueError as exc:
        parser.error(str(exc))
    return args


def main_oga049m(argv: list[str] | None = None) -> int:
    """Parse a caller-supplied OGA049M file behind an explicit local-rights gate."""
    args = _oga049m_parse_args(argv)
    input_path = _outside_repository(args.permit_master, "OGA049M input")
    output = _outside_repository(args.output, "OGA049M parsed-record output")
    manifest_path = output.with_suffix(".manifest.json")
    if output == input_path or manifest_path == input_path:
        raise SystemExit("Output and manifest must have different paths from the input file.")
    if output.suffix.casefold() not in {".json", ".geojson"}:
        raise SystemExit("Parsed output must use a .json or .geojson extension.")
    if not args.force and (output.exists() or manifest_path.exists()):
        raise SystemExit("Output or manifest already exists; choose a new name or pass --force.")

    try:
        content = input_path.read_bytes()
        records, issues = parse_oga049m_permit_records(content)
    except (OSError, Oga049mFormatError) as exc:
        raise SystemExit(str(exc)) from None

    skipped = [issue for issue in issues if issue.disposition == "skipped"]
    rejected = [issue for issue in issues if issue.disposition == "rejected"]
    counts = {
        "total_input_rows": len(records) + len(issues),
        "accepted_permit_rows": len(records),
        "skipped_non_permit_rows": len(skipped),
        "rejected_rows": len(rejected),
    }
    encoded_output = (json.dumps({
        "operation": "rrc_oga049m_permit_parse",
        "source": {
            "source_url": args.source_url,
            "data_as_of": args.data_as_of,
            "rights_state": args.rights_state,
            "terms_note": args.terms_note.strip(),
            "file_sha256": _sha256_bytes(content),
        },
        "counts": counts,
        "records": [asdict(record) for record in records],
        "issues": [asdict(issue) for issue in issues],
    }, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded_output)
    manifest = {
        "operation": "rrc_oga049m_permit_parse",
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_as_of": args.data_as_of,
        "rights_state": args.rights_state,
        "terms_note": args.terms_note.strip(),
        "rights_state_is_user_attested_not_a_legal_determination": True,
        "source": {
            "source_url": args.source_url,
            "sha256": _sha256_bytes(content),
            "size_bytes": len(content),
            "layout_manual": OGA049M_MANUAL_URL,
        },
        "counts": counts,
        "accepted_source_rows": [record.row_number for record in records],
        "skipped_rows": [asdict(issue) for issue in skipped[:50]],
        "rejected_rows": [asdict(issue) for issue in rejected[:50]],
        "output_sha256": _sha256_bytes(encoded_output),
        "limitations": [
            "Record positions and conservative row handling have synthetic-fixture verification only until an authorized source snapshot is checked.",
            "Permit number and sequence are preserved as a candidate key; no well-to-permit relationship is inferred or assigned.",
            "The selected rights state is user-attested and is not a legal determination or a redistribution grant.",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "manifest": str(manifest_path), "counts": counts}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    well_path = _outside_repository(args.well_points, "well-location input")
    api_path = _outside_repository(args.maf016, "MAF016 input")
    output = _outside_repository(args.output, "joined GeoJSON output")
    manifest_path = output.with_suffix(".manifest.json")
    if output in {well_path, api_path} or manifest_path in {well_path, api_path}:
        raise SystemExit("Output and manifest must have different paths from both input files.")
    if output.suffix.casefold() not in {".json", ".geojson"}:
        raise SystemExit("Joined output must use a .geojson or .json extension.")
    if not args.force and (output.exists() or manifest_path.exists()):
        raise SystemExit("Output or manifest already exists; choose a new name or pass --force.")

    try:
        api_content = api_path.read_bytes()
        well_content = well_path.read_bytes()
        api_records, api_issues = parse_maf016(api_content)
        well_features, well_issues = _load_well_points(well_path.name, well_content)
    except (OSError, ImportFormatError, Maf016FormatError) as exc:
        raise SystemExit(str(exc)) from None

    joined, counts = join_well_features(well_features, api_records)
    counts["maf016_rejected_rows"] = len(api_issues)
    counts["well_location_rejected_rows"] = len(well_issues)
    output_collection = {"type": "FeatureCollection", "features": joined}
    encoded_output = (json.dumps(output_collection, ensure_ascii=False, default=str, separators=(",", ":")) + "\n").encode("utf-8")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded_output)
    manifest = {
        "operation": "rrc_maf016_api_well_candidate_join",
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_as_of": args.data_as_of,
        "rights_state": args.rights_state,
        "terms_note": args.terms_note.strip(),
        "rights_state_is_user_attested_not_a_legal_determination": True,
        "sources": {
            "well_points": {"source_url": args.well_source_url, "sha256": _sha256_bytes(well_content), "size_bytes": len(well_content)},
            "maf016": {"source_url": args.api_source_url, "sha256": _sha256_bytes(api_content), "size_bytes": len(api_content)},
            "maf016_layout_manual": MAF016_MANUAL_URL,
        },
        "join_key": "8-digit Texas API county+well-bore number; supported 10/14 digit state-prefixed forms normalize to the same 8-digit key",
        "ambiguous_keys_are_not_enriched": True,
        "counts": counts,
        "rejected_maf016_rows": [asdict(issue) for issue in api_issues[:50]],
        "rejected_well_rows": well_issues[:50],
        "output_sha256": hashlib.sha256(encoded_output).hexdigest(),
        "limitations": [
            "This local parser and candidate join have only synthetic-fixture verification until an authorized source snapshot is checked.",
            "A nonzero MAF016 permit number is preserved as a source attribute, not proof of a match to the current drilling-permit master file.",
            "API values that are unsupported, duplicated, or one-to-many are reported without selecting a winner.",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "manifest": str(manifest_path), "counts": counts}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
