"""Acquire a bounded set of licensed public datasets for OpenEnergy workflows.

Raw source downloads are cached under the Git-ignored data/reference/downloads/
directory. Tracked extracts are written under data/reference/canada/ with a
manifest for every output. Open Canada licence metadata is re-read from the
Government of Canada's CKAN API; BCER layers verify public access and link the
current BCER Open Data Licence before acquisition.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
OUTPUT = REFERENCE / "canada"
USER_AGENT = "OpenEnergyPublicDataResearch/1.0"
MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024
MAX_TRACKED_BYTES = 50 * 1024 * 1024
CKAN_API = "https://open.canada.ca/data/api/action/package_show?id={}"
OPEN_CANADA = "https://open.canada.ca/data/en/dataset/{}"
OGL_CANADA = "Open Government Licence - Canada"
LICENSE_URLS = {
    OGL_CANADA.casefold(): "https://open.canada.ca/en/open-government-licence-canada",
    "open government licence - alberta": "https://open.alberta.ca/licence",
    "open government licence - british columbia": "https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc",
    "open government licence - ontario": "https://www.ontario.ca/page/open-government-licence-ontario",
}

FAMILIES = {
    "subsurface": "CER formation tops",
    "production": "CER crude and marketable natural gas production",
    "midstream": "CER pipeline throughput, capacity, and attributes",
    "bc_tenure": "British Columbia non-confidential petroleum tenure registry",
    "bc_applications": "British Columbia well surface-hole applications",
    "ontario_wells": "Ontario petroleum wells",
    "alberta_agreements": "Alberta petroleum and natural gas agreements",
    "power_capacity": "Statistics Canada installed electricity capacity",
    "canada_wind": "Natural Resources Canada wind turbine locations and attributes",
    "nrcan_fields": "Natural Resources Canada oil and gas field locations",
    "bc_dormant_wells": "British Columbia dormant wells and restoration status",
    "bc_pipeline_segments": "British Columbia permitted oil and gas pipeline segments",
    "alberta_oil_production": "Alberta municipal annual oil production",
    "ontario_renewables": "Ontario renewable energy approval projects",
    "us_wind": "USGS Texas wind turbine locations and attributes",
    "eia860m": "EIA monthly Texas generator inventory and status",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def license_url_for(title: str) -> str:
    url = LICENSE_URLS.get(title.casefold())
    if not url:
        raise ValueError(f"no official licence URL is configured for {title!r}")
    return url


def request_bytes(url: str, *, headers: dict[str, str] | None = None) -> tuple[bytes, dict[str, str]]:
    request_headers = {"User-Agent": USER_AGENT}
    request_headers.update(headers or {})
    request = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(request, timeout=90) as response:
        data = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(data) > MAX_DOWNLOAD_BYTES:
            raise ValueError(f"refusing response larger than {MAX_DOWNLOAD_BYTES} bytes: {url}")
        return data, dict(response.headers.items())


def cached_source(url: str, filename: str, *, refresh: bool) -> tuple[bytes, dict[str, str], Path]:
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    path = DOWNLOADS / filename
    if path.exists() and not refresh:
        return path.read_bytes(), {}, path
    data, headers = request_bytes(url)
    path.write_bytes(data)
    return data, headers, path


def catalog_package(package_id: str, expected_license: str, resource_url: str | None = None) -> dict[str, Any]:
    data, _ = request_bytes(CKAN_API.format(package_id))
    response = json.loads(data)
    if not response.get("success") or not isinstance(response.get("result"), dict):
        raise ValueError(f"Open Canada package_show failed for {package_id}")
    package = response["result"]
    actual_license = package.get("license_title")
    def normalized_license(value: str) -> str:
        return value.replace("\ufffd", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\u2011", "-").strip().casefold()
    if not isinstance(actual_license, str) or normalized_license(actual_license) != normalized_license(expected_license):
        raise ValueError(
            f"licence changed for {package_id}: expected {expected_license!r}, got {actual_license!r}"
        )
    if resource_url:
        def normalized_url(value: str) -> str:
            return urllib.parse.quote(value, safe=":/?&=%#")
        urls = [normalized_url(resource.get("url", "")) for resource in package.get("resources", [])]
        if normalized_url(resource_url) not in urls:
            raise ValueError(f"catalog no longer lists the expected resource URL for {package_id}")
    return package


def safe_output(path: Path) -> Path:
    output_root = REFERENCE.resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(output_root):
        raise ValueError(f"output path escaped {output_root}: {path}")
    return resolved


def parse_csv(data: bytes, *, delimiter: str = ",") -> tuple[list[str], list[dict[str, str]], bytes | None, dict[str, Any]]:
    try:
        text = data.decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError:
        # Some legacy CER flat files contain Windows-1252 characters. Preserve
        # the source bytes in the output while using this fallback only to
        # validate the table shape and row count.
        text = data.decode("cp1252")
        encoding = "cp1252"
    raw_rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    if not raw_rows or not raw_rows[0]:
        raise ValueError("CSV is missing one or more header names")
    source_fields = list(raw_rows[0])
    width = max(len(source_fields), max((len(row) for row in raw_rows[1:]), default=0))
    source_fields.extend([""] * (width - len(source_fields)))
    generated_fields: list[str] = []
    removed_empty_fields: list[int] = []
    fields: list[str] = []
    kept_indices: list[int] = []
    seen: set[str] = set()
    for index, field in enumerate(source_fields):
        name = field.strip()
        values = [row[index].strip() if index < len(row) else "" for row in raw_rows[1:]]
        if not name and not any(values):
            removed_empty_fields.append(index + 1)
            continue
        if not name:
            name = f"source_column_{index + 1}"
            generated_fields.append(name)
        if name in seen:
            raise ValueError(f"CSV contains a duplicate named header: {name}")
        seen.add(name)
        fields.append(name)
        kept_indices.append(index)
    rows: list[dict[str, str]] = []
    normalized_rows: list[list[str]] = []
    for row in raw_rows[1:]:
        values = [row[index] if index < len(row) else "" for index in kept_indices]
        if not any(value for value in values):
            continue
        rows.append(dict(zip(fields, values)))
        normalized_rows.append(values)
    if not rows:
        raise ValueError("CSV contains no data rows")
    normalization: dict[str, Any] = {
        "encoding_used_for_validation": encoding,
        "empty_unnamed_source_columns_removed": removed_empty_fields,
        "nonempty_unnamed_source_columns_renamed": generated_fields,
    }
    normalized_bytes = None
    if removed_empty_fields or generated_fields or width != len(raw_rows[0]):
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(normalized_rows)
        normalized_bytes = buffer.getvalue().encode("utf-8")
    normalization["applied_to_tracked_output"] = normalized_bytes is not None
    return fields, rows, normalized_bytes, {"source_fields": source_fields, **normalization}


def add_source_keys(
    rows: list[dict[str, Any]], key_fields: list[str], *, field_name: str = "source_key"
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Add a Registry-compatible key while retaining every original attribute.

    Published keys are used directly when their configured composite is unique.
    Duplicate or incomplete keys are made deterministic with a row digest and,
    only for byte-identical repeated rows, a source-order ordinal.
    """
    if any(field_name in row for row in rows):
        raise ValueError(f"source already contains the reserved derived field {field_name!r}")
    seeds: list[str] = []
    row_digests: list[str] = []
    fallback_rows = 0
    for row in rows:
        components = [str(row.get(field, "")).strip() for field in key_fields]
        if key_fields and all(components):
            seed = "|".join(urllib.parse.quote(value, safe="-_.~") for value in components)
            if len(seed) > 24:
                seed = "k:" + sha256(seed.encode("utf-8"))[:16]
        else:
            canonical = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
            seed = "r:" + sha256(canonical.encode("utf-8"))[:16]
            fallback_rows += 1
        seeds.append(seed)
        canonical = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
        row_digests.append(sha256(canonical.encode("utf-8")))

    seed_counts: dict[str, int] = {}
    for seed in seeds:
        seed_counts[seed] = seed_counts.get(seed, 0) + 1
    seed_ordinals: dict[str, int] = {}
    digest_ordinals: dict[tuple[str, str], int] = {}
    output: list[dict[str, Any]] = []
    duplicate_records = 0
    for row, seed, row_digest in zip(rows, seeds, row_digests):
        key = seed
        if seed_counts[seed] > 1:
            duplicate_records += 1
            seed_ordinals[seed] = seed_ordinals.get(seed, 0) + 1
            digest_key = (seed, row_digest)
            digest_ordinals[digest_key] = digest_ordinals.get(digest_key, 0) + 1
            key = f"{seed}|row={row_digest[:24]}"
            if digest_ordinals[digest_key] > 1:
                key += f"|duplicate={digest_ordinals[digest_key]}"
        if len(key) > 500:
            key = "keysha256:" + sha256(key.encode("utf-8"))
        enriched = dict(row)
        enriched[field_name] = key
        output.append(enriched)
    if len({row[field_name] for row in output}) != len(output):
        raise ValueError("derived source keys are not unique")
    duplicate_groups = sum(1 for count in seed_counts.values() if count > 1)
    return output, {
        "field": field_name,
        "configured_key_fields": key_fields,
        "fallback_rows_without_complete_key_fields": fallback_rows,
        "duplicate_key_groups": duplicate_groups,
        "rows_with_duplicate_configured_key": duplicate_records,
        "method": "published key fields are ordered as listed in key_fields; short composites remain readable, longer composites use a 64-bit SHA-256 key; duplicate composites append a row digest, and exact repeated rows append a 1-based occurrence ordinal",
    }


def registry_import(entity_type: str, name_field: str | None = None) -> dict[str, Any]:
    return {
        "entity_type": entity_type,
        "source_key_field": "source_key",
        "name_field": name_field,
        "status": "artifact-only; database import has not been run",
    }


def write_asset(
    output: Path,
    payload: bytes,
    manifest: dict[str, Any],
    *,
    force: bool,
) -> dict[str, Any]:
    output = safe_output(output)
    sidecar = output.with_suffix(".manifest.json")
    if not force and (output.exists() or sidecar.exists()):
        raise FileExistsError(f"{output} or its manifest already exists; pass --force to replace it")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    manifest["output_file"] = output.relative_to(REFERENCE).as_posix()
    manifest["output_bytes"] = len(payload)
    manifest["output_sha256"] = sha256(payload)
    manifest["retrieved_at_utc"] = utc_now()
    sidecar.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def direct_csv(
    *,
    family: str,
    package_id: str,
    license_title: str,
    source_url: str,
    source_filename: str,
    output_relpath: str,
    publisher: str,
    attribution: str,
    scope: str,
    limitations: list[str],
    workflow_mapping: str,
    key_fields: list[str],
    registry_entity_type: str = "energy_reference_record",
    registry_name_field: str | None = None,
    included_fields: list[str] | None = None,
    force: bool,
    refresh: bool,
) -> dict[str, Any]:
    package = catalog_package(package_id, license_title, source_url)
    source, headers, source_path = cached_source(source_url, source_filename, refresh=refresh)
    fields, rows, normalized, csv_metadata = parse_csv(source)
    if included_fields is not None:
        missing = sorted(set(included_fields) - set(fields))
        if missing:
            raise ValueError(f"CSV is missing configured output fields: {missing}")
        fields = included_fields
        rows = [{field: row.get(field, "") for field in fields} for row in rows]
        csv_metadata["included_source_fields"] = fields
        normalized = None
    keyed_rows, key_metadata = add_source_keys(rows, key_fields)
    output_fields = [*fields, "source_key"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=output_fields, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(keyed_rows)
    output_bytes = buffer.getvalue().encode("utf-8")
    output = OUTPUT / output_relpath
    manifest = write_asset(output, output_bytes, {
        "family": family,
        "dataset": package.get("title"),
        "publisher": publisher,
        "license": license_title,
        "license_url": license_url_for(license_title),
        "attribution": attribution,
        "catalog_record": OPEN_CANADA.format(package_id),
        "catalog_modified": package.get("metadata_modified"),
        "source_url": source_url,
        "source_cache_file": source_path.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(source),
        "source_bytes": len(source),
        "source_last_modified": headers.get("Last-Modified"),
        "source_vintage_note": "Raw source bytes are preserved in the Git-ignored downloads cache; the tracked table preserves source rows and fields, is encoded as UTF-8, and adds a derived source_key column for Data Registry import.",
        "scope": scope,
        "workflow_mapping": workflow_mapping,
        "key_fields": key_fields,
        "derived_source_key": key_metadata,
        "registry_import": registry_import(registry_entity_type, registry_name_field),
        "fields": output_fields,
        "csv_validation": {**csv_metadata, "derived_source_key_added": True, "tracked_output_encoding": "UTF-8"},
        "record_count": len(keyed_rows),
        "limitations": limitations,
    }, force=force)
    manifest["source_row_count"] = len(rows)
    sidecar = output.with_suffix(".manifest.json")
    sidecar.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def statcan_capacity(*, force: bool, refresh: bool) -> dict[str, Any]:
    package_id = "342954dc-cacd-4ee9-9cc2-96d389050ad9"
    source_url = "https://www150.statcan.gc.ca/n1/tbl/csv/25100022-eng.zip"
    package = catalog_package(package_id, OGL_CANADA, source_url)
    source, headers, source_path = cached_source(source_url, "statcan_25100022_installed_capacity.zip", refresh=refresh)
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        member = "25100022.csv"
        if member not in archive.namelist():
            raise ValueError(f"Statistics Canada archive did not contain {member}")
        csv_bytes = archive.read(member)
    fields, rows, normalized, csv_metadata = parse_csv(csv_bytes)
    latest_reference_period = max(row.get("REF_DATE", "") for row in rows)
    keyed_rows, key_metadata = add_source_keys(
        rows, ["REF_DATE", "GEO", "Class of electricity producer", "Type of electricity generation"]
    )
    output_fields = [*fields, "source_key"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=output_fields, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(keyed_rows)
    table_bytes = buffer.getvalue().encode("utf-8")
    output = OUTPUT / "power/installed_plants_annual_capacity_25-10-0022.csv"
    manifest = write_asset(output, table_bytes, {
        "family": "power_capacity",
        "dataset": package.get("title"),
        "publisher": "Statistics Canada",
        "license": OGL_CANADA,
        "license_url": license_url_for(OGL_CANADA),
        "attribution": "Statistics Canada, table 25-10-0022, Installed plants, annual generating capacity by type of electricity generation.",
        "catalog_record": OPEN_CANADA.format(package_id),
        "catalog_modified": package.get("metadata_modified"),
        "source_url": source_url,
        "source_cache_file": source_path.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(source),
        "source_bytes": len(source),
        "source_last_modified": headers.get("Last-Modified"),
        "source_archive_member": member,
        "source_vintage_note": f"Latest REF_DATE in the extracted table is {latest_reference_period}.",
        "scope": "Full Statistics Canada table; annual generating-capacity totals by geography, producer class, and generation type.",
        "workflow_mapping": "Power supply context for power-position-scenarios; registry reference only for a site-level power-site-screen because this table has no plant coordinates.",
        "key_fields": ["REF_DATE", "GEO", "Class of electricity producer", "Type of electricity generation"],
        "derived_source_key": key_metadata,
        "registry_import": registry_import("power_capacity_observation", "GEO"),
        "fields": output_fields,
        "csv_validation": {**csv_metadata, "derived_source_key_added": True, "tracked_output_encoding": "UTF-8"},
        "record_count": len(keyed_rows),
        "latest_reference_period": latest_reference_period,
        "limitations": [
            "Aggregated annual capacity, not individual plant records or observed generation.",
            "Keep suppressed and status-coded values as published; no interpolation is performed.",
        ],
    }, force=force)
    manifest["source_row_count"] = len(rows)
    output.with_suffix(".manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def csv_text_from_zip(archive: zipfile.ZipFile, member: str) -> io.TextIOWrapper:
    return io.TextIOWrapper(archive.open(member), encoding="cp1252", newline="")


def bc_tenure(*, force: bool, refresh: bool) -> list[dict[str, Any]]:
    package_id = "300c0980-b5e3-4202-b0da-d816f14fadad"
    source_url = (
        "https://catalogue.data.gov.bc.ca/dataset/300c0980-b5e3-4202-b0da-d816f14fadad/"
        "resource/c212a8a7-c625-4464-b9c8-4527c843f52f/download/ips_extract.zip"
    )
    license_title = "Open Government Licence - British Columbia"
    package = catalog_package(package_id, license_title, source_url)
    source, headers, source_path = cached_source(source_url, "bc_ips_tenure_extract.zip", refresh=refresh)
    output_dir = OUTPUT / "bc/active_tenure"
    results: list[dict[str, Any]] = []

    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        csv_members = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not csv_members:
            raise ValueError("British Columbia tenure archive contains no CSV source tables")
        archive_root = csv_members[0].split("/")[0]
        member_by_basename = {name.rsplit("/", 1)[-1]: name for name in csv_members}
        required = {"Status_Types.csv", "Titles.csv"}
        if not required <= member_by_basename.keys():
            raise ValueError("British Columbia tenure archive is missing required status/title tables")

        status_reader = csv.DictReader(csv_text_from_zip(archive, member_by_basename["Status_Types.csv"]), delimiter="|")
        status_codes = {
            row["Title Status Code"]: row["Description"].strip().upper()
            for row in status_reader
        }
        active_codes = {code for code, meaning in status_codes.items() if meaning == "ACTIVE"}
        if active_codes != {"A"}:
            raise ValueError(f"unexpected active title status code mapping: {active_codes}")

        title_reader = csv.DictReader(csv_text_from_zip(archive, member_by_basename["Titles.csv"]), delimiter="|")
        title_fields = title_reader.fieldnames or []
        if "Title Number Id" not in title_fields or "Title Status Code" not in title_fields:
            raise ValueError("British Columbia Titles table has an unexpected key/status schema")
        active_titles: list[dict[str, str]] = []
        source_title_count = 0
        for row in title_reader:
            source_title_count += 1
            if row.get("Title Status Code", "").strip() in active_codes:
                active_titles.append({key: value or "" for key, value in row.items()})
        active_ids = {row["Title Number Id"].strip() for row in active_titles}
        if len(active_ids) != len(active_titles):
            raise ValueError("active title IDs are not unique")
        if not active_ids:
            raise ValueError("no current active title rows were found")

        table_specs: list[tuple[str, str, bool]] = [
            ("active_titles.csv", "Titles.csv", True),
            ("active_title_owners.csv", "Title_Owner.csv", False),
            ("active_title_wells.csv", "Title_Wells.csv", False),
            ("active_title_tract_locations.csv", "Title_Tract_Locations.csv", False),
            ("active_title_tract_rights.csv", "Title_Tract_Rights.csv", False),
            ("active_title_conditions.csv", "Title_Conditions.csv", False),
            ("active_title_projects.csv", "Title_Projects.csv", False),
            ("active_title_unit_agreements.csv", "Title_Unit_Agreements.csv", False),
            ("status_types.csv", "Status_Types.csv", True),
            ("tenure_types.csv", "Tenure_Types.csv", True),
            ("standard_zones.csv", "Standard_Zones.csv", True),
            ("strata_types.csv", "Strata_Types.csv", True),
            ("fluid_types.csv", "Fluid_Types.csv", True),
            ("secondary_term_authorities.csv", "Secondary_Term_Authorities.csv", True),
            ("payment_term_types.csv", "Payment_Term_Types.csv", True),
            ("unit_agreements.csv", "Unit_Agreements.csv", True),
        ]
        for output_name, source_basename, is_complete_table in table_specs:
            member = member_by_basename.get(source_basename)
            if not member:
                raise ValueError(f"British Columbia tenure archive is missing {source_basename}")
            out = safe_output(output_dir / output_name)
            sidecar = out.with_suffix(".manifest.json")
            if not force and (out.exists() or sidecar.exists()):
                raise FileExistsError(f"{out} or its manifest already exists; pass --force to replace it")
            out.parent.mkdir(parents=True, exist_ok=True)
            with csv_text_from_zip(archive, member) as source_stream:
                reader = csv.DictReader(source_stream, delimiter="|")
                fields = reader.fieldnames or []
                if not fields:
                    raise ValueError(f"British Columbia table has no header: {source_basename}")
                source_rows = 0
                rows_to_write: list[dict[str, str]] = []
                if is_complete_table and source_basename == "Titles.csv":
                    source_rows = source_title_count
                    rows_to_write = active_titles
                elif is_complete_table:
                    for row in reader:
                        source_rows += 1
                        rows_to_write.append({key: value or "" for key, value in row.items()})
                else:
                    if "Title Number Id" not in fields:
                        raise ValueError(f"relational table has no Title Number Id: {source_basename}")
                    for row in reader:
                        source_rows += 1
                        if row.get("Title Number Id", "").strip() in active_ids:
                            rows_to_write.append({key: value or "" for key, value in row.items()})
            if not rows_to_write:
                raise ValueError(f"active-title subset unexpectedly empty for {source_basename}")
            configured_keys = {
                "Titles.csv": ["Title Number Id"],
                "Title_Owner.csv": ["Title Number Id", "Client Code"],
                "Title_Wells.csv": ["Title Number Id", "Uwi", "Wa Number"],
                "Title_Tract_Locations.csv": ["Title Number Id", "Tract Number"],
                "Title_Tract_Rights.csv": ["Title Number Id", "Tract Number", "Tract Right Order"],
                "Title_Conditions.csv": ["Title Number Id", "Sort Order"],
                "Title_Projects.csv": ["Title Number Id", "Project Code", "Pool Sequence"],
                "Title_Unit_Agreements.csv": ["Title Number Id", "Unit Agreement Code"],
                "Status_Types.csv": ["Title Status Code"],
                "Tenure_Types.csv": ["Title Type Code"],
                "Standard_Zones.csv": ["Standard Zone Code"],
                "Strata_Types.csv": ["Strata Zone Code"],
                "Fluid_Types.csv": ["Fluid Type Code"],
                "Secondary_Term_Authorities.csv": ["Acc Secondary Term Code"],
                "Payment_Term_Types.csv": ["Title Extension Code"],
                "Unit_Agreements.csv": ["Unit Agreement Code"],
            }[source_basename]
            keyed_rows, key_metadata = add_source_keys(rows_to_write, configured_keys)
            fields_out = [*fields, "source_key"]
            with out.open("w", newline="", encoding="utf-8") as destination:
                writer = csv.DictWriter(destination, fieldnames=fields_out, extrasaction="raise", lineterminator="\n")
                writer.writeheader()
                writer.writerows(keyed_rows)
            output_rows = len(keyed_rows)
            payload = out.read_bytes()
            if output_rows == 0:
                raise ValueError(f"active-title subset unexpectedly empty for {source_basename}")
            manifest = {
                "family": "bc_tenure",
                "dataset": package.get("title"),
                "publisher": "Government of British Columbia",
                "license": license_title,
                "license_url": license_url_for(license_title),
                "attribution": "Contains information licensed under the Open Government Licence - British Columbia.",
                "catalog_record": OPEN_CANADA.format(package_id),
                "catalog_modified": package.get("metadata_modified"),
                "source_url": source_url,
                "source_cache_file": source_path.relative_to(ROOT).as_posix(),
                "source_sha256": sha256(source),
                "source_bytes": len(source),
                "source_last_modified": headers.get("Last-Modified"),
                "source_archive_root": archive_root,
                "source_archive_member": member,
                "source_row_count": source_rows,
                "record_count": output_rows,
                "selection": "Title rows whose Title Status Code is mapped to ACTIVE by Status_Types.csv; relationship rows retain every row whose Title Number Id is in that active set.",
                "filter": {"Title Status Code": "A / ACTIVE"} if source_basename == "Titles.csv" else (None if is_complete_table else {"Title Number Id": "member of active title ID set"}),
                "source_fields": fields,
                "fields": fields_out,
                "key_fields": configured_keys,
                "derived_source_key": key_metadata,
                "registry_import": registry_import(
                    {
                        "Titles.csv": "petroleum_title",
                        "Title_Owner.csv": "tenure_owner_interest",
                        "Title_Wells.csv": "title_well_link",
                        "Title_Tract_Locations.csv": "tenure_tract_location",
                        "Title_Tract_Rights.csv": "tenure_right",
                        "Title_Conditions.csv": "title_condition",
                        "Title_Projects.csv": "title_project_link",
                        "Title_Unit_Agreements.csv": "unit_agreement_link",
                    }.get(source_basename, "tenure_code_value"),
                    {
                        "Title_Owner.csv": "Client Code",
                        "Title_Wells.csv": "Uwi",
                        "Title_Conditions.csv": "Caveat Description",
                        "Status_Types.csv": "Description",
                        "Tenure_Types.csv": "Description",
                        "Standard_Zones.csv": "Short Name",
                        "Strata_Types.csv": "Description",
                        "Fluid_Types.csv": "Description",
                        "Secondary_Term_Authorities.csv": "Description",
                        "Payment_Term_Types.csv": "Description",
                        "Unit_Agreements.csv": "Agreement Description",
                    }.get(source_basename),
                ),
                "workflow_mapping": "Relational land-tenure input for reviewer-led title/owner/well linking and lease-status triage. Keep the source IDs; do not treat this export as a legal title opinion.",
                "limitations": [
                    "Only the source registry's non-confidential records are supplied by the publisher.",
                    "The client/contact table is deliberately excluded; owner relations contain source Client Code values only.",
                    "No geometry is included in this relational export; Title_Tract_Locations are legal location descriptions, not coordinates.",
                    "The source's Title Status Code A maps to ACTIVE in the included Status_Types lookup; source terms and dates remain as published.",
                ],
            }
            manifest["output_file"] = out.relative_to(REFERENCE).as_posix()
            manifest["output_bytes"] = len(payload)
            manifest["output_sha256"] = sha256(payload)
            manifest["retrieved_at_utc"] = utc_now()
            sidecar.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            results.append(manifest)
    return results


def positions(coordinates: Any) -> Iterable[tuple[float, float]]:
    if not isinstance(coordinates, list) or not coordinates:
        return
    if isinstance(coordinates[0], (int, float)):
        if len(coordinates) < 2:
            raise ValueError("GeoJSON has a coordinate tuple shorter than two values")
        yield float(coordinates[0]), float(coordinates[1])
    else:
        for child in coordinates:
            yield from positions(child)


def validate_geojson(payload: dict[str, Any], *, expected_count: int | None = None, key_field: str | None = None) -> None:
    features = payload.get("features")
    if payload.get("type") != "FeatureCollection" or not isinstance(features, list) or not features:
        raise ValueError("source response is not a non-empty GeoJSON FeatureCollection")
    if expected_count is not None and len(features) != expected_count:
        raise ValueError(f"GeoJSON feature count differs from source count: {len(features)} != {expected_count}")
    keys: list[str] = []
    for feature in features:
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") not in {"Point", "Polygon", "MultiPolygon", "MultiPoint", "LineString", "MultiLineString"}:
            raise ValueError("GeoJSON has a missing or unsupported geometry")
        for longitude, latitude in positions(geometry.get("coordinates")):
            if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
                raise ValueError("GeoJSON coordinates exceed WGS84 longitude/latitude bounds")
        if key_field:
            key = (feature.get("properties") or {}).get(key_field)
            if key in (None, ""):
                raise ValueError(f"GeoJSON feature has no {key_field}")
            keys.append(str(key))
    if key_field and len(keys) != len(set(keys)):
        raise ValueError(f"GeoJSON {key_field} is not unique in the acquired file")


def arcgis_sample(
    *,
    family: str,
    package_id: str,
    license_title: str,
    layer_url: str,
    catalog_resource_url: str,
    output_relpath: str,
    publisher: str,
    attribution: str,
    bbox: list[float],
    key_field: str,
    registry_entity_type: str,
    registry_name_field: str | None,
    workflow_mapping: str,
    limitations: list[str],
    force: bool,
    refresh: bool,
) -> dict[str, Any]:
    package = catalog_package(package_id, license_title, catalog_resource_url)
    metadata_bytes, _ = request_bytes(layer_url + "?f=pjson")
    metadata = json.loads(metadata_bytes)
    count_params = {
        "where": "1=1", "geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope",
        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "returnCountOnly": "true", "f": "json",
    }
    count_data, _ = request_bytes(layer_url + "/query?" + urllib.parse.urlencode(count_params))
    count_response = json.loads(count_data)
    count = int(count_response["count"])
    if count <= 0 or count > 2000:
        raise ValueError(f"bounded sample count {count} is outside the expected 1..2000 range")
    query_params = {
        "where": "1=1", "geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope",
        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "outSR": "4326",
        "returnGeometry": "true", "orderByFields": metadata.get("objectIdField", "OBJECTID") + " ASC",
        "resultRecordCount": "2000", "f": "geojson",
    }
    features: list[dict[str, Any]] = []
    offset = 0
    while offset < count:
        page_params = dict(query_params)
        page_params["resultOffset"] = str(offset)
        page_data, _ = request_bytes(layer_url + "/query?" + urllib.parse.urlencode(page_params))
        page = json.loads(page_data)
        if page.get("error"):
            raise ValueError(f"ArcGIS feature query failed: {page['error']}")
        batch = page.get("features")
        if not isinstance(batch, list) or not batch:
            raise ValueError("ArcGIS feature query ended before all counted records were returned")
        features.extend(batch)
        offset += len(batch)
        if len(features) > count:
            raise ValueError("ArcGIS paging returned more features than the count query")
    properties_rows = [dict(feature.get("properties") or {}) for feature in features]
    keyed_rows, key_metadata = add_source_keys(properties_rows, [key_field])
    for feature, properties in zip(features, keyed_rows):
        feature["properties"] = properties
    payload = {"type": "FeatureCollection", "features": features, "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4326"}}}
    validate_geojson(payload, expected_count=count, key_field=key_field)
    payload_bytes = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    source_filename = Path(output_relpath).with_suffix(".geojson").name
    source, headers, source_path = cached_source(layer_url + "/query?" + urllib.parse.urlencode(query_params), source_filename, refresh=True if refresh else not (DOWNLOADS / source_filename).exists())
    # Keep the bytes used as the output as the immutable source-response snapshot too.
    source_path.write_bytes(payload_bytes)
    manifest = {
        "family": family,
        "dataset": package.get("title"),
        "publisher": publisher,
        "license": license_title,
        "license_url": license_url_for(license_title),
        "attribution": attribution,
        "catalog_record": OPEN_CANADA.format(package_id),
        "catalog_modified": package.get("metadata_modified"),
        "catalog_resource_url": catalog_resource_url,
        "source_url": layer_url,
        "source_query": query_params,
        "source_cache_file": source_path.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(payload_bytes),
        "source_bytes": len(payload_bytes),
        "service_metadata": {
            "name": metadata.get("name"), "geometry_type": metadata.get("geometryType"),
            "native_spatial_reference": metadata.get("extent", {}).get("spatialReference"),
            "last_edit_date_epoch_ms": metadata.get("editingInfo", {}).get("lastEditDate"),
            "fields": [field.get("name") for field in metadata.get("fields", [])],
        },
        "query_bbox_wgs84": bbox,
        "coordinate_system": "EPSG:4326 requested with outSR=4326; all returned coordinates were range-checked.",
        "record_count": count,
        "key_fields": [key_field],
        "derived_source_key": key_metadata,
        "registry_import": registry_import(registry_entity_type, registry_name_field),
        "fields": [*([field.get("name") for field in metadata.get("fields", [])]), "source_key"],
        "workflow_mapping": workflow_mapping,
        "limitations": limitations,
    }
    result = write_asset(OUTPUT / output_relpath, payload_bytes, manifest, force=force)
    return result


def bc_dormant_wells(*, force: bool, refresh: bool) -> dict[str, Any]:
    """Acquire an explicitly licensed, bounded dormant-well snapshot from BCER."""
    layer_url = "https://geoweb-ags.bc-er.ca/arcgis/rest/services/OPERATIONAL/DMS_DORMANT_WELLS/FeatureServer/0"
    service_data, _ = request_bytes(layer_url + "?f=pjson")
    service = json.loads(service_data)
    item_id = service.get("serviceItemId")
    if not isinstance(item_id, str) or not item_id:
        raise ValueError("BCER dormant-well service did not identify its public item")

    item_url = layer_url + "/iteminfo?f=json"
    item_data, _ = request_bytes(item_url)
    item_info = json.loads(item_data)
    license_info = item_info.get("licenseInfo", "")
    license_url = "https://www.bc-er.ca/files/gis/BCER-Open-Data-Licence.pdf"
    if license_url not in license_info:
        raise ValueError("BCER dormant-well layer no longer links its Open Data Licence")
    license_pdf, _ = request_bytes(license_url)
    if not license_pdf.startswith(b"%PDF"):
        raise ValueError("BCER Open Data Licence PDF could not be verified")

    bbox = [-120.90, 56.10, -120.70, 56.30]
    common_query = {
        "where": "1=1", "geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope",
        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
    }
    # Operator and well-name fields are intentionally omitted because the BCER licence
    # does not grant rights to personal information. The status, field and lifecycle
    # attributes are enough for a public, source-traceable screening example.
    selected_fields = [
        "OBJECTID", "WA_NUM", "WELL_SURFACE_LOCATION", "MODE_CODE", "OPS_TYPE", "FLUID_TYPE",
        "FIELD_NAME", "LAST_SPUD_DATE", "LAST_RIG_RELS_DATE", "LAST_COMPLTN_DATE",
        "LAST_ACTIVE_PRODUCTION_YR", "LAST_ACTIVE_INJ_DISP_YR", "ABANDONMENT_DATE",
        "WELL_DORMANCY_DATE", "SHARED_PAD", "DORMANT_STATUS_SITE", "DORMANCY_DATE_SITE",
        "DORMANCY_YEAR_SITE", "DORMANCY_TYPE", "PRIORITY_SITE_IND", "FORMER_SITE_IND",
        "DECOM_STAGE_GATE_COMPLETE", "DECOM_STAGE_GATE_YEAR", "ASSESS_STAGE_GATE_COMPLETE",
        "ASSESS_STAGE_GATE_YEAR", "RESTO_STAGE_GATE_COMPLETE", "RESTO_STAGE_GATE_YEAR",
        "COFR_ISSUE_DATE", "COR_FLAG", "CURRENT_STAGE_GATE",
    ]
    id_query = {**common_query, "returnIdsOnly": "true", "f": "json"}
    source_cache = DOWNLOADS / "bc_dormant_wells_fort_st_john_raw.json"
    output_path = OUTPUT / "bc/dormant_wells_fort_st_john_sample.geojson"
    previous_manifest_path = output_path.with_suffix(".manifest.json")
    if source_cache.exists() and not refresh:
        raw = source_cache.read_bytes()
        headers: dict[str, str] = {}
        previous_manifest = json.loads(previous_manifest_path.read_text(encoding="utf-8")) if previous_manifest_path.exists() else {}
        dataset_total_count = int(previous_manifest.get("dataset_total_count_at_acquisition", 0))
    else:
        total_data, _ = request_bytes(layer_url + "/query?" + urllib.parse.urlencode({
            "where": "1=1", "returnCountOnly": "true", "f": "json",
        }))
        total_response = json.loads(total_data)
        if total_response.get("error"):
            raise ValueError(f"BCER dormant-well total count query failed: {total_response['error']}")
        dataset_total_count = int(total_response["count"])
        id_data, _ = request_bytes(layer_url + "/query?" + urllib.parse.urlencode(id_query))
        id_response = json.loads(id_data)
        if id_response.get("error"):
            raise ValueError(f"BCER dormant-well sample ID query failed: {id_response['error']}")
        object_ids = id_response.get("objectIds")
        expected_count = len(object_ids) if isinstance(object_ids, list) else 0
        if expected_count <= 0 or expected_count > 2000:
            raise ValueError(f"bounded BCER dormant-well sample count {expected_count} is outside 1..2000")
        features_query = {
            "objectIds": ",".join(map(str, object_ids)), "outFields": ",".join(selected_fields), "outSR": "4326",
            "returnGeometry": "true", "orderByFields": "OBJECTID ASC", "resultRecordCount": "2000", "f": "json",
        }
        query_url = layer_url + "/query?" + urllib.parse.urlencode(features_query)
        raw, headers = request_bytes(query_url)
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        source_cache.write_bytes(raw)
        previous_manifest = {
            "dataset_total_count_at_acquisition": dataset_total_count,
            "sample_count": expected_count,
            "source_query": {"id_query": id_query, "features_query": features_query},
        }
    source_payload = json.loads(raw)
    source_features = source_payload.get("features")
    count = len(source_features) if isinstance(source_features, list) else 0
    if source_payload.get("error") or not isinstance(source_features, list) or count <= 0 or count > 2000:
        raise ValueError("BCER dormant-well query returned an invalid or oversized bounded sample")
    if "expected_count" in locals() and count != expected_count:
        raise ValueError(f"BCER dormant-well query returned {count} of {expected_count} counted features")
    if previous_manifest.get("sample_count") and count != int(previous_manifest["sample_count"]):
        raise ValueError(f"cached BCER dormant-well query contains {count} of {previous_manifest['sample_count']} features")
    if dataset_total_count <= 0:
        dataset_total_count = count

    rows = [dict(feature.get("attributes") or {}) for feature in source_features]
    keyed_rows, key_metadata = add_source_keys(rows, ["WA_NUM"])
    features: list[dict[str, Any]] = []
    for source_feature, properties in zip(source_features, keyed_rows):
        geometry = source_feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("x") is None or geometry.get("y") is None:
            raise ValueError("BCER dormant-well result has a missing point geometry")
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [geometry["x"], geometry["y"]]},
            "properties": properties,
        })
    payload = {
        "type": "FeatureCollection", "features": features,
        "numberMatched": count, "numberReturned": len(features),
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4326"}},
    }
    validate_geojson(payload, expected_count=count, key_field="source_key")
    payload_bytes = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    return write_asset(OUTPUT / "bc/dormant_wells_fort_st_john_sample.geojson", payload_bytes, {
        "family": "bc_dormant_wells",
        "dataset": "Dormant Well Location",
        "publisher": "BC Energy Regulator",
        "license": "BC Energy Regulator Open Data Licence",
        "license_url": license_url,
        "attribution": "Contains information licensed under the BC Energy Regulator Open Data Licence.",
        "catalog_record": "https://data-bc-er.opendata.arcgis.com/datasets/37788a35068d4c80990e99b2402a7c59_0/explore",
        "service_item_url": item_url,
        "source_url": layer_url,
        "source_query": previous_manifest.get("source_query", {"id_query": id_query}),
        "source_cache_file": source_cache.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(raw),
        "source_bytes": len(raw),
        "source_last_modified": headers.get("Last-Modified"),
        "service_metadata": {
            "service_item_id": item_id,
            "access": "unauthenticated ArcGIS REST query succeeded; the BCER Data Centre lists this as a Geographic Dataset",
            "layer_name": service.get("name"),
            "native_spatial_reference": service.get("extent", {}).get("spatialReference"),
            "editing_info": service.get("editingInfo"),
            "max_record_count": service.get("maxRecordCount"),
        },
        "query_bbox_wgs84": bbox,
        "coordinate_system": "EPSG:4326 requested with outSR=4326; all returned coordinates were range-checked.",
        "dataset_total_count_at_acquisition": dataset_total_count,
        "record_count": count,
        "key_fields": ["WA_NUM"],
        "derived_source_key": key_metadata,
        "registry_import": registry_import("dormant_well", "FIELD_NAME"),
        "fields": [*selected_fields, "source_key"],
        "workflow_mapping": "Source-backed dormant-well screening and site-restoration status review; can inform analyst triage when paired with separately licensed land and environmental records.",
        "limitations": [
            "This is a 0.2-degree WGS84 sample around Fort St. John, British Columbia, not a provincial or national inventory.",
            "The service count of 10,506 is the count returned at acquisition time; records are updated nightly and can change.",
            "BCER defines dormancy by its regulation and source-reported activity thresholds; this is not a production-volume or permit ledger.",
            "Site closure stage gates rely on permit-holder declarations in annual reports and may lag actual field activity; the source is not an independent cleanup audit.",
            "Operator and well-name fields were excluded; the BCER Open Data Licence does not grant rights to personal information.",
            "This sample does not establish site ownership, environmental liability, restoration cost, or regulatory compliance.",
        ],
    }, force=force)


def bc_pipeline_segments(*, force: bool, refresh: bool) -> dict[str, Any]:
    """Acquire a bounded, source-licensed BCER pipeline-centreline snapshot."""
    item_id = "359b7e14fafa4abc84ff873bc55015fb"
    catalog_record = f"https://data-bc-er.opendata.arcgis.com/datasets/{item_id}_0/explore"
    item_url = f"https://www.arcgis.com/sharing/rest/content/items/{item_id}?f=json"
    item_data, _ = request_bytes(item_url)
    item = json.loads(item_data)
    layer_url = "https://geoweb-ags.bc-er.ca/arcgis/rest/services/PASR/PASR_PL_SEGMENT_LN/MapServer/0"
    license_url = "https://www.bc-er.ca/files/gis/BCER-Open-Data-Licence.pdf"
    if item.get("access") != "public" or item.get("url") != layer_url or license_url not in item.get("licenseInfo", ""):
        raise ValueError("BCER pipeline segment item access, service URL, or Open Data Licence metadata changed")
    license_pdf, _ = request_bytes(license_url)
    if not license_pdf.startswith(b"%PDF"):
        raise ValueError("BCER Open Data Licence PDF could not be verified")

    service_data, _ = request_bytes(layer_url + "?f=pjson")
    service = json.loads(service_data)
    bbox = [-120.90, 56.10, -120.70, 56.30]
    common_query = {
        "where": "1=1", "geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope",
        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
    }
    id_query = {**common_query, "returnIdsOnly": "true", "f": "json"}
    source_cache = DOWNLOADS / "bc_pipeline_segments_fort_st_john_raw.json"
    output_path = OUTPUT / "bc/pipeline_segments_fort_st_john_sample.geojson"
    previous_manifest_path = output_path.with_suffix(".manifest.json")
    if source_cache.exists() and not refresh:
        raw = source_cache.read_bytes()
        headers: dict[str, str] = {}
        previous_manifest = json.loads(previous_manifest_path.read_text(encoding="utf-8")) if previous_manifest_path.exists() else {}
        dataset_total_count = int(previous_manifest.get("dataset_total_count_at_acquisition", 0))
    else:
        total_data, _ = request_bytes(layer_url + "/query?" + urllib.parse.urlencode({
            "where": "1=1", "returnCountOnly": "true", "f": "json",
        }))
        total_response = json.loads(total_data)
        if total_response.get("error"):
            raise ValueError(f"BCER pipeline segment total count query failed: {total_response['error']}")
        dataset_total_count = int(total_response["count"])
        id_data, _ = request_bytes(layer_url + "/query?" + urllib.parse.urlencode(id_query))
        id_response = json.loads(id_data)
        if id_response.get("error"):
            raise ValueError(f"BCER pipeline segment sample ID query failed: {id_response['error']}")
        object_ids = id_response.get("objectIds")
        expected_count = len(object_ids) if isinstance(object_ids, list) else 0
        if expected_count <= 0 or expected_count > 2000:
            raise ValueError(f"bounded BCER pipeline segment sample count {expected_count} is outside 1..2000")
        selected_fields = [
            "OBJECTID", "PROJECT_NUMBER", "SEGMENT_NUMBER", "LINE_TYPE", "LINE_TYPE_DESC",
            "PHYSICAL_PIPE_LENGTH", "STATUS", "APPLICATION_DETERMINATION_NUM",
            "ACTIVITY_APPROVAL_DATE", "ACTIVITY_CANCEL_DATE", "AUTHORITY_TYPE", "DATA_SOURCE",
        ]
        features_query = {
            "objectIds": ",".join(map(str, object_ids)), "outFields": ",".join(selected_fields), "outSR": "4326",
            "returnGeometry": "true", "orderByFields": "OBJECTID ASC", "resultRecordCount": "2000", "f": "json",
        }
        raw, headers = request_bytes(layer_url + "/query?" + urllib.parse.urlencode(features_query))
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        source_cache.write_bytes(raw)
        previous_manifest = {
            "dataset_total_count_at_acquisition": dataset_total_count,
            "sample_count": expected_count,
            "source_query": {"id_query": id_query, "features_query": features_query},
        }

    source_payload = json.loads(raw)
    source_features = source_payload.get("features")
    count = len(source_features) if isinstance(source_features, list) else 0
    if source_payload.get("error") or not isinstance(source_features, list) or count <= 0 or count > 2000:
        raise ValueError("BCER pipeline segment query returned an invalid or oversized bounded sample")
    if "expected_count" in locals() and count != expected_count:
        raise ValueError(f"BCER pipeline segment query returned {count} of {expected_count} counted features")
    if previous_manifest.get("sample_count") and count != int(previous_manifest["sample_count"]):
        raise ValueError(f"cached BCER pipeline segment query contains {count} of {previous_manifest['sample_count']} features")
    if dataset_total_count <= 0:
        dataset_total_count = count

    selected_fields = [
        "OBJECTID", "PROJECT_NUMBER", "SEGMENT_NUMBER", "LINE_TYPE", "LINE_TYPE_DESC",
        "PHYSICAL_PIPE_LENGTH", "STATUS", "APPLICATION_DETERMINATION_NUM",
        "ACTIVITY_APPROVAL_DATE", "ACTIVITY_CANCEL_DATE", "AUTHORITY_TYPE", "DATA_SOURCE",
    ]
    rows = [dict(feature.get("attributes") or {}) for feature in source_features]
    keyed_rows, key_metadata = add_source_keys(rows, ["OBJECTID"])
    features: list[dict[str, Any]] = []
    for source_feature, properties in zip(source_features, keyed_rows):
        geometry = source_feature.get("geometry")
        if not isinstance(geometry, dict) or not isinstance(geometry.get("paths"), list) or not geometry["paths"]:
            raise ValueError("BCER pipeline segment result has missing line geometry")
        paths = geometry["paths"]
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": paths[0]} if len(paths) == 1 else {"type": "MultiLineString", "coordinates": paths},
            "properties": properties,
        })
    payload = {
        "type": "FeatureCollection", "features": features,
        "numberMatched": count, "numberReturned": len(features),
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4326"}},
    }
    validate_geojson(payload, expected_count=count, key_field="source_key")
    payload_bytes = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    return write_asset(OUTPUT / "bc/pipeline_segments_fort_st_john_sample.geojson", payload_bytes, {
        "family": "bc_pipeline_segments",
        "dataset": item.get("title"),
        "publisher": "BC Energy Regulator",
        "license": "BC Energy Regulator Open Data Licence",
        "license_url": license_url,
        "attribution": "Contains information licensed under the BC Energy Regulator Open Data Licence.",
        "catalog_record": catalog_record,
        "service_item_url": item_url,
        "source_url": layer_url,
        "source_query": previous_manifest.get("source_query", {"id_query": id_query}),
        "source_cache_file": source_cache.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(raw),
        "source_bytes": len(raw),
        "source_last_modified": headers.get("Last-Modified"),
        "service_metadata": {
            "item_access": item.get("access"), "layer_name": service.get("name"),
            "native_spatial_reference": service.get("extent", {}).get("spatialReference"),
            "editing_info": service.get("editingInfo"), "max_record_count": service.get("maxRecordCount"),
        },
        "query_bbox_wgs84": bbox,
        "coordinate_system": "EPSG:4326 requested with outSR=4326; all returned coordinates were range-checked.",
        "dataset_total_count_at_acquisition": dataset_total_count,
        "record_count": count,
        "key_fields": ["OBJECTID"],
        "derived_source_key": key_metadata,
        "registry_import": registry_import("pipeline_segment", "PROJECT_NUMBER"),
        "fields": [*selected_fields, "source_key"],
        "workflow_mapping": "Permitted pipeline-centreline sample for spatial midstream network context and reviewed proximity screening.",
        "limitations": [
            "This is a 0.2-degree WGS84 line sample around Fort St. John, not a province-wide pipeline network.",
            "The service returned 6,210 total rows when acquired and updates nightly; current geometry and status may change.",
            "The layer is limited to approved pipeline centre-lines collected on or after July 11, 2016 and falling within mapped right-of-way areas.",
            "This is not a live nomination, throughput, capacity, tariff, ownership, easement, integrity, or parcel-access record.",
            "Proponent and legacy file-number attributes were omitted; the licence does not grant rights to personal information.",
        ],
    }, force=force)


def bc_well_applications(*, force: bool, refresh: bool) -> dict[str, Any]:
    package_id = "44a2eb48-c7af-4754-bad1-04d2e42b649a"
    item_url = "https://governmentofbc.maps.arcgis.com/home/item.html?id=2d5e5db251654d51b33b2d2b1ffc1712"
    package = catalog_package(package_id, "Open Government Licence - British Columbia", item_url)
    item_bytes, _ = request_bytes("https://governmentofbc.maps.arcgis.com/sharing/rest/content/items/2d5e5db251654d51b33b2d2b1ffc1712?f=json")
    item = json.loads(item_bytes)
    license_info = item.get("licenseInfo", "")
    license_url = "https://www.bc-er.ca/files/gis/BCER-Open-Data-Licence.pdf"
    if (
        item.get("access") != "public"
        or "BC Energy Regulator Open Data License" not in license_info
        or license_url not in license_info
    ):
        raise ValueError("BCER public item or open-data licence metadata changed")
    license_pdf, _ = request_bytes(license_url)
    if not license_pdf.startswith(b"%PDF"):
        raise ValueError("BC Energy Regulator licence PDF could not be verified")
    base = "https://openmaps.gov.bc.ca/geo/pub/WHSE_MINERAL_TENURE.OG_WELL_SURFACE_HOLE_APPL_SP/wfs"
    query = {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeNames": "pub:WHSE_MINERAL_TENURE.OG_WELL_SURFACE_HOLE_APPL_SP",
        "count": "2000", "outputFormat": "application/json", "srsName": "EPSG:4326",
    }
    query_url = base + "?" + urllib.parse.urlencode(query)
    raw, headers, source_path = cached_source(query_url, "bc_well_surface_hole_applications_raw.geojson", refresh=refresh)
    source_payload = json.loads(raw)
    total = int(source_payload.get("totalFeatures", source_payload.get("numberMatched", 0)))
    source_features = source_payload.get("features", [])
    if total <= 0 or total > 2000 or len(source_features) != total:
        raise ValueError(f"BCER WFS returned an incomplete or oversized snapshot: {len(source_features)} of {total}")
    source_fields = sorted({key for feature in source_features for key in (feature.get("properties") or {})})
    allowed = {
        "OG_WELL_SURFACE_HOLE_APPL_ID", "WELL_AUTHORITY_NUMBER", "WELL_TYPE", "WELL_TYPE_DESC",
        "OPERATOR_ABBREVIATION", "BH_WELL_PROFILE_CODE", "FIELD_NAME", "WELL_SEQUENCE",
        "WELL_SURFACE_LOCATION", "APPLICATION_NUMBER", "APPLICATION_TYPE", "APPLICATION_STATUS",
        "APPLICATION_SUBMITTED_DATE", "REVISION_NUMBER", "APPLICATION_DETERMINATION_NUM", "DATA_SOURCE", "OBJECTID",
    }
    features: list[dict[str, Any]] = []
    for feature in source_features:
        properties = feature.get("properties") or {}
        feature["properties"] = {key: properties.get(key) for key in sorted(allowed) if key in properties}
        features.append(feature)
    keyed_properties, key_metadata = add_source_keys(
        [dict(feature.get("properties") or {}) for feature in features], ["OG_WELL_SURFACE_HOLE_APPL_ID"]
    )
    for feature, properties in zip(features, keyed_properties):
        feature["properties"] = properties
    output_payload = {
        "type": "FeatureCollection", "features": features,
        "numberMatched": total, "numberReturned": len(features),
        "crs": source_payload.get("crs"),
    }
    validate_geojson(output_payload, expected_count=total, key_field="OG_WELL_SURFACE_HOLE_APPL_ID")
    payload_bytes = (json.dumps(output_payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    manifest = write_asset(OUTPUT / "bc/well_surface_hole_applications.geojson", payload_bytes, {
        "family": "bc_applications",
        "dataset": package.get("title"),
        "publisher": "British Columbia Energy Regulator / Government of British Columbia",
        "license": "Open Government Licence - British Columbia (catalog record); BC Energy Regulator Open Data Licence (service)",
        "license_urls": [license_url_for("Open Government Licence - British Columbia"), license_url],
        "attribution": "Contains information licensed under the BC Energy Regulator Open Data Licence.",
        "catalog_record": OPEN_CANADA.format(package_id),
        "catalog_modified": package.get("metadata_modified"),
        "catalog_resource_url": item_url,
        "service_item_url": item.get("url"),
        "service_url": base,
        "source_url": query_url,
        "source_query": query,
        "source_cache_file": source_path.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(raw),
        "source_bytes": len(raw),
        "source_last_modified": headers.get("Last-Modified"),
        "source_timestamp": source_payload.get("timeStamp"),
        "service_access": "The item endpoint reports public access; DataBC WFS GetFeature returned the full layer without credentials.",
        "source_record_count": total,
        "record_count": len(features),
        "source_fields": source_fields,
        "fields": [*sorted(allowed), "source_key"],
        "key_fields": ["OG_WELL_SURFACE_HOLE_APPL_ID"],
        "derived_source_key": key_metadata,
        "registry_import": registry_import("well_application", "APPLICATION_NUMBER"),
        "excluded_fields": ["WELL_NAME", "PROPONENT", "WORK_INTEREST_PARTNER_ABBR", "SE_ANNO_CAD_DATA"],
        "coordinate_system": "EPSG:4326 requested via srsName; all returned point coordinates were range-checked.",
        "workflow_mapping": "Well application evidence and well authority number references; useful for a BC-only well/application join once matching identifiers are confirmed.",
        "limitations": [
            "These are BC well surface-hole location applications, not a complete well inventory or a guarantee that an application was approved or drilled.",
            "The ArcGIS item description contains a BCER-user restriction note, while the official catalogue marks the dataset open and the linked service is publicly readable; recheck this discrepancy before refreshing or republishing.",
            "Name/proponent and partner fields are excluded from this snapshot to avoid distributing possible personal information under a licence that excludes personal information.",
            "Never join these rows to Texas RRC records or treat the BC data as proof about a Texas permit.",
        ],
    }, force=force)
    return manifest


def canada_wind_turbines(*, force: bool, refresh: bool) -> dict[str, Any]:
    package_id = "79fdad93-9025-49ad-ba16-c26d718cc070"
    service_url = "https://maps-cartes.services.geo.ca/server_serveur/rest/services/NRCan/wind_turbine_database2_en/MapServer"
    package = catalog_package(package_id, OGL_CANADA, service_url)
    service_data, _ = request_bytes(service_url + "?f=pjson")
    service = json.loads(service_data)
    layers = service.get("layers")
    if not isinstance(layers, list) or not layers:
        raise ValueError("Canadian Wind Turbine Database service has no provincial layers")

    features: list[dict[str, Any]] = []
    raw_layers: list[dict[str, Any]] = []
    layer_summaries: list[dict[str, Any]] = []
    all_fields: set[str] = set()
    for layer in layers:
        layer_id = int(layer["id"])
        layer_url = f"{service_url}/{layer_id}"
        layer_metadata_bytes, _ = request_bytes(layer_url + "?f=pjson")
        layer_metadata = json.loads(layer_metadata_bytes)
        count_query = urllib.parse.urlencode({"where": "1=1", "returnCountOnly": "true", "f": "json"})
        count_bytes, _ = request_bytes(layer_url + "/query?" + count_query)
        count_response = json.loads(count_bytes)
        count = int(count_response.get("count", 0))
        if count > 50000:
            raise ValueError(f"unexpectedly large Canadian wind service layer {layer_id}: {count}")
        layer_features: list[dict[str, Any]] = []
        page_size = min(1000, int(layer_metadata.get("maxRecordCount", 1000)))
        oid_field = next(
            (field.get("name") for field in layer_metadata.get("fields", []) if field.get("type") == "esriFieldTypeOID"),
            "OBJECTID",
        )
        offset = 0
        while offset < count:
            params = {
                "where": "1=1", "outFields": "*", "outSR": "4326", "returnGeometry": "true",
                "orderByFields": f"{oid_field} ASC", "resultRecordCount": str(page_size),
                "resultOffset": str(offset), "f": "geojson",
            }
            page_url = layer_url + "/query?" + urllib.parse.urlencode(params)
            page_bytes, _ = request_bytes(page_url)
            page = json.loads(page_bytes)
            if page.get("error"):
                raise ValueError(f"Canadian wind query failed for {layer.get('name')}: {page['error']}")
            batch = page.get("features")
            if not isinstance(batch, list) or not batch:
                raise ValueError(f"Canadian wind query ended early for {layer.get('name')}")
            layer_features.extend(batch)
            offset += len(batch)
            if len(layer_features) > count:
                raise ValueError(f"Canadian wind query returned too many features for {layer.get('name')}")
        if len(layer_features) != count:
            raise ValueError(f"Canadian wind layer count changed during extraction for {layer.get('name')}")
        fields = sorted({name for feature in layer_features for name in (feature.get("properties") or {})})
        all_fields.update(fields)
        raw_layers.append({"layer_id": layer_id, "layer_name": layer.get("name"), "features": layer_features})
        features.extend(layer_features)
        layer_summaries.append({
            "layer_id": layer_id,
            "province_or_territory": layer.get("name"),
            "record_count": count,
            "last_edit_date_epoch_ms": layer_metadata.get("editingInfo", {}).get("lastEditDate"),
            "native_spatial_reference": layer_metadata.get("extent", {}).get("spatialReference"),
            "fields": fields,
        })
    if not features:
        raise ValueError("Canadian Wind Turbine Database returned no turbine features")
    property_rows = [dict(feature.get("properties") or {}) for feature in features]
    keyed_rows, key_metadata = add_source_keys(property_rows, ["Province_Territory", "OBJECTID"])
    for feature, properties in zip(features, keyed_rows):
        feature["properties"] = properties
    payload = {
        "type": "FeatureCollection",
        "features": features,
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4326"}},
    }
    validate_geojson(payload, expected_count=len(features), key_field="source_key")
    payload_bytes = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    raw_bytes = (json.dumps({"service": service, "layers": raw_layers}, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    source_path = DOWNLOADS / "nrcan_canadian_wind_turbine_database_response.json"
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_bytes(raw_bytes)
    manifest = {
        "family": "canada_wind",
        "dataset": package.get("title"),
        "publisher": "Natural Resources Canada",
        "license": OGL_CANADA,
        "license_url": license_url_for(OGL_CANADA),
        "attribution": "Natural Resources Canada, Canadian Wind Turbine Database.",
        "catalog_record": OPEN_CANADA.format(package_id),
        "catalog_modified": package.get("metadata_modified"),
        "catalog_resource_url": service_url,
        "source_url": service_url,
        "source_cache_file": source_path.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(raw_bytes),
        "source_bytes": len(raw_bytes),
        "source_vintage_note": "The catalog entry was modified 2026-04-24 and reports the Wild Rose 2 commissioning date as 2025-09-16.",
        "source_layers": layer_summaries,
        "source_row_count": len(features),
        "record_count": len(features),
        "source_fields": sorted(all_fields),
        "fields": sorted(all_fields | {"source_key"}),
        "key_fields": ["Province_Territory", "OBJECTID"],
        "derived_source_key": key_metadata,
        "registry_import": registry_import("wind_turbine", "Turbine_Identifier"),
        "coordinate_system": "EPSG:4326 requested with outSR=4326; all returned point coordinates were range-checked.",
        "workflow_mapping": "Installed wind-asset reference for Canadian renewable project and site-screen review; source IDs remain within this source and are not developer numbering.",
        "limitations": [
            "Contains installed turbines only; it is not a proposed-project, interconnection-queue, wind-resource, or land-control dataset.",
            "NRCan notes that its turbine numbering is not intended to match developer asset numbering.",
            "Project-level capacity is sourced from public information and can differ from the sum of turbine ratings because of derating and other factors.",
        ],
    }
    return write_asset(OUTPUT / "wind_turbines.geojson", payload_bytes, manifest, force=force)


def eia860m_texas(*, force: bool, refresh: bool) -> dict[str, Any]:
    source_url = "https://www.eia.gov/electricity/data/eia860m/xls/october_generator2026.xlsx"
    source, headers, source_path = cached_source(source_url, "eia860m_october_generator2026.xlsx", refresh=refresh)
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("EIA-860M extraction requires openpyxl; install requirements-data.txt") from exc
    workbook = load_workbook(io.BytesIO(source), read_only=True, data_only=True)
    sheet_status = {
        "Operating": "operating",
        "Planned": "planned",
        "Retired": "retired",
        "Canceled or Postponed": "canceled_or_postponed",
    }
    selected_rows: list[dict[str, Any]] = []
    source_sheets: list[dict[str, Any]] = []
    union_fields: list[str] = []
    source_row_counts: dict[str, int] = {}
    for sheet_name, status in sheet_status.items():
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f"EIA-860M workbook is missing sheet {sheet_name!r}")
        sheet = workbook[sheet_name]
        header_values = next(sheet.iter_rows(min_row=3, max_row=3, values_only=True))
        fields = [str(value).strip() if value is not None else f"source_column_{index + 1}" for index, value in enumerate(header_values)]
        while fields and fields[-1].startswith("source_column_"):
            fields.pop()
        if len(fields) != len(set(fields)):
            raise ValueError(f"EIA-860M sheet {sheet_name!r} has duplicate column headers")
        if "Plant State" not in fields:
            raise ValueError(f"EIA-860M sheet {sheet_name!r} has no Plant State column")
        union_fields.extend(field for field in fields if field not in union_fields)
        state_index = fields.index("Plant State")
        source_rows = 0
        for values in sheet.iter_rows(min_row=4, values_only=True):
            if not any(value is not None for value in values):
                continue
            source_rows += 1
            if state_index >= len(values) or str(values[state_index]).strip().upper() != "TX":
                continue
            row: dict[str, Any] = {}
            for field, value in zip(fields, values):
                if value is None:
                    row[field] = ""
                elif hasattr(value, "isoformat"):
                    row[field] = value.isoformat()
                else:
                    row[field] = str(value).strip()
            row["inventory_status"] = status
            row["data_as_of_month"] = "2026-10"
            row["source_sheet"] = sheet_name
            selected_rows.append(row)
        source_row_counts[sheet_name] = source_rows
        source_sheets.append({"sheet": sheet_name, "status": status, "source_row_count": source_rows})
    workbook.close()
    if not selected_rows:
        raise ValueError("EIA-860M October 2026 contains no Texas generator records")
    key_fields = ["Plant ID", "Generator ID", "inventory_status", "data_as_of_month"]
    keyed_rows, key_metadata = add_source_keys(selected_rows, key_fields)
    output_fields = [*union_fields, "inventory_status", "data_as_of_month", "source_sheet", "source_key"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=output_fields, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(keyed_rows)
    output_bytes = buffer.getvalue().encode("utf-8")
    return write_asset(REFERENCE / "us/eia860m_2026_october_texas_generators.csv", output_bytes, {
        "family": "eia860m",
        "dataset": "Preliminary Monthly Electric Generator Inventory, October 2026",
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. government public-domain data; EIA asks users to cite the agency and source.",
        "license_url": "https://www.eia.gov/about/copyrights_reuse.php",
        "attribution": "U.S. Energy Information Administration, Form EIA-860M, October 2026.",
        "source_url": source_url,
        "source_cache_file": source_path.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(source),
        "source_bytes": len(source),
        "source_last_modified": headers.get("Last-Modified"),
        "source_workbook_sheets": source_sheets,
        "source_row_counts_by_sheet": source_row_counts,
        "source_vintage_note": "EIA page release date 2026-11-24; inventory data are as of October 2026 and may be revised in later monthly releases.",
        "selection": "Rows whose Plant State is TX from Operating, Planned, Retired, and Canceled or Postponed sheets; Puerto Rico sheets are excluded.",
        "scope": "Texas power-generator inventory and preliminary status snapshot, including operational, planned, retired, and canceled/postponed records.",
        "source_fields": union_fields,
        "fields": output_fields,
        "key_fields": key_fields,
        "derived_source_key": key_metadata,
        "registry_import": registry_import("power_generator", "Plant Name"),
        "record_count": len(keyed_rows),
        "workflow_mapping": "Power-asset status reference for project siting, existing supply, proposed capacity, and retirement context; link to annual EIA-860 only through an explicit Plant ID and Generator ID review.",
        "limitations": [
            "EIA describes these monthly capacities as preliminary estimates that may be corrected in later months; they are not capacity commitments.",
            "This extract is Texas-only and includes state/county identifiers; it is not an interconnection queue, transmission study, or wholesale-price dataset.",
            "Plant latitude and longitude are retained as workbook fields; no coordinate reference system is asserted or geometry generated.",
        ],
    }, force=force)


def usgs_wind_scurry_county(*, force: bool, refresh: bool) -> dict[str, Any]:
    api_url = "https://energy.usgs.gov/api/uswtdb/v1/turbines"
    query_pairs = [
        ("t_state", "eq.TX"), ("t_county", "eq.Scurry County"),
        ("order", "case_id.asc"), ("limit", "1000"), ("offset", "0"),
    ]
    query_url = api_url + "?" + urllib.parse.urlencode(query_pairs)
    count_url = api_url + "?" + urllib.parse.urlencode([
        ("t_state", "eq.TX"), ("t_county", "eq.Scurry County"), ("select", "case_id"), ("limit", "1"),
    ])
    count_request = urllib.request.Request(count_url, headers={"User-Agent": USER_AGENT, "Prefer": "count=exact", "Range": "0-0"})
    with urllib.request.urlopen(count_request, timeout=90) as response:
        count_headers = dict(response.headers.items())
        sample = json.loads(response.read())
    content_range = next((value for key, value in count_headers.items() if key.casefold() == "content-range"), "")
    try:
        count = int(content_range.rsplit("/", 1)[1])
    except (IndexError, ValueError):
        raise ValueError(f"USWTDB API did not report an exact count: {content_range!r}") from None
    if count <= 0 or count > 5000 or not sample:
        raise ValueError(f"Scurry County USWTDB count is outside the expected 1..5000 range: {count}")
    records: list[dict[str, Any]] = []
    page_size = 500
    for offset in range(0, count, page_size):
        pairs = [(key, (str(offset) if key == "offset" else str(page_size) if key == "limit" else value)) for key, value in query_pairs]
        page_url = api_url + "?" + urllib.parse.urlencode(pairs)
        page_bytes, _ = request_bytes(page_url)
        page = json.loads(page_bytes)
        if not isinstance(page, list) or not page:
            raise ValueError("USWTDB API returned an empty page before all Scurry County records were fetched")
        records.extend(page)
        if len(records) > count:
            raise ValueError("USWTDB API returned more rows than the exact count")
    if len(records) != count:
        raise ValueError(f"USWTDB API returned {len(records)} records but reported {count}")
    features: list[dict[str, Any]] = []
    for record in records:
        longitude, latitude = record.get("xlong"), record.get("ylat")
        if longitude is None or latitude is None:
            raise ValueError(f"USWTDB case {record.get('case_id')} has no coordinates")
        feature = {
            "type": "Feature",
            "id": record.get("case_id"),
            "geometry": {"type": "Point", "coordinates": [float(longitude), float(latitude)]},
            "properties": record,
        }
        features.append(feature)
    keyed_rows, key_metadata = add_source_keys([feature["properties"] for feature in features], ["case_id"])
    for feature, properties in zip(features, keyed_rows):
        feature["properties"] = properties
    payload = {
        "type": "FeatureCollection",
        "features": features,
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4326"}},
    }
    validate_geojson(payload, expected_count=count, key_field="source_key")
    output_bytes = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    raw_path = DOWNLOADS / "usgs_uswtdb_scurry_county_tx.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(json.dumps(records, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return write_asset(REFERENCE / "usgs/uswtdb_scurry_county_tx.geojson", output_bytes, {
        "family": "us_wind",
        "dataset": "United States Wind Turbine Database v9.1, Texas, Scurry County",
        "publisher": "U.S. Geological Survey, American Clean Power Association, and Lawrence Berkeley National Laboratory",
        "license": "Public domain; USGS requests attribution to the USGS, American Clean Power Association, and LBNL.",
        "license_url": "https://energy.usgs.gov/uswtdb/",
        "attribution": "U.S. Wind Turbine Database, provided by the U.S. Geological Survey, American Clean Power Association, and Lawrence Berkeley National Laboratory via https://energy.usgs.gov/uswtdb.",
        "source_url": api_url,
        "source_query": {"t_state": "TX", "t_county": "Scurry County", "order": "case_id.asc", "coordinate_fields": ["xlong", "ylat"]},
        "source_cache_file": raw_path.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(raw_path.read_bytes()),
        "source_bytes": raw_path.stat().st_size,
        "source_vintage_note": "USWTDB v9.1 release dated 2026-09-28; turbine records are position-verified with an estimated positional tolerance of about 10 m according to USGS documentation.",
        "scope": "Complete API result for Scurry County, Texas, selected by the source's state and county attributes.",
        "record_count": count,
        "source_fields": sorted(records[0].keys()),
        "fields": sorted(set(records[0].keys()) | {"source_key"}),
        "key_fields": ["case_id"],
        "derived_source_key": key_metadata,
        "registry_import": registry_import("wind_turbine", "p_name"),
        "coordinate_system": "USWTDB longitude/latitude points represented as EPSG:4326 GeoJSON; all coordinate ranges were checked.",
        "workflow_mapping": "High-density installed-wind reference for power-site-screen, developer/project research, and county-level asset review.",
        "limitations": [
            "This is a county subset, not a statewide turbine or project inventory.",
            "Turbines are installed assets; the dataset is not a proposed-project or interconnection-queue source.",
            "USWTDB states that the public database is substantially complete but carries no warranty of accuracy or completeness.",
        ],
    }, force=force)


def acquire_all(args: argparse.Namespace) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    selected = set(args.dataset or ["all"])
    if "all" in selected:
        selected = set(FAMILIES)
    unknown = selected - set(FAMILIES)
    if unknown:
        raise ValueError(f"unknown dataset family names: {sorted(unknown)}")

    def want(family: str) -> bool:
        return family in selected

    if want("subsurface"):
        results.append(direct_csv(
            family="subsurface", package_id="9573c76f-3987-4ef7-afda-b7f8a45d96ed", license_title=OGL_CANADA,
            source_url="https://www.cer-rec.gc.ca/open/energy/formation-tops.csv", source_filename="cer_formation_tops.csv",
            output_relpath="cer/formation_tops.csv", publisher="Canada Energy Regulator",
            attribution="Canada Energy Regulator, Formation Tops.",
            scope="Full source CSV of formation tops for non-confidential wells under CER federal jurisdiction on frontier lands and offshore areas.",
            limitations=["Not a complete Canadian, Alberta, or Texas well/formation inventory.", "The source file is an older snapshot; its HTTP Last-Modified header is retained in the manifest."],
            workflow_mapping="Subsurface registry context for frontier well/formation review; not a direct production forecast input.",
            key_fields=["Unique Well Identifier (UWI)", "Formation Code"],
            registry_entity_type="formation_top", registry_name_field="Geological Name",
            force=args.force, refresh=args.refresh,
        ))

    if want("production"):
        results.append(direct_csv(
            family="production", package_id="f83f252c-bb16-439d-8441-5a4157b924fd", license_title=OGL_CANADA,
            source_url="https://www.cer-rec.gc.ca/open/energy/estimated-monthly-production-of-crude-oil-by-province.csv",
            source_filename="cer_estimated_crude_oil_by_province.csv", output_relpath="cer/estimated_crude_oil_by_province.csv",
            publisher="Canada Energy Regulator", attribution="Canada Energy Regulator, Estimated Crude Oil Production by Province.",
            scope="Full monthly estimated crude-oil production table by province, date, unit, and product type.",
            limitations=["CER estimates based on provincial statistics; values are not operator-, lease-, or well-level production.", "Not a price forecast, reserve estimate, or independently audited measurement."],
            workflow_mapping="Supplies provincial actual-series candidates for production-history-backtest after an explicit forecast and source period are selected.",
            key_fields=["Date", "Region", "Type", "Unit"],
            registry_entity_type="production_series_observation", registry_name_field="Region",
            force=args.force, refresh=args.refresh,
        ))
        results.append(direct_csv(
            family="production", package_id="3bb59253-94d9-47e7-893d-5a794496e931", license_title=OGL_CANADA,
            source_url="https://www.cer-rec.gc.ca/open/energy/historical-canadian-provincial-marketable-natural-gas-production.csv",
            source_filename="cer_marketable_natural_gas_by_province.csv", output_relpath="cer/marketable_natural_gas_by_province.csv",
            publisher="Canada Energy Regulator", attribution="Canada Energy Regulator, Historical Canadian Provincial Marketable Natural Gas Production.",
            scope="Monthly marketable natural-gas production series by province, from 2000 to the most current available month per province.",
            limitations=["Province-level derived marketable gas, not well-head/raw gas or asset-level production.", "Provincial source methods and reported units should be checked in the included source data dictionary before cross-province comparison."],
            workflow_mapping="Adds a gas actual-series candidate for production-history-backtest; the workflow still requires user-supplied forecast bounds.",
            key_fields=["Date", "Province"],
            registry_entity_type="production_series_observation", registry_name_field="Province",
            force=args.force, refresh=args.refresh,
        ))

    if want("midstream"):
        for label, package_id, url, filename, outpath in [
            ("Trans Mountain", "dc343c43-a592-4a27-8ee7-c77df56afb34", "https://www.cer-rec.gc.ca/open/energy/throughput-capacity/trans-mountain-throughput-and-capacity.csv", "cer_trans_mountain_throughput.csv", "cer/trans_mountain_throughput_and_capacity.csv"),
            ("Enbridge Canadian Mainline", "dc343c43-a592-4a27-8ee7-c77df56afb34", "https://www.cer-rec.gc.ca/open/energy/throughput-capacity/enbridge-mainline-throughput-and-capacity.csv", "cer_enbridge_mainline_throughput.csv", "cer/enbridge_mainline_throughput_and_capacity.csv"),
        ]:
            results.append(direct_csv(
                family="midstream", package_id=package_id, license_title=OGL_CANADA, source_url=url,
                source_filename=filename, output_relpath=outpath, publisher="Canada Energy Regulator",
                attribution=f"Canada Energy Regulator, Pipeline Throughput and Capacity Data, {label}.",
                scope=f"Full published monthly throughput and reported capacity data for the CER-regulated {label} system.",
                limitations=["Key-point volumes and capacities use the source unit 1000 m3/d; directions, products, and reporting schemas differ between systems.", "Not a live nomination, tariff, pipeline topology, contract capacity, or parcel-level service guarantee."],
                workflow_mapping="System-level reference for midstream-netback scenarios after converting to a consistent unit and selecting a matching product/key point; user costs and contract terms remain external inputs.",
                key_fields=["Date", "Pipeline", "Key Point", "Direction Of Flow", "Product"],
                registry_entity_type="pipeline_flow_observation", registry_name_field="Pipeline",
                force=args.force, refresh=args.refresh,
            ))
        results.append(direct_csv(
            family="midstream", package_id="16282d1a-383f-4b9e-b703-a3ee21e59dc5", license_title=OGL_CANADA,
            source_url="https://www.cer-rec.gc.ca/open/energy/pipeline-attributes.csv", source_filename="cer_pipeline_attributes.csv",
            output_relpath="cer/pipeline_attributes.csv", publisher="Canada Energy Regulator",
            attribution="Canada Energy Regulator, Major Canadian Oil and Natural Gas Pipelines: Key Attributes.",
            scope="Full source table of major CER-regulated pipeline system attributes, commodities, locations and links.",
            limitations=["System summaries do not provide parcel-level access or contract/tariff terms.", "Use together with the source-specific throughput dictionary; do not infer pipeline topology from this table."],
            workflow_mapping="Pipeline context lookup for midstream-netback inputs and source references.",
            key_fields=["Pipeline name"], registry_entity_type="pipeline", registry_name_field="Pipeline name",
            force=args.force, refresh=args.refresh,
        ))

    if want("power_capacity"):
        results.append(statcan_capacity(force=args.force, refresh=args.refresh))

    if want("bc_tenure"):
        results.extend(bc_tenure(force=args.force, refresh=args.refresh))

    if want("bc_applications"):
        results.append(bc_well_applications(force=args.force, refresh=args.refresh))

    if want("bc_dormant_wells"):
        results.append(bc_dormant_wells(force=args.force, refresh=args.refresh))

    if want("bc_pipeline_segments"):
        results.append(bc_pipeline_segments(force=args.force, refresh=args.refresh))

    if want("ontario_wells"):
        results.append(arcgis_sample(
            family="ontario_wells", package_id="235fcd04-6632-4cce-a403-556089cc4276",
            license_title="Open Government Licence - Ontario",
            layer_url="https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/LIO_Open08/MapServer/22",
            catalog_resource_url="https://ws.lioservices.lrc.gov.on.ca/arcgis2/rest/services/LIO_OPEN_DATA/LIO_Open08/MapServer/22",
            output_relpath="ontario/petroleum_wells_sarnia_sample.geojson", publisher="Government of Ontario",
            attribution="Contains information licensed under the Open Government Licence - Ontario.",
            bbox=[-82.15, 42.75, -82.05, 42.85], key_field="WELL_ID",
            registry_entity_type="petroleum_well", registry_name_field=None,
            workflow_mapping="Bounded real-well registry sample for location and operator/source-reference review; not Texas data and not a production ledger.",
            limitations=["Spatial sample near the Petrolia/Sarnia oil-producing area only; the complete Ontario layer is larger.", "The source includes drilled petroleum, gas, salt, and underground-storage wells; well type/status fields must be interpreted from the source guide.", "Do not infer production, permit approval, or current operation from a well location row."],
            force=args.force, refresh=args.refresh,
        ))

    if want("alberta_agreements"):
        results.append(arcgis_sample(
            family="alberta_agreements", package_id="0cd8aae3-f499-4227-90bb-a26fe377ea88",
            license_title="Open Government Licence - Alberta",
            layer_url="https://geospatial.alberta.ca/titan/rest/services/energy/mineral_agreement/MapServer/8",
            catalog_resource_url=None,
            output_relpath="alberta/petroleum_natural_gas_agreements_fox_creek_sample.geojson",
            publisher="Alberta Energy and Minerals, Government of Alberta",
            attribution="Contains information licensed under the Open Government Licence - Alberta.",
            bbox=[-116.66, 54.32, -116.42, 54.50], key_field="OBJECTID",
            registry_entity_type="petroleum_agreement_feature", registry_name_field="BusinessKey",
            workflow_mapping="Bounded Crown agreement geometry and status context for land-portfolio-screen follow-up; BusinessKey can group related geometries but is not unique within this sample.",
            limitations=["Fox Creek-area bounding-box sample only, not the provincial agreement inventory.", "The layer includes applications and different agreement types; geometry and status are not a title opinion or surface-rights record.", "BusinessKey repeats across multiple geometry features; OBJECTID is the snapshot-unique feature key."],
            force=args.force, refresh=args.refresh,
        ))

    if want("nrcan_fields"):
        results.append(arcgis_sample(
            family="nrcan_fields", package_id="000183ed-8864-42f0-ae43-c4313a860720",
            license_title=OGL_CANADA,
            layer_url="https://maps-cartes.services.geo.ca/server_serveur/rest/services/NRCan/900A_and_top_100_en/MapServer/13",
            catalog_resource_url="https://maps-cartes.services.geo.ca/server_serveur/rest/services/NRCan/900A_and_top_100_en/MapServer/1",
            output_relpath="nrcan_900a_oil_gas_field_locations.geojson",
            publisher="Natural Resources Canada",
            attribution="Natural Resources Canada, Principal Mineral Areas, Producing Mines, and Oil and Gas Fields (900A).",
            bbox=[-141.0, 41.0, -52.0, 84.0], key_field="OBJECTID",
            registry_entity_type="oil_gas_field", registry_name_field="operation_en",
            workflow_mapping="National reference locations for named oil and gas field operations in hydrocarbon prospect screening and energy asset research.",
            limitations=[
                "This is 275 point locations for significant oil and gas field operations, not field boundaries, well inventories, permits, reserves, or ownership records.",
                "The source is updated annually; confirm operation status and production through the cited provincial or federal source before making a decision.",
            ],
            force=args.force, refresh=args.refresh,
        ))

    if want("canada_wind"):
        results.append(canada_wind_turbines(force=args.force, refresh=args.refresh))

    if want("alberta_oil_production"):
        results.append(direct_csv(
            family="alberta_oil_production", package_id="12f0f376-4289-4d4e-b30a-f48a91927128",
            license_title="Open Government Licence - Alberta",
            source_url="https://regionaldashboard.alberta.ca/export/opendata/Oil%20Production/csvs",
            source_filename="alberta_oil_production_by_municipality.csv",
            output_relpath="alberta/oil_production_by_municipality.csv",
            publisher="Government of Alberta",
            attribution="Government of Alberta, Oil production by municipality.",
            scope="Full annual table of conventional and non-conventional oil production by Alberta municipal district.",
            limitations=[
                "Municipal annual aggregates, not well-, lease-, or operator-level production.",
                "The portal record reports temporal coverage through 2021 while the linked current CSV includes later periods; use the extracted Period range as the data vintage and check source metadata before refresh.",
            ],
            workflow_mapping="Regional activity context for production-history backtests, area screening, and supply scenarios; not a well-level forecast target.",
            key_fields=["CSDUID", "Period", "IndicatorSummaryDescription", "UnitOfMeasure"],
            registry_entity_type="municipal_oil_production_observation", registry_name_field="CSD",
            force=args.force, refresh=args.refresh,
        ))

    if want("ontario_renewables"):
        results.append(direct_csv(
            family="ontario_renewables", package_id="9d3cf9bc-4aad-4177-9698-95f79349b551",
            license_title="Open Government Licence - Ontario",
            source_url="https://files.ontario.ca/moe_mapping/downloads/4Other/REA/Renewable_Energy_Projects_2025_EN.csv",
            source_filename="ontario_renewable_energy_projects_2025_en.csv",
            output_relpath="ontario/renewable_energy_projects_2025.csv",
            publisher="Government of Ontario",
            attribution="Contains information licensed under the Open Government Licence - Ontario; Renewable Energy Approval Projects, English 2025 extract.",
            scope="The 2025 English project table of Ontario Renewable Energy Approval projects, including project type, approval identifiers, location, region and application status.",
            limitations=[
                "The supplied CSV is a 2025 snapshot, not a live application tracker or complete project-interconnection queue.",
                "Proponent name and website fields are excluded from the tracked extract because the Ontario licence excludes personal and third-party information.",
                "Location is published as a municipality or county description; this file contains no project coordinates or parcel boundaries.",
            ],
            workflow_mapping="Permit and approved-project context for renewable project siting, development pipeline review, and source-cited project comparison.",
            key_fields=["MOE approval number"],
            registry_entity_type="renewable_energy_approval_project", registry_name_field="Project name",
            included_fields=[
                "Project name", "Project description", "Project type", "MOE approval number",
                "Project approval type", "Location", "MOE region", "Application status", "EBR number",
            ],
            force=args.force, refresh=args.refresh,
        ))

    if want("us_wind"):
        results.append(usgs_wind_scurry_county(force=args.force, refresh=args.refresh))

    if want("eia860m"):
        results.append(eia860m_texas(force=args.force, refresh=args.refresh))

    return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", action="append", choices=["all", *FAMILIES], help="family to acquire; repeat to select more than one (default: all)")
    parser.add_argument("--force", action="store_true", help="replace tracked outputs and sidecar manifests")
    parser.add_argument("--refresh", action="store_true", help="redownload cached source files and refresh public service snapshots")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        results = acquire_all(args)
        tracked_bytes = sum(path.stat().st_size for path in REFERENCE.rglob("*") if path.is_file() and "downloads" not in path.parts)
        if tracked_bytes > MAX_TRACKED_BYTES:
            raise ValueError(f"reference data exceeded the {MAX_TRACKED_BYTES}-byte tracked-data cap: {tracked_bytes}")
    except Exception as exc:
        print(f"open-energy reference acquisition failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({
        "families": {family: FAMILIES[family] for family in sorted({result["family"] for result in results})},
        "artifact_count": len(results),
        "record_counts": {result["output_file"]: result.get("record_count") for result in results},
        "tracked_reference_bytes_including_manifests": sum(path.stat().st_size for path in REFERENCE.rglob("*") if path.is_file() and "downloads" not in path.parts),
        "outputs": [{"file": result["output_file"], "sha256": result["output_sha256"], "bytes": result["output_bytes"]} for result in results],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
