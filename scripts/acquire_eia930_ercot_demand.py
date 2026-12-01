"""Acquire one calendar year of ERCOT hourly demand through the EIA API.

Exact paginated API responses and the derived CSV stay in the ignored
data/reference/downloads/ cache. EIA's reported period is retained in the
balancing authority's local reporting convention; no UTC offset is inferred.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
SOURCE_PAGE = "https://www.eia.gov/electricity/930-content/about.html"
API_PAGE = "https://www.eia.gov/opendata/browser/electricity/rto/region-data"
API_URL = "https://api.eia.gov/v2/electricity/rto/region-data/data/"
COPYRIGHT_URL = "https://www.eia.gov/about/copyrights_reuse.php"
YEAR = 2025
RESPONDENT = "ERCO"
SERIES_TYPE = "D"
PAGE_SIZE = 5000
MAX_DOWNLOAD_BYTES = 12 * 1024 * 1024
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (EIA-930 ERCOT demand)"


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _query(offset: int, api_key: str) -> str:
    params = [
        ("api_key", api_key),
        ("frequency", "hourly"),
        ("data[0]", "value"),
        ("facets[respondent][]", RESPONDENT),
        ("facets[type][]", SERIES_TYPE),
        ("start", f"{YEAR}-01-01T00"),
        ("end", f"{YEAR}-12-31T23"),
        ("sort[0][column]", "period"),
        ("sort[0][direction]", "asc"),
        ("offset", str(offset)),
        ("length", str(PAGE_SIZE)),
    ]
    return urllib.parse.urlencode(params)


def _read_page(offset: int, api_key: str, refresh: bool) -> tuple[bytes, dict[str, Any], str]:
    cache_path = DOWNLOADS / f"eia930_erco_demand_2025_offset_{offset}.json"
    if cache_path.is_file() and not refresh:
        content = cache_path.read_bytes()
        retrieval = "used cached official EIA-930 API page"
    else:
        request = urllib.request.Request(API_URL + "?" + _query(offset, api_key), headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                content = response.read(MAX_DOWNLOAD_BYTES + 1)
        except urllib.error.HTTPError as exc:
            detail = exc.read(3000).decode("utf-8", errors="replace")
            raise RuntimeError(f"EIA API returned HTTP {exc.code}: {detail}") from None
        if len(content) > MAX_DOWNLOAD_BYTES:
            raise ValueError(f"EIA-930 response page exceeds {MAX_DOWNLOAD_BYTES}-byte cap")
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(content)
        retrieval = "downloaded official EIA-930 API page"
    if not content or len(content) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"invalid EIA-930 response page size: {len(content)} bytes")
    payload = json.loads(content.decode("utf-8"))
    response_data = payload.get("response")
    if not isinstance(response_data, dict) or not isinstance(response_data.get("data"), list):
        raise ValueError("EIA-930 response is missing response.data")
    return content, payload, retrieval


def fetch(refresh: bool) -> tuple[list[bytes], list[dict[str, Any]], list[str], int]:
    api_key = os.environ.get("EIA_API_KEY", "").strip() or "DEMO_KEY"
    page_bytes: list[bytes] = []
    page_payloads: list[dict[str, Any]] = []
    retrievals: list[str] = []
    expected_total: int | None = None
    offset = 0
    while expected_total is None or offset < expected_total:
        content, payload, retrieval = _read_page(offset, api_key, refresh)
        response_data = payload["response"]
        total = int(response_data.get("total") or 0)
        if total <= 0:
            raise ValueError(f"EIA-930 API reports no rows for {RESPONDENT}/{SERIES_TYPE}/{YEAR}")
        if expected_total is None:
            expected_total = total
        elif total != expected_total:
            raise ValueError(f"EIA-930 total changed between pages: {expected_total} then {total}")
        rows = response_data["data"]
        if offset < total and not rows:
            raise ValueError(f"EIA-930 returned an empty page before end of series at offset {offset}")
        page_bytes.append(content)
        page_payloads.append(payload)
        retrievals.append(retrieval)
        offset += len(rows)
        if len(rows) > PAGE_SIZE or offset > expected_total:
            raise ValueError(f"invalid EIA-930 page length {len(rows)} at offset {offset - len(rows)}")
    assert expected_total is not None
    return page_bytes, page_payloads, retrievals, expected_total


def extract(payloads: list[dict[str, Any]], expected_total: int) -> tuple[bytes, list[dict[str, Any]], dict[str, Any]]:
    observations: list[dict[str, Any]] = []
    period_occurrences: Counter[str] = Counter()
    units: set[str] = set()
    for payload in payloads:
        for source_row in payload["response"]["data"]:
            if source_row.get("respondent") != RESPONDENT or source_row.get("type") != SERIES_TYPE:
                raise ValueError(f"unexpected EIA-930 facet row: {source_row}")
            period = str(source_row.get("period") or "")
            parsed = datetime.strptime(period, "%Y-%m-%dT%H")
            if parsed.year != YEAR:
                raise ValueError(f"unexpected period outside {YEAR}: {period}")
            occurrence = period_occurrences[period] + 1
            period_occurrences[period] = occurrence
            units.add(str(source_row.get("value-units") or ""))
            observations.append({
                "source_key": f"EIA930:{RESPONDENT}:{SERIES_TYPE}:{period}:occurrence-{occurrence}",
                "source_row_number": len(observations) + 1,
                "period": period,
                "respondent": source_row.get("respondent", ""),
                "respondent_name": source_row.get("respondent-name", ""),
                "series_type": source_row.get("type", ""),
                "series_type_name": source_row.get("type-name", ""),
                "value": source_row.get("value", ""),
                "value_units": source_row.get("value-units", ""),
                "reporting_time_basis": "balancing-authority-selected local reporting time; EIA API row has no per-record UTC offset",
            })
    if len(observations) != expected_total:
        raise ValueError(f"extracted {len(observations)} rows but API reported {expected_total}")
    keys = [row["source_key"] for row in observations]
    if len(keys) != len(set(keys)):
        raise ValueError("derived EIA-930 source keys are not unique")
    if len(units) != 1 or not next(iter(units)):
        raise ValueError(f"EIA-930 unit label changed or is missing: {sorted(units)}")

    fields = list(observations[0])
    import io
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(observations)
    duplicate_periods = {period: count for period, count in period_occurrences.items() if count > 1}
    return stream.getvalue().encode("utf-8"), observations, {
        "fields": fields,
        "record_count": len(observations),
        "first_period": observations[0]["period"],
        "last_period": observations[-1]["period"],
        "value_units": sorted(units),
        "duplicate_local_periods": duplicate_periods,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="request current API data instead of using cached responses")
    parser.add_argument("--force", action="store_true", help="replace generated CSV and manifest")
    args = parser.parse_args()
    if not DOWNLOADS.resolve().is_relative_to(REFERENCE.resolve()):
        raise RuntimeError("downloads path failed the cache boundary check")

    page_bytes, payloads, retrievals, api_total = fetch(args.refresh)
    output, records, metadata = extract(payloads, api_total)
    if len(output) > MAX_UPLOAD_BYTES:
        raise ValueError(f"derived CSV exceeds the Registry's {MAX_UPLOAD_BYTES}-byte upload limit")
    output_name = f"eia930_ercot_hourly_demand_{YEAR}.csv"
    output_path = DOWNLOADS / output_name
    manifest_path = output_path.with_suffix(".manifest.json")
    if not args.force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite {output_path}; pass --force to replace generated outputs")

    page_manifest = []
    for index, content in enumerate(page_bytes):
        offset = int(payloads[index]["request"]["params"].get("offset", index * PAGE_SIZE))
        page_manifest.append({
            "offset": offset,
            "response_file": f"eia930_erco_demand_{YEAR}_offset_{offset}.json",
            "bytes": len(content),
            "sha256": digest(content),
            "retrieval": retrievals[index],
        })
    source_bundle = b"\n".join(page_bytes)
    manifest = {
        "family": "eia930_ercot_hourly_demand",
        "dataset": "EIA-930 ERCOT hourly demand, calendar 2025",
        "registry_name": "EIA-930 ERCOT hourly electricity demand, 2025 local reporting periods",
        "publisher": "U.S. Energy Information Administration",
        "license": "U.S. government work; EIA information products are public domain with attribution. Third-party protected material and EIA marks are excluded.",
        "license_url": COPYRIGHT_URL,
        "attribution": "Source: U.S. Energy Information Administration, Form EIA-930, respondent ERCO, hourly demand (2025); API snapshot retrieved 2026-11-30.",
        "source_url": SOURCE_PAGE,
        "source_page": API_PAGE,
        "source_file_url": API_URL,
        "source_query": {
            "frequency": "hourly",
            "respondent": RESPONDENT,
            "type": SERIES_TYPE,
            "start": f"{YEAR}-01-01T00",
            "end": f"{YEAR}-12-31T23",
            "sort": "period ascending",
            "page_size": PAGE_SIZE,
        },
        "source_pages": page_manifest,
        "source_sha256": digest(source_bundle),
        "source_bytes": sum(len(content) for content in page_bytes),
        "source_record_count": api_total,
        "data_as_of": f"{YEAR}-12-31",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scope": "Hourly ERCOT balancing-authority demand observations for January through December 2025, as reported to Form EIA-930. The API's reported value and unit are preserved.",
        "record_count": len(records),
        "first_period": metadata["first_period"],
        "last_period": metadata["last_period"],
        "value_units": metadata["value_units"],
        "duplicate_local_periods": metadata["duplicate_local_periods"],
        "fields": metadata["fields"],
        "source_key_basis": "Respondent, series type, local reporting period and duplicate-period occurrence number within the frozen API response.",
        "output_file": f"downloads/{output_name}",
        "output_sha256": digest(output),
        "output_bytes": len(output),
        "registry_import": {
            "entity_type": "grid_demand_observation",
            "source_key_field": "source_key",
            "name_field": "respondent_name",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            "EIA-930 is a timely operational data collection; balancing authorities can revise earlier submissions and EIA warns that reporting, telemetry and metering issues affect data quality.",
            "EIA's API period uses the balancing authority's selected local reporting time and does not provide a per-row UTC offset. Daylight-saving transitions may have 23- or 25-hour local days; repeated local labels are preserved with occurrence keys and are not assigned inferred UTC timestamps.",
            "EIA returns the source unit label as megawatthours for the hourly demand series. The project stores that published label without converting it to MW or energy volume.",
            "This is ERCOT BA demand only; it is not a wholesale market price, settlement interval, zonal/node-level load, gas burn, forecast, or a direct measure of upstream gas demand.",
            "The API may revise the historical year. Re-run with --refresh to create a new source vintage; use --force only when intentionally replacing the same cached output.",
        ],
    }
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"source={API_URL} respondent={RESPONDENT} type={SERIES_TYPE} year={YEAR}")
    print(f"source_pages={len(page_bytes)} source_rows={api_total} source_sha256={manifest['source_sha256']}")
    print(f"output={output_path.relative_to(ROOT)} rows={len(records)} bytes={len(output)} sha256={manifest['output_sha256']}")
    print(f"period={metadata['first_period']}..{metadata['last_period']} units={metadata['value_units']} duplicate_periods={len(metadata['duplicate_local_periods'])}")
    print(f"tracked_reference_bytes={sum(p.stat().st_size for p in REFERENCE.rglob('*') if p.is_file() and 'downloads' not in p.parts)}/{50*1024*1024}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
