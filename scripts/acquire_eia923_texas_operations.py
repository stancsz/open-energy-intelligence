"""Acquire the latest EIA-923 monthly Texas plant/fuel operating observations.

The exact official ZIP and derived CSV remain under ignored
data/reference/downloads/. The CSV keeps EIA's plant/fuel/prime-mover values,
reported physical units, MMBtu and MWh without estimating missing months.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import urllib.request
from calendar import month_name
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
SOURCE_PAGE = "https://www.eia.gov/electricity/data/eia923/index.php"
SOURCE_URL = "https://www.eia.gov/electricity/data/eia923/xls/f923_2026.zip"
COPYRIGHT_URL = "https://www.eia.gov/about/copyrights_reuse.php"
CACHE_NAME = "eia923_2026.zip"
MAX_DOWNLOAD_BYTES = 40 * 1024 * 1024
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA-923 monthly Texas operations)"
SHEET_NAME = "Page 1 Generation and Fuel Data"
HEADER_ROW = 6
FIRST_DATA_ROW = 7
MONTHS = tuple(month_name[index] for index in range(1, 13))
MISSING = {"", ".", "..", "...", "n/a", "na"}


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def fetch(refresh: bool) -> tuple[bytes, str]:
    cache = DOWNLOADS / CACHE_NAME
    if cache.is_file() and not refresh:
        content = cache.read_bytes()
        retrieval = "used cached official EIA-923 September 2026 archive"
    else:
        request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=120) as response:
            content = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(content) > MAX_DOWNLOAD_BYTES:
            raise ValueError(f"EIA-923 archive exceeds {MAX_DOWNLOAD_BYTES}-byte download cap")
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(content)
        retrieval = "downloaded official EIA-923 September 2026 archive"
    if not content or len(content) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"invalid EIA-923 archive size: {len(content)} bytes")
    return content, retrieval


def _normalise_header(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def extract(archive_bytes: bytes) -> tuple[bytes, list[dict[str, Any]], dict[str, Any]]:
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError("install requirements-data.txt to read the EIA workbook") from exc

    with ZipFile(io.BytesIO(archive_bytes)) as archive:
        candidates = [
            name for name in archive.namelist()
            if name.casefold().endswith(".xlsx") and "schedules_2_3_4_5_m_09_2026" in name.casefold()
        ]
        if len(candidates) != 1:
            raise ValueError(f"expected one EIA-923 September 2026 workbook, found {candidates}")
        workbook_name = candidates[0]
        workbook = openpyxl.load_workbook(io.BytesIO(archive.read(workbook_name)), read_only=True, data_only=True)

    if SHEET_NAME not in workbook.sheetnames:
        workbook.close()
        raise ValueError(f"EIA-923 workbook is missing {SHEET_NAME!r}")
    sheet = workbook[SHEET_NAME]
    release_title = _cell(sheet.cell(row=2, column=1).value)
    release_match = re.search(r"(20\d{2})\s+([A-Za-z]+)", release_title)
    if not release_match:
        workbook.close()
        raise ValueError(f"cannot read data month from EIA-923 sheet title: {release_title!r}")
    report_year = int(release_match.group(1))
    report_month_name = release_match.group(2).title()
    report_month = datetime.strptime(report_month_name, "%B").month
    if (report_year, report_month) != (2026, 9):
        workbook.close()
        raise ValueError(f"the configured source is expected to end at 2026-09, got {report_year}-{report_month:02d}")

    headers = [_normalise_header(value) for value in next(sheet.iter_rows(min_row=HEADER_ROW, max_row=HEADER_ROW, values_only=True))]

    def column(name: str) -> int:
        target = _normalise_header(name)
        matches = [index for index, value in enumerate(headers) if value == target]
        if len(matches) != 1:
            raise ValueError(f"expected one EIA-923 column {name!r}, found {matches}")
        return matches[0]

    required = {
        "plant_id": column("Plant Id"),
        "plant_name": column("Plant Name"),
        "operator_name": column("Operator Name"),
        "operator_id": column("Operator Id"),
        "plant_state": column("Plant State"),
        "census_region": column("Census Region"),
        "nerc_region": column("NERC Region"),
        "sector_name": column("Sector Name"),
        "prime_mover": column("Reported Prime Mover"),
        "reported_fuel_type_code": column("Reported Fuel Type Code"),
        "mer_fuel_type_code": column("MER Fuel Type Code"),
        "balancing_authority_code": column("Balancing Authority Code"),
        "physical_unit_label": column("Physical Unit Label"),
        "year": column("YEAR"),
    }
    monthly_columns: dict[str, dict[str, int]] = {}
    for month_index, month in enumerate(MONTHS, start=1):
        if month_index > report_month:
            continue
        monthly_columns[month] = {
            "fuel_quantity_for_electricity": column(f"Elec_Quantity {month}"),
            "heat_content_mmbtu_per_unit": column(f"MMBtuPer_Unit {month}"),
            "fuel_consumption_mmbtu_for_electricity": column(f"Elec_MMBtu {month}"),
            "net_generation_mwh": column(f"Netgen {month}"),
        }

    fields = [
        "source_key", "source_row_number", "plant_id", "plant_name", "operator_name", "operator_id",
        "state", "census_region", "nerc_region", "sector_name", "prime_mover",
        "reported_fuel_type_code", "mer_fuel_type_code", "balancing_authority_code",
        "physical_unit_label", "year", "month", "reporting_month", "fuel_quantity_for_electricity",
        "heat_content_mmbtu_per_unit", "fuel_consumption_mmbtu_for_electricity", "net_generation_mwh",
        "source_release_month",
    ]
    records: list[dict[str, Any]] = []
    texas_source_rows = 0
    source_keys: set[str] = set()
    for source_row_number, row in enumerate(sheet.iter_rows(min_row=FIRST_DATA_ROW, values_only=True), start=FIRST_DATA_ROW):
        if len(row) <= max(required.values()) or _cell(row[required["plant_state"]]).upper() != "TX":
            continue
        texas_source_rows += 1
        source_year = _cell(row[required["year"]])
        if source_year and source_year != str(report_year):
            raise ValueError(f"unexpected EIA-923 year {source_year!r} on source row {source_row_number}")
        for month_number, (month, metric_columns) in enumerate(monthly_columns.items(), start=1):
            values = {metric: _cell(row[index]) for metric, index in metric_columns.items()}
            if all(value.casefold() in MISSING for value in values.values()):
                continue
            month_iso = f"{report_year}-{month_number:02d}"
            record = {
                "source_key": f"EIA923:2026-09:row-{source_row_number}:month-{month_number:02d}",
                "source_row_number": source_row_number,
                "plant_id": _cell(row[required["plant_id"]]),
                "plant_name": _cell(row[required["plant_name"]]),
                "operator_name": _cell(row[required["operator_name"]]),
                "operator_id": _cell(row[required["operator_id"]]),
                "state": "TX",
                "census_region": _cell(row[required["census_region"]]),
                "nerc_region": _cell(row[required["nerc_region"]]),
                "sector_name": _cell(row[required["sector_name"]]),
                "prime_mover": _cell(row[required["prime_mover"]]),
                "reported_fuel_type_code": _cell(row[required["reported_fuel_type_code"]]),
                "mer_fuel_type_code": _cell(row[required["mer_fuel_type_code"]]),
                "balancing_authority_code": _cell(row[required["balancing_authority_code"]]),
                "physical_unit_label": _cell(row[required["physical_unit_label"]]),
                "year": report_year,
                "month": month_number,
                "reporting_month": month_iso,
                **values,
                "source_release_month": "2026-09",
            }
            if record["source_key"] in source_keys:
                raise ValueError(f"duplicate EIA-923 derived key: {record['source_key']}")
            source_keys.add(record["source_key"])
            records.append(record)

    if not records or texas_source_rows == 0:
        workbook.close()
        raise ValueError("EIA-923 Texas extraction returned no records")
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(records)
    workbook.close()
    return stream.getvalue().encode("utf-8"), records, {
        "release_title": release_title,
        "release_month": "2026-09",
        "source_row_count_texas": texas_source_rows,
        "source_fields": [headers[index] for index in sorted(set(required.values()) | {i for columns in monthly_columns.values() for i in columns.values()})],
        "output_fields": fields,
        "record_count": len(records),
        "first_month": records[0]["reporting_month"],
        "last_month": records[-1]["reporting_month"],
        "nonempty_months": sorted({str(record["reporting_month"]) for record in records}),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download the official archive instead of using the cache")
    parser.add_argument("--force", action="store_true", help="replace generated CSV and manifest")
    args = parser.parse_args()
    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the cache boundary check")

    archive, retrieval = fetch(args.refresh)
    output, records, metadata = extract(archive)
    if len(output) > MAX_UPLOAD_BYTES:
        raise ValueError(f"derived CSV exceeds the Registry's {MAX_UPLOAD_BYTES}-byte upload limit")
    output_name = "eia923_texas_plant_fuel_operations_2026-01_to_2026-09.csv"
    output_path = DOWNLOADS / output_name
    manifest_path = output_path.with_suffix(".manifest.json")
    if not args.force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite {output_path}; pass --force to replace generated outputs")

    manifest = {
        "family": "eia923_texas_monthly_plant_operations",
        "dataset": "EIA-923 Texas plant/fuel monthly operations, January-September 2026",
        "registry_name": "EIA-923 Texas plant/fuel generation and fuel-use observations, 2026-01 to 2026-09",
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. government work; EIA information products are public domain with attribution. Third-party protected material and EIA marks are excluded.",
        "license_url": COPYRIGHT_URL,
        "attribution": "Source: U.S. Energy Information Administration, Form EIA-923 September 2026 monthly file (released 2026-11-24); workbook identifies EIA-923 and EIA-860 reports as data sources.",
        "source_url": SOURCE_PAGE,
        "source_page": SOURCE_PAGE,
        "source_file_url": SOURCE_URL,
        "source_file": CACHE_NAME,
        "source_sha256": digest(archive),
        "source_bytes": len(archive),
        "source_workbook": metadata["release_title"],
        "source_sheet": SHEET_NAME,
        "source_header_row": HEADER_ROW,
        "source_release_date": "2026-11-24",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "retrieval": retrieval,
        "selection": "Rows with Plant State TX from the main generation and fuel sheet; months January through the published September 2026 reporting month; missing dot cells are omitted, while reported numeric zeros are retained.",
        "scope": "Monthly plant/prime-mover/reported-fuel observations for Texas electricity generation and associated fuel consumption, January-September 2026. Physical fuel quantities preserve the source's row-specific Physical Unit Label; heat and electric-fuel consumption are MMBtu; net generation is MWh.",
        "source_row_count_texas": metadata["source_row_count_texas"],
        "record_count": len(records),
        "first_month": metadata["first_month"],
        "last_month": metadata["last_month"],
        "source_fields": metadata["source_fields"],
        "fields": metadata["output_fields"],
        "source_key_basis": "EIA September 2026 workbook sheet row number plus reporting month; q-style identifiers are retained as plant/prime-mover/fuel source fields, not treated as permanent cross-vintage IDs.",
        "output_file": f"downloads/{output_name}",
        "output_sha256": digest(output),
        "output_bytes": len(output),
        "registry_import": {
            "entity_type": "generation_fuel_observation",
            "source_key_field": "source_key",
            "name_field": "plant_name",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            "This is a Texas subset of EIA's monthly survey data, not a complete metered census of every Texas generator; 2026 observations are preliminary and may be revised.",
            "Records are reported by plant, prime mover and fuel row. Physical fuel quantity units vary by reported fuel and must be read from physical_unit_label; MMBtu and net_generation_mwh remain source-reported measures.",
            "Blank/dot cells mean no reported value and are omitted; they are not converted to zero. Numeric zeroes reported by EIA are retained.",
            "Plant fuel use and generation are not well-level gas demand, pipeline nominations, dispatch prices or causal evidence of an upstream sale. No location, ownership or pipeline join is inferred.",
            "Source-row keys identify this frozen workbook snapshot and are not permanent EIA business identifiers. Use plant_id and the source year/month context when reviewing links across datasets.",
        ],
    }
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"source={SOURCE_URL}")
    print(f"source_sha256={manifest['source_sha256']} source_bytes={len(archive)}")
    print(f"output={output_path.relative_to(ROOT)} rows={len(records)} bytes={len(output)} sha256={manifest['output_sha256']}")
    print(f"Texas source rows={metadata['source_row_count_texas']} months={metadata['first_month']}..{metadata['last_month']}")
    print(f"tracked_reference_bytes={sum(p.stat().st_size for p in REFERENCE.rglob('*') if p.is_file() and 'downloads' not in p.parts)}/{50*1024*1024}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
