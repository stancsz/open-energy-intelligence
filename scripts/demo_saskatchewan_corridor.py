#!/usr/bin/env python3
"""Start an isolated local demo, import a bounded public snapshot, and write a benchmark receipt.

The dedicated Compose project keeps its own PostGIS volume. It never resets or
deletes another workspace. Raw downloads and generated receipts stay in the
Git-ignored data/reference/downloads tree.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BBOX = "-108.5,52,-107.5,53"
PINNED_SOURCE_HASHES = {
    "pipelines": "91b409d8404369a418b066b25bb5f15d78abf13653d04b9aa33fbd7dcf60ff20",
    "incidents": "6eea44eeb8ba4a4a3d7f475830f51fa8fa780a7c23f9ec6a9de1ffca89c2fd8a",
}
PINNED_GEOMETRY_COUNTS = {"LINESTRING": 44, "POINT": 53}


class DemoError(RuntimeError):
    pass


def _request(url: str, *, method: str = "GET", payload: Any = None, timeout: int = 30) -> bytes:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json, text/csv, application/geo+json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DemoError(f"request failed for {url}: {exc}") from None


def _json(url: str, *, method: str = "GET", payload: Any = None) -> dict[str, Any]:
    try:
        result = json.loads(_request(url, method=method, payload=payload).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DemoError(f"service returned invalid JSON: {exc}") from None
    if not isinstance(result, dict):
        raise DemoError("service JSON root must be an object")
    return result


def _compose(project: str, env: dict[str, str], *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["docker", "compose", "-p", project, *args], cwd=ROOT, env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    if check and result.returncode:
        raise DemoError(f"docker compose {' '.join(args)} failed:\n{result.stdout[-4000:]}")
    return result


def _port_available(port: int) -> bool:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _check(name: str, condition: bool, detail: str, receipt: dict[str, Any], started: float) -> None:
    result = {"name": name, "status": "passed" if condition else "failed", "detail": detail,
              "elapsed_seconds": round(time.perf_counter() - started, 3)}
    receipt["tasks"].append(result)
    if not condition:
        raise DemoError(f"{name} failed: {detail}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="oe-corridor-demo", help="dedicated Compose project name")
    parser.add_argument("--web-port", type=int, default=4174)
    parser.add_argument("--db-port", type=int, default=15433)
    parser.add_argument("--bbox", default=DEFAULT_BBOX, help="bounded WGS84 west,south,east,north")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/reference/downloads/saskatchewan-corridor-demo")
    parser.add_argument("--no-browser", action="store_true", help="do not open the local app after the run")
    args = parser.parse_args()

    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,45}", args.project) or args.project == "openenergy-intelligence":
        parser.error("--project must be a distinct lowercase Compose project name")
    if not 1024 <= args.web_port <= 65535 or not 1024 <= args.db_port <= 65535 or args.web_port == args.db_port:
        parser.error("web and database ports must be distinct values between 1024 and 65535")
    if not _port_available(args.web_port) or not _port_available(args.db_port):
        parser.error("a requested local port is already in use; choose another --web-port or --db-port")
    output_dir = args.output_dir.expanduser().resolve()
    if not output_dir.is_relative_to(ROOT / "data/reference/downloads"):
        parser.error("--output-dir must remain under the Git-ignored data/reference/downloads directory")

    base_url = f"http://127.0.0.1:{args.web_port}"
    volume_name = f"{args.project}_openenergy_db"
    volume_check = subprocess.run(["docker", "volume", "inspect", volume_name], cwd=ROOT,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fresh_volume = volume_check.returncode != 0
    env = os.environ.copy()
    env["WEB_PORT"] = str(args.web_port)
    env["DB_PORT"] = str(args.db_port)
    started_at = datetime.now(timezone.utc).isoformat()
    receipt: dict[str, Any] = {
        "schema_version": "openenergy.local-benchmark/v1",
        "started_at": started_at,
        "project": args.project,
        "base_url": base_url,
        "fresh_database_volume": fresh_volume,
        "bbox_wgs84": args.bbox,
        "tasks": [],
        "status": "running",
    }
    receipt_path = output_dir / "local-benchmark.json"
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        started = time.perf_counter()
        _compose(args.project, env, "up", "-d", "--build")
        deadline = time.monotonic() + 240
        health: dict[str, Any] | None = None
        while time.monotonic() < deadline:
            try:
                health = _json(f"{base_url}/api/v1/health")
                if health.get("status") == "ok" and health.get("database") == "ok":
                    break
            except DemoError:
                time.sleep(2)
        _check("isolated compose startup", bool(health and health.get("status") == "ok" and health.get("database") == "ok"),
               f"health={health}; fresh_database_volume={fresh_volume}", receipt, started)

        initial_summary = _json(f"{base_url}/api/v1/summary")
        if fresh_volume and initial_summary.get("asset_count") != 0:
            raise DemoError("new Compose volume was expected to start empty but the API reports existing assets")
        receipt["empty_start_asset_count"] = initial_summary.get("asset_count")

        started = time.perf_counter()
        importer = ROOT / "scripts/import_saskatchewan_corridor.py"
        result = subprocess.run(
            [sys.executable, str(importer), "--bbox", args.bbox, "--api", base_url, "--output-dir", str(output_dir), "--no-import"],
            cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        if result.returncode:
            raise DemoError(f"public snapshot acquisition/preflight failed:\n{result.stdout[-4000:]}")
        manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
        total_features = int(manifest.get("total_features", 0))
        observed_hashes = {layer.get("key"): layer.get("geojson_sha256") for layer in manifest.get("layers", [])}
        snapshot_is_pinned = observed_hashes == PINNED_SOURCE_HASHES and total_features == sum(PINNED_GEOMETRY_COUNTS.values())
        documented = all(layer.get("rights_state") == "documented" and layer.get("rejected_feature_count") == 0 for layer in manifest.get("layers", []))
        if not snapshot_is_pinned or not documented:
            raise DemoError(f"public snapshot differs from the reviewed pin or lacks documented rights; no rows imported; observed hashes={observed_hashes}")
        result = subprocess.run(
            [sys.executable, str(importer), "--bbox", args.bbox, "--api", base_url, "--output-dir", str(output_dir), "--import-snapshot"],
            cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        if result.returncode:
            raise DemoError(f"validated snapshot import failed:\n{result.stdout[-4000:]}")
        manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
        receipts_ok = all(layer.get("import_receipt", {}).get("accepted_rows") == layer.get("accepted_key_count")
                          and layer.get("import_receipt", {}).get("rejected_rows") == 0 for layer in manifest.get("layers", []))
        _check("pinned documented-rights public import", receipts_ok,
               f"{total_features} rows; hashes={observed_hashes}; preflight completed before local import", receipt, started)

        started = time.perf_counter()
        bbox_params = urllib.parse.urlencode({"bbox": args.bbox, "limit": 1000})
        assets = _json(f"{base_url}/api/v1/assets?{bbox_params}")
        items = assets.get("items", [])
        geometry_counts: dict[str, int] = {}
        for item in items:
            geometry_counts[item["geometry_type"]] = geometry_counts.get(item["geometry_type"], 0) + 1
        # The API and import manifest are the authority for the current snapshot; this
        # also detects an unexpected layer drift instead of silently changing counts.
        details: dict[str, Any] = {}
        for record_type in ("pipeline", "reported_incident"):
            found = _json(f"{base_url}/api/v1/assets?{urllib.parse.urlencode({'bbox': args.bbox, 'record_type': record_type, 'limit': 1})}")
            if found.get("count", 0):
                details[record_type] = _json(f"{base_url}/api/v1/assets/{found['items'][0]['id']}")
        detail_ok = set(details) == {"pipeline", "reported_incident"} and all(
            item.get("source_url") and item.get("sha256") and item.get("terms_label") and item.get("location_granularity")
            for item in details.values()
        )
        detail_ok = detail_ok and "best-fit" in details.get("pipeline", {}).get("location_granularity", "").lower()
        detail_ok = detail_ok and "centroid" in details.get("reported_incident", {}).get("location_granularity", "").lower()
        pipeline_licenses = {str(item.get("attributes", {}).get("LICENCENUMBER") or "").strip()
                             for item in items if item.get("record_type") == "pipeline"}
        linked_incident = next((item for item in items if item.get("record_type") == "reported_incident"
                                and str(item.get("attributes", {}).get("SOURCELICENCENUMBER") or "").strip() in pipeline_licenses
                                and str(item.get("attributes", {}).get("SOURCELICENCENUMBER") or "").strip()), None)
        candidate_info = _json(f"{base_url}/api/v1/assets/{linked_incident['id']}/link-candidates") if linked_incident else {}
        candidate_ok = bool(candidate_info.get("candidate_count", 0)) and candidate_info.get("automatic_link_created") is False
        detail_ok = detail_ok and candidate_ok
        manifest_geometry_counts = {
            "LINESTRING": next((layer["accepted_key_count"] for layer in manifest["layers"] if layer["key"] == "pipelines"), 0),
            "POINT": next((layer["accepted_key_count"] for layer in manifest["layers"] if layer["key"] == "incidents"), 0),
        }
        _check("source and location-quality inspection", detail_ok,
               f"details expose source/terms/digest/precision; exact incident licence field yields {candidate_info.get('candidate_count', 0)} unconfirmed segment candidate(s)", receipt, started)
        _check("exact bounded AOI read", assets.get("count") == total_features and geometry_counts == manifest_geometry_counts == PINNED_GEOMETRY_COUNTS,
               f"API={assets.get('count')} {geometry_counts}; manifest={total_features} {manifest_geometry_counts}", receipt, started)

        started = time.perf_counter()
        export_query = urllib.parse.urlencode({"bbox": args.bbox})
        feature_payload = _request(f"{base_url}/api/v1/export?format=geojson&{export_query}")
        csv_payload = _request(f"{base_url}/api/v1/export?format=csv&{export_query}")
        case_payload = _request(f"{base_url}/api/v1/cases/export?{export_query}")
        geojson_doc = json.loads(feature_payload.decode("utf-8"))
        case_doc = json.loads(case_payload.decode("utf-8"))
        csv_rows = list(csv.DictReader(io.StringIO(csv_payload.decode("utf-8-sig"))))
        geo_keys = {(feature["properties"]["dataset_id"], feature["properties"]["source_key"]) for feature in geojson_doc.get("features", [])}
        csv_keys = {(row["dataset_id"], row["source_key"]) for row in csv_rows}
        case_meta = case_doc.get("openenergy_case", {})
        case_keys = {(row["dataset_id"], row["source_key"]) for row in case_meta.get("selection", {}).get("source_records", [])}
        provenance_ok = all(feature["properties"].get("sha256") and feature["properties"].get("source_url") and feature["properties"].get("rights_state") for feature in geojson_doc.get("features", []))
        export_ok = len(geo_keys) == total_features and geo_keys == csv_keys == case_keys and provenance_ok
        _check("matched exports and auditable case bundle", export_ok,
               f"{len(geo_keys)} matching keys; case bytes SHA-256={hashlib.sha256(case_payload).hexdigest()}", receipt, started)
        (output_dir / "saskatchewan-corridor-case.geojson").write_bytes(case_payload)
        receipt["case_bundle"] = {
            "file": "saskatchewan-corridor-case.geojson",
            "sha256": hashlib.sha256(case_payload).hexdigest(),
            "record_count": len(case_keys),
            "source_hashes": sorted({source["sha256"] for source in case_meta.get("sources", [])}),
        }
        receipt["exports"] = {
            "csv_sha256": hashlib.sha256(csv_payload).hexdigest(),
            "geojson_sha256": hashlib.sha256(feature_payload).hexdigest(),
        }

        started = time.perf_counter()
        workflow_catalog = _json(f"{base_url}/api/v1/workflows")
        workflow = next((item for item in workflow_catalog.get("items", []) if item.get("workflow_id") == "production-forecast"), None)
        if not workflow or not isinstance(workflow.get("example"), dict):
            raise DemoError("versioned production-forecast example is unavailable")
        run = _json(f"{base_url}/api/v1/workflow-runs", method="POST", payload={"workflow_id": workflow["workflow_id"], "inputs": workflow["example"], "source_refs": []})
        calculation_ok = bool(run.get("workflow_version") and run.get("engine_version") and isinstance(run.get("output", {}).get("unit_basis"), dict))
        _check("versioned reproducible calculation", calculation_ok,
               f"workflow={run.get('workflow_id')} contract={run.get('workflow_version')} engine={run.get('engine_version')} units={run.get('output', {}).get('unit_basis')}", receipt, started)
        receipt["workflow_run"] = {"run_id": run["run_id"], "workflow_id": run["workflow_id"],
                                   "workflow_version": run["workflow_version"], "engine_version": run["engine_version"],
                                   "input_sha256": run["input_sha256"], "output_sha256": run["output_sha256"]}
        receipt["import_manifest"] = "manifest.json"
        receipt["status"] = "passed"
        receipt["finished_at"] = datetime.now(timezone.utc).isoformat()
        (output_dir / "local-benchmark.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Local demo passed: {total_features} spatial records ({geometry_counts})")
        print(f"Case bundle: {output_dir / 'saskatchewan-corridor-case.geojson'}")
        print(f"Benchmark receipt: {receipt_path}")
        print(f"Open the area view: {base_url}/?demo=saskatchewan-corridor")
        print(f"Stop this isolated workspace with: docker compose -p {args.project} down")
        if not args.no_browser:
            webbrowser.open(f"{base_url}/?demo=saskatchewan-corridor")
        return 0
    except (DemoError, OSError, KeyError, TypeError, ValueError) as exc:
        receipt["status"] = "failed"
        receipt["failure"] = str(exc)
        receipt["finished_at"] = datetime.now(timezone.utc).isoformat()
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Local demo failed: {exc}", file=sys.stderr)
        print(f"Partial receipt: {receipt_path}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
