"""Acquire the current EIA monthly tight-oil production-by-play workbook.

The generated long-form CSV and exact source workbook stay under the ignored
reference-data cache. The source includes broad formation-level estimates, not
well-level production; trailing all-zero placeholder months are excluded.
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
SOURCE_URL = "https://www.eia.gov/outlooks/steo/xls/Fig42.xlsx"
SOURCE_PAGE = "https://www.eia.gov/petroleum/data.php"
RELEASE_PAGE = "https://www.eia.gov/outlooks/steo/data.php"
COPYRIGHT_URL = "https://www.eia.gov/about/copyrights_reuse.php"
CACHE_NAME = "eia_steo_tight_oil_fig42.xlsx"
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
MAX_TRACKED_BYTES = 50 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA STEO play series)"
EXPECTED_PLAY_ORDER = (
    "Permian", "Bakken", "Eagle Ford", "Niobrara-Codell", "Austin Chalk",
    "Mississippian", "Woodford", "Rest of U.S. L48",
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


def extract(workbook_bytes: bytes) -> tuple[bytes, list[dict[str, Any]], dict[str, Any]]:
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError("install requirements-data.txt to read the EIA workbook") from exc

    workbook = openpyxl.load_workbook(io.BytesIO(workbook_bytes), read_only=True, data_only=True)
    if "42" not in workbook.sheetnames:
        raise ValueError(f"EIA workbook is missing expected chart worksheet 42: {workbook.sheetnames}")
    sheet = workbook["42"]
    release_title = str(sheet["A2"].value or "").strip()
    release_match = re.search(r"Short-Term Energy Outlook,\s+([A-Za-z]+)\s+(20\d{2})", release_title)
    if not release_match:
        raise ValueError(f"cannot read EIA STEO release vintage from A2: {release_title!r}")
    release_month, release_year = release_match.group(1), int(release_match.group(2))

    legend: dict[str, str] = {}
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 40), values_only=True):
        name = row[15] if len(row) > 15 else None
        series_id = row[16] if len(row) > 16 else None
        if name in EXPECTED_PLAY_ORDER and isinstance(series_id, str):
            legend[str(name)] = series_id.strip()
    if tuple(legend) != EXPECTED_PLAY_ORDER:
        raise ValueError(f"EIA play/series legend changed: {legend}")

    header_row_number: int | None = None
    for index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
        values = list(row)
        if len(values) >= len(EXPECTED_PLAY_ORDER) + 1 and tuple(values[1:len(EXPECTED_PLAY_ORDER) + 1]) == EXPECTED_PLAY_ORDER:
            header_row_number = index
            break
    if header_row_number is None:
        raise ValueError("EIA worksheet no longer has the expected date/formation header")

    dated_rows: list[tuple[datetime, list[float]]] = []
    for row in sheet.iter_rows(min_row=header_row_number + 1, values_only=True):
        period = row[0] if row else None
        if not isinstance(period, datetime):
            continue
        values: list[float] = []
        for index, play in enumerate(EXPECTED_PLAY_ORDER, start=1):
            raw = row[index] if index < len(row) else None
            if raw is None:
                value = 0.0
            elif isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise ValueError(f"non-numeric EIA value for {play} at {period:%Y-%m}: {raw!r}")
            else:
                value = float(raw)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"invalid EIA value for {play} at {period:%Y-%m}: {raw!r}")
            values.append(value)
        dated_rows.append((period, values))
    if not dated_rows:
        raise ValueError("no dated monthly EIA observations were found")
    dated_rows.sort(key=lambda row: row[0])

    nonzero_positions = [index for index, (_period, values) in enumerate(dated_rows) if any(value > 0 for value in values)]
    if not nonzero_positions:
        raise ValueError("all EIA play values are zero")
    last_positive = nonzero_positions[-1]
    if any(any(value > 0 for value in values) for _period, values in dated_rows[last_positive + 1:]):
        raise ValueError("EIA workbook has positive data after the selected cutoff")
    included = dated_rows[:last_positive + 1]

    expected_month_count = (included[-1][0].year - included[0][0].year) * 12 + included[-1][0].month - included[0][0].month + 1
    if len(included) != expected_month_count:
        raise ValueError(f"EIA monthly series has gaps: found {len(included)} dated rows, expected {expected_month_count}")

    records: list[dict[str, Any]] = []
    for period, values in included:
        for play, value in zip(EXPECTED_PLAY_ORDER, values):
            records.append({
                "source_key": f"EIA_TOPR:{legend[play]}:{period:%Y-%m}",
                "report_date": period.strftime("%Y-%m"),
                "report_year": period.year,
                "report_month": period.month,
                "play_name": play,
                "eia_series_id": legend[play],
                "crude_oil_production_million_bbl_per_day": str(value),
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
        "first_period": included[0][0].strftime("%Y-%m"),
        "last_period": included[-1][0].strftime("%Y-%m"),
        "series_ids": legend,
        "monthly_period_rows": len(included),
        "play_count": len(EXPECTED_PLAY_ORDER),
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
    output_name = f"eia_tight_oil_production_by_play_{first_label}-{last_label}_steo_{release_slug}.csv"
    output_path = DOWNLOADS / output_name
    manifest_path = output_path.with_suffix(".manifest.json")
    if not args.force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite {output_path}; pass --force to replace generated outputs")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    registry_name = (
        f"EIA tight-oil play production estimates, {metadata['first_period']} to {metadata['last_period']} "
        f"(STEO {metadata['release_month']} {metadata['release_year']})"
    )
    manifest = {
        "family": "eia_tight_oil_production_by_play",
        "dataset": registry_name,
        "registry_name": registry_name,
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. government work; EIA information products are public domain. Third-party protected items and EIA marks are excluded.",
        "license_url": COPYRIGHT_URL,
        "attribution": f"Source: U.S. Energy Information Administration, Short-Term Energy Outlook, {metadata['release_month']} {metadata['release_year']}; data through {metadata['last_period']}.",
        "source_url": SOURCE_PAGE,
        "source_page": RELEASE_PAGE,
        "source_file_url": SOURCE_URL,
        "source_file": CACHE_NAME,
        "source_sha256": digest(source_bytes),
        "source_bytes": len(source_bytes),
        "source_worksheet": "42",
        "source_release_title": metadata["release_title"],
        "source_series_ids": metadata["series_ids"],
        "retrieved_at_utc": now,
        "retrieval": retrieval,
        "scope": f"All eight published formation/play series; monthly observations from {metadata['first_period']} through {metadata['last_period']}. The workbook has trailing all-zero months; extraction ends at the last month with at least one positive published value.",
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
            "EIA describes monthly tight-oil production by play as estimates derived from state administrative data; these are broad play/formation estimates, not well-level production records or independently metered volumes.",
            "EIA periodically revises play designations and formation definitions as geological interpretation changes; do not compare vintages without preserving the release and source hash.",
            "Values are million barrels per day (million bbl/d), not monthly total barrels. The file has no well/API, operator, county, permit, ownership or coordinates, so it cannot validate a well-level decline curve or a regulatory join.",
            "The source workbook includes trailing months encoded as zero after the last positive formation values; the extraction truncates at the last positive month rather than representing those placeholders as observed zeros.",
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
