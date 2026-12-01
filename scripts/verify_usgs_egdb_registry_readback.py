"""Compare every imported USGS EGDB Texas Registry record with its source CSV."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
SOURCES = (
    {
        "name": "USGS Energy Geochemistry Database v2.0 (Texas samples)",
        "entity_type": "geochemistry_sample",
        "csv": DOWNLOADS / "usgs_egdb_v2_texas_samples.csv",
        "manifest": DOWNLOADS / "usgs_egdb_v2_texas_samples.manifest.json",
        "expected_rows": 6_164,
    },
    {
        "name": "USGS Energy Geochemistry Database v2.0 (Texas analyses)",
        "entity_type": "geochemistry_analysis",
        "csv": DOWNLOADS / "usgs_egdb_v2_texas_analysis.csv",
        "manifest": DOWNLOADS / "usgs_egdb_v2_texas_analysis.manifest.json",
        "expected_rows": 114_320,
    },
)
REPORT = DOWNLOADS / "usgs_egdb_v2_registry_readback.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_row_hash(row: dict[str, Any]) -> str:
    encoded = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def request_json(url: str, *, timeout: int = 180) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError(f"expected a JSON object from {url}")
            return payload
        except urllib.error.HTTPError as exc:
            detail = exc.read(2000).decode("utf-8", errors="replace")
            if exc.code < 500 or attempt == 2:
                raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from None
            last_error = exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt == 2:
                break
        time.sleep(2 ** attempt)
    raise RuntimeError(f"request failed after retries: {url}: {last_error}")


def read_expected(source: dict[str, Any], known_sample_keys: dict[str, str] | None = None) -> tuple[dict[str, str], dict[str, str], dict[str, Any], str]:
    manifest = json.loads(source["manifest"].read_text(encoding="utf-8"))
    output_hash = sha256_file(source["csv"])
    if output_hash != manifest.get("output_sha256"):
        raise ValueError(f"CSV digest differs from its extraction manifest: {source['csv'].name}")
    if manifest.get("registry_name") != source["name"]:
        raise ValueError(f"unexpected Registry name in manifest: {source['manifest'].name}")

    expected_hashes: dict[str, str] = {}
    collected_sample_keys: dict[str, str] = {}
    row_count = 0
    with source["csv"].open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "source_key" not in reader.fieldnames:
            raise ValueError(f"missing Registry source_key column: {source['csv'].name}")
        for row in reader:
            row_count += 1
            key = row.get("source_key") or ""
            if not key or key in expected_hashes:
                raise ValueError(f"missing or duplicate source_key in {source['csv'].name}: {key!r}")
            logical_row = int(row["source_row_number"])
            record_number = int(row["source_record_number"])
            physical_line = int(row["source_physical_line_number"])
            if logical_row != record_number + 1 or physical_line < logical_row:
                raise ValueError(f"invalid row/ordinal/physical-line provenance in {source['csv'].name}: {key}")

            if source["entity_type"] == "geochemistry_sample":
                composite = json.dumps(
                    [row["OrderID"], row["SampleNumber"]], ensure_ascii=False, separators=(",", ":")
                )
                if row["sample_composite_key"] != composite:
                    raise ValueError(f"sample composite key mismatch: {key}")
                if key != "USGS-EGDB-v2-SAMPLE:" + composite:
                    raise ValueError(f"sample Registry source key mismatch: {key}")
                collected_sample_keys[composite] = key
            else:
                expected_key = f"USGS-EGDB-v2-ANALYSIS:{row['source_zip_member']}:{logical_row}"
                if key != expected_key:
                    raise ValueError(f"analysis Registry source key does not preserve logical row: {key}")
                composite = row["sample_composite_key"]
                if known_sample_keys is None or row["sample_source_key"] != known_sample_keys.get(composite):
                    raise ValueError(f"analysis-to-sample key mismatch: {key}")
                if row["joined_sample_state"] != "Texas":
                    raise ValueError(f"non-Texas state on selected analysis record: {key}")

            expected_hashes[key] = canonical_row_hash(row)

    if row_count != source["expected_rows"] or row_count != manifest.get("record_count"):
        raise ValueError(f"record count mismatch in {source['csv'].name}: {row_count}")
    return expected_hashes, collected_sample_keys, manifest, output_hash


def read_dataset_metadata(api_base: str, source: dict[str, Any], manifest: dict[str, Any], output_hash: str) -> dict[str, Any]:
    data = request_json(f"{api_base}/api/v1/registry/datasets")
    matches = [item for item in data.get("items", []) if item.get("name") == source["name"]]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one Registry dataset named {source['name']}; found {len(matches)}")
    dataset = matches[0]
    expected = {
        "entity_count": source["expected_rows"],
        "sha256": output_hash,
        "rights_state": "documented",
        "terms_label": "CC0 1.0 Universal; source: U.S. Geological Survey",
        "data_as_of": manifest.get("data_as_of"),
        "source_url": manifest.get("source_page"),
    }
    for field, value in expected.items():
        if dataset.get(field) != value:
            raise ValueError(f"Registry metadata mismatch for {source['name']} field {field}: {dataset.get(field)!r} != {value!r}")
    if source["entity_type"] not in dataset.get("entity_types", []):
        raise ValueError(f"Registry entity type mismatch for {source['name']}")
    return dataset


def verify_readback(api_base: str, source: dict[str, Any], dataset: dict[str, Any], expected_hashes: dict[str, str], pass_number: int) -> dict[str, Any]:
    offset = 0
    total: int | None = None
    seen: set[str] = set()
    digest = hashlib.sha256()
    pages = 0
    url_root = f"{api_base}/api/v1/registry/entities"
    while total is None or offset < total:
        query = urllib.parse.urlencode({
            "dataset_id": dataset["dataset_id"],
            "entity_type": source["entity_type"],
            "limit": 1000,
            "offset": offset,
        })
        page = request_json(f"{url_root}?{query}")
        pages += 1
        page_total = int(page.get("count", -1))
        if total is None:
            total = page_total
        elif page_total != total:
            raise ValueError(f"API count changed during readback for {source['name']}: {total} -> {page_total}")
        if total != source["expected_rows"]:
            raise ValueError(f"API count mismatch for {source['name']}: {total}")
        items = page.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError(f"empty or invalid API page before end of {source['name']} at offset {offset}")
        for item in items:
            key = item.get("source_key") or ""
            if key in seen:
                raise ValueError(f"duplicate API source_key in pass {pass_number}: {key}")
            expected_hash = expected_hashes.get(key)
            if expected_hash is None:
                raise ValueError(f"API returned an unexpected source_key in pass {pass_number}: {key}")
            attributes = item.get("attributes")
            if not isinstance(attributes, dict):
                raise ValueError(f"API attributes are not an object for {key}")
            actual_hash = canonical_row_hash(attributes)
            if actual_hash != expected_hash:
                raise ValueError(f"row payload mismatch in pass {pass_number} for {key}: {actual_hash} != {expected_hash}")
            for field, value in (
                ("dataset_id", dataset["dataset_id"]),
                ("dataset_name", source["name"]),
                ("entity_type", source["entity_type"]),
                ("sha256", dataset["sha256"]),
                ("rights_state", "documented"),
                ("data_as_of", dataset.get("data_as_of")),
            ):
                if item.get(field) != value:
                    raise ValueError(f"API lineage metadata mismatch for {key}: {field}={item.get(field)!r}")
            seen.add(key)
            digest.update(key.encode("utf-8"))
            digest.update(b"\0")
            digest.update(actual_hash.encode("ascii"))
            digest.update(b"\n")
        offset += len(items)

    expected_keys = set(expected_hashes)
    if total is None or offset != total or seen != expected_keys:
        missing = len(expected_keys - seen)
        extra = len(seen - expected_keys)
        raise ValueError(f"full readback did not close for {source['name']}: rows={offset}, expected={total}, missing={missing}, extra={extra}")
    return {"pass": pass_number, "rows": len(seen), "pages": pages, "ordered_key_hash_sha256": digest.hexdigest()}


def verify_import_run(api_base: str, source: dict[str, Any], dataset: dict[str, Any], output_hash: str) -> dict[str, Any]:
    data = request_json(f"{api_base}/api/v1/imports?limit=100")
    matches = [
        row for row in data.get("items", [])
        if row.get("dataset_id") == dataset["dataset_id"] and row.get("sha256") == output_hash
    ]
    if not matches:
        raise ValueError(f"no import run found for {source['name']} and source hash")
    run = matches[0]
    for field, expected in (
        ("total_rows", source["expected_rows"]),
        ("accepted_rows", source["expected_rows"]),
        ("rejected_rows", 0),
        ("rights_state", "documented"),
    ):
        if run.get(field) != expected:
            raise ValueError(f"import run mismatch for {source['name']}: {field}={run.get(field)!r}")
    return {key: run.get(key) for key in ("import_id", "retrieved_at", "total_rows", "accepted_rows", "rejected_rows")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-base", default="http://127.0.0.1:4173")
    parser.add_argument("--passes", type=int, default=2, help="complete paginated readbacks per dataset")
    args = parser.parse_args()
    if not 1 <= args.passes <= 5:
        raise ValueError("--passes must be between 1 and 5")
    api_base = args.api_base.rstrip("/")
    health = request_json(f"{api_base}/api/v1/health")
    if health.get("status") != "ok" or health.get("database") != "ok":
        raise RuntimeError(f"Registry health is not ready: {health}")

    expected: dict[str, dict[str, str]] = {}
    manifests: dict[str, dict[str, Any]] = {}
    hashes: dict[str, str] = {}
    datasets: dict[str, dict[str, Any]] = {}
    sample_keys: dict[str, str] | None = None
    for source in SOURCES:
        expected[source["name"]], source_sample_keys, manifests[source["name"]], hashes[source["name"]] = read_expected(
            source, known_sample_keys=sample_keys
        )
        if source["entity_type"] == "geochemistry_sample":
            sample_keys = source_sample_keys
    if sample_keys is None:
        raise RuntimeError("sample key map was not built")
    analysis_source = next(item for item in SOURCES if item["entity_type"] == "geochemistry_analysis")
    analysis_count = 0
    linked_keys: set[str] = set()
    with analysis_source["csv"].open("r", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            analysis_count += 1
            composite = row["sample_composite_key"]
            if composite not in sample_keys or row["sample_source_key"] != sample_keys[composite]:
                raise ValueError(f"analysis references a missing/mismatched Texas sample: {row['source_key']}")
            linked_keys.add(composite)
    if len(sample_keys) != 6_164 or analysis_count != 114_320 or len(linked_keys) != 6_129 or len(sample_keys) - len(linked_keys) != 35:
        raise ValueError("independent Texas output join reconciliation did not close")

    results: list[dict[str, Any]] = []
    for source in SOURCES:
        dataset = read_dataset_metadata(api_base, source, manifests[source["name"]], hashes[source["name"]])
        datasets[source["name"]] = dataset
        import_run = verify_import_run(api_base, source, dataset, hashes[source["name"]])
        pass_results = [
            verify_readback(api_base, source, dataset, expected[source["name"]], pass_number)
            for pass_number in range(1, args.passes + 1)
        ]
        if len({item["ordered_key_hash_sha256"] for item in pass_results}) != 1:
            raise ValueError(f"API readback changed between passes for {source['name']}")
        results.append({
            "dataset_name": source["name"],
            "dataset_id": dataset["dataset_id"],
            "entity_type": source["entity_type"],
            "rights_state": dataset["rights_state"],
            "terms_label": dataset["terms_label"],
            "data_as_of": dataset.get("data_as_of"),
            "source_url": dataset["source_url"],
            "record_count": source["expected_rows"],
            "output_sha256": hashes[source["name"]],
            "import_run": import_run,
            "readback_passes": pass_results,
        })

    report = {
        "verified_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "api_base": api_base,
        "health": health,
        "plan_revision_sha256": "688cecbfbafe9ab328c43960e89fa81e73206b33a78281eb3fa52213e8039a66",
        "source_inspection_sha256": sha256_file(ROOT / "docs" / "research" / "iteration-12-source-inspection.json"),
        "logical_blank_csv_record_number_including_header": 109_559,
        "blank_record_physical_end_line_number": 109_604,
        "texas_join": {"samples": 6_164, "samples_with_analysis": 6_129, "samples_without_analysis": 35, "analysis_rows": 114_320, "join_failures": 0},
        "datasets": results,
        "status": "two complete row-hash API readbacks per dataset passed",
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for dataset in results:
        print(f"dataset={dataset['dataset_name']} rows={dataset['record_count']} passes={len(dataset['readback_passes'])} pages_each={dataset['readback_passes'][0]['pages']} output_sha256={dataset['output_sha256']}")
    print(f"readback_report={REPORT.relative_to(ROOT)} sha256={sha256_file(REPORT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
