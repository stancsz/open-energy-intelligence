"""Acquire and normalize EIA South Central weekly working-gas series.

Official XLS files and derived artifacts remain under the ignored
data/reference/downloads/ cache. Workbook Sourcekey values are kept separately
from the weekly-history URL codes, which have a trailing ``W``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import xlrd


ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "data" / "reference" / "downloads"
SOURCE_PAGE = "https://www.eia.gov/dnav/ng/ng_stor_wkly_s1_w.htm"
REUSE_PAGE = "https://www.eia.gov/about/copyrights_reuse.php"
MAX_SOURCE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_OUTPUT_BYTES = 10 * 1024 * 1024
DATASET_NAME = "EIA South Central weekly natural-gas working-gas inventory, total, salt and nonsalt"
PUBLISHER = "U.S. Energy Information Administration"
LICENSE = "U.S. public domain; EIA reuse policy requires source/date acknowledgement and excludes protected third-party material and marks"
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA weekly storage extraction)"

SERIES: dict[str, dict[str, str]] = {
    "NW2_EPG0_SWO_R33_BCF": {
        "page_code": "NW2_EPG0_SWO_R33_BCFW",
        "component": "total",
        "title": "Weekly South Central  Region Natural Gas Working Underground Storage (Billion Cubic Feet)",
        "label": "South Central total working gas",
    },
    "NW2_EPG0_SSO_R33_BCF": {
        "page_code": "NW2_EPG0_SSO_R33_BCFW",
        "component": "salt",
        "title": "Weekly Salt South Central Region Natural Gas Working Underground Storage (Billion Cubic Feet)",
        "label": "South Central salt working gas",
    },
    "NW2_EPG0_SNO_R33_BCF": {
        "page_code": "NW2_EPG0_SNO_R33_BCFW",
        "component": "nonsalt",
        "title": "Weekly Nonsalt South Central Region Natural Gas Working Underground Storage (Billion Cubic Feet)",
        "label": "South Central nonsalt working gas",
    },
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def history_url(page_code: str) -> str:
    return f"https://www.eia.gov/dnav/ng/hist/{page_code.casefold()}.htm"


def workbook_url(page_code: str) -> str:
    return f"https://www.eia.gov/dnav/ng/hist_xls/{page_code.casefold()}.xls"


def retrieve(url: str, path: Path, *, refresh: bool) -> dict[str, Any]:
    if path.is_file() and not refresh:
        data = path.read_bytes()
        if not data or len(data) > MAX_SOURCE_BYTES:
            raise ValueError(f"cached source size violates the 5 MiB limit: {path.name}")
        return {
            "url": url,
            "file": path.name,
            "bytes": len(data),
            "sha256": sha256(data),
            "retrieval": "reused cached official source artifact",
        }

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            content_type = response.headers.get("Content-Type", "")
            data = response.read(MAX_SOURCE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        detail = exc.read(2_000).decode("utf-8", errors="replace")
        raise RuntimeError(f"EIA workbook request returned HTTP {exc.code}: {detail}") from None
    if not data or len(data) > MAX_SOURCE_BYTES:
        raise ValueError(f"downloaded source size violates the 5 MiB limit: {url}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_bytes(data)
    os.replace(temporary, path)
    return {
        "url": url,
        "file": path.name,
        "bytes": len(data),
        "sha256": sha256(data),
        "content_type": content_type,
        "retrieval": "downloaded from official EIA XLS history",
    }


def parse_release_metadata(contents: xlrd.sheet.Sheet) -> dict[str, str]:
    metadata: dict[str, str] = {}
    for row_number in range(contents.nrows):
        values = [str(contents.cell_value(row_number, col)).strip() for col in range(contents.ncols)]
        for col, value in enumerate(values):
            if value in {"Release Date:", "Next Release Date:", "Excel File Name:", "Available from Web Page:", "Source:"}:
                right = next((item for item in values[col + 1:] if item), "")
                key = value.rstrip(":").lower().replace(" ", "_")
                metadata[key] = right
    if contents.nrows < 7 or contents.cell_value(5, 5) != "Latest Data for":
        raise ValueError("EIA Contents sheet lacks its Latest Data for heading")
    latest_data = str(contents.cell_value(6, 5)).strip()
    if not latest_data:
        raise ValueError("EIA workbook has no Latest Data for release stamp")
    datetime.strptime(latest_data, "%m/%d/%Y")
    metadata["latest_data_for"] = latest_data
    if not metadata.get("release_date"):
        raise ValueError("EIA workbook has no release date")
    datetime.strptime(metadata["release_date"], "%m/%d/%Y")
    return metadata


def excel_col(number: int) -> str:
    """Return a one-based Excel column label."""
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def csv_bytes(rows: list[dict[str, str]], fields: tuple[str, ...]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(rows)
    data = buffer.getvalue().encode("utf-8")
    if len(data) > MAX_TOTAL_OUTPUT_BYTES:
        raise ValueError(f"derived CSV exceeds the {MAX_TOTAL_OUTPUT_BYTES}-byte cap")
    return data


def write_artifact(path: Path, data: bytes, *, force: bool) -> None:
    if path.exists() and not force:
        raise FileExistsError(f"refusing to overwrite {path.name}; rerun with --force")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def parse_workbook(
    source_path: Path,
    source: dict[str, Any],
    series_id: str,
    spec: dict[str, str],
    retrieved_at: str,
) -> tuple[list[dict[str, str]], list[dict[str, str]], dict[str, Any]]:
    workbook = xlrd.open_workbook(str(source_path), on_demand=True)
    if "Contents" not in workbook.sheet_names() or "Data 1" not in workbook.sheet_names():
        raise ValueError(f"{source_path.name} is missing the expected Contents/Data 1 sheets")
    contents = workbook.sheet_by_name("Contents")
    sheet = workbook.sheet_by_name("Data 1")
    metadata = parse_release_metadata(contents)
    expected_page = history_url(spec["page_code"])
    advertised_page = metadata.get("available_from_web_page", "").replace("http://", "https://", 1)

    if sheet.ncols != 2 or sheet.nrows < 4:
        raise ValueError(f"unexpected EIA Data 1 dimensions in {source_path.name}: {sheet.nrows}x{sheet.ncols}")
    if sheet.cell_value(1, 0) != "Sourcekey" or sheet.cell_value(1, 1) != series_id:
        raise ValueError(f"EIA workbook Sourcekey mismatch for {series_id}: {sheet.cell_value(1, 1)!r}")
    if sheet.cell_value(2, 0) != "Date" or sheet.cell_value(2, 1) != spec["title"]:
        raise ValueError(f"EIA workbook title mismatch for {series_id}: {sheet.cell_value(2, 1)!r}")
    if metadata.get("excel_file_name", "").casefold() != source_path.name.casefold():
        raise ValueError(f"EIA workbook filename metadata mismatch: {metadata.get('excel_file_name')!r}")
    if advertised_page.rstrip("/").casefold() != expected_page.rstrip("/").casefold():
        raise ValueError(f"EIA workbook page metadata mismatch: {advertised_page!r} != {expected_page!r}")
    latest_data_date = datetime.strptime(metadata["latest_data_for"], "%m/%d/%Y").date()
    release_date = datetime.strptime(metadata["release_date"], "%m/%d/%Y").date()

    observations: list[dict[str, str]] = []
    blank_values: list[dict[str, str]] = []
    source_dates: list[date] = []
    all_dates: set[date] = set()
    empty_rows = 0
    source_row_count = 0
    for row_index in range(3, sheet.nrows):
        raw_date = sheet.cell_value(row_index, 0)
        raw_value = sheet.cell_value(row_index, 1)
        excel_row = row_index + 1
        if raw_date in ("", None):
            if raw_value not in ("", None):
                raise ValueError(f"EIA {series_id} row {excel_row} has a value without a date")
            empty_rows += 1
            continue
        if not isinstance(raw_date, (int, float)):
            raise ValueError(f"EIA {series_id} row {excel_row} date is not an Excel serial: {raw_date!r}")
        observed_date = xlrd.xldate_as_datetime(raw_date, workbook.datemode).date()
        if observed_date in all_dates:
            raise ValueError(f"EIA {series_id} has duplicate report date {observed_date}")
        all_dates.add(observed_date)
        source_dates.append(observed_date)
        source_row_count += 1
        cell_range = f"Data 1!{excel_col(1)}{excel_row}:{excel_col(2)}{excel_row}"
        if raw_value in ("", None):
            blank_values.append({
                "series_id": series_id,
                "series_page_code": spec["page_code"],
                "series_component": spec["component"],
                "period": observed_date.isoformat(),
                "value_units": "Bcf",
                "source_file": source_path.name,
                "source_row_number": str(excel_row),
                "source_cell_reference": cell_range,
                "reason": "dated source row has a blank value; not imputed",
            })
            continue
        if not isinstance(raw_value, (int, float)):
            raise ValueError(f"EIA {series_id} row {excel_row} value is not numeric or blank: {raw_value!r}")
        value = format(Decimal(str(raw_value)), "f")
        observations.append({
            "source_key": f"EIA:{series_id}:{observed_date.isoformat()}",
            "entity_type": "energy_market_observation",
            "series_id": series_id,
            "series_page_code": spec["page_code"],
            "series_component": spec["component"],
            "series_name": spec["label"],
            "source_series_title": spec["title"],
            "region": "EIA South Central natural gas storage region",
            "frequency": "weekly",
            "period": observed_date.isoformat(),
            "value": value,
            "value_units": "Bcf",
            "source_release_date": release_date.isoformat(),
            "latest_data_for": latest_data_date.isoformat(),
            "retrieved_at_utc": retrieved_at,
            "source_page_url": expected_page,
            "source_file": source_path.name,
            "source_file_sha256": source["sha256"],
            "source_sheet": "Data 1",
            "source_row_number": str(excel_row),
            "source_cell_reference": cell_range,
            "source_date_excel_serial": format(Decimal(str(raw_date)), "f"),
            "source_value_numeric": value,
                "published_attribution": (
                    f"Source: U.S. Energy Information Administration "
                    f"({release_date.strftime('%b. ')}{release_date.day}{release_date.strftime(', %Y')})."
                ),
        })

    if not observations:
        raise ValueError(f"EIA {series_id} workbook contains no numeric observations")
    if source_dates != sorted(source_dates):
        raise ValueError(f"EIA {series_id} source dates are not in ascending order")
    if source_dates[-1] != latest_data_date:
        raise ValueError(f"EIA {series_id} last source date {source_dates[-1]} does not match latest-data stamp {latest_data_date}")

    gaps: list[dict[str, str]] = []
    for previous, current in zip(source_dates, source_dates[1:]):
        delta = (current - previous).days
        if delta > 7:
            missing_week = previous + timedelta(days=7)
            while missing_week < current:
                gaps.append({
                    "series_id": series_id,
                    "series_page_code": spec["page_code"],
                    "previous_source_period": previous.isoformat(),
                    "next_source_period": current.isoformat(),
                    "unobserved_expected_period": missing_week.isoformat(),
                    "gap_days": str(delta),
                    "reason": "source report date is absent from an otherwise observed weekly interval; no value synthesized",
                })
                missing_week += timedelta(days=7)

    source_info = {
        "series_id": series_id,
        "series_page_code": spec["page_code"],
        "component": spec["component"],
        "label": spec["label"],
        "source_title": spec["title"],
        "source_url": source["url"],
        "history_page_url": expected_page,
        "workbook_sourcekey": sheet.cell_value(1, 1),
        "source_rows_with_dates": source_row_count,
        "numeric_output_rows": len(observations),
        "blank_value_rows": len(blank_values),
        "empty_excel_rows": empty_rows,
        "unobserved_interval_count": len(gaps),
        "first_period": source_dates[0].isoformat(),
        "last_period": source_dates[-1].isoformat(),
        "latest_data_for": latest_data_date.isoformat(),
        "release_date": release_date.isoformat(),
        "next_release_date": datetime.strptime(metadata["next_release_date"], "%m/%d/%Y").date().isoformat(),
        "value_units": "Bcf",
        "workbook_rows": sheet.nrows,
        "workbook_columns": sheet.ncols,
        "workbook_metadata": metadata,
        "source_file": source_path.name,
        "source_bytes": source["bytes"],
        "source_sha256": source["sha256"],
    }
    return observations, blank_values, {"series": source_info, "gaps": gaps}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="redownload official sources over cached workbooks")
    parser.add_argument("--force", action="store_true", help="replace existing generated CSVs and manifest")
    args = parser.parse_args()

    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    source_files: list[dict[str, Any]] = []
    all_observations: list[dict[str, str]] = []
    all_blanks: list[dict[str, str]] = []
    all_gaps: list[dict[str, str]] = []
    series_results: list[dict[str, Any]] = []

    for series_id, spec in SERIES.items():
        url = workbook_url(spec["page_code"])
        path = DOWNLOADS / f"{spec['page_code'].casefold()}.xls"
        source = retrieve(url, path, refresh=args.refresh)
        if source["bytes"] > MAX_SOURCE_BYTES:
            raise ValueError(f"source exceeds limit: {path.name}")
        source_files.append(source)
        rows, blanks, details = parse_workbook(path, source, series_id, spec, retrieved_at)
        all_observations.extend(rows)
        all_blanks.extend(blanks)
        all_gaps.extend(details["gaps"])
        series_results.append(details["series"])

    observation_fields = tuple(all_observations[0])
    blank_fields = (
        "series_id", "series_page_code", "series_component", "period", "value_units",
        "source_file", "source_row_number", "source_cell_reference", "reason",
    )
    gap_fields = (
        "series_id", "series_page_code", "previous_source_period", "next_source_period",
        "unobserved_expected_period", "gap_days", "reason",
    )
    output_path = DOWNLOADS / "eia_south_central_weekly_working_gas.csv"
    blanks_path = DOWNLOADS / "eia_south_central_weekly_working_gas_blank_values.csv"
    gaps_path = DOWNLOADS / "eia_south_central_weekly_working_gas_unobserved_intervals.csv"
    manifest_path = DOWNLOADS / "eia_south_central_weekly_working_gas.manifest.json"
    if args.refresh and not args.force and any(path.exists() for path in (output_path, blanks_path, gaps_path, manifest_path)):
        raise FileExistsError("generated EIA storage artifacts already exist; refresh sources with --force to keep the snapshot consistent")
    output_bytes = csv_bytes(all_observations, observation_fields)
    blanks_bytes = csv_bytes(all_blanks, blank_fields)
    gaps_bytes = csv_bytes(all_gaps, gap_fields)
    output_hash = sha256(output_bytes)
    blank_hash = sha256(blanks_bytes)
    gap_hash = sha256(gaps_bytes)
    aggregate_output_bytes = len(output_bytes) + len(blanks_bytes) + len(gaps_bytes)
    if aggregate_output_bytes > MAX_TOTAL_OUTPUT_BYTES:
        raise ValueError(f"total derived CSV bytes exceed {MAX_TOTAL_OUTPUT_BYTES}")

    manifest: dict[str, Any] = {
        "dataset": DATASET_NAME,
        "registry_name": "EIA South Central weekly working-gas inventory — total, salt and nonsalt",
        "publisher": PUBLISHER,
        "license": LICENSE,
        "reuse_policy_url": REUSE_PAGE,
        "attribution": "Source: U.S. Energy Information Administration; include the source publication/release date. EIA logos and protected third-party material are excluded.",
        "source_page": SOURCE_PAGE,
        "source_files": source_files,
        "series": series_results,
        "source_series_count": len(SERIES),
        "retrieved_at_utc": retrieved_at,
        "geography": "EIA South Central natural gas storage region, as published; no state or facility inference.",
        "frequency": "weekly",
        "value_units": "Bcf",
        "missingness": "Dated blank values are listed in a separate ledger. No values or periods were imputed.",
        "limitations": [
            "These are sample-based regional estimates of working gas, not field-level or facility-level inventories.",
            "EIA notes that changes in reported levels reflect all events affecting working gas, including injection, withdrawal and reclassification.",
            "This extract does not include EIA sampling-variability measures; levels and changes must not be presented as precise asset facts.",
            "Do not sum the total with its salt and nonsalt components or infer facility capacity, deliverability, flows, value or forecasts.",
        ],
        "source_row_count": sum(int(row["source_rows_with_dates"]) for row in series_results),
        "record_count": len(all_observations),
        "blank_value_count": len(all_blanks),
        "unobserved_interval_count": len(all_gaps),
        "output_file": output_path.relative_to(ROOT / "data" / "reference").as_posix(),
        "output_bytes": len(output_bytes),
        "output_sha256": output_hash,
        "blank_values_file": blanks_path.name,
        "blank_values_bytes": len(blanks_bytes),
        "blank_values_sha256": blank_hash,
        "unobserved_intervals_file": gaps_path.name,
        "unobserved_intervals_bytes": len(gaps_bytes),
        "unobserved_intervals_sha256": gap_hash,
        "total_derived_csv_bytes": aggregate_output_bytes,
        "registry_import": {
            "entity_type": "energy_market_observation",
            "source_key_field": "source_key",
            "name_field": "series_name",
        },
        "source_key_contract": "EIA:<exact workbook Sourcekey>:<published weekly report date>",
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if len(manifest_bytes) + aggregate_output_bytes > MAX_TOTAL_OUTPUT_BYTES:
        raise ValueError("derived output plus manifest exceeds the 10 MiB budget")

    write_artifact(output_path, output_bytes, force=args.force)
    write_artifact(blanks_path, blanks_bytes, force=args.force)
    write_artifact(gaps_path, gaps_bytes, force=args.force)
    write_artifact(manifest_path, manifest_bytes, force=args.force)

    print(f"retrieved_at_utc={retrieved_at}")
    print(f"dataset={DATASET_NAME}")
    print(f"output={output_path.relative_to(ROOT).as_posix()} rows={len(all_observations)} bytes={len(output_bytes)} sha256={output_hash}")
    print(f"blank_values={len(all_blanks)} sha256={blank_hash}; unobserved_intervals={len(all_gaps)} sha256={gap_hash}")
    for item in series_results:
        print(
            f"series_id={item['series_id']} page_code={item['series_page_code']} "
            f"rows={item['numeric_output_rows']} source_dated_rows={item['source_rows_with_dates']} "
            f"blank_values={item['blank_value_rows']} first={item['first_period']} last={item['last_period']} "
            f"unit={item['value_units']} first_value_cell=Data 1!A4:B4"
        )
        print(
            f"source_file={item['source_file']} bytes={item['source_bytes']} sha256={item['source_sha256']} "
            f"release={item['release_date']} latest_data_for={item['latest_data_for']}"
        )
    print(f"manifest={manifest_path.relative_to(ROOT).as_posix()} bytes={len(manifest_bytes)} sha256={sha256(manifest_bytes)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
