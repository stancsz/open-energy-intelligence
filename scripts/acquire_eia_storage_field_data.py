"""Acquire Texas field-level EIA-191 storage reference snapshots.

The official EIA Respondent Query System is the source. Raw responses and
generated CSV/manifest pairs are kept under the ignored downloads cache so the
repository's tracked-reference-data cap remains unchanged. Run the generic
Registry importer after acquisition to preview or import the two snapshots.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import urllib.request
from calendar import month_abbr
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA-191 reference snapshot)"
COPYRIGHT_URL = "https://www.eia.gov/about/copyrights_reuse.php"
ANNUAL_PAGE = "https://www.eia.gov/naturalgas/annual/"
QUERY_PAGE = "https://www.eia.gov/naturalgas/ngqs/"
MAX_RESPONSE_BYTES = 20 * 1024 * 1024

SNAPSHOTS = (
    {
        "report": "RP7",
        "year": 2024,
        "endpoint": "https://www.eia.gov/naturalgas/ngqs/data/report/RP7/data/2024/2024",
        "cache": "eia_ngqs_rp7_2024.json",
        "output": "eia_natural_gas_storage_field_capacity_texas_2024.csv",
        "dataset": "EIA-191 natural gas storage field capacity, Texas annual 2024",
        "page": ANNUAL_PAGE,
        "entity_type": "gas_storage_field_capacity",
        "source_key_basis": "EIA RP7 record ID scoped to annual report year 2024",
        "state_field": "b",
        "name_source_field": "f",
        "columns": (
            ("record_id", "id"), ("year", "a"), ("state", "b"),
            ("gas_field_code", "c"), ("reservoir_code", "d"),
            ("operator", "e"), ("field_name", "f"), ("reservoir_name", "g"),
            ("field_type", "h"), ("county", "i"), ("region", "j"),
            ("status", "k"), ("base_gas_mcf", "l"),
            ("working_gas_capacity_mcf", "m"), ("total_field_capacity_mcf", "n"),
            ("maximum_daily_delivery_mcf", "o"),
        ),
        "limitations": [
            "Annual capacity and field-type attributes are reported as of December 31, 2024; this is not a live asset feed or a measure of current inventory or flow.",
            "The EIA query result supplies no facility coordinates or pipeline interconnection geometry; company, field, reservoir, and county text are not a verified spatial join.",
            "Operator-reported survey attributes can be revised; retain the source report year and file hash when comparing snapshots.",
        ],
    },
    {
        "report": "RP8",
        "year": 2026,
        "endpoint": "https://www.eia.gov/naturalgas/ngqs/data/report/RP8/data/2026/2026",
        "cache": "eia_ngqs_rp8_2026.json",
        "output": "eia_natural_gas_storage_field_capacity_texas_2026_monthly_jan-aug.csv",
        "dataset": "EIA-191 natural gas storage field capacity, Texas monthly 2026 through August",
        "page": QUERY_PAGE,
        "entity_type": "gas_storage_field_capacity_observation",
        "source_key_basis": "EIA RP8 record ID scoped to each 2026 report month",
        "state_field": "c",
        "name_source_field": "g",
        "columns": (
            ("record_id", "id"), ("year", "a"), ("month", "b"), ("state", "c"),
            ("gas_field_code", "d"), ("reservoir_code", "e"),
            ("operator", "f"), ("field_name", "g"), ("reservoir_name", "h"),
            ("field_type", "i"), ("county", "j"), ("region", "k"),
            ("status", "l"), ("base_gas_mcf", "m"),
            ("working_gas_capacity_mcf", "n"), ("total_field_capacity_mcf", "o"),
            ("maximum_daily_delivery_mcf", "p"),
        ),
        "limitations": [
            "This EIA-191 monthly report contains field-level base gas and capacity/status attributes; it does not supply actual monthly injections, withdrawals, or observed inventory in this table.",
            "The downloaded 2026 snapshot contains January through August 2026; it does not imply data for later months or real-time conditions.",
            "The EIA query result supplies no facility coordinates or pipeline interconnection geometry; company, field, reservoir, and county text are not a verified spatial join.",
            "Operator-reported survey attributes can be revised; retain the source report month and file hash when comparing snapshots.",
        ],
    },
)


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def fetch(url: str, cache: Path, refresh: bool) -> tuple[bytes, str]:
    if cache.is_file() and not refresh:
        content = cache.read_bytes()
        retrieval = "used cached EIA NGQS response"
    else:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=90) as response:
            content = response.read(MAX_RESPONSE_BYTES + 1)
        if len(content) > MAX_RESPONSE_BYTES:
            raise ValueError(f"EIA response exceeds {MAX_RESPONSE_BYTES}-byte cap")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(content)
        retrieval = "downloaded official EIA NGQS response"
    if not content or len(content) > MAX_RESPONSE_BYTES:
        raise ValueError(f"invalid EIA response size: {len(content)} bytes")
    return content, retrieval


def build_extract(snapshot: dict[str, Any], response: bytes) -> tuple[bytes, list[dict[str, Any]]]:
    document = json.loads(response.decode("utf-8-sig"))
    rows = document.get("data")
    columns = document.get("columns")
    if not isinstance(rows, list) or not isinstance(columns, list):
        raise ValueError("EIA NGQS response must contain data and columns arrays")
    available_fields = {column.get("field") for column in columns if isinstance(column, dict)}
    expected_fields = {source for _target, source in snapshot["columns"]} - {"id"}
    if not expected_fields.issubset(available_fields):
        raise ValueError(f"EIA {snapshot['report']} column contract changed: {sorted(available_fields)}")

    records: list[dict[str, Any]] = []
    for source_row in rows:
        if str(source_row.get(snapshot["state_field"]) or "").strip().upper() != "TX":
            continue
        if int(source_row.get("a") or 0) != snapshot["year"]:
            raise ValueError(f"unexpected year in EIA {snapshot['report']} response")
        month = int(source_row.get("b") or 0) if snapshot["report"] == "RP8" else None
        if snapshot["report"] == "RP8" and not 1 <= month <= 12:
            raise ValueError(f"invalid report month in EIA row: {source_row.get('b')!r}")
        record_id = str(source_row.get("id") or "").strip()
        if not record_id:
            raise ValueError(f"EIA {snapshot['report']} row is missing its source ID")
        key = (
            f"EIA_{snapshot['report']}:{snapshot['year']}-{month:02d}:{record_id}"
            if month is not None else f"EIA_{snapshot['report']}:{snapshot['year']}:{record_id}"
        )
        row: dict[str, Any] = {"source_key": key}
        row.update({target: source_row.get(source) for target, source in snapshot["columns"]})
        for text_field in ("operator", "field_name", "reservoir_name", "field_type", "county", "region", "status"):
            if row.get(text_field) is not None:
                row[text_field] = str(row[text_field]).strip()
        records.append(row)
    if not records:
        raise ValueError(f"Texas filter produced no rows for EIA {snapshot['report']}")
    keys = [record["source_key"] for record in records]
    if len(keys) != len(set(keys)):
        raise ValueError(f"duplicate source keys in EIA {snapshot['report']} Texas result")

    headers = ["source_key", *(target for target, _source in snapshot["columns"])]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=headers, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(records)
    return output.getvalue().encode("utf-8"), records


def output_filename(snapshot: dict[str, Any], records: list[dict[str, Any]]) -> str:
    if snapshot["report"] != "RP8":
        return snapshot["output"]
    months = sorted({int(row["month"]) for row in records})
    if not months or months != list(range(1, months[-1] + 1)):
        raise ValueError(f"expected a continuous January-to-current-month RP8 window; got {months}")
    first, last = month_abbr[months[0]].lower(), month_abbr[months[-1]].lower()
    return f"eia_natural_gas_storage_field_capacity_texas_2026_monthly_{first}-{last}.csv"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="fetch both EIA responses again instead of using the local cache")
    parser.add_argument("--force", action="store_true", help="replace generated CSVs and manifests")
    args = parser.parse_args()

    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the cache boundary check")

    generated: list[tuple[dict[str, Any], bytes, bytes, str, list[dict[str, Any]], bytes, str]] = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for snapshot in SNAPSHOTS:
        source_path = DOWNLOADS / snapshot["cache"]
        response, retrieval = fetch(snapshot["endpoint"], source_path, args.refresh)
        output, records = build_extract(snapshot, response)
        months = sorted({int(row["month"]) for row in records if row.get("month") is not None})
        output_name = output_filename(snapshot, records)
        manifest = {
            "family": "eia_191_natural_gas_storage",
            "dataset": snapshot["dataset"],
            "publisher": "U.S. Energy Information Administration",
            "license": "U.S. government work; EIA information products are public domain. Third-party protected items and EIA marks are excluded.",
            "license_url": COPYRIGHT_URL,
            "attribution": f"Source: U.S. Energy Information Administration; EIA Form 191, report {snapshot['report']}, data year {snapshot['year']}.",
            "source_url": snapshot["page"],
            "source_page": QUERY_PAGE,
            "source_api_url": snapshot["endpoint"],
            "source_file": source_path.name,
            "source_sha256": digest(response),
            "source_bytes": len(response),
            "source_report": snapshot["report"],
            "source_report_description": "191 Field Level Storage Data (Annual)" if snapshot["report"] == "RP7" else "191 Field Level Storage Data (Monthly)",
            "retrieved_at_utc": now,
            "retrieval": retrieval,
            "report_year": snapshot["year"],
            "report_months": months,
            "scope": "All reported Texas rows; preserve active and inactive field status; no further operator or field-name filter.",
            "record_count": len(records),
            "source_fields": [target for target, _source in snapshot["columns"]],
            "source_key_basis": snapshot["source_key_basis"],
            "output_file": f"downloads/{output_name}",
            "output_sha256": digest(output),
            "output_bytes": len(output),
            "registry_import": {
                "entity_type": snapshot["entity_type"],
                "source_key_field": "source_key",
                "name_field": "field_name",
                "status": "ready for documented-rights Registry import",
            },
            "limitations": snapshot["limitations"],
        }
        manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        generated.append((snapshot, output, response, retrieval, records, manifest_bytes, output_name))

    target_paths = [
        path
        for snapshot, _output, _response, _retrieval, _records, _manifest, output_name in generated
        for path in (
            DOWNLOADS / output_name,
            (DOWNLOADS / output_name).with_suffix(".manifest.json"),
        )
    ]
    if not args.force and any(path.exists() for path in target_paths):
        raise FileExistsError(f"refusing to overwrite {next(path for path in target_paths if path.exists())}; pass --force to replace generated outputs")

    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    for snapshot, output, _response, _retrieval, records, manifest_bytes, output_name in generated:
        output_path = DOWNLOADS / output_name
        manifest_path = output_path.with_suffix(".manifest.json")
        output_path.write_bytes(output)
        manifest_path.write_bytes(manifest_bytes)
        months = sorted({row["month"] for row in records if row.get("month") is not None})
        month_label = f" months={months[0]}-{months[-1]}" if months else ""
        print(f"{output_path.relative_to(ROOT).as_posix()}: rows={len(records)} bytes={len(output)}{month_label} sha256={digest(output)}")
    tracked_bytes = sum(
        path.stat().st_size for path in REFERENCE.rglob("*")
        if path.is_file() and DOWNLOADS.resolve() not in path.resolve().parents
    )
    if tracked_bytes > 50 * 1024 * 1024:
        raise RuntimeError(f"tracked reference data exceed the 50 MiB cap: {tracked_bytes} bytes")
    print(f"tracked_reference_bytes={tracked_bytes}/{50 * 1024 * 1024}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
