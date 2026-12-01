"""Acquire Texas utility, service territory and reliability tables from EIA-861.

The official 2025 ZIP and generated Texas-only CSV/manifest pairs stay in the
ignored reference download cache. Each workbook tab is imported separately so
the source, annual scope and original columns remain visible in Registry.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
SOURCE_URL = "https://www.eia.gov/electricity/data/eia861/zip/f8612025.zip"
SOURCE_PAGE = "https://www.eia.gov/electricity/data/eia861/"
COPYRIGHT_URL = "https://www.eia.gov/about/copyrights_reuse.php"
ARCHIVE_NAME = "eia861_2025.zip"
MAX_ARCHIVE_BYTES = 30 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA-861 Texas siting references)"

TABLES: tuple[dict[str, Any], ...] = (
    {
        "member": "Service_Territory_2025.xlsx",
        "sheet": "Counties_States",
        "header_rows": (1,),
        "first_data_row": 2,
        "output": "eia861_2025_texas_service_territory.csv",
        "registry_name": "EIA-861 2025 Texas utility service territory by county",
        "entity_type": "utility_service_territory",
        "key_fields": ("utility_number", "state", "county"),
        "name_field": "utility_name",
        "limitations": [
            "The table names counties and states where a utility reports equipment to distribute electricity to ultimate customers; it is not a service-territory polygon, feeder map, interconnection study, capacity guarantee or parcel-level availability determination.",
            "The snapshot is annual 2025 survey data. County membership does not establish that every address in a county is served by the named utility.",
        ],
    },
    {
        "member": "Sales_Ult_Cust_2025.xlsx",
        "sheet": "States",
        "header_rows": (1, 2, 3),
        "first_data_row": 4,
        "output": "eia861_2025_texas_utility_sales_by_sector.csv",
        "registry_name": "EIA-861 2025 Texas utility sales, revenue and customers by sector",
        "entity_type": "utility_sales_observation",
        "key_fields": ("utility_number", "part", "service_type", "state", "ba_code"),
        "name_field": "utility_name",
        "row_number_key_if_duplicate": True,
        "limitations": [
            "These annual utility survey values are sales, revenue and customer counts, not hourly load, peak deliverability, spare capacity, a data-center forecast or a current tariff quote.",
            "The source distinguishes observed and imputed records; retain data_type and service_type when comparing observations.",
        ],
    },
    {
        "member": "Delivery_Companies_2025.xlsx",
        "sheet": "Delivery Companies",
        "header_rows": (1, 2, 3),
        "first_data_row": 4,
        "output": "eia861_2025_texas_delivery_company_sales.csv",
        "registry_name": "EIA-861 2025 Texas delivery-company sales, revenue and customers",
        "entity_type": "utility_delivery_company_observation",
        "key_fields": ("utility_number", "state"),
        "name_field": "utility_name",
        "limitations": [
            "This is a 2025 annual, utility-reported delivery-company table with sector totals; it does not report hourly demand, substation constraints, available capacity, a specific facility load or a guaranteed service commitment.",
        ],
    },
    {
        "member": "Utility_Data_2025.xlsx",
        "sheet": "States",
        "header_rows": (1, 2),
        "first_data_row": 3,
        "output": "eia861_2025_texas_utility_grid_roles.csv",
        "registry_name": "EIA-861 2025 Texas utility grid roles and RTO affiliations",
        "entity_type": "utility_grid_role",
        "key_fields": ("utility_number", "state"),
        "name_field": "utility_name",
        "row_number_key_if_duplicate": True,
        "limitations": [
            "Reported utility activities and NERC/RTO affiliations provide organizational context only; they are not a nodal market map, transmission path, service-capacity measure or proof of a specific interconnection right.",
        ],
    },
    {
        "member": "Reliability_2025.xlsx",
        "sheet": "Reliability_States",
        "header_rows": (1, 2, 3),
        "first_data_row": 4,
        "output": "eia861_2025_texas_utility_reliability.csv",
        "registry_name": "EIA-861 2025 Texas utility-reported distribution reliability",
        "entity_type": "utility_reliability_observation",
        "key_fields": ("utility_number", "state"),
        "name_field": "utility_name",
        "limitations": [
            "SAIDI, SAIFI and CAIDI are annual utility-reported distribution reliability measures; the table includes differing reporting standards and event treatments, and is not an outage forecast or a site-specific reliability guarantee.",
            "Periods or metrics reported as a dot or blank remain missing and are not converted to zero. Compare only rows with compatible standards and event definitions.",
        ],
    },
)


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def fetch_archive(path: Path, refresh: bool) -> tuple[bytes, str]:
    if path.is_file() and not refresh:
        content = path.read_bytes()
        retrieval = "used cached official EIA-861 2025 ZIP"
    else:
        request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=90) as response:
            content = response.read(MAX_ARCHIVE_BYTES + 1)
        if len(content) > MAX_ARCHIVE_BYTES:
            raise ValueError(f"EIA-861 archive exceeds {MAX_ARCHIVE_BYTES}-byte cap")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        retrieval = "downloaded official EIA-861 2025 ZIP"
    if not content or len(content) > MAX_ARCHIVE_BYTES or not zipfile.is_zipfile(io.BytesIO(content)):
        raise ValueError("cached EIA-861 source is not a valid ZIP within the size limit")
    return content, retrieval


def _slug(value: Any) -> str:
    text = str(value or "").strip().casefold()
    text = text.replace("&", " and ").replace("/", " ")
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text


def _merged_value(sheet: Any, row: int, column: int, merged: dict[tuple[int, int], Any]) -> Any:
    value = sheet.cell(row, column).value
    return value if value is not None else merged.get((row, column))


def _merged_lookup(sheet: Any) -> dict[tuple[int, int], Any]:
    lookup: dict[tuple[int, int], Any] = {}
    for area in sheet.merged_cells.ranges:
        value = sheet.cell(area.min_row, area.min_col).value
        for row in range(area.min_row, area.max_row + 1):
            for column in range(area.min_col, area.max_col + 1):
                lookup[(row, column)] = value
    return lookup


def _headers(sheet: Any, header_rows: tuple[int, ...]) -> list[str]:
    merged = _merged_lookup(sheet)
    headers: list[str] = []
    for column in range(1, sheet.max_column + 1):
        parts: list[str] = []
        for row in header_rows:
            value = _merged_value(sheet, row, column, merged)
            if value is None:
                continue
            if str(value).strip().casefold().startswith("data type"):
                value = "data_type"
            part = _slug(value)
            if part and part not in parts and part not in {"utility_characteristics", "characteristics"}:
                parts.append(part)
        header = "_".join(parts)
        if not header:
            raise ValueError(f"blank header in {sheet.title} column {column}")
        headers.append(header)
    duplicates = sorted({header for header in headers if headers.count(header) > 1})
    if duplicates:
        raise ValueError(f"duplicate flattened headers in {sheet.title}: {duplicates}")
    return headers


def _records_for_table(archive: zipfile.ZipFile, table: dict[str, Any]) -> tuple[bytes, list[dict[str, Any]], bytes]:
    try:
        workbook_bytes = archive.read(table["member"])
    except KeyError:
        raise ValueError(f"source archive is missing {table['member']}") from None
    workbook = load_workbook(io.BytesIO(workbook_bytes), read_only=False, data_only=True)
    if table["sheet"] not in workbook.sheetnames:
        raise ValueError(f"source workbook is missing expected sheet {table['sheet']}")
    sheet = workbook[table["sheet"]]
    headers = _headers(sheet, table["header_rows"])
    if not headers or sheet.max_row < table["first_data_row"]:
        raise ValueError(f"source sheet has no data rows: {table['sheet']}")

    key_fields = list(table["key_fields"])
    if not set(key_fields).issubset(headers):
        raise ValueError(f"key fields changed for {table['sheet']}: {key_fields} not in {headers}")
    if table["name_field"] not in headers:
        raise ValueError(f"name field {table['name_field']} is missing from {table['sheet']}")

    records: list[dict[str, Any]] = []
    for source_row_number, values in enumerate(
        sheet.iter_rows(min_row=table["first_data_row"], max_row=sheet.max_row, values_only=True),
        start=table["first_data_row"],
    ):
        if all(value is None for value in values):
            continue
        record = {headers[index]: values[index] if index < len(values) else None for index in range(len(headers))}
        if str(record.get("state") or "").strip().upper() != "TX":
            continue
        if int(record.get("data_year") or 0) != 2025:
            raise ValueError(f"unexpected year in {table['sheet']}: {record.get('data_year')!r}")
        if table.get("row_number_key_if_duplicate"):
            record["source_sheet_row_number"] = source_row_number
        key_values = [str(record.get(field) or "").strip() for field in key_fields]
        if any(not value for value in key_values):
            raise ValueError(f"missing source-key field {key_fields} in {table['sheet']}")
        record["source_key"] = "EIA861:2025:" + ":".join(key_values)
        records.append(record)

    if not records:
        raise ValueError(f"Texas filter produced no rows for {table['sheet']}")
    source_key_counts: dict[str, int] = {}
    for record in records:
        source_key_counts[record["source_key"]] = source_key_counts.get(record["source_key"], 0) + 1
    if any(count > 1 for count in source_key_counts.values()):
        if not table.get("row_number_key_if_duplicate"):
            raise ValueError(f"duplicate source keys in {table['sheet']} Texas result")
        for record in records:
            if source_key_counts[record["source_key"]] > 1:
                record["source_key"] += f":row-{record['source_sheet_row_number']}"
    keys = [record["source_key"] for record in records]
    if len(keys) != len(set(keys)):
        raise ValueError(f"duplicate source keys remain in {table['sheet']} Texas result")

    # Put the stable Registry key first and retain every flattened source field.
    output_headers = ["source_key", *headers]
    if table.get("row_number_key_if_duplicate"):
        output_headers.append("source_sheet_row_number")
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=output_headers, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(records)
    return stream.getvalue().encode("utf-8"), records, workbook_bytes


def _manifest(table: dict[str, Any], archive_bytes: bytes, retrieval: str, output: bytes,
              records: list[dict[str, Any]], workbook_bytes: bytes, retrieved_at: str) -> bytes:
    document = {
        "family": "eia_861_texas_utility_siting",
        "dataset": table["registry_name"],
        "registry_name": table["registry_name"],
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. government work; EIA information products are public domain. Third-party protected items and EIA marks are excluded.",
        "license_url": COPYRIGHT_URL,
        "attribution": "Source: U.S. Energy Information Administration, Form EIA-861 detailed data, 2025 annual survey.",
        "source_url": SOURCE_PAGE,
        "source_file_url": SOURCE_URL,
        "source_file": ARCHIVE_NAME,
        "source_sha256": digest(archive_bytes),
        "source_bytes": len(archive_bytes),
        "source_member": table["member"],
        "source_member_sha256": digest(workbook_bytes),
        "source_member_bytes": len(workbook_bytes),
        "source_sheet": table["sheet"],
        "retrieved_at_utc": retrieved_at,
        "retrieval": retrieval,
        "data_year": 2025,
        "scope": "All rows whose reported State field is TX in the selected 2025 EIA-861 source sheet; no county, company-name or metric-value filtering.",
        "record_count": len(records),
        "source_fields": [key for key in records[0] if key != "source_key"],
        "source_key_basis": (
            "EIA 2025 row fields: " + ", ".join(table["key_fields"])
            + ("; source worksheet row number appended only to disambiguate repeated withheld respondent rows" if table.get("row_number_key_if_duplicate") else "")
        ),
        "output_file": f"downloads/{table['output']}",
        "output_sha256": digest(output),
        "output_bytes": len(output),
        "registry_import": {
            "entity_type": table["entity_type"],
            "source_key_field": "source_key",
            "name_field": table["name_field"],
            "status": "ready for documented-rights Registry import",
        },
        "limitations": table["limitations"],
    }
    return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download the official source ZIP again")
    parser.add_argument("--force", action="store_true", help="replace generated CSVs and manifests")
    args = parser.parse_args()

    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the reference-cache boundary check")
    archive_path = DOWNLOADS / ARCHIVE_NAME
    archive_bytes, retrieval = fetch_archive(archive_path, args.refresh)
    extracted: list[tuple[dict[str, Any], bytes, list[dict[str, Any]], bytes, bytes]] = []
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        for table in TABLES:
            output, records, workbook_bytes = _records_for_table(archive, table)
            manifest_bytes = _manifest(
                table, archive_bytes, retrieval, output, records, workbook_bytes,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
            extracted.append((table, output, records, workbook_bytes, manifest_bytes))

    targets = [DOWNLOADS / name for table, *_rest in extracted for name in (
        table["output"], Path(table["output"]).with_suffix(".manifest.json").name,
    )]
    if not args.force and any(path.exists() for path in targets):
        existing = next(path for path in targets if path.exists())
        raise FileExistsError(f"refusing to overwrite {existing}; pass --force")

    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    for table, output, records, _workbook_bytes, manifest_bytes in extracted:
        output_path = DOWNLOADS / table["output"]
        manifest_path = output_path.with_suffix(".manifest.json")
        output_path.write_bytes(output)
        manifest_path.write_bytes(manifest_bytes)
        print(f"{output_path.relative_to(ROOT).as_posix()}: rows={len(records)} bytes={len(output)} sha256={digest(output)}")

    tracked_bytes = sum(
        path.stat().st_size for path in REFERENCE.rglob("*")
        if path.is_file() and DOWNLOADS.resolve() not in path.resolve().parents
    )
    if tracked_bytes > 50 * 1024 * 1024:
        raise RuntimeError(f"tracked reference data exceed the 50 MiB cap: {tracked_bytes} bytes")
    print(f"source_zip_bytes={len(archive_bytes)} source_sha256={digest(archive_bytes)}")
    print(f"tracked_reference_bytes={tracked_bytes}/{50 * 1024 * 1024}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
