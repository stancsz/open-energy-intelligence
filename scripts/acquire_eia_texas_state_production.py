"""Acquire official EIA monthly Texas crude-oil and marketed-gas history.

The two published Texas series provide state-level production context. They
are not play, operator, or well production data. Exact source HTML, CSVs, and
manifests are kept in the ignored reference-data cache.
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
from calendar import month_abbr
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
COPYRIGHT_URL = "https://www.eia.gov/about/copyrights_reuse.php"
MAX_DOWNLOAD_BYTES = 5 * 1024 * 1024
MAX_TRACKED_BYTES = 50 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA Texas state production series)"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
EIA_PUBLIC_DOMAIN = "U.S. government work; EIA information products are public domain. Third-party protected items and EIA marks are excluded."

SERIES = (
    {
        "key": "crude_oil",
        "source_url": "https://www.eia.gov/petroleum/data.php",
        "source_page": "https://www.eia.gov/petroleum/data.php",
        "history_url": "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?f=M&n=PET&s=MCRFPTX1",
        "cache_file": "eia_texas_crude_oil_monthly_history.html",
        "title": "Texas Field Production of Crude Oil (Thousand Barrels)",
        "dataset_base": "EIA Texas crude oil production",
        "registry_name": "EIA Texas crude oil production, monthly state estimates",
        "entity_type": "production_series_observation",
        "value_field": "crude_oil_production_thousand_barrels",
        "unit": "thousand barrels per month",
        "series_id": "MCRFPTX1",
        "limitation": "EIA state production estimates can differ from Texas Railroad Commission totals; do not treat this monthly statewide series as play, operator, or well-level production.",
    },
    {
        "key": "marketed_gas",
        "source_url": "https://www.eia.gov/naturalgas/data.php",
        "source_page": "https://www.eia.gov/naturalgas/data.php",
        "history_url": "https://www.eia.gov/dnav/ng/hist/n9050tx2m.htm",
        "cache_file": "eia_texas_marketed_natural_gas_monthly_history.html",
        "title": "Texas Natural Gas Marketed Production (Million Cubic Feet)",
        "dataset_base": "EIA Texas marketed natural gas production",
        "registry_name": "EIA Texas marketed natural gas production, monthly state estimates",
        "entity_type": "production_series_observation",
        "value_field": "marketed_natural_gas_production_million_cubic_feet",
        "unit": "million cubic feet per month",
        "series_id": "N9050TX2",
        "limitation": "This is a Texas statewide marketed-gas volume series, not play, operator, or well production. Before 1997 the published Texas value includes a portion of Federal Offshore Gulf production; preserve that break when comparing history.",
    },
)


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class TableRows(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self.row: list[str] = []
        self.cell: list[str] = []
        self.in_row = False
        self.in_cell = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.in_row = True
            self.row = []
        elif tag in {"td", "th"} and self.in_row:
            self.in_cell = True
            self.cell = []

    def handle_data(self, data: str) -> None:
        if self.in_cell:
            self.cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self.in_cell:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.in_cell = False
        elif tag == "tr" and self.in_row:
            if self.row:
                self.rows.append(self.row)
            self.in_row = False


def fetch(spec: dict[str, str], refresh: bool) -> tuple[bytes, str]:
    cache = DOWNLOADS / spec["cache_file"]
    if cache.is_file() and not refresh:
        content = cache.read_bytes()
        retrieval = "used cached official EIA history page"
    else:
        request = urllib.request.Request(spec["history_url"], headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(content) > MAX_DOWNLOAD_BYTES:
            raise ValueError(f"EIA page exceeds {MAX_DOWNLOAD_BYTES}-byte download cap: {spec['key']}")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(content)
        retrieval = "downloaded official EIA history page"
    if not content or len(content) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"invalid EIA history page size: {len(content)} bytes for {spec['key']}")
    return content, retrieval


def extract(spec: dict[str, str], html_bytes: bytes) -> tuple[bytes, list[dict[str, Any]], dict[str, Any]]:
    parser = TableRows()
    parser.feed(html_bytes.decode("utf-8", errors="replace"))
    rows = parser.rows
    title = spec["title"]
    if not any(len(row) == 1 and row[0] == title for row in rows):
        raise ValueError(f"EIA history page title changed for {spec['key']}")
    header_index = next((i for i, row in enumerate(rows) if row[:13] == ["Year", *MONTHS]), None)
    if header_index is None:
        raise ValueError(f"EIA history page is missing the expected Year/month columns for {spec['key']}")

    release_date = None
    for row in rows:
        match = re.fullmatch(r"Release Date:\s*(\d{1,2})/(\d{1,2})/(\d{4})", row[0] if row else "")
        if match:
            release_date = f"{int(match.group(3)):04d}-{int(match.group(1)):02d}-{int(match.group(2)):02d}"
            break
    if release_date is None:
        raise ValueError(f"EIA history page is missing its release date for {spec['key']}")

    records: list[dict[str, Any]] = []
    missing_periods: list[str] = []
    for row in rows[header_index + 1:]:
        if not row or not re.fullmatch(r"\d{4}", row[0].strip()):
            continue
        year = int(row[0].strip())
        values = row[1:13]
        if len(values) != 12:
            raise ValueError(f"unexpected month-cell count in EIA {spec['key']} row {year}: {len(values)}")
        for month, raw in enumerate(values, start=1):
            cell = raw.strip()
            if not cell:
                missing_periods.append(f"{year:04d}-{month:02d}")
                continue
            if not re.fullmatch(r"\d[\d,]*(?:\.\d+)?", cell):
                raise ValueError(f"unsupported EIA value for {spec['key']} at {year:04d}-{month:02d}: {cell!r}")
            normalized = cell.replace(",", "")
            number = float(normalized)
            value = str(int(number)) if number.is_integer() else format(number, ".12g")
            period = f"{year:04d}-{month:02d}"
            records.append({
                "source_key": f"EIA:{spec['series_id']}:{period}",
                "report_date": period,
                "report_year": year,
                "report_month": month,
                "state_code": "TX",
                "state_name": "Texas",
                spec["value_field"]: value,
            })

    if not records:
        raise ValueError(f"no numeric monthly EIA values were found for {spec['key']}")
    periods = [record["report_date"] for record in records]
    if len(periods) != len(set(periods)):
        raise ValueError(f"duplicate monthly periods in EIA {spec['key']}")
    periods.sort()
    first_year, first_month = map(int, periods[0].split("-"))
    last_year, last_month = map(int, periods[-1].split("-"))
    expected_period_count = (last_year - first_year) * 12 + last_month - first_month + 1
    if len(periods) != expected_period_count:
        raise ValueError(f"EIA {spec['key']} series has missing periods: {len(periods)} rows, expected {expected_period_count}")
    if missing_periods:
        # The released table is a rectangular year/month grid; blanks are only
        # acceptable after the latest numeric observation.
        last_period = periods[-1]
        internal_blanks = [period for period in missing_periods if period < last_period]
        if internal_blanks:
            raise ValueError(f"EIA {spec['key']} series has a blank month before its latest value: {internal_blanks[0]}")

    output = io.StringIO(newline="")
    headers = list(records[0])
    writer = csv.DictWriter(output, fieldnames=headers, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(records)
    metadata = {
        "first_period": periods[0],
        "last_period": periods[-1],
        "record_count": len(records),
        "release_date": release_date,
        "series_id": spec["series_id"],
        "unit": spec["unit"],
        "title": title,
    }
    return output.getvalue().encode("utf-8"), records, metadata


def build_one(spec: dict[str, str], refresh: bool, force: bool) -> dict[str, Any]:
    source_bytes, retrieval = fetch(spec, refresh)
    output, records, metadata = extract(spec, source_bytes)
    first, last = metadata["first_period"], metadata["last_period"]
    output_name = f"eia_texas_{spec['key']}_production_monthly_{first}-{last}.csv"
    output_path = DOWNLOADS / output_name
    manifest_path = output_path.with_suffix(".manifest.json")
    if not force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite {output_path}; pass --force to replace generated outputs")

    registry_name = f"{spec['registry_name']} ({first} to {last})"
    manifest = {
        "family": f"eia_texas_{spec['key']}_monthly_production",
        "dataset": registry_name,
        "registry_name": registry_name,
        "publisher": "U.S. Energy Information Administration",
        "license": EIA_PUBLIC_DOMAIN,
        "license_url": COPYRIGHT_URL,
        "attribution": f"Source: U.S. Energy Information Administration, {metadata['title']}; release date listed {metadata['release_date']}.",
        "source_url": spec["source_url"],
        "source_page": spec["source_page"],
        "source_file_url": spec["history_url"],
        "source_file": Path(spec["history_url"].split("?")[0]).name,
        "source_sha256": digest(source_bytes),
        "source_bytes": len(source_bytes),
        "source_title": metadata["title"],
        "source_series_id": metadata["series_id"],
        "source_release_date": metadata["release_date"],
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "retrieval": retrieval,
        "scope": f"Texas monthly state-level production series, {first} through {last}; unit {metadata['unit']}; preserves EIA's published values without transforming to daily rates or play-level volumes.",
        "record_count": metadata["record_count"],
        "source_fields": list(records[0]),
        "source_key_basis": f"EIA time series {metadata['series_id']} plus YYYY-MM period",
        "output_file": f"downloads/{output_name}",
        "output_sha256": digest(output),
        "output_bytes": len(output),
        "registry_import": {
            "entity_type": spec["entity_type"],
            "source_key_field": "source_key",
            "name_field": "state_name",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            spec["limitation"],
            "These EIA statewide series support broad market context only. They do not provide well/API, operator, county, permit, ownership, lease, or location records and cannot establish a regulatory join or company-specific production.",
            "The Registry stores source-reported monthly volume, not a per-day production rate. Preserve the source series definition and EIA release vintage when comparing with state-agency totals or formation-level estimates.",
        ],
    }
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "path": output_path,
        "rows": len(records),
        "first": first,
        "last": last,
        "output_sha256": digest(output),
        "source_sha256": digest(source_bytes),
        "source_bytes": len(source_bytes),
        "release_date": metadata["release_date"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download current EIA history pages instead of using the local cache")
    parser.add_argument("--force", action="store_true", help="replace generated CSVs and manifests")
    args = parser.parse_args()
    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the cache boundary check")

    results = [build_one(spec, args.refresh, args.force) for spec in SERIES]
    tracked_bytes = sum(
        path.stat().st_size for path in REFERENCE.rglob("*")
        if path.is_file() and DOWNLOADS.resolve() not in path.resolve().parents
    )
    if tracked_bytes > MAX_TRACKED_BYTES:
        raise RuntimeError(f"tracked reference data exceed the 50 MiB cap: {tracked_bytes} bytes")
    for result in results:
        print(f"{result['path'].relative_to(ROOT).as_posix()}: rows={result['rows']} range={result['first']}..{result['last']} output_sha256={result['output_sha256']} source_sha256={result['source_sha256']} source_bytes={result['source_bytes']} release_date={result['release_date']}")
    print(f"tracked_reference_bytes={tracked_bytes}/{MAX_TRACKED_BYTES}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
