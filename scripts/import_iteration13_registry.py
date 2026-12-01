"""Preflight or import the frozen Iteration 13 open-data Registry outputs.

The default invocation is preview-only. ``--apply`` posts only to a loopback
Registry and is idempotent for an identical dataset name/content hash.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ITERATION = ROOT / "data" / "reference" / "downloads" / "iteration13"
GATES = ROOT / "docs" / "research" / "iteration-13-output-gates.csv"
INSPECTION = ITERATION / "iteration13-source-inspection.json"
PROGRESS = ITERATION / "import-progress.json"
API_DEFAULT = "http://127.0.0.1:4173"


@dataclass(frozen=True)
class Asset:
    gate: dict[str, str]
    content: bytes
    entity_type: str
    name_field: str
    data_as_of: str
    terms_label: str
    logical_sha256: str
    rows: int

    @property
    def name(self) -> str:
        return self.gate["dataset_name"]

    @property
    def filename(self) -> str:
        return self.gate["import_filename"]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_gates() -> list[dict[str, str]]:
    with GATES.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def choose_entity_type(name: str) -> str:
    folded = name.casefold()
    if folded.startswith("usgs permian"):
        return "assessment_unit" if "assessment units" in folded else "upstream_assessment_observation"
    if folded.startswith("eia natural gas gross") or folded.startswith("statistics canada"):
        return "gas_supply_observation"
    if folded.startswith("eia u.s. natural-gas pipeline capacity"):
        return "pipeline_capacity_observation"
    if folded.startswith("cer pipeline throughput"):
        return "pipeline_flow_observation"
    if "financial information" in folded:
        return "pipeline_financial_observation"
    if "pipeline" in folded and "toll" in folded:
        return "pipeline_toll_observation"
    raise ValueError(f"no explicit Registry entity type for {name!r}")


def choose_name_field(name: str, fields: set[str]) -> str:
    folded = name.casefold()
    if folded.startswith("usgs permian"):
        candidates = ("AssessmentUnitName", "ASSESSNAME", "ASSESSAREANAME", "AssessmentUnitNumber")
    elif folded.startswith("eia natural gas gross"):
        candidates = ("series_label",)
    elif folded.startswith("eia u.s. natural-gas pipeline capacity"):
        candidates = ("pipeline",)
    elif folded.startswith("cer pipeline throughput"):
        candidates = ("Pipeline",)
    elif "financial information" in folded:
        candidates = ("Pipeline name",)
    elif "pipeline" in folded and "toll" in folded:
        candidates = ("Pipeline Name",)
    elif folded.startswith("statistics canada"):
        candidates = ("Supply and disposition",)
    else:
        candidates = ()
    selected = next((candidate for candidate in candidates if candidate in fields), None)
    if selected is None:
        raise ValueError(f"no reviewed display/name field found for {name!r}; candidates={candidates}")
    return selected


def normalize_as_of(raw: str) -> str:
    value = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value).isoformat()
    release_date = re.search(r"(?:published|release)\s+(\d{4}-\d{2}-\d{2})", value, re.I)
    if release_date:
        return date.fromisoformat(release_date.group(1)).isoformat()
    if re.fullmatch(r"\d{4}-\d{2}", value):
        year, month = map(int, value.split("-"))
        next_month = date(year + (month == 12), month % 12 + 1, 1)
        return (next_month.fromordinal(next_month.toordinal() - 1)).isoformat()
    if re.fullmatch(r"\d{4}", value):
        return f"{value}-12-31"
    raise ValueError(f"cannot normalize data_as_of value {raw!r}")


def prepare_assets() -> list[Asset]:
    if not INSPECTION.is_file():
        raise FileNotFoundError(f"source inspection is missing: {INSPECTION}")
    inspection = json.loads(INSPECTION.read_text(encoding="utf-8"))
    if inspection.get("plan_revision") != "iter13-plan-r3":
        raise ValueError("source inspection is not for the accepted iter13-plan-r3 revision")
    if inspection.get("registry_imported") is not False or inspection.get("key_and_size_gate") != "pass":
        raise ValueError("source inspection does not show a passing pre-import gate")

    gates = read_gates()
    if len(gates) != 20:
        raise ValueError(f"expected exactly 20 frozen output gates, got {len(gates)}")
    assets: list[Asset] = []
    names: set[str] = set()
    for gate in gates:
        name = gate["dataset_name"]
        if name in names:
            raise ValueError(f"duplicate dataset name in gate table: {name}")
        names.add(name)
        compressed = (ITERATION / gate["output_file"]).read_bytes()
        if len(compressed) != int(gate["output_bytes"]) or sha256(compressed) != gate["output_sha256"]:
            raise ValueError(f"compressed artifact size/hash mismatch: {gate['output_file']}")
        if gate["output_encoding"] == "gzip":
            content = gzip.decompress(compressed)
        elif gate["output_encoding"] in ("identity", "none", ""):
            content = compressed
        else:
            raise ValueError(f"unsupported artifact encoding: {gate['output_encoding']}")
        if len(content) != int(gate["logical_output_bytes"]):
            raise ValueError(f"logical artifact byte count mismatch: {gate['logical_output_file']}")
        logical_hash = sha256(content)
        if logical_hash != gate["logical_output_sha256"]:
            raise ValueError(f"logical artifact SHA-256 mismatch: {gate['logical_output_file']}")

        key_field = gate["registry_key_field"]
        if gate["import_content_type"] == "text/csv":
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise ValueError(f"Registry CSV is not UTF-8: {gate['logical_output_file']}") from None
            reader = csv.DictReader(io.StringIO(text, newline=""))
            fields = set(reader.fieldnames or [])
            parsed_rows = list(reader)
        elif gate["import_content_type"] == "application/geo+json":
            document = json.loads(content.decode("utf-8-sig"))
            if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
                raise ValueError(f"Registry GeoJSON is not a FeatureCollection: {gate['logical_output_file']}")
            parsed_rows = document["features"]
            properties = parsed_rows[0].get("properties", {}) if parsed_rows else {}
            fields = set(properties)
        else:
            raise ValueError(f"unsupported import content type: {gate['import_content_type']}")
        if key_field != "source_key" or not parsed_rows:
            raise ValueError(f"unexpected Registry key or empty output in {gate['logical_output_file']}")
        if gate["import_content_type"] == "text/csv" and key_field not in fields:
            raise ValueError(f"CSV is missing its Registry key field: {gate['logical_output_file']}")
        if len(parsed_rows) != int(gate["rows"]):
            raise ValueError(f"row count mismatch: {gate['logical_output_file']}")

        # Reuse the API parser as a preflight so upload and Registry semantics match.
        from backend.app.registry import iter_registry_rows

        name_field = choose_name_field(name, fields)
        rows = list(iter_registry_rows(gate["import_filename"], content, key_field, name_field))
        if len(rows) != int(gate["rows"]):
            raise ValueError(f"Registry parser row count mismatch: {gate['logical_output_file']}")
        seen: set[str] = set()
        for row in rows:
            if row.parse_error or not row.source_key:
                raise ValueError(f"Registry parser rejected {gate['logical_output_file']} row {row.row_number}: {row.parse_error}")
            if row.source_key in seen:
                raise ValueError(f"duplicate Registry key in {gate['logical_output_file']}: {row.source_key}")
            seen.add(row.source_key)

        landing = gate["source_url_or_record"].strip()
        parsed_url = urllib.parse.urlparse(landing)
        if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc or parsed_url.query or parsed_url.fragment:
            raise ValueError(f"source landing page is not a clean public URL: {landing}")
        terms = f"{gate['reuse_terms'].strip()}; source: {gate['publisher'].strip()}"
        if len(terms) > 240:
            raise ValueError(f"terms and attribution exceed Registry field length for {name}")
        if len(name) > 160:
            raise ValueError(f"Registry dataset name exceeds 160 characters: {name}")

        assets.append(Asset(
            gate=gate,
            content=content,
            entity_type=choose_entity_type(name),
            name_field=name_field,
            data_as_of=normalize_as_of(gate["data_as_of"]),
            terms_label=terms,
            logical_sha256=logical_hash,
            rows=len(rows),
        ))
    return assets


def request_json(url: str, *, method: str = "GET", body: bytes | None = None,
                 headers: dict[str, str] | None = None) -> dict[str, Any]:
    request = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(5000).decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from None


def multipart(fields: dict[str, str], filename: str, content: bytes) -> tuple[str, bytes]:
    boundary = "----Iteration13Registry" + uuid.uuid4().hex
    body: list[bytes] = []
    for key, value in fields.items():
        body.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n".encode("ascii")
            + value.encode("utf-8") + b"\r\n"
        )
    content_type = "text/csv" if filename.casefold().endswith(".csv") else "application/geo+json"
    body.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {content_type}\r\n\r\n".encode("ascii") + content + b"\r\n"
    )
    body.append(f"--{boundary}--\r\n".encode("ascii"))
    return boundary, b"".join(body)


def write_progress(payload: dict[str, Any]) -> None:
    PROGRESS.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def apply_imports(assets: list[Asset], api_base: str) -> dict[str, Any]:
    parsed_base = urllib.parse.urlparse(api_base)
    if parsed_base.scheme != "http" or parsed_base.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Iteration 13 imports are restricted to the local loopback Registry")
    health = request_json(f"{api_base}/api/v1/health")
    if health.get("status") != "ok" or health.get("database") != "ok":
        raise RuntimeError(f"Registry health is not ready: {health}")
    current = request_json(f"{api_base}/api/v1/registry/datasets")
    existing = {row["name"]: row for row in current.get("items", [])}
    results: list[dict[str, Any]] = []
    write_progress({"plan_revision": "iter13-plan-r3", "state": "importing", "results": results})

    for index, asset in enumerate(assets, start=1):
        prior = existing.get(asset.name)
        if prior:
            if prior.get("sha256") != asset.logical_sha256:
                raise RuntimeError(f"same-name Registry dataset has a different logical hash: {asset.name}")
            if int(prior.get("entity_count") or 0) != asset.rows:
                raise RuntimeError(f"same-hash Registry dataset has a different row count: {asset.name}")
            results.append({
                "name": asset.name, "dataset_id": prior.get("dataset_id"),
                "entity_count": int(prior.get("entity_count") or 0),
                "sha256": asset.logical_sha256, "state": "already-imported-identical-hash",
            })
            write_progress({"plan_revision": "iter13-plan-r3", "state": "importing", "results": results})
            continue

        print(f"[{index}/{len(assets)}] importing {asset.name} ({asset.rows} rows)", flush=True)
        fields = {
            "name": asset.name,
            "entity_type": asset.entity_type,
            "source_key_field": asset.gate["registry_key_field"],
            "name_field": asset.name_field,
            "source_url": asset.gate["source_url_or_record"],
            "data_as_of": asset.data_as_of,
            "rights_state": "documented",
            "terms_label": asset.terms_label,
        }
        boundary, body = multipart(fields, asset.filename, asset.content)
        response = request_json(
            f"{api_base}/api/v1/registry/import", method="POST", body=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        if response.get("sha256") != asset.logical_sha256 or response.get("total_rows") != asset.rows:
            raise RuntimeError(f"Registry import hash/count differs from frozen artifact: {asset.name}: {response}")
        if response.get("accepted_rows") != asset.rows or response.get("rejected_rows") != 0:
            raise RuntimeError(f"Registry rejected rows from {asset.name}: {response}")
        saved = {
            "name": asset.name, "dataset_id": response.get("dataset_id"),
            "import_id": response.get("import_id"), "entity_type": asset.entity_type,
            "name_field": asset.name_field, "entity_count": response.get("accepted_rows"),
            "sha256": response.get("sha256"), "state": "imported",
        }
        results.append(saved)
        existing[asset.name] = {"sha256": asset.logical_sha256, **saved}
        write_progress({"plan_revision": "iter13-plan-r3", "state": "importing", "results": results})
        print(f"  accepted={response['accepted_rows']} rejected={response['rejected_rows']} dataset_id={response['dataset_id']}", flush=True)

    total_rows = sum(int(row["entity_count"]) for row in results)
    summary = {
        "plan_revision": "iter13-plan-r3", "state": "imported",
        "datasets": len(results), "rows": total_rows,
        "newly_imported": sum(row["state"] == "imported" for row in results),
        "already_identical": sum(row["state"] == "already-imported-identical-hash" for row in results),
        "rejected_rows": 0, "results": results,
    }
    write_progress(summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="POST the preflighted outputs to the local Registry")
    parser.add_argument("--api-base", default=API_DEFAULT, help="local proxy base URL")
    args = parser.parse_args()
    assets = prepare_assets()
    print(f"revision=iter13-plan-r3 outputs={len(assets)} rows={sum(a.rows for a in assets)} logical_bytes={sum(len(a.content) for a in assets)}")
    for asset in assets:
        print(f"READY {asset.name} rows={asset.rows} entity={asset.entity_type} name_field={asset.name_field} as_of={asset.data_as_of} sha256={asset.logical_sha256}")
    if not args.apply:
        print("PREVIEW ONLY: pass --apply to import these exact preflighted logical files")
        return 0
    result = apply_imports(assets, args.api_base.rstrip("/"))
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
