"""Acquire monthly EIA dry shale-gas production estimates by formation.

The November 2026 STEO workbook also contains forward forecast values. This
extract keeps only the published monthly estimate period ending one month
before the workbook's release month. The original workbook and generated
long-form CSV stay in the ignored reference-data cache.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
import urllib.request
from calendar import month_abbr
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
SOURCE_URL = "https://www.eia.gov/outlooks/steo/xls/Fig43.xlsx"
SOURCE_PAGE = "https://www.eia.gov/naturalgas/data.php"
RELEASE_PAGE = "https://www.eia.gov/outlooks/steo/data.php"
COPYRIGHT_URL = "https://www.eia.gov/about/copyrights_reuse.php"
CACHE_NAME = "eia_steo_shale_gas_fig43.xlsx"
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
MAX_TRACKED_BYTES = 50 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA STEO shale-gas play series)"
EXPECTED_PLAY_ORDER = (
    "Permian", "Haynesville", "Marcellus", "Utica", "Eagle Ford", "Bakken",
    "Barnett", "Fayetteville", "Mississippian", "Niobrara-Codell", "Woodford",
    "Rest of U.S.",
)


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def fetch(refresh: bool) -> tuple[bytes, str]:
    cache = DOWNLOADS / CACHE_NAME
    if cache.is_file() and not refresh:
        content = cache.read_bytes()
        retrieval = "used cached official EIA STEO workbook"
    else:
        request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=120) as response:
            content = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(content) > MAX_DOWNLOAD_BYTES:
            raise ValueError(f"EIA workbook exceeds {MAX_DOWNLOAD_BYTES}-byte download cap")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(content)
        retrieval = "downloaded official EIA STEO workbook"
    if not content or len(content) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"invalid EIA workbook size: {len(content)} bytes")
    return content, retrieval


def prior_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def extract(workbook_bytes: bytes) -> tuple[bytes, list[dict[str, Any]], dict[str, Any]]:
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError("install requirements-data.txt to read the EIA workbook") from exc

    workbook = openpyxl.load_workbook(io.BytesIO(workbook_bytes), read_only=True, data_only=True)
    if "43" not in workbook.sheetnames:
        raise ValueError(f"EIA workbook is missing expected chart worksheet 43: {workbook.sheetnames}")
    sheet = workbook["43"]
    release_title = str(sheet["A2"].value or "").strip()
    release_match = re.search(r"Short-Term Energy Outlook,\s+([A-Za-z]+)\s+(20\d{2})", release_title)
    if not release_match:
        raise ValueError(f"cannot read EIA STEO release vintage from A2: {release_title!r}")
    release_month, release_year = release_match.group(1), int(release_match.group(2))
    release_month_number = datetime.strptime(release_month, "%B").month
    cutoff_year, cutoff_month = prior_month(release_year, release_month_number)
    cutoff = (cutoff_year, cutoff_month)

    legend: dict[str, str] = {}
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 40), values_only=True):
        name = row[15] if len(row) > 15 else None
        series_id = row[16] if len(row) > 16 else None
        if name in EXPECTED_PLAY_ORDER and isinstance(series_id, str):
            legend[str(name)] = series_id.strip()
    if set(legend) != set(EXPECTED_PLAY_ORDER) or len(legend) != len(EXPECTED_PLAY_ORDER):
        raise ValueError(f"EIA formation/series legend changed: {legend}")

    header_row_number: int | None = None
    for index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
        values = list(row)
        if len(values) >= len(EXPECTED_PLAY_ORDER) + 1 and tuple(values[1:len(EXPECTED_PLAY_ORDER) + 1]) == EXPECTED_PLAY_ORDER:
            header_row_number = index
            break
    if header_row_number is None:
        raise ValueError("EIA worksheet no longer has the expected date/formation header")

    dated_rows: list[tuple[datetime, list[float]]] = []
    seen_periods: set[str] = set()
    for row in sheet.iter_rows(min_row=header_row_number + 1, values_only=True):
        period = row[0] if row else None
        if not isinstance(period, datetime):
            continue
        period_key = period.strftime("%Y-%m")
        if period_key in seen_periods:
            raise ValueError(f"duplicate EIA production period {period_key}")
        seen_periods.add(period_key)
        if (period.year, period.month) > cutoff:
            continue
        values: list[float] = []
        for index, play in enumerate(EXPECTED_PLAY_ORDER, start=1):
            raw = row[index] if index < len(row) else None
            if raw is None or isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise ValueError(f"missing or non-numeric EIA value for {play} at {period_key}: {raw!r}")
            value = float(raw)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"invalid EIA value for {play} at {period_key}: {raw!r}")
            values.append(value)
        dated_rows.append((period, values))
    if not dated_rows:
        raise ValueError("no published monthly EIA observations were found before the release-month cutoff")
    dated_rows.sort(key=lambda row: row[0])

    expected_month_count = (dated_rows[-1][0].year - dated_rows[0][0].year) * 12 + dated_rows[-1][0].month - dated_rows[0][0].month + 1
    if len(dated_rows) != expected_month_count:
        raise ValueError(f"EIA monthly series has gaps: found {len(dated_rows)} dated rows, expected {expected_month_count}")
    if (dated_rows[-1][0].year, dated_rows[-1][0].month) != cutoff:
        raise ValueError(f"latest published estimate is {dated_rows[-1][0]:%Y-%m}, expected cutoff {cutoff_year:04d}-{cutoff_month:02d}")

    records: list[dict[str, Any]] = []
    for period, values in dated_rows:
        for play, value in zip(EXPECTED_PLAY_ORDER, values):
            records.append({
                "source_key": f"EIA_SNGPR:{legend[play]}:{period:%Y-%m}",
                "report_date": period.strftime("%Y-%m"),
                "report_year": period.year,
                "report_month": period.month,
                "play_name": play,
                "eia_series_id": legend[play],
                "dry_shale_gas_production_billion_cubic_feet_per_day": str(value),
            })

    output = io.StringIO(newline="")
    headers = list(records[0])
    writer = csv.DictWriter(output, fieldnames=headers, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(records)
    metadata = {
        "release_title": release_title,
        "release_month": release_month,
        "release_year": release_year,
        "first_period": dated_rows[0][0].strftime("%Y-%m"),
        "last_period": dated_rows[-1][0].strftime("%Y-%m"),
        "series_ids": legend,
        "monthly_period_rows": len(dated_rows),
        "play_count": len(EXPECTED_PLAY_ORDER),
        "forecast_cutoff_exclusive": f"{release_year:04d}-{release_month_number:02d}",
    }
    workbook.close()
    return output.getvalue().encode("utf-8"), records, metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download the current EIA workbook instead of using the local cache")
    parser.add_argument("--force", action="store_true", help="replace generated CSV and manifest")
    args = parser.parse_args()
    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the cache boundary check")

    source_bytes, retrieval = fetch(args.refresh)
    output, records, metadata = extract(source_bytes)
    first_period = metadata["first_period"]
    last_period = metadata["last_period"]
    first_label = f"{month_abbr[int(first_period[5:])].lower()}-{first_period[:4]}"
    last_label = f"{month_abbr[int(last_period[5:])].lower()}-{last_period[:4]}"
    release_slug = f"{metadata['release_year']}-{datetime.strptime(metadata['release_month'], '%B').month:02d}"
    output_name = f"eia_shale_gas_production_by_play_{first_label}-{last_label}_steo_{release_slug}.csv"
    output_path = DOWNLOADS / output_name
    manifest_path = output_path.with_suffix(".manifest.json")
    if not args.force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite {output_path}; pass --force to replace generated outputs")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    registry_name = (
        f"EIA dry shale-gas play production estimates, {first_period} to {last_period} "
        f"(STEO {metadata['release_month']} {metadata['release_year']})"
    )
    manifest = {
        "family": "eia_dry_shale_gas_production_by_play",
        "dataset": registry_name,
        "registry_name": registry_name,
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. government work; EIA information products are public domain. Third-party protected items and EIA marks are excluded.",
        "license_url": COPYRIGHT_URL,
        "attribution": f"Source: U.S. Energy Information Administration, Short-Term Energy Outlook, {metadata['release_month']} {metadata['release_year']}; dry shale-gas production estimates through {last_period}.",
        "source_url": SOURCE_PAGE,
        "source_page": RELEASE_PAGE,
        "source_file_url": SOURCE_URL,
        "source_file": CACHE_NAME,
        "source_sha256": digest(source_bytes),
        "source_bytes": len(source_bytes),
        "source_worksheet": "43",
        "source_release_title": metadata["release_title"],
        "source_series_ids": metadata["series_ids"],
        "retrieved_at_utc": now,
        "retrieval": retrieval,
        "scope": f"All twelve published formation series; monthly observations from {first_period} through {last_period}. Forward-looking workbook values from release month {metadata['forecast_cutoff_exclusive']} onward are excluded.",
        "record_count": len(records),
        "source_fields": list(records[0]),
        "source_key_basis": "EIA STEO production series ID plus YYYY-MM period",
        "output_file": f"downloads/{output_name}",
        "output_sha256": digest(output),
        "output_bytes": len(output),
        "registry_import": {
            "entity_type": "play_production_observation",
            "source_key_field": "source_key",
            "name_field": "play_name",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            "EIA describes the monthly dry shale-gas series as estimates derived from state administrative data; values are broad formation-level production estimates, not well-level records or independently metered volumes.",
            "Values are billion cubic feet per day (Bcf/d), a daily rate, not a monthly total. EIA revisions and formation definitions can change over time; preserve release vintage and source hash when comparing.",
            "The source workbook includes forward-looking values. This extract keeps observations through the month before the report release and does not import the release-month or later forecasts.",
            "The source has no well/API, operator, county, permit, ownership or coordinates and cannot validate a well-level decline curve, regulatory join or company-specific production claim.",
        ],
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)
    manifest_path.write_bytes(manifest_bytes)

    tracked_bytes = sum(
        path.stat().st_size for path in REFERENCE.rglob("*")
        if path.is_file() and DOWNLOADS.resolve() not in path.resolve().parents
    )
    if tracked_bytes > MAX_TRACKED_BYTES:
        raise RuntimeError(f"tracked reference data exceed the 50 MiB cap: {tracked_bytes} bytes")
    print(f"{output_path.relative_to(ROOT).as_posix()}: rows={len(records)} periods={metadata['monthly_period_rows']} plays={metadata['play_count']} range={metadata['first_period']}..{metadata['last_period']} bytes={len(output)} sha256={digest(output)}")
    print(f"source_sha256={digest(source_bytes)} source_bytes={len(source_bytes)} release={metadata['release_title']}")
    print(f"tracked_reference_bytes={tracked_bytes}/{MAX_TRACKED_BYTES}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
