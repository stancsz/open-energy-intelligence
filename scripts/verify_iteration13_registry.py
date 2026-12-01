"""Perform two complete, independent paginated Registry readbacks for Iteration 13."""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.import_iteration13_registry import API_DEFAULT, ITERATION, prepare_assets  # noqa: E402
from backend.app.registry import iter_registry_rows  # noqa: E402

RESULT = ROOT / "docs" / "research" / "iteration-13-registry-readback.json"
PROGRESS = ITERATION / "readback-progress.json"
PAGE_LIMIT = 1000


def get_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def expected_records(asset: Any) -> dict[str, str]:
    records: dict[str, str] = {}
    for row in iter_registry_rows(asset.filename, asset.content, asset.gate["registry_key_field"], asset.name_field):
        if row.parse_error or not row.source_key:
            raise ValueError(f"frozen source parser error in {asset.name}, row {row.row_number}: {row.parse_error}")
        if row.source_key in records:
            raise ValueError(f"duplicate frozen key in {asset.name}: {row.source_key}")
        records[row.source_key] = canonical_hash({
            "entity_type": asset.entity_type,
            "source_key": row.source_key,
            "name": row.name,
            "attributes": row.attributes,
        })
    if len(records) != asset.rows:
        raise ValueError(f"frozen record count mismatch for {asset.name}: {len(records)} != {asset.rows}")
    return records


def verify_metadata(record: dict[str, Any], asset: Any, dataset_id: str) -> None:
    expected = {
        "dataset_id": dataset_id,
        "dataset_name": asset.name,
        "entity_type": asset.entity_type,
        "source_url": asset.gate["source_url_or_record"],
        "data_as_of": asset.data_as_of,
        "rights_state": "documented",
        "terms_label": asset.terms_label,
        "sha256": asset.logical_sha256,
    }
    for key, value in expected.items():
        if record.get(key) != value:
            raise ValueError(f"Registry {key} mismatch in {asset.name}: {record.get(key)!r} != {value!r}")


def one_readback(api_base: str, asset: Any, dataset_id: str, expected: dict[str, str], pass_number: int) -> dict[str, Any]:
    ordered_keys = hashlib.sha256()
    ordered_records = hashlib.sha256()
    seen: set[str] = set()
    returned = 0
    observed_total: int | None = None
    offset = 0
    pages = 0
    while observed_total is None or offset < observed_total:
        query = urllib.parse.urlencode({"dataset_id": dataset_id, "limit": PAGE_LIMIT, "offset": offset})
        page = get_json(f"{api_base}/api/v1/registry/entities?{query}")
        if int(page.get("offset", -1)) != offset or int(page.get("limit", -1)) != PAGE_LIMIT:
            raise ValueError(f"Registry pagination metadata mismatch in {asset.name}, offset {offset}")
        total = int(page.get("count", -1))
        if observed_total is None:
            observed_total = total
            if observed_total != asset.rows:
                raise ValueError(f"Registry dataset count mismatch for {asset.name}: {observed_total} != {asset.rows}")
        elif observed_total != total:
            raise ValueError(f"Registry count changed during readback for {asset.name}: {observed_total} != {total}")
        items = page.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError(f"empty or malformed Registry page in {asset.name}, offset {offset}")
        for record in items:
            key = record.get("source_key")
            if not isinstance(key, str) or not key:
                raise ValueError(f"missing source key in Registry readback for {asset.name}")
            if key in seen:
                raise ValueError(f"duplicate source key in Registry readback for {asset.name}: {key}")
            seen.add(key)
            expected_record_hash = expected.get(key)
            if expected_record_hash is None:
                raise ValueError(f"unexpected Registry source key in {asset.name}: {key}")
            verify_metadata(record, asset, dataset_id)
            actual_record_hash = canonical_hash({
                "entity_type": record.get("entity_type"),
                "source_key": key,
                "name": record.get("name"),
                "attributes": record.get("attributes"),
            })
            if actual_record_hash != expected_record_hash:
                raise ValueError(f"full source record mismatch in {asset.name}, key {key}")
            key_bytes = key.encode("utf-8")
            ordered_keys.update(key_bytes + b"\n")
            ordered_records.update(key_bytes + b"\0" + actual_record_hash.encode("ascii") + b"\n")
            returned += 1
        if len(items) > PAGE_LIMIT:
            raise ValueError(f"Registry page exceeded limit in {asset.name}, offset {offset}")
        offset += len(items)
        pages += 1
    if returned != asset.rows or len(seen) != asset.rows or seen != expected.keys():
        raise ValueError(f"missing or extra Registry records in {asset.name}: returned={returned}, expected={asset.rows}")
    return {
        "pass": pass_number, "pages": pages, "rows": returned,
        "ordered_source_keys_sha256": ordered_keys.hexdigest(),
        "ordered_full_record_hashes_sha256": ordered_records.hexdigest(),
        "metadata_matches": True, "unique_keys": len(seen),
    }


def write_progress(payload: dict[str, Any]) -> None:
    PROGRESS.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-base", default=API_DEFAULT)
    args = parser.parse_args()
    parsed = urllib.parse.urlparse(args.api_base)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Iteration 13 readbacks are restricted to the local loopback Registry")
    api_base = args.api_base.rstrip("/")

    health = get_json(f"{api_base}/api/v1/health")
    if health.get("status") != "ok" or health.get("database") != "ok":
        raise RuntimeError(f"Registry health is not ready: {health}")
    assets = prepare_assets()
    dataset_payload = get_json(f"{api_base}/api/v1/registry/datasets")
    current = {row["name"]: row for row in dataset_payload.get("items", [])}
    if len(current) != int(dataset_payload.get("count", -1)):
        raise ValueError("Registry dataset list count does not match its rows")

    started = datetime.now(timezone.utc).isoformat()
    results: list[dict[str, Any]] = []
    write_progress({"plan_revision": "iter13-plan-r3", "state": "reading", "started_at_utc": started, "results": results})
    for index, asset in enumerate(assets, start=1):
        metadata = current.get(asset.name)
        if not metadata:
            raise ValueError(f"candidate dataset is missing from Registry: {asset.name}")
        if metadata.get("sha256") != asset.logical_sha256 or int(metadata.get("entity_count") or 0) != asset.rows:
            raise ValueError(f"Registry dataset-list hash/count mismatch: {asset.name}")
        dataset_id = metadata["dataset_id"]
        expected = expected_records(asset)
        print(f"[{index}/{len(assets)}] two full reads: {asset.name} ({asset.rows} rows)", flush=True)
        first = one_readback(api_base, asset, dataset_id, expected, 1)
        second = one_readback(api_base, asset, dataset_id, expected, 2)
        if first["ordered_source_keys_sha256"] != second["ordered_source_keys_sha256"]:
            raise ValueError(f"ordered source keys changed between readbacks: {asset.name}")
        if first["ordered_full_record_hashes_sha256"] != second["ordered_full_record_hashes_sha256"]:
            raise ValueError(f"ordered full records changed between readbacks: {asset.name}")
        result = {
            "name": asset.name, "dataset_id": dataset_id,
            "entity_count": asset.rows, "logical_sha256": asset.logical_sha256,
            "source_url": asset.gate["source_url_or_record"], "rights_state": "documented",
            "terms_label": asset.terms_label, "data_as_of": asset.data_as_of,
            "readbacks": [first, second], "status": "pass",
        }
        results.append(result)
        write_progress({"plan_revision": "iter13-plan-r3", "state": "reading", "started_at_utc": started, "results": results})
        print(f"  pass1_pages={first['pages']} pass2_pages={second['pages']} ordered_key_sha256={first['ordered_source_keys_sha256']}", flush=True)

    expected_names = {asset.name for asset in assets}
    present_names = expected_names & set(current)
    if len(present_names) != len(assets):
        raise ValueError("Registry candidate dataset set changed during the readback run")
    completed = {
        "schema": "openenergy-iteration13-registry-readback-v1",
        "plan_revision": "iter13-plan-r3",
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "api_base": api_base,
        "registry_dataset_count_after_import": int(dataset_payload["count"]),
        "candidate_dataset_count": len(results),
        "candidate_row_count": sum(row["entity_count"] for row in results),
        "readbacks_per_dataset": 2,
        "pagination_limit": PAGE_LIMIT,
        "rejected_rows": 0,
        "dataset_results": results,
        "status": "pass",
    }
    RESULT.write_text(json.dumps(completed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_progress(completed)
    print(json.dumps({key: value for key, value in completed.items() if key != "dataset_results"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
