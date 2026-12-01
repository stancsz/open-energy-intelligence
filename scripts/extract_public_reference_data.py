"""Extract attributed, reproducible public reference data for the project.

Only the Python standard library is required. Original downloads remain local
under data/reference/downloads/; generated extracts and snapshots are written
to data/reference/ with sidecar manifests and source/output hashes.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterator


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_DIR = ROOT / "data" / "reference"
DOWNLOAD_DIR = REFERENCE_DIR / "downloads"
EIA_URL = "https://www.eia.gov/electricity/data/eia860/index.php"
EIA_FILE_URL = "https://www.eia.gov/electricity/data/eia860/xls/eia8602025.zip"
EPA_URL = "https://www.epa.gov/egrid/detailed-data"
EPA_FILE_URL = "https://www.epa.gov/system/files/documents/2025-06/egrid2023_data_rev2.xlsx"
GHGRP_URL = "https://www.epa.gov/ghgreporting/data-sets"
GHGRP_FILE_URL = "https://www.epa.gov/system/files/other-files/2024-10/2023_data_summary_spreadsheets.zip"
URDB_URL = "https://data.openei.org/submissions/5"
URDB_FILE_URL = "https://openei.org/apps/USURDB/download/usurdb.csv.gz"
USGS_MINE_WASTE_URL = "https://www.usgs.gov/data/national-mine-waste-inventory"
USGS_MINE_WASTE_QUERY_URL = (
    "https://energy.usgs.gov/arcgis/rest/services/MRData/"
    "National_Mine_Waste_Inventory/MapServer/1/query"
    "?where=1%3D1&outFields=*&outSR=4326&returnGeometry=true&f=geojson"
)

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = {"m": MAIN_NS, "r": REL_NS}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _column_index(cell_ref: str) -> int:
    letters = re.match(r"[A-Z]+", cell_ref)
    if not letters:
        raise ValueError(f"invalid worksheet cell reference: {cell_ref}")
    result = 0
    for char in letters.group(0):
        result = result * 26 + ord(char) - ord("A") + 1
    return result


def _cell_value(cell: ET.Element, shared_strings: list[str]) -> str:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(text.text or "" for text in cell.iter(f"{{{MAIN_NS}}}t"))
    value = cell.find("m:v", NS)
    if value is None or value.text is None:
        return ""
    raw = value.text
    if cell_type == "s":
        return shared_strings[int(raw)]
    return raw


def _sheet_xml(book: zipfile.ZipFile, sheet_name: str) -> tuple[ET.Element, list[str]]:
    workbook = ET.fromstring(book.read("xl/workbook.xml"))
    relationships = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
    targets = {item.attrib["Id"]: item.attrib["Target"] for item in relationships}
    sheet_path = None
    sheets = workbook.find("m:sheets", NS)
    for sheet in list(sheets) if sheets is not None else []:
        if sheet.attrib.get("name") == sheet_name:
            target = targets[sheet.attrib[f"{{{REL_NS}}}id"]]
            sheet_path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
            break
    if sheet_path is None:
        raise ValueError(f"worksheet {sheet_name!r} was not found")

    shared_strings: list[str] = []
    if "xl/sharedStrings.xml" in book.namelist():
        strings_xml = ET.fromstring(book.read("xl/sharedStrings.xml"))
        shared_strings = [
            "".join(text.text or "" for text in item.iter(f"{{{MAIN_NS}}}t"))
            for item in strings_xml
        ]
    return ET.fromstring(book.read(sheet_path)), shared_strings


def _records_from_sheet(
    data: bytes,
    sheet_name: str,
    *,
    required_headers: set[str] | None = None,
) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        sheet, shared_strings = _sheet_xml(book, sheet_name)
        sheet_data = sheet.find("m:sheetData", NS)
        if sheet_data is None:
            raise ValueError(f"worksheet {sheet_name!r} has no sheet data")
        rows = list(sheet_data)

        header_index = None
        headers: list[str] = []
        for index, row in enumerate(rows):
            cells = {_column_index(cell.attrib["r"]): _cell_value(cell, shared_strings) for cell in row}
            candidate = [cells.get(column, "").strip() for column in range(1, max(cells, default=0) + 1)]
            candidate_fields = {field for field in candidate if field}
            if (
                "Plant Code" in candidate_fields
                or {"YEAR", "SUBRGN", "SRC2ERTA"}.issubset(candidate_fields)
                or (required_headers is not None and required_headers.issubset(candidate_fields))
            ):
                header_index = index
                headers = candidate
                break
        if header_index is None:
            raise ValueError(f"could not locate the data header row in {sheet_name!r}")

        for row in rows[header_index + 1 :]:
            cells = {_column_index(cell.attrib["r"]): _cell_value(cell, shared_strings) for cell in row}
            record = {
                header: cells.get(index + 1, "").strip()
                for index, header in enumerate(headers)
                if header
            }
            if any(record.values()):
                yield record


def _decimal_or_none(value: str) -> Decimal | None:
    if not value or value in {"--", "-", "NA", "N/A"}:
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _write_csv_and_manifest(
    output: Path,
    manifest_path: Path,
    fieldnames: list[str],
    rows: list[dict[str, Any]],
    manifest: dict[str, Any],
    *,
    force: bool,
) -> dict[str, Any]:
    if not force and (output.exists() or manifest_path.exists()):
        raise FileExistsError(f"{output} or its manifest already exists; pass --force to replace it")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    manifest["record_count"] = len(rows)
    manifest["generated_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest["output_file"] = output.name
    manifest["output_sha256"] = sha256_file(output)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def extract_eia860_texas(source: Path, output: Path, *, force: bool) -> dict[str, Any]:
    with zipfile.ZipFile(source) as archive:
        plant_records = list(_records_from_sheet(archive.read("2___Plant_Y2025.xlsx"), "Plant"))
        generator_records = list(_records_from_sheet(archive.read("3_1_Generator_Y2025.xlsx"), "Operable"))

    aggregates: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "capacity_mw": Decimal(0), "technology": defaultdict(lambda: {"count": 0, "capacity_mw": Decimal(0)})}
    )
    for generator in generator_records:
        if generator.get("State") != "TX":
            continue
        plant_code = generator.get("Plant Code", "").strip()
        if not plant_code:
            continue
        group = aggregates[plant_code]
        group["count"] += 1
        technology = generator.get("Technology", "").strip() or "Unknown"
        mix = group["technology"][technology]
        mix["count"] += 1
        capacity = _decimal_or_none(generator.get("Nameplate Capacity (MW)", ""))
        if capacity is not None:
            group["capacity_mw"] += capacity
            mix["capacity_mw"] += capacity

    selected = [record for record in plant_records if record.get("State") == "TX"]
    plant_codes = [record.get("Plant Code", "").strip() for record in selected]
    if len(set(plant_codes)) != len(plant_codes):
        raise ValueError("EIA-860 Plant table contains duplicate Plant Code values for Texas")

    fields = [
        "source_key", "data_year", "plant_code", "plant_name", "utility_id", "utility_name",
        "state", "county", "city", "street_address", "zip", "eia_latitude_raw", "eia_longitude_raw",
        "coordinate_datum", "nerc_region", "balancing_authority_code", "balancing_authority_name",
        "sector_name", "regulatory_status", "energy_storage", "operable_generator_count",
        "operable_nameplate_capacity_mw", "operable_capacity_by_technology_json", "source_url",
    ]
    rows: list[dict[str, Any]] = []
    for plant in selected:
        plant_code = plant["Plant Code"].strip()
        group = aggregates.get(plant_code, {"count": 0, "capacity_mw": Decimal(0), "technology": {}})
        technology_mix = [
            {
                "technology": name,
                "generator_count": group["technology"][name]["count"],
                "nameplate_capacity_mw": format(group["technology"][name]["capacity_mw"], "f"),
            }
            for name in sorted(group["technology"])
        ]
        rows.append({
            "source_key": f"EIA860-2025-TX:{plant_code}",
            "data_year": "2025",
            "plant_code": plant_code,
            "plant_name": plant.get("Plant Name", ""),
            "utility_id": plant.get("Utility ID", ""),
            "utility_name": plant.get("Utility Name", ""),
            "state": plant.get("State", ""),
            "county": plant.get("County", ""),
            "city": plant.get("City", ""),
            "street_address": plant.get("Street Address", ""),
            "zip": plant.get("Zip", ""),
            "eia_latitude_raw": plant.get("Latitude", ""),
            "eia_longitude_raw": plant.get("Longitude", ""),
            "coordinate_datum": "not reported in the 2025 Plant sheet; coordinates retained as raw attributes",
            "nerc_region": plant.get("NERC Region", ""),
            "balancing_authority_code": plant.get("Balancing Authority Code", ""),
            "balancing_authority_name": plant.get("Balancing Authority Name", ""),
            "sector_name": plant.get("Sector Name", ""),
            "regulatory_status": plant.get("Regulatory Status", ""),
            "energy_storage": plant.get("Energy Storage", ""),
            "operable_generator_count": group["count"],
            "operable_nameplate_capacity_mw": format(group["capacity_mw"], "f"),
            "operable_capacity_by_technology_json": json.dumps(technology_mix, ensure_ascii=False, separators=(",", ":")),
            "source_url": EIA_FILE_URL,
        })

    output = output.resolve()
    manifest_path = output.with_suffix(".manifest.json")
    return _write_csv_and_manifest(output, manifest_path, fields, rows, {
        "dataset": "EIA-860 Annual Electric Generator Report, 2025 Texas plant extract",
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. federal government work; EIA content is public domain. Excludes any third-party material and logos.",
        "attribution": "Source: U.S. Energy Information Administration, Form EIA-860, 2025.",
        "source_page": EIA_URL,
        "source_file_url": EIA_FILE_URL,
        "source_file": source.name,
        "source_sha256": sha256_file(source),
        "source_worksheets": ["2___Plant_Y2025.xlsx / Plant", "3_1_Generator_Y2025.xlsx / Operable"],
        "scope": "Texas (state code TX) plant rows. Plant rows are joined to the general Operable generator sheet on Plant Code; generator capacity mix is a reported-unit aggregate, not observed generation.",
        "coordinate_note": "Plant latitude/longitude are retained as raw source attributes. The Plant sheet does not provide a coordinate reference datum; this extract does not create point geometry or assert WGS84.",
        "attribution_url": "https://www.eia.gov/about/copyrights_reuse.php",
        "counts": {
            "all_plant_rows_in_source": len(plant_records),
            "texas_plant_rows": len(selected),
            "texas_generator_rows_in_operable_sheet": sum(1 for record in generator_records if record.get("State") == "TX"),
            "texas_plants_with_blank_coordinate_fields": sum(
                1 for record in selected if not record.get("Latitude") or not record.get("Longitude")
            ),
        },
    }, force=force)


def extract_egrid_subregions(source: Path, output: Path, *, force: bool) -> dict[str, Any]:
    rows = list(_records_from_sheet(source.read_bytes(), "SRL23"))
    field_map = {
        "YEAR": "data_year",
        "SUBRGN": "subregion_code",
        "SRNAME": "subregion_name",
        "SRNGENAN": "annual_net_generation_mwh",
        "SRCO2AN": "annual_co2_emissions_tons",
        "SRCO2EQA": "annual_co2e_emissions_tons",
        "SRCO2RTA": "annual_co2_output_rate_lb_per_mwh",
        "SRC2ERTA": "annual_co2e_output_rate_lb_per_mwh",
    }
    if not rows or not field_map.keys() <= rows[0].keys():
        raise ValueError("eGRID SRL23 worksheet did not contain the expected 2023 fields")
    selected = [{target: row.get(source_field, "") for source_field, target in field_map.items()} for row in rows]
    selected = [row for row in selected if row["subregion_code"] and row["data_year"] == "2023"]
    fields = list(field_map.values())
    output = output.resolve()
    manifest_path = output.with_suffix(".manifest.json")
    return _write_csv_and_manifest(output, manifest_path, fields, selected, {
        "dataset": "EPA eGRID2023 subregion annual emissions and rates, revision 2",
        "publisher": "U.S. Environmental Protection Agency",
        "license": "Public domain; EPA states eGRID is available for commercial and noncommercial use.",
        "attribution": "U.S. Environmental Protection Agency (EPA). (2025). Emissions & Generation Resource Integrated Database (eGRID), 2023. Office of Atmospheric Protection, Clean Air and Power Division.",
        "source_page": EPA_URL,
        "source_file_url": EPA_FILE_URL,
        "source_file": source.name,
        "source_sha256": sha256_file(source),
        "source_worksheet": "SRL23",
        "source_fields": field_map,
        "units": {
            "annual_net_generation_mwh": "MWh",
            "annual_co2_emissions_tons": "short tons CO2",
            "annual_co2e_emissions_tons": "short tons CO2e",
            "annual_co2_output_rate_lb_per_mwh": "lb CO2/MWh",
            "annual_co2e_output_rate_lb_per_mwh": "lb CO2e/MWh",
        },
        "important_limit": "Annual eGRID subregion average output rates for data year 2023; not marginal emissions, a real-time factor, or a location-specific plant factor.",
    }, force=force)


def _first_value(record: dict[str, str], names: tuple[str, ...]) -> str:
    for name in names:
        value = record.get(name, "").strip()
        if value:
            return value
    return ""


def extract_ghgrp_2023(source: Path, output: Path, *, force: bool) -> dict[str, Any]:
    """Build a source-aware index of EPA's 2023 energy-facility summary sheets."""
    source_member = "ghgp_data_2023.xlsx"
    worksheet_contracts = {
        "Direct Point Emitters": {"Facility Id", "Facility Name", "State", "Total reported direct emissions"},
        "Onshore Oil & Gas Prod.": {"Facility Id", "Facility Name", "Reported State", "Reported Latitude"},
        "Gathering & Boosting": {"Facility Id", "Facility Name", "Reported State", "Reported Latitude"},
        "Transmission Pipelines": {
            "Facility Id", "Facility Name", "Reported State", "State where Emissions Occur"
        },
    }
    fields = [
        "source_key", "facility_id", "frs_id", "reporting_year", "source_sheet", "facility_name",
        "city", "state", "state_where_emissions_occur", "county", "basin", "zip_code", "address",
        "primary_naics_code", "industry_subparts", "industry_sectors",
        "total_reported_emissions_metric_tons_co2e", "total_emissions_source_field",
        "reported_emissions_by_gas_json", "latitude_raw", "longitude_raw", "coordinate_note",
        "source_as_of_date", "source_url",
    ]
    rows: list[dict[str, Any]] = []
    counts_by_sheet: dict[str, int] = {}
    source_fields_by_sheet: dict[str, list[str]] = {}
    source_hash = sha256_file(source)

    with zipfile.ZipFile(source) as archive:
        if source_member not in archive.namelist():
            raise ValueError(f"EPA GHGRP archive is missing {source_member}")
        workbook_bytes = archive.read(source_member)
        for sheet_name, required_headers in worksheet_contracts.items():
            sheet_records = list(_records_from_sheet(
                workbook_bytes,
                sheet_name,
                required_headers=required_headers,
            ))
            if not sheet_records:
                raise ValueError(f"EPA GHGRP worksheet {sheet_name!r} has no data rows")
            source_fields = list(sheet_records[0])
            source_fields_by_sheet[sheet_name] = source_fields
            total_field = next((
                field for field in source_fields
                if "total" in field.casefold()
                and "emission" in field.casefold()
                and "reported" in field.casefold()
            ), None)
            if total_field is None:
                raise ValueError(f"EPA GHGRP worksheet {sheet_name!r} has no reported-total emissions field")

            gas_tokens = (
                "co2 emissions", "methane (ch4)", "nitrous oxide (n2o)", "hfc emissions",
                "pfc emissions", "sf6 emissions", "nf3 emissions", "fully fluorinated",
                "hfe emissions", "very short-lived compounds",
            )
            gas_fields = [
                field for field in source_fields
                if any(token in field.casefold() for token in gas_tokens)
            ]
            sheet_slug = re.sub(r"[^a-z0-9]+", "-", sheet_name.casefold()).strip("-")
            for row_number, record in enumerate(sheet_records, start=1):
                facility_id = record.get("Facility Id", "").strip()
                if not facility_id:
                    raise ValueError(f"EPA GHGRP worksheet {sheet_name!r} has a row without Facility Id")
                gas_values = {field: record[field] for field in gas_fields if record.get(field, "")}
                source_state = _first_value(record, ("Reported State", "State"))
                emissions_state = record.get("State where Emissions Occur", "").strip()
                partition_slug = re.sub(r"[^a-z0-9]+", "-", emissions_state.casefold()).strip("-")
                source_key = f"EPA-GHGRP-2023:{sheet_slug}:{facility_id}"
                if partition_slug:
                    source_key = f"{source_key}:{partition_slug}"
                rows.append({
                    "source_key": source_key,
                    "facility_id": facility_id,
                    "frs_id": record.get("FRS Id", "").strip(),
                    "reporting_year": "2023",
                    "source_sheet": sheet_name,
                    "facility_name": record.get("Facility Name", "").strip(),
                    "city": _first_value(record, ("Reported City", "City")),
                    "state": source_state,
                    "state_where_emissions_occur": emissions_state,
                    "county": _first_value(record, ("Reported County", "County")),
                    "basin": record.get("Basin", "").strip(),
                    "zip_code": _first_value(record, ("Reported Zip Code", "Zip Code")),
                    "address": _first_value(record, ("Reported Address", "Address")),
                    "primary_naics_code": record.get("Primary NAICS Code", "").strip(),
                    "industry_subparts": record.get("Industry Type (subparts)", "").strip(),
                    "industry_sectors": record.get("Industry Type (sectors)", "").strip(),
                    "total_reported_emissions_metric_tons_co2e": record.get(total_field, "").strip(),
                    "total_emissions_source_field": total_field,
                    "reported_emissions_by_gas_json": json.dumps(
                        gas_values, ensure_ascii=False, separators=(",", ":")
                    ),
                    "latitude_raw": _first_value(record, ("Reported Latitude", "Latitude")),
                    "longitude_raw": _first_value(record, ("Reported Longitude", "Longitude")),
                    "coordinate_note": "EPA-reported coordinate values retained as attributes; no CRS asserted by this extract.",
                    "source_as_of_date": "2024-08-16",
                    "source_url": GHGRP_FILE_URL,
                })
            counts_by_sheet[sheet_name] = len(sheet_records)

    keys = [row["source_key"] for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("EPA GHGRP worksheet and facility keys are not unique")
    output = output.resolve()
    return _write_csv_and_manifest(output, output.with_suffix(".manifest.json"), fields, rows, {
        "dataset": "EPA GHGRP 2023 energy-facility emissions summary index",
        "publisher": "U.S. Environmental Protection Agency",
        "license": "EPA public-domain default unless the selected dataset metadata specifies otherwise; verify source-page updates before republishing a refreshed snapshot.",
        "attribution": "U.S. Environmental Protection Agency, Greenhouse Gas Reporting Program (GHGRP), 2023 data summary spreadsheets.",
        "license_url": "https://pasteur.epa.gov/license/sciencehub-license.html",
        "source_page": GHGRP_URL,
        "source_file_url": GHGRP_FILE_URL,
        "source_file": source.name,
        "source_sha256": source_hash,
        "source_member": source_member,
        "source_worksheets": list(worksheet_contracts),
        "source_fields_by_worksheet": source_fields_by_sheet,
        "scope": "All U.S. rows in the Direct Point Emitters, Onshore Oil & Gas Production, Gathering & Boosting, and Transmission Pipelines sheets. The stable key includes worksheet and EPA Facility ID because one facility may appear in multiple source sheets.",
        "emissions_units": "Metric tons of CO2 equivalent as stated in the source workbook, unless an individual source field specifies otherwise.",
        "source_as_of_date": "2024-08-16 (the date printed in the 2023 workbook).",
        "coordinate_note": "Latitude and longitude are retained as raw source values. This extract does not assign a coordinate reference system or create geometry.",
        "important_limits": [
            "This is reported GHGRP data for reporting year 2023, not a complete inventory of every energy facility or every source of emissions.",
            "Worksheet rows can represent different reporting scopes for the same facility; do not sum duplicate facilities across sheets without a defined method.",
            "Emissions are reported values and may be revised; the source snapshot is as of 2024-08-16.",
            "This dataset has no well-level production or permit relationship and cannot close the RRC well-to-permit validation gate.",
        ],
        "counts_by_worksheet": counts_by_sheet,
        "unique_source_key_count": len(keys),
    }, force=force)


def extract_urdb_rate_index(source: Path, output: Path, *, force: bool) -> dict[str, Any]:
    """Build a compact searchable index without flattening tariff calculations."""
    fields = [
        "source_key", "rate_id", "eia_utility_id", "rate_name", "utility_name", "sector",
        "is_default", "start_date_raw", "end_date_raw", "latest_update_raw", "rate_detail_url",
    ]
    rows: list[dict[str, Any]] = []
    rate_ids: set[str] = set()
    utility_ids: set[str] = set()
    missing_utility_id_count = 0
    sector_counts: dict[str, int] = defaultdict(int)
    with gzip.open(source, "rt", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"label", "eiaid", "name", "utility", "sector", "is_default", "startdate", "enddate", "latest_update"}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError("OpenEI URDB bulk CSV is missing one or more expected fields")
        for row in reader:
            rate_id = (row.get("label") or "").strip()
            if not rate_id:
                raise ValueError("OpenEI URDB contains a row without the stable rate label")
            if rate_id in rate_ids:
                raise ValueError(f"OpenEI URDB contains duplicate rate label {rate_id}")
            rate_ids.add(rate_id)
            eia_id = (row.get("eiaid") or "").strip()
            if eia_id:
                utility_ids.add(eia_id)
            else:
                missing_utility_id_count += 1
            sector = (row.get("sector") or "").strip()
            sector_counts[sector or "(blank)"] += 1
            rows.append({
                "source_key": f"OpenEI-URDB:{rate_id}",
                "rate_id": rate_id,
                "eia_utility_id": eia_id,
                "rate_name": (row.get("name") or "").strip(),
                "utility_name": (row.get("utility") or "").strip(),
                "sector": sector,
                "is_default": (row.get("is_default") or "").strip(),
                "start_date_raw": (row.get("startdate") or "").strip(),
                "end_date_raw": (row.get("enddate") or "").strip(),
                "latest_update_raw": (row.get("latest_update") or "").strip(),
                "rate_detail_url": f"https://apps.openei.org/USURDB/rate/view/{rate_id}",
            })
    if not rows:
        raise ValueError("OpenEI URDB bulk CSV contained no rate records")
    output = output.resolve()
    return _write_csv_and_manifest(output, output.with_suffix(".manifest.json"), fields, rows, {
        "dataset": "OpenEI U.S. Utility Rate Database approved-rate index",
        "publisher": "National Renewable Energy Laboratory / OpenEI",
        "license": "Creative Commons Attribution 4.0 International (CC BY 4.0). This index omits tariff schedule fields from the full source export.",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "Zimny-Schmitt, Daniel, and Jay Huggins. Utility Rate Database (URDB). National Renewable Energy Laboratory (NREL), Open Energy Data Initiative (OEDI).",
        "source_page": URDB_URL,
        "source_file_url": URDB_FILE_URL,
        "source_file": source.name,
        "source_sha256": sha256_file(source),
        "scope": "All U.S. approved-rate rows in the bulk CSV at retrieval time; the extract contains an index for search and registry import, not the nested tariff calculation structures.",
        "catalog_record_last_updated": "2025-10-07 as displayed by OEDI when checked on 2026-11-29.",
        "important_limits": [
            "The full bulk file carries tariff schedule and tier fields; this compact index does not calculate bills or project economics.",
            "The bulk CSV has no state or service-territory field. Do not infer a tariff service area from utility name or EIA utility ID, and do not map these rows without a verified territory source.",
            "Blank end dates and update dates are retained as source values; this extract does not label a rate as currently effective.",
            "The OpenEI API requires a free API key; the public approved-rate bulk CSV used here did not require one.",
        ],
        "counts": {
            "rows": len(rows),
            "distinct_nonblank_eia_utility_ids": len(utility_ids),
            "rows_without_eia_utility_id": missing_utility_id_count,
            "rows_by_sector": dict(sorted(sector_counts.items())),
        },
    }, force=force)


def _iter_coordinate_pairs(value: Any) -> Iterator[tuple[float, float]]:
    if not isinstance(value, list) or not value:
        return
    if isinstance(value[0], (int, float)):
        if len(value) < 2 or not isinstance(value[1], (int, float)):
            raise ValueError("USGS mine-waste GeoJSON contains a malformed coordinate position")
        yield float(value[0]), float(value[1])
        return
    for child in value:
        yield from _iter_coordinate_pairs(child)


def extract_usgs_mine_waste_geojson(source: Path, output: Path, *, force: bool) -> dict[str, Any]:
    """Validate and copy the bounded USGS CC0 polygon snapshot unchanged."""
    payload = json.loads(source.read_text(encoding="utf-8"))
    features = payload.get("features") if isinstance(payload, dict) else None
    if payload.get("type") != "FeatureCollection" or not isinstance(features, list) or not features:
        raise ValueError("USGS mine-waste source is not a nonempty GeoJSON FeatureCollection")
    if len(features) >= 2000:
        raise ValueError("USGS mine-waste response reached the service page limit; use paged retrieval")
    keys: list[str] = []
    geometry_types: dict[str, int] = defaultdict(int)
    coordinate_count = 0
    for feature in features:
        properties = feature.get("properties") or {}
        feature_key = (properties.get("Ftr_ID") or "").strip()
        geometry = feature.get("geometry") or {}
        if not feature_key or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
            raise ValueError("USGS mine-waste feature is missing Ftr_ID or polygon geometry")
        keys.append(feature_key)
        geometry_types[geometry["type"]] += 1
        for longitude, latitude in _iter_coordinate_pairs(geometry.get("coordinates")):
            coordinate_count += 1
            if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
                raise ValueError("USGS mine-waste coordinates are outside the requested WGS84 ranges")
    if len(keys) != len(set(keys)):
        raise ValueError("USGS mine-waste Ftr_ID values are not unique in this snapshot")

    output = output.resolve()
    manifest_path = output.with_suffix(".manifest.json")
    if not force and (output.exists() or manifest_path.exists()):
        raise FileExistsError(f"{output} or its manifest already exists; pass --force to replace it")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(source.read_bytes())
    manifest = {
        "dataset": "USGS National Mine Waste Inventory, version 2.0 polygon snapshot",
        "publisher": "U.S. Geological Survey",
        "license": "Creative Commons CC0 1.0 Universal, as marked on the USGS release.",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "attribution": "U.S. Geological Survey, 2026, National Mine Waste Inventory (ver. 2.0, October 2026), https://doi.org/10.5066/P148EEUA.",
        "source_page": USGS_MINE_WASTE_URL,
        "source_file_url": USGS_MINE_WASTE_QUERY_URL,
        "source_file": source.name,
        "source_sha256": sha256_file(source),
        "source_layer": "MRData/National_Mine_Waste_Inventory/MapServer/1 (Waste_Polygons)",
        "source_query": "where=1=1; outFields=*; outSR=4326; returnGeometry=true; f=geojson",
        "scope": "All polygon features returned by the USGS Mine Waste Inventory v2 layer at retrieval time; the captured 2026-11-29 service count was 764.",
        "coordinate_system": "EPSG:4326 requested with outSR=4326; coordinates validated against longitude/latitude bounds.",
        "feature_key": "Ftr_ID",
        "geometry_types": dict(sorted(geometry_types.items())),
        "record_count": len(features),
        "coordinate_position_count": coordinate_count,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "output_file": output.name,
        "output_sha256": sha256_file(output),
        "important_limits": [
            "This is a partial national inventory assembled from public sources, not a complete mine or mine-waste census.",
            "The release includes listed U.S. states and features with approximately 2,000 square meters or larger extent; the published v2 state list does not include Texas.",
            "Feature geometry and attributes support environmental/minerals screening only; they do not establish ownership, liability, title, reserves, or economic recovery.",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build attributed reference-data extracts from the public source downloads.")
    parser.add_argument("--eia-zip", type=Path, default=DOWNLOAD_DIR / "eia860_2025.zip")
    parser.add_argument("--egrid-xlsx", type=Path, default=DOWNLOAD_DIR / "epa_egrid2023_rev2.xlsx")
    parser.add_argument("--ghgrp-zip", type=Path, default=DOWNLOAD_DIR / "epa_ghgrp_2023_data_summaries.zip")
    parser.add_argument("--urdb-gz", type=Path, default=DOWNLOAD_DIR / "openei_usurdb_approved_rates.csv.gz")
    parser.add_argument(
        "--usgs-mine-waste-geojson",
        type=Path,
        default=DOWNLOAD_DIR / "usgs_national_mine_waste_v2_polygons.geojson",
    )
    parser.add_argument("--out-dir", type=Path, default=REFERENCE_DIR)
    parser.add_argument("--force", action="store_true", help="replace existing output extracts and manifests")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        eia_manifest = extract_eia860_texas(args.eia_zip, args.out_dir / "eia860_2025_texas_plant_registry.csv", force=args.force)
        egrid_manifest = extract_egrid_subregions(args.egrid_xlsx, args.out_dir / "egrid2023_subregion_emissions.csv", force=args.force)
        ghgrp_manifest = extract_ghgrp_2023(
            args.ghgrp_zip,
            args.out_dir / "epa_ghgrp_2023_energy_facilities.csv",
            force=args.force,
        )
        urdb_manifest = extract_urdb_rate_index(
            args.urdb_gz,
            args.out_dir / "openei_urdb_approved_rate_index.csv",
            force=args.force,
        )
        mine_waste_manifest = extract_usgs_mine_waste_geojson(
            args.usgs_mine_waste_geojson,
            args.out_dir / "usgs_national_mine_waste_v2_polygons.geojson",
            force=args.force,
        )
    except Exception as exc:
        print(f"reference-data extraction failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({
        "eia860": {"output_file": eia_manifest["output_file"], "records": eia_manifest["record_count"], "sha256": eia_manifest["output_sha256"], "counts": eia_manifest["counts"]},
        "egrid": {"output_file": egrid_manifest["output_file"], "records": egrid_manifest["record_count"], "sha256": egrid_manifest["output_sha256"]},
        "epa_ghgrp_2023": {
            "output_file": ghgrp_manifest["output_file"],
            "records": ghgrp_manifest["record_count"],
            "sha256": ghgrp_manifest["output_sha256"],
            "counts_by_worksheet": ghgrp_manifest["counts_by_worksheet"],
        },
        "openei_urdb": {
            "output_file": urdb_manifest["output_file"],
            "records": urdb_manifest["record_count"],
            "sha256": urdb_manifest["output_sha256"],
            "counts": urdb_manifest["counts"],
        },
        "usgs_mine_waste_v2": {
            "output_file": mine_waste_manifest["output_file"],
            "records": mine_waste_manifest["record_count"],
            "sha256": mine_waste_manifest["output_sha256"],
            "geometry_types": mine_waste_manifest["geometry_types"],
        },
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
