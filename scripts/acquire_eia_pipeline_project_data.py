"""Acquire two Texas-focused extracts from EIA's public pipeline project workbooks.

Raw workbooks stay under the Git-ignored data/reference/downloads directory.
The tracked CSVs contain only Texas-including project rows and retain a source
manifest with terms, source hash, extraction scope, and Registry mapping.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
MAX_TRACKED_BYTES = 50 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0"
COPYRIGHT_URL = "https://www.eia.gov/about/copyrights_reuse.php"

SOURCES = (
    {
        "dataset": "EIA U.S. liquids pipeline projects, Texas-including active tracker rows (October 2026)",
        "publisher": "U.S. Energy Information Administration",
        "source_url": "https://www.eia.gov/petroleum/xls/EIA_LiqPipProject.xlsx",
        "source_page": "https://www.eia.gov/petroleum/data.php",
        "source_file": "eia_liquid_pipeline_projects.xlsx",
        "sheet": "Pipeline_projects",
        "output_file": "us/eia_liquids_pipeline_projects_texas_active_october_2026.csv",
        "entity_type": "liquid_pipeline_project",
        "source_key_field": "source_key",
        "name_field": "Project Name",
        "filter": "State(s) contains TX as a complete comma-separated state token; Status is not Completed.",
    },
    {
        "dataset": "EIA U.S. natural gas pipeline projects, Texas-including tracker rows (October 2026)",
        "publisher": "U.S. Energy Information Administration",
        "source_url": "https://www.eia.gov/naturalgas/pipelines/EIA-NaturalGasPipelineProjectsOct2026.xlsx",
        "source_page": "https://www.eia.gov/naturalgas/data.php",
        "source_file": "eia_natural_gas_pipeline_projects_october_2026.xlsx",
        "sheet": "Natural Gas Pipeline Projects",
        "output_file": "us/eia_natural_gas_pipeline_projects_texas_october_2026.csv",
        "entity_type": "natural_gas_pipeline_project",
        "source_key_field": "source_key",
        "name_field": "Project Name",
        "filter": "State(s) contains TX as a complete comma-separated state token; retain all published statuses.",
    },
    {
        "dataset": "EIA U.S. LNG liquefaction capacity, Texas facilities and projects (3Q 2026)",
        "publisher": "U.S. Energy Information Administration",
        "source_url": "https://www.eia.gov/naturalgas/importsexports/liquefactioncapacity/U.S.liquefactioncapacity_2026_Q3.xlsx",
        "source_page": "https://www.eia.gov/naturalgas/data.php",
        "source_file": "eia_liquefaction_capacity_2026_q3.xlsx",
        "sheet": "Existing & Under Construction + Approved",
        "output_file": "us/eia_lng_liquefaction_capacity_texas_2026_q3.csv",
        "entity_type": "lng_project_capacity_record",
        "source_key_field": "source_key",
        "name_field": "project_name",
        "filter": "Rows in the 3Q 2026 Existing & Under Construction and Approved worksheets whose location state is TX.",
    },
)


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def fetch(source: dict[str, str], refresh: bool) -> tuple[bytes, str]:
    cache_path = DOWNLOADS / source["source_file"]
    if cache_path.exists() and not refresh:
        content = cache_path.read_bytes()
        retrieval = "used existing cached source workbook"
    else:
        request = urllib.request.Request(
            source["source_url"], headers={"User-Agent": USER_AGENT}
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            content = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(content) > MAX_DOWNLOAD_BYTES:
            raise ValueError(f"source workbook exceeds {MAX_DOWNLOAD_BYTES}-byte download cap")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(content)
        retrieval = "downloaded source workbook"
    if not content or len(content) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"invalid source workbook size: {len(content)} bytes")
    return content, retrieval


def csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["source_key", *headers])
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def extract(source: dict[str, str], workbook: bytes) -> tuple[bytes, list[str], list[list[Any]], str]:
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError("install requirements-data.txt to read the EIA XLSX workbooks") from exc

    book = openpyxl.load_workbook(io.BytesIO(workbook), read_only=True, data_only=True)
    required_sheets = (
        ["Existing & Under Construction", "Approved"]
        if source["source_file"] == "eia_liquefaction_capacity_2026_q3.xlsx"
        else [source["sheet"]]
    )
    missing_sheets = [sheet_name for sheet_name in required_sheets if sheet_name not in book.sheetnames]
    if missing_sheets:
        raise ValueError(f"source workbook is missing sheet(s): {', '.join(missing_sheets)}")
    sheet = book[source["sheet"]] if source["sheet"] in book.sheetnames else None
    raw_rows = sheet.iter_rows(values_only=True) if sheet is not None else iter(())

    if source["source_file"] == "eia_liquid_pipeline_projects.xlsx":
        raw_header = next(raw_rows, None)
        if not raw_header:
            raise ValueError("liquids pipeline worksheet is empty")
        headers = [str(value).strip() if value is not None else "" for value in raw_header]
        while headers and not headers[-1]:
            headers.pop()
        rows: list[list[Any]] = []
        for row in raw_rows:
            values = list(row[:len(headers)])
            values.extend([None] * (len(headers) - len(values)))
            record = dict(zip(headers, values))
            states = {part.strip().upper() for part in str(record.get("State(s)") or "").split(",")}
            status = str(record.get("Status") or "").strip().casefold()
            if "TX" in states and status != "completed":
                rows.append([f"EIA_LIQPIP:{record.get('ID')}", *values])
        key_basis = "EIA source ID"
    elif source["source_file"] == "eia_natural_gas_pipeline_projects_october_2026.xlsx":
        # The natural-gas workbook starts its header on worksheet row 2; it has
        # many formatted empty columns after the 23 published fields.
        _title = next(raw_rows, None)
        raw_header = next(raw_rows, None)
        if not raw_header:
            raise ValueError("natural-gas pipeline worksheet is missing its header")
        headers = [str(value).strip() if value is not None else "" for value in raw_header]
        while headers and not headers[-1]:
            headers.pop()
        rows = []
        for source_row_number, row in enumerate(raw_rows, start=3):
            values = list(row[:len(headers)])
            values.extend([None] * (len(headers) - len(values)))
            record = dict(zip(headers, values))
            states = {part.strip().upper() for part in str(record.get("State(s)") or "").split(",")}
            if "TX" in states:
                rows.append([f"EIA_NGPIPE_OCT2026:ROW{source_row_number:04d}", *values])
        key_basis = "source worksheet row number in the hash-pinned October 2026 snapshot"
    else:
        headers = [
            "source_sheet", "source_row_number", "project_name", "train", "operator", "status",
            "in_service_date", "commercial_service_start_date", "state",
            "baseload_nameplate_capacity_bcf_per_day", "baseload_nameplate_capacity_mtpa",
            "peak_nameplate_capacity_bcf_per_day", "peak_nameplate_capacity_mtpa",
            "number_of_trains", "proposed_capacity_per_train_bcf_per_day", "proposed_capacity_per_train_mtpa",
            "total_proposed_capacity_bcf_per_day", "total_proposed_capacity_mtpa",
            "doe_authorized_fta_bcf_per_day", "doe_authorized_fta_mtpa", "doe_fta_docket",
            "doe_authorized_nonfta_bcf_per_day", "doe_authorized_nonfta_mtpa", "doe_nonfta_docket",
            "ferc_authorized_export_bcf_per_day", "ferc_authorized_export_mtpa", "ferc_docket", "project_type",
        ]
        rows = []
        specifications = (
            ("Existing & Under Construction", 2, 4, 10),
            ("Approved", 3, 5, 8),
        )
        for sheet_name, _header_row, first_data_row, state_index in specifications:
            sheet = book[sheet_name]
            for row_number, row in enumerate(sheet.iter_rows(min_row=first_data_row, values_only=True), start=first_data_row):
                if state_index >= len(row) or str(row[state_index] or "").strip().upper() != "TX":
                    continue
                iso = lambda value: value.date().isoformat() if hasattr(value, "date") else value
                if sheet_name == "Existing & Under Construction":
                    project, train, operator = row[0], row[1], row[21]
                    status, in_service, commercial_start, state = row[7], iso(row[8]), iso(row[9]), row[10]
                    baseload, baseload_mtpa, peak, peak_mtpa = row[2], row[3], row[4], row[5]
                    train_count = per_train_bcf = per_train_mtpa = total_bcf = total_mtpa = None
                    fta_bcf, fta_mtpa, fta_docket = row[11], row[12], row[13]
                    nonfta_bcf, nonfta_mtpa, nonfta_docket = row[14], row[15], row[16]
                    ferc_bcf, ferc_mtpa, ferc_docket = row[17], row[18], row[19]
                    project_type = row[20]
                    prefix = "EUC"
                else:
                    project, operator = row[0], row[1]
                    train = None
                    status, state = row[7], row[8]
                    in_service = commercial_start = None
                    baseload = baseload_mtpa = peak = peak_mtpa = None
                    per_train_bcf, per_train_mtpa, train_count = row[2], row[3], row[4]
                    total_bcf, total_mtpa = row[5], row[6]
                    fta_bcf, fta_mtpa, fta_docket = row[9], row[10], row[11]
                    nonfta_bcf, nonfta_mtpa, nonfta_docket = row[12], row[13], row[14]
                    ferc_bcf, ferc_mtpa, ferc_docket = row[15], row[16], row[17]
                    project_type = row[18]
                    prefix = "APP"
                rows.append([
                    f"EIA_LNG_Q3_2026:{prefix}:ROW{row_number:03d}", sheet_name, row_number, project, train, operator,
                    status, in_service, commercial_start, state, baseload, baseload_mtpa, peak, peak_mtpa,
                    train_count, per_train_bcf, per_train_mtpa, total_bcf, total_mtpa,
                    fta_bcf, fta_mtpa, fta_docket, nonfta_bcf, nonfta_mtpa, nonfta_docket,
                    ferc_bcf, ferc_mtpa, ferc_docket, project_type,
                ])
        key_basis = "source worksheet name and row number in the hash-pinned third-quarter 2026 snapshot"

    if not rows:
        raise ValueError(f"Texas filter produced no rows for {source['dataset']}")
    result = csv_bytes(headers, rows)
    book.close()
    return result, headers, rows, key_basis


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download source workbooks again")
    parser.add_argument("--force", action="store_true", help="replace the generated CSVs and manifests")
    args = parser.parse_args()

    generated: list[tuple[dict[str, str], bytes, dict[str, Any]]] = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for source in SOURCES:
        source_bytes, retrieval = fetch(source, args.refresh)
        output, fields, rows, key_basis = extract(source, source_bytes)
        manifest: dict[str, Any] = {
            "family": "eia_pipeline_projects",
            "dataset": source["dataset"],
            "publisher": source["publisher"],
            "license": "U.S. government work; EIA information products are public domain. Third-party protected items and EIA marks are excluded.",
            "license_url": COPYRIGHT_URL,
            "attribution": f"Source: U.S. Energy Information Administration (October 2026); {source['dataset']}.",
            "source_url": source["source_url"],
            "source_page": source["source_page"],
            "source_file": source["source_file"],
            "source_sha256": digest(source_bytes),
            "source_bytes": len(source_bytes),
            "source_worksheet": source["sheet"],
            "source_worksheets": (
                ["Existing & Under Construction", "Approved"]
                if source["source_file"] == "eia_liquefaction_capacity_2026_q3.xlsx"
                else [source["sheet"]]
            ),
            "retrieved_at_utc": now,
            "retrieval": retrieval,
            "scope": source["filter"],
            "record_count": len(rows),
            "source_fields": fields,
            "source_key_basis": key_basis,
            "output_file": source["output_file"],
            "output_sha256": digest(output),
            "output_bytes": len(output),
            "registry_import": {
                "entity_type": source["entity_type"],
                "source_key_field": source["source_key_field"],
                "name_field": source["name_field"],
                "status": "ready for documented-rights Registry import",
            },
            "limitations": [
                "This is the Texas-including subset of EIA's published project tracker, not a complete facility-level pipeline network.",
                "The records summarize projects and statuses from EIA's cited source materials; they are not verified construction progress, throughput, rights-of-way, ownership, or in-service measurements.",
                "No project geometry is supplied; state and region values are textual screening context only.",
            ],
        }
        generated.append((source, output, manifest))

    targets: list[Path] = []
    total_generated_bytes = 0
    for source, output, manifest in generated:
        output_path = REFERENCE / source["output_file"]
        manifest_path = output_path.with_name(output_path.name.replace(".csv", ".manifest.json"))
        targets.extend([output_path, manifest_path])
        total_generated_bytes += len(output) + len((json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    if not args.force and any(path.exists() for path in targets):
        existing = next(path for path in targets if path.exists())
        raise FileExistsError(f"refusing to overwrite {existing}; pass --force to replace generated outputs")

    current_bytes = sum(
        path.stat().st_size for path in REFERENCE.rglob("*")
        if path.is_file() and "downloads" not in path.parts and path not in targets
    )
    if current_bytes + total_generated_bytes > MAX_TRACKED_BYTES:
        raise ValueError(
            f"generated data would exceed the {MAX_TRACKED_BYTES}-byte tracked-data cap: "
            f"{current_bytes + total_generated_bytes} bytes"
        )

    for source, output, manifest in generated:
        output_path = REFERENCE / source["output_file"]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(output)
        manifest_path = output_path.with_name(output_path.name.replace(".csv", ".manifest.json"))
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{output_path.relative_to(ROOT).as_posix()}: rows={manifest['record_count']} bytes={len(output)} sha256={manifest['output_sha256']}")
    print(f"tracked_reference_bytes={current_bytes + total_generated_bytes}/{MAX_TRACKED_BYTES}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
