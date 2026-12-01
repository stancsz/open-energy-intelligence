"""Refresh the repository's public-data import ledger from Registry readback."""

from __future__ import annotations

import argparse
import csv
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "research" / "public-data-import-results.csv"
FIELDS = (
    "dataset_id", "name", "entity_count", "entity_types", "sha256", "source_url", "rights_state", "terms_label"
)


def get_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "OpenEnergyRegistryLedger/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise RuntimeError(f"Registry API returned HTTP {exc.code}: {detail}") from None
    if not isinstance(payload, dict):
        raise ValueError("Registry API response must be a JSON object")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-base", default="http://127.0.0.1:4173", help="local application base URL")
    args = parser.parse_args()

    base = args.api_base.rstrip("/")
    health = get_json(f"{base}/api/v1/health")
    if health.get("status") != "ok" or health.get("database") != "ok":
        raise RuntimeError(f"Registry health is not ready: {health}")
    response = get_json(f"{base}/api/v1/registry/datasets")
    items = response.get("items")
    if not isinstance(items, list) or response.get("count") != len(items):
        raise ValueError("Registry dataset count does not match its returned items")

    rows = []
    for item in sorted(items, key=lambda row: (str(row.get("name", "")).casefold(), row.get("dataset_id", ""))):
        if not all(item.get(field) is not None for field in ("dataset_id", "name", "entity_count", "sha256", "source_url", "rights_state", "terms_label")):
            raise ValueError(f"Registry dataset entry is missing a required ledger field: {item}")
        rows.append({
            "dataset_id": item["dataset_id"],
            "name": item["name"],
            "entity_count": item["entity_count"],
            "entity_types": ";".join(item.get("entity_types") or []),
            "sha256": item["sha256"],
            "source_url": item["source_url"],
            "rights_state": item["rights_state"],
            "terms_label": item["terms_label"],
        })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n", quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)
    total_entities = sum(int(row["entity_count"]) for row in rows)
    unique_hashes = len({row["sha256"] for row in rows})
    print(f"output={OUTPUT.relative_to(ROOT)} datasets={len(rows)} rows={total_entities} unique_hashes={unique_hashes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
