"""Acquire the Texas portion of Berkeley Lab's Queued Up 2026 dataset.

The official workbook and Texas-only derived CSV remain under the ignored
data/reference/downloads/ cache. This is a snapshot of proposed generation
requests through 2025, not committed or forecast capacity.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import openpyxl


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
SOURCE_PAGE = "https://emp.lbl.gov/queues"
SOURCE_URL = "https://eta-publications.lbl.gov/sites/default/files/2026-05/lbnl_ix_queue_data_file_thru2025.xlsx"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
CACHE_NAME = "lbnl_queued_up_2026.xlsx"
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (LBNL Queued Up Texas project data)"
SHEET_NAME = "03. Complete Queue Data"
HEADER_ROW = 2
FIRST_DATA_ROW = 3


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def fetch(refresh: bool) -> tuple[bytes, str]:
    cache = DOWNLOADS / CACHE_NAME
    if cache.is_file() and not refresh:
        content = cache.read_bytes()
        retrieval = "used cached official Berkeley Lab Queued Up 2026 workbook"
    else:
        request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=180) as response:
            content = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(content) > MAX_DOWNLOAD_BYTES:
            raise ValueError(f"LBNL workbook exceeds {MAX_DOWNLOAD_BYTES}-byte download cap")
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(content)
        retrieval = "downloaded official Berkeley Lab Queued Up 2026 workbook"
    if not content or len(content) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"invalid LBNL workbook size: {len(content)} bytes")
    return content, retrieval


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def extract(workbook_bytes: bytes) -> tuple[bytes, list[dict[str, Any]], dict[str, Any]]:
    workbook = openpyxl.load_workbook(__import__("io").BytesIO(workbook_bytes), read_only=True, data_only=True)
    if SHEET_NAME not in workbook.sheetnames:
        workbook.close()
        raise ValueError(f"Berkeley Lab workbook is missing {SHEET_NAME!r}")
    sheet = workbook[SHEET_NAME]
    raw_headers = next(sheet.iter_rows(min_row=HEADER_ROW, max_row=HEADER_ROW, values_only=True))
    fields = [" ".join(str(value or "").split()) for value in raw_headers]
    if not fields or fields[0] != "q_id" or "state" not in fields or "mw_1" not in fields:
        workbook.close()
        raise ValueError(f"unexpected LBNL complete-queue schema: {fields}")
    if len(fields) != len(set(fields)):
        workbook.close()
        raise ValueError("LBNL complete-queue header has duplicate field names")
    state_index = fields.index("state")
    records: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for row_number, values in enumerate(sheet.iter_rows(min_row=FIRST_DATA_ROW, values_only=True), start=FIRST_DATA_ROW):
        if len(values) <= state_index or _cell(values[state_index]).upper() != "TX":
            continue
        record: dict[str, Any] = {
            "source_key": f"LBNL_QUEUED_UP_2026:TX:sheet-row-{row_number}",
            "source_row_number": row_number,
        }
        for index, field in enumerate(fields):
            record[field] = _cell(values[index]) if index < len(values) else ""
        if record["source_key"] in seen_keys:
            workbook.close()
            raise ValueError(f"duplicate LBNL snapshot row key {record['source_key']}")
        seen_keys.add(record["source_key"])
        records.append(record)
    if not records:
        workbook.close()
        raise ValueError("Berkeley Lab Texas queue extract returned no rows")

    output_fields = ["source_key", "source_row_number", *fields]
    import io
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=output_fields, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(records)
    workbook.close()
    q_ids = [record.get("q_id", "") for record in records]
    return stream.getvalue().encode("utf-8"), records, {
        "source_sheet": SHEET_NAME,
        "source_header_row": HEADER_ROW,
        "source_fields": fields,
        "output_fields": output_fields,
        "record_count": len(records),
        "unique_publisher_queue_id_count": len({value for value in q_ids if value and value.casefold() not in {"not assigned", "na", "n/a"}}),
        "blank_or_unassigned_queue_id_count": sum(not value or value.casefold() in {"not assigned", "na", "n/a"} for value in q_ids),
        "states": sorted({record.get("state", "") for record in records}),
        "regions": sorted({record.get("region", "") for record in records if record.get("region")}),
        "status_counts": _counts(records, "q_status"),
        "type_counts": _counts(records, "type_clean"),
    }


def _counts(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        value = str(record.get(field) or "(blank)")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold())))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download the official workbook instead of using the cache")
    parser.add_argument("--force", action="store_true", help="replace generated CSV and manifest")
    args = parser.parse_args()
    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the cache boundary check")

    source_bytes, retrieval = fetch(args.refresh)
    output, records, metadata = extract(source_bytes)
    if len(output) > MAX_UPLOAD_BYTES:
        raise ValueError(f"derived CSV exceeds the Registry's {MAX_UPLOAD_BYTES}-byte upload limit")
    output_name = "lbnl_queued_up_2026_texas_interconnection_requests.csv"
    output_path = DOWNLOADS / output_name
    manifest_path = output_path.with_suffix(".manifest.json")
    if not args.force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite {output_path}; pass --force to replace generated outputs")

    manifest = {
        "family": "lbnl_queued_up_2026_texas",
        "dataset": "Berkeley Lab Queued Up 2026 Texas project-level queue extract",
        "registry_name": "Berkeley Lab and GridTracker Queued Up 2026, Texas interconnection requests through 2025",
        "publisher": "Lawrence Berkeley National Laboratory and GridTracker",
        "license": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "license_url": LICENSE_URL,
        "attribution": "Lawrence Berkeley National Laboratory and GridTracker, Queued Up: 2026 Edition, project-level data through the end of 2025; workbook updated May 2026.",
        "source_url": SOURCE_PAGE,
        "source_page": SOURCE_PAGE,
        "source_file_url": SOURCE_URL,
        "source_file": CACHE_NAME,
        "source_sha256": digest(source_bytes),
        "source_bytes": len(source_bytes),
        "source_sheet": metadata["source_sheet"],
        "source_header_row": metadata["source_header_row"],
        "data_through": "2025-12-31",
        "workbook_last_updated": "2026-05",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "retrieval": retrieval,
        "selection": "All rows in the publisher's complete queue data sheet whose state field is TX; preserves source row fields and publisher queue ID when present.",
        "scope": "Texas project requests for transmission-connected generation and storage, including active and historical withdrawn/completed requests represented by the 2026 workbook. No map geometry is inferred from county or point-of-interconnection text.",
        "record_count": len(records),
        "unique_publisher_queue_id_count": metadata["unique_publisher_queue_id_count"],
        "blank_or_unassigned_queue_id_count": metadata["blank_or_unassigned_queue_id_count"],
        "regions": metadata["regions"],
        "status_counts": metadata["status_counts"],
        "technology_type_counts": metadata["type_counts"],
        "source_fields": metadata["source_fields"],
        "fields": metadata["output_fields"],
        "source_key_basis": "Complete Queue Data worksheet row number from this frozen 2026 workbook; q_id is preserved separately and may be blank or unassigned for some records.",
        "output_file": f"downloads/{output_name}",
        "output_sha256": digest(output),
        "output_bytes": len(output),
        "registry_import": {
            "entity_type": "interconnection_queue_request",
            "source_key_field": "source_key",
            "name_field": "project_name",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            "Queue records are project requests seeking transmission interconnection, not load interconnection, distribution-connected projects or behind-the-meter projects.",
            "Proposed capacity and dates are developer/request values and do not establish site control, permits, financing, an executed agreement, construction or commercial operation; most queued capacity is not ultimately built.",
            "This workbook summarizes published queue sources using LBNL and GridTracker cleaning and aggregation. Preserve this vintage and attribution; subsequent source updates can change project status and fields.",
            "County and point-of-interconnection names are retained as reported text and are not coordinates, parcel evidence or an inferred asset match. Blank or unassigned publisher queue IDs remain visible; source_row_number is only a snapshot identity.",
            "The CC BY 4.0 license requires attribution to Lawrence Berkeley National Laboratory and GridTracker and does not imply endorsement of this application.",
        ],
    }
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"source={SOURCE_URL}")
    print(f"source_sha256={manifest['source_sha256']} source_bytes={len(source_bytes)}")
    print(f"output={output_path.relative_to(ROOT)} rows={len(records)} bytes={len(output)} sha256={manifest['output_sha256']}")
    print(f"unique publisher queue IDs={metadata['unique_publisher_queue_id_count']} blank/unassigned={metadata['blank_or_unassigned_queue_id_count']}")
    print(f"status_counts={json.dumps(metadata['status_counts'], ensure_ascii=False, sort_keys=True)}")
    print(f"tracked_reference_bytes={sum(p.stat().st_size for p in REFERENCE.rglob('*') if p.is_file() and 'downloads' not in p.parts)}/{50*1024*1024}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
