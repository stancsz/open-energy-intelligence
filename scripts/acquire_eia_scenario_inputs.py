"""Acquire and extract official EIA scenario-input data.

The cache retains the official 2025 EIA-930 six-month CSVs, the EIA file-list
metadata, and the daily WTI/Henry Hub workbooks. Generated CSVs and manifests
stay under the ignored data/reference/downloads/ directory.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import xlrd


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
SOURCE_PAGE = "https://www.eia.gov/electricity/930-content/about.html"
SIX_MONTH_META_URL = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_File_List_Meta.csv"
EIA_REUSE_URL = "https://www.eia.gov/about/copyrights_reuse.php"
SIX_MONTH_ROOT = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles"
MAX_SOURCE_FILE_BYTES = 60 * 1024 * 1024
MAX_OUTPUT_BYTES = 100 * 1024 * 1024
YEAR = 2025
BA = "ERCO"
SERIES = {
    "DF": ("Demand Forecast (MW)", "ERCOT balancing-authority day-ahead demand forecast"),
    "NG": ("Net Generation (MW)", "ERCOT balancing-authority net generation"),
    "TI": ("Total Interchange (MW)", "ERCOT balancing-authority total interchange"),
}
BALANCE_FILES = (
    "EIA930_BALANCE_2025_Jan_Jun.csv",
    "EIA930_BALANCE_2025_Jul_Dec.csv",
)
PRICE_SPECS = {
    "RWTC": {
        "source_file": "RWTCd.xls",
        "url": "https://www.eia.gov/dnav/pet/hist_xls/RWTCd.xls",
        "output_file": "eia_wti_cushing_daily.csv",
        "dataset": "EIA Cushing, Oklahoma WTI spot price FOB, daily published history",
        "title": "Cushing, OK WTI Spot Price FOB (Dollars per Barrel)",
        "unit": "$/BBL",
    },
    "RNGWHHD": {
        "source_file": "RNGWHHDd.xls",
        "url": "https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls",
        "output_file": "eia_henry_hub_daily.csv",
        "dataset": "EIA Henry Hub natural gas spot price, daily published history",
        "title": "Henry Hub Natural Gas Spot Price (Dollars per Million Btu)",
        "unit": "$/MMBtu",
    },
}
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA scenario input extraction)"


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def retrieve(url: str, path: Path, *, refresh: bool, max_bytes: int) -> dict[str, Any]:
    if path.is_file() and not refresh:
        content_bytes = path.stat().st_size
        if content_bytes <= 0 or content_bytes > max_bytes:
            raise ValueError(f"cached source size is invalid for {path.name}: {content_bytes}")
        return {
            "url": url,
            "file": path.name,
            "bytes": content_bytes,
            "sha256": sha256_file(path),
            "retrieval": "reused cached official source artifact",
        }

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            content_type = response.headers.get("Content-Type", "")
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(path.suffix + ".part")
            digest = hashlib.sha256()
            total = 0
            try:
                with temporary.open("wb") as output:
                    while chunk := response.read(1024 * 1024):
                        total += len(chunk)
                        if total > max_bytes:
                            raise ValueError(f"source exceeds {max_bytes}-byte cap: {url}")
                        digest.update(chunk)
                        output.write(chunk)
                if total == 0:
                    raise ValueError(f"official source returned an empty file: {url}")
                os.replace(temporary, path)
            except Exception:
                temporary.unlink(missing_ok=True)
                raise
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise RuntimeError(f"EIA source returned HTTP {exc.code}: {detail}") from None

    return {
        "url": url,
        "file": path.name,
        "bytes": total,
        "sha256": digest.hexdigest(),
        "content_type": content_type,
        "retrieval": "downloaded official EIA source artifact",
    }


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> bytes:
    import io

    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(rows)
    content = buffer.getvalue().encode("utf-8")
    if len(content) > MAX_OUTPUT_BYTES:
        raise ValueError(f"derived output exceeds Registry's {MAX_OUTPUT_BYTES}-byte file limit: {path.name}")
    return content


def write_artifact(path: Path, content: bytes, *, force: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        raise FileExistsError(f"refusing to overwrite {path}; pass --force to replace generated outputs")
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_bytes(content)
    os.replace(temporary, path)


def write_json(path: Path, payload: dict[str, Any], *, force: bool) -> bytes:
    content = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_artifact(path, content, force=force)
    return content


def parse_meta(meta_path: Path) -> tuple[list[dict[str, str]], bytes]:
    content = meta_path.read_bytes()
    with meta_path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "FILENAME" not in reader.fieldnames or "YEAR" not in reader.fieldnames:
            raise ValueError("EIA six-month file metadata is missing required headers")
        rows = list(reader)
    selected = [
        row for row in rows
        if row.get("YEAR") == str(YEAR)
        and row.get("DESCRIPTION", "").strip().casefold() == "balance"
        and row.get("CONTENT_FILENAME") in BALANCE_FILES
    ]
    if {row["CONTENT_FILENAME"] for row in selected} != set(BALANCE_FILES):
        raise ValueError("EIA official file list does not identify both expected 2025 balance CSVs")
    return selected, content


def excel_release_metadata(sheet: xlrd.sheet.Sheet) -> dict[str, str]:
    found: dict[str, str] = {}
    for row in range(sheet.nrows):
        values = [str(sheet.cell_value(row, col)).strip() for col in range(sheet.ncols)]
        for index, label in enumerate(values[:-1]):
            if label in {"Latest Data for", "Release Date:", "Next Release Date:"}:
                found[label.rstrip(":")] = values[index + 1]
    return found


def extract_daily_price(series_id: str, spec: dict[str, str], source: dict[str, Any], retrieved_at: str, *, force: bool) -> dict[str, Any]:
    workbook_path = DOWNLOADS / spec["source_file"]
    workbook = xlrd.open_workbook(str(workbook_path), on_demand=True)
    if "Data 1" not in workbook.sheet_names():
        raise ValueError(f"EIA {series_id} workbook is missing Data 1 sheet")
    sheet = workbook.sheet_by_name("Data 1")
    if sheet.cell_value(1, 0) != "Sourcekey" or sheet.cell_value(1, 1) != series_id:
        raise ValueError(f"unexpected EIA workbook series ID for {series_id}")
    if sheet.cell_value(2, 0) != "Date" or sheet.cell_value(2, 1) != spec["title"]:
        raise ValueError(f"unexpected EIA workbook data headings for {series_id}: {sheet.cell_value(2, 1)!r}")

    values_by_date: dict[date, Decimal] = {}
    workbook_rows = 0
    blank_value_dates: list[date] = []
    blank_date_rows = 0
    raw_row_dates: set[date] = set()
    for row_number in range(3, sheet.nrows):
        serial = sheet.cell_value(row_number, 0)
        raw_value = sheet.cell_value(row_number, 1)
        if serial in ("", None):
            if raw_value not in ("", None):
                raise ValueError(f"EIA {series_id} workbook has a value without a date at row {row_number + 1}")
            blank_date_rows += 1
            continue
        observed_date = xlrd.xldate_as_datetime(serial, workbook.datemode).date()
        workbook_rows += 1
        if observed_date in raw_row_dates:
            raise ValueError(f"EIA {series_id} workbook has duplicate date {observed_date}")
        raw_row_dates.add(observed_date)
        if raw_value in ("", None):
            blank_value_dates.append(observed_date)
            continue
        if not isinstance(raw_value, (int, float)):
            raise ValueError(f"EIA {series_id} value is not numeric at row {row_number + 1}: {raw_value!r}")
        values_by_date[observed_date] = Decimal(str(raw_value))

    if not values_by_date:
        raise ValueError(f"EIA {series_id} workbook contains no usable daily observations")
    ordered_dates = sorted(values_by_date)
    data_rows: list[dict[str, str]] = []
    source_row_for_date: dict[date, int] = {}
    for row_number in range(3, sheet.nrows):
        serial = sheet.cell_value(row_number, 0)
        if serial not in ("", None):
            source_row_for_date[xlrd.xldate_as_datetime(serial, workbook.datemode).date()] = row_number + 1
    for observed_date in ordered_dates:
        raw_number = values_by_date[observed_date]
        canonical_number = format(raw_number, "f")
        data_rows.append({
            "source_key": f"EIA:{series_id}:{observed_date.isoformat()}",
            "series_id": series_id,
            "series_name": spec["dataset"],
            "period": observed_date.isoformat(),
            "value": canonical_number,
            "value_units": spec["unit"],
            "source_sheet": "Data 1",
            "source_row_number": str(source_row_for_date[observed_date]),
            "source_date_excel_serial": str(sheet.cell_value(source_row_for_date[observed_date] - 1, 0)),
            "source_value_numeric": canonical_number,
        })

    duplicate_dates = []
    if len(data_rows) != len(set(row["period"] for row in data_rows)):
        duplicate_dates.append("duplicate daily keys detected")
    if duplicate_dates:
        raise ValueError(f"EIA {series_id} output dates are not unique")

    blank_date_set = set(blank_value_dates)
    observed_set = set(values_by_date)
    gaps: list[dict[str, str]] = []
    day = ordered_dates[0]
    while day <= ordered_dates[-1]:
        if day in observed_set:
            day += timedelta(days=1)
            continue
        if day in blank_date_set:
            reason = "source workbook row has a date but blank value"
        elif day.weekday() >= 5:
            reason = "weekend with no workbook observation"
        else:
            reason = "weekday absent from workbook; source does not identify holiday versus other gap"
        gaps.append({
            "series_id": series_id,
            "period": day.isoformat(),
            "weekday": day.strftime("%A"),
            "reason": reason,
        })
        day += timedelta(days=1)
    gap_fields = ["series_id", "period", "weekday", "reason"]
    gap_output = write_csv(DOWNLOADS / f"{series_id.casefold()}_unobserved_calendar_dates.csv", gaps, gap_fields)
    gap_path = DOWNLOADS / f"{series_id.casefold()}_unobserved_calendar_dates.csv"
    output_path = DOWNLOADS / spec["output_file"]
    output = write_csv(output_path, data_rows, list(data_rows[0]))

    contents = workbook.sheet_by_name("Contents")
    release = excel_release_metadata(contents)
    manifest = {
        "family": f"eia_daily_{series_id.casefold()}_spot_price",
        "dataset": spec["dataset"],
        "registry_name": spec["dataset"],
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. government work. EIA information products may be used and distributed with source/date acknowledgment, subject to protected third-party material and EIA mark exclusions.",
        "license_url": EIA_REUSE_URL,
        "attribution": f"Source: U.S. Energy Information Administration, series {series_id}, daily workbook; accessed 2026-11-30.",
        "source_url": spec["url"],
        "source_page": spec["url"].replace("_xls/", "/").replace("d.xls", "d.htm"),
        "source_file_url": spec["url"],
        "source_file": source,
        "source_sha256": source["sha256"],
        "source_bytes": source["bytes"],
        "source_series_id": series_id,
        "source_sheet": "Data 1",
        "source_value_heading": spec["title"],
        "workbook_release_metadata": release,
        "retrieved_at_utc": retrieved_at,
        "period_start": ordered_dates[0].isoformat(),
        "period_end": ordered_dates[-1].isoformat(),
        "data_as_of": ordered_dates[-1].isoformat(),
        "source_rows_with_dates": workbook_rows,
        "source_blank_date_rows": blank_date_rows,
        "blank_value_dates": [day.isoformat() for day in blank_value_dates],
        "unobserved_calendar_date_counts": {
            "weekends": sum(row["reason"].startswith("weekend") for row in gaps),
            "weekdays_absent_from_workbook": sum("weekday absent" in row["reason"] for row in gaps),
            "dated_source_rows_blank_value": sum("blank value" in row["reason"] for row in gaps),
        },
        "duplicate_dates": 0,
        "value_units": spec["unit"],
        "record_count": len(data_rows),
        "output_file": f"downloads/{output_path.name}",
        "output_sha256": sha256(output),
        "output_bytes": len(output),
        "calendar_gap_report": {
            "file": f"downloads/{gap_path.name}",
            "rows": len(gaps),
            "bytes": len(gap_output),
            "sha256": sha256(gap_output),
        },
        "source_key_basis": "EIA series identifier plus published date from Data 1; blank source dates/values are reported separately and are not fabricated.",
        "registry_import": {
            "entity_type": "commodity_spot_price",
            "source_key_field": "source_key",
            "name_field": "series_name",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            "The series is a public EIA benchmark, not a local crude or gas basis, wellhead/plant-gate price, realized sale price, or asset-level valuation input.",
            "Only dates with nonblank values are Registry observations. The sidecar gap report separates weekends, dated blank cells, and weekdays absent from the workbook; the source does not identify each missing weekday as a holiday versus another gap.",
            "Values and units are retained as published. No unit conversion, weekend fill, interpolation, or forecast is added.",
        ],
    }
    write_artifact(output_path, output, force=force)
    write_artifact(gap_path, gap_output, force=force)
    write_json(output_path.with_suffix(".manifest.json"), manifest, force=force)
    return manifest


def build_eia930(metadata_rows: list[dict[str, str]], source_files: dict[str, dict[str, Any]], retrieved_at: str) -> dict[str, Any]:
    """Pure-ish EIA-930 source parser used by the CLI after download."""
    required = {
        "Balancing Authority", "Data Date", "Hour Number", "Local Time at End of Hour",
        "UTC Time at End of Hour", "Region", *[field for field, _ in SERIES.values()],
    }
    all_rows = 0
    erco_rows: list[dict[str, str]] = []
    file_counts: dict[str, int] = {}
    headers: list[str] | None = None
    for filename in BALANCE_FILES:
        with (DOWNLOADS / filename).open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise ValueError(f"EIA-930 source columns are missing in {filename}")
            if headers is None:
                headers = reader.fieldnames
            elif headers != reader.fieldnames:
                raise ValueError("EIA-930 balance files have mismatched headers")
            file_count = 0
            for source_row_number, raw in enumerate(reader, start=2):
                all_rows += 1
                file_count += 1
                if raw.get("Balancing Authority") != BA:
                    continue
                local_date = datetime.strptime(raw["Data Date"], "%m/%d/%Y").date()
                if local_date.year == YEAR:
                    raw["__source_file"] = filename
                    raw["__source_row_number"] = str(source_row_number)
                    erco_rows.append(raw)
            file_counts[filename] = file_count

    base: list[dict[str, str]] = []
    by_series: dict[str, list[dict[str, str]]] = {code: [] for code in SERIES}
    gap_rows: list[dict[str, str]] = []
    for raw in erco_rows:
        local_date = datetime.strptime(raw["Data Date"], "%m/%d/%Y").date()
        local_dt = datetime.strptime(raw["Local Time at End of Hour"], "%m/%d/%Y %I:%M:%S %p")
        utc_dt = datetime.strptime(raw["UTC Time at End of Hour"], "%m/%d/%Y %I:%M:%S %p")
        hour = int(raw["Hour Number"])
        if hour < 1 or hour > 25:
            raise ValueError(f"invalid source Hour Number {hour}")
        utc_period = utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        local_period = local_dt.strftime("%Y-%m-%d %H:%M:%S")
        base.append({"local_date": local_date.isoformat(), "hour": str(hour), "local": local_period, "utc": utc_period})
        for code, (field, title) in SERIES.items():
            raw_value = raw.get(field, "") or ""
            if raw_value.strip():
                Decimal(raw_value.strip())
            else:
                gap_rows.append({
                    "series_id": code, "data_date": local_date.isoformat(), "hour_number": str(hour),
                    "period_local_source": raw["Local Time at End of Hour"], "period_utc": utc_period,
                    "source_file": raw["__source_file"], "source_row_number": raw["__source_row_number"],
                    "reason": "source value is blank; no imputation or adjustment applied",
                })
            by_series[code].append({
                "source_key": f"EIA930:{BA}:{code}:{utc_period}",
                "source_row_number": "",  # assigned below in output order
                "respondent": BA,
                "series_id": code,
                "series_name": title,
                "value_field": field,
                "value": raw_value,
                "value_units": "MW",
                "data_date": local_date.isoformat(),
                "hour_number": str(hour),
                "period_local": local_period,
                "period_local_source": raw["Local Time at End of Hour"],
                "period_utc": utc_period,
                "period_utc_source": raw["UTC Time at End of Hour"],
                "reporting_time_basis": "EIA official CSV: source-published local and UTC hour-ending timestamps; neither is inferred",
                "region": raw["Region"],
                "source_file": raw["__source_file"],
                "source_file_row": raw["__source_row_number"],
            })
    if len(base) != 8760:
        raise ValueError(f"expected 8760 ERCO rows keyed to Data Date 2025; found {len(base)}")
    utc_labels = [row["utc"] for row in base]
    if len(set(utc_labels)) != 8760:
        raise ValueError("ERCO hourly source has duplicate UTC hour-ending timestamps")
    utc_sorted = sorted(datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ") for value in utc_labels)
    missing_transitions = [pair for pair in zip(utc_sorted, utc_sorted[1:]) if pair[1] - pair[0] != timedelta(hours=1)]
    if missing_transitions:
        raise ValueError(f"ERCO 2025 source has missing/non-hourly UTC transitions: {len(missing_transitions)}")
    repeated_local = {label: n for label, n in Counter(row["local"] for row in base).items() if n > 1}

    fields = [
        "source_key", "source_row_number", "respondent", "series_id", "series_name", "value_field", "value",
        "value_units", "data_date", "hour_number", "period_local", "period_local_source", "period_utc",
        "period_utc_source", "reporting_time_basis", "region", "source_file", "source_file_row",
    ]
    output_rows: list[dict[str, str]] = []
    per_series: dict[str, dict[str, Any]] = {}
    for code, rows in by_series.items():
        rows.sort(key=lambda row: row["period_utc"])
        keys = [row["source_key"] for row in rows]
        if len(keys) != len(set(keys)):
            raise ValueError(f"duplicate source key in EIA-930 series {code}")
        for row in rows:
            row["source_row_number"] = str(len(output_rows) + 1)
            output_rows.append(row)
        per_series[code] = {
            "source_field": SERIES[code][0], "source_unit": "MW", "source_rows": len(rows),
            "nonblank_values": sum(bool(row["value"].strip()) for row in rows),
            "blank_values": sum(not row["value"].strip() for row in rows),
            "distinct_utc_hours": len({row["period_utc"] for row in rows}),
            "first_utc_period": rows[0]["period_utc"], "last_utc_period": rows[-1]["period_utc"],
            "first_local_period": min(row["period_local"] for row in rows),
            "last_local_period": max(row["period_local"] for row in rows),
            "duplicate_keys": 0, "repeated_local_labels": repeated_local, "missing_utc_hours": 0,
        }
    output = write_csv(DOWNLOADS / "eia930_ercot_scenario_inputs_2025.csv", output_rows, fields)
    gap_fields = ["series_id", "data_date", "hour_number", "period_local_source", "period_utc", "source_file", "source_row_number", "reason"]
    gap_bytes = write_csv(DOWNLOADS / "eia930_ercot_2025_blank_values.csv", gap_rows, gap_fields)
    meta = {row["CONTENT_FILENAME"]: row for row in metadata_rows}
    source_file_manifest = []
    for filename in BALANCE_FILES:
        artifact = source_files[filename]
        source_file_manifest.append({
            **artifact,
            "source_rows_all_authorities": file_counts[filename],
            "metadata_last_updated": meta[filename].get("LAST_UPDATED"),
            "metadata_last_revised": meta[filename].get("LAST_REVISED"),
        })
    meta_bytes = (DOWNLOADS / "eia930_sixmonth_file_list.csv").read_bytes()
    manifest = {
        "family": "eia930_ercot_scenario_inputs",
        "dataset": "EIA-930 ERCOT demand forecast, net generation, and total interchange, 2025",
        "registry_name": "EIA-930 ERCOT hourly forecast, net generation, and interchange, 2025",
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. government work. EIA information products may be used and distributed with source/date acknowledgment, subject to protected third-party material and EIA mark exclusions.",
        "license_url": EIA_REUSE_URL,
        "attribution": "Source: U.S. Energy Information Administration, Form EIA-930, official six-month balance CSVs updated 2026-11-29; accessed 2026-11-30.",
        "source_url": SOURCE_PAGE,
        "source_page": f"{SIX_MONTH_ROOT}/",
        "source_file_url": SIX_MONTH_META_URL,
        "source_files": source_file_manifest,
        "source_metadata_file": {"url": SIX_MONTH_META_URL, "file": "eia930_sixmonth_file_list.csv", "bytes": len(meta_bytes), "sha256": sha256(meta_bytes)},
        "source_sha256": sha256(b"\n".join((DOWNLOADS / name).read_bytes() for name in BALANCE_FILES)),
        "source_record_count_all_authorities": sum(file_counts.values()),
        "retrieved_at_utc": retrieved_at,
        "data_as_of": "2025-12-31",
        "data_as_of_basis": "EIA Data Date",
        "scope": "The ERCO balancing-authority rows whose EIA Data Date is in calendar 2025, reshaped into three source series. Values are extracted from raw Demand Forecast (MW), Net Generation (MW), and Total Interchange (MW) columns; imputed and adjusted columns are excluded.",
        "source_rows_per_series": per_series,
        "record_count": len(output_rows),
        "record_count_per_series": {code: 8760 for code in SERIES},
        "blank_value_count_per_series": {code: per_series[code]["blank_values"] for code in SERIES},
        "duplicate_keys_per_series": {code: 0 for code in SERIES},
        "repeated_local_hour_labels": repeated_local,
        "missing_utc_hours_per_series": {code: 0 for code in SERIES},
        "output_file": "downloads/eia930_ercot_scenario_inputs_2025.csv",
        "output_sha256": sha256(output), "output_bytes": len(output),
        "blank_gap_report": {"file": "downloads/eia930_ercot_2025_blank_values.csv", "bytes": len(gap_bytes), "sha256": sha256(gap_bytes), "rows": len(gap_rows)},
        "source_key_basis": "EIA respondent, source series type, and EIA-published UTC hour-ending period; original local label, UTC label, Data Date and Hour Number remain in attributes.",
        "registry_import": {"entity_type": "balancing_authority_observation", "source_key_field": "source_key", "name_field": "series_name", "status": "ready for documented-rights Registry import"},
        "limitations": [
            "The official six-month CSV column headings report MW. Values are preserved as published; this extract does not convert them to MWh.",
            "The official CSV publishes local and UTC hour-ending timestamps. The fall-back repeated local label remains two observations with distinct UTC source timestamps; no offset is inferred.",
            "Each selected source series has 48 blank values among 8,760 ERCO hourly rows. Blanks remain in output and are separately listed; no imputed or adjusted column is substituted.",
            "EIA-930 BA submissions may be revised. These ERCOT-wide observations are not plant output, nodal prices, market settlements, or asset-level forecasts.",
        ],
        "_output_bytes": output,
        "_gap_bytes": gap_bytes,
    }
    return manifest


def parse_eia930_with_force(metadata_rows: list[dict[str, str]], source_files: dict[str, dict[str, Any]], retrieved_at: str, *, force: bool) -> dict[str, Any]:
    manifest = build_eia930(metadata_rows, source_files, retrieved_at)
    output_path = DOWNLOADS / "eia930_ercot_scenario_inputs_2025.csv"
    gap_path = DOWNLOADS / "eia930_ercot_2025_blank_values.csv"
    output = manifest.pop("_output_bytes")
    gap = manifest.pop("_gap_bytes")
    write_artifact(output_path, output, force=force)
    write_artifact(gap_path, gap, force=force)
    write_json(output_path.with_suffix(".manifest.json"), manifest, force=force)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-source", action="store_true", help="download current official sources rather than reuse cache")
    parser.add_argument("--force", action="store_true", help="replace generated output CSVs and manifests")
    args = parser.parse_args()
    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the cache boundary check")

    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    source_manifest: dict[str, dict[str, Any]] = {}
    meta_path = DOWNLOADS / "eia930_sixmonth_file_list.csv"
    source_manifest[meta_path.name] = retrieve(SIX_MONTH_META_URL, meta_path, refresh=args.refresh_source, max_bytes=1024 * 1024)
    for filename in BALANCE_FILES:
        source_manifest[filename] = retrieve(f"{SIX_MONTH_ROOT}/{filename}", DOWNLOADS / filename, refresh=args.refresh_source, max_bytes=MAX_SOURCE_FILE_BYTES)
    for spec in PRICE_SPECS.values():
        source_manifest[spec["source_file"]] = retrieve(spec["url"], DOWNLOADS / spec["source_file"], refresh=args.refresh_source, max_bytes=1024 * 1024)

    metadata_rows, _ = parse_meta(meta_path)
    eia_output = DOWNLOADS / "eia930_ercot_scenario_inputs_2025.csv"
    eia_gap = DOWNLOADS / "eia930_ercot_2025_blank_values.csv"
    output_manifests = [eia_output.with_suffix(".manifest.json")]
    price_outputs = [DOWNLOADS / spec["output_file"] for spec in PRICE_SPECS.values()]
    output_manifests.extend(path.with_suffix(".manifest.json") for path in price_outputs)
    gap_files = [eia_gap] + [DOWNLOADS / f"{code.casefold()}_unobserved_calendar_dates.csv" for code in PRICE_SPECS]
    if not args.force and any(path.exists() for path in [eia_output, *price_outputs, *output_manifests, *gap_files]):
        raise FileExistsError("refusing to replace existing generated outputs; pass --force")

    eia930_manifest = parse_eia930_with_force(metadata_rows, source_manifest, retrieved_at, force=args.force)
    price_manifests = [
        extract_daily_price(code, spec, source_manifest[spec["source_file"]], retrieved_at, force=args.force)
        for code, spec in PRICE_SPECS.items()
    ]

    print(f"retrieved_at_utc={retrieved_at}")
    print(f"EIA930 source_rows_all_authorities={eia930_manifest['source_record_count_all_authorities']} output_rows={eia930_manifest['record_count']} source_sha256={eia930_manifest['source_sha256']} output_sha256={eia930_manifest['output_sha256']}")
    for code, result in eia930_manifest["source_rows_per_series"].items():
        print(f"EIA930 series={code} unit=MW rows={result['source_rows']} nonblank={result['nonblank_values']} blank={result['blank_values']} utc={result['first_utc_period']}..{result['last_utc_period']} duplicate_keys={result['duplicate_keys']} missing_utc_hours={result['missing_utc_hours']}")
    for manifest in price_manifests:
        print(f"series={manifest['source_series_id']} rows={manifest['record_count']} source_rows={manifest['source_rows_with_dates']} unit={manifest['value_units']} period={manifest['period_start']}..{manifest['period_end']} blank_values={len(manifest['blank_value_dates'])} duplicate_dates={manifest['duplicate_dates']} source_sha256={manifest['source_sha256']} output_sha256={manifest['output_sha256']}")
        print(f"series={manifest['source_series_id']} unobserved_weekdays={manifest['unobserved_calendar_date_counts']['weekdays_absent_from_workbook']} weekends={manifest['unobserved_calendar_date_counts']['weekends']} blank_source_dates={manifest['unobserved_calendar_date_counts']['dated_source_rows_blank_value']}")
    print(f"cache_bytes={sum(path.stat().st_size for path in DOWNLOADS.iterdir() if path.is_file())}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
