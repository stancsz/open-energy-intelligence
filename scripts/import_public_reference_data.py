"""Preflight and optionally import documented-open reference data to Registry.

The default mode only validates local artifacts. Use --apply to POST them to a
running local Registry. The BCER well-application artifact is held out because
its public catalog, service item, and licence metadata conflict on reuse terms.
"""

from __future__ import annotations

import argparse
import hashlib
import json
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

from backend.app.registry import RegistryFormatError, iter_registry_rows, validate_entity_type


REFERENCE = ROOT / "data" / "reference"
HELD_OUTPUTS = {
    "canada/bc/well_surface_hole_applications.geojson":
        "BCER item restriction note conflicts with the open catalogue/licence; terms require reconciliation."
}
LEGACY_MAPPINGS = {
    "eia860_2025_texas_plant_registry.csv": ("power_plant", "source_key", "plant_name"),
    "egrid2023_subregion_emissions.csv": ("emissions_factor", "subregion_code", "subregion_name"),
    "epa_ghgrp_2023_energy_facilities.csv": ("ghgrp_facility", "source_key", "facility_name"),
    "openei_urdb_approved_rate_index.csv": ("utility_rate", "source_key", "rate_name"),
    "usgs_national_mine_waste_v2_polygons.geojson": ("mine_waste_site", "Ftr_ID", "Ftr_Name"),
    "public_snapshots/usgs_dowdb_2026_andrews_texas_orphan_wells.geojson": (
        "documented_orphan_well", "record_key", "well_name"
    ),
}


@dataclass(frozen=True)
class Asset:
    path: Path
    relative_path: str
    manifest_path: Path
    manifest: dict[str, Any]
    entity_type: str
    key_field: str
    name_field: str | None
    source_url: str
    dataset_name: str
    terms_label: str
    data_as_of: str | None
    rows: int
    sha256: str


def _output_path(manifest_path: Path, manifest: dict[str, Any]) -> Path | None:
    output_file = manifest.get("output_file")
    if not output_file:
        return None
    candidate = Path(output_file)
    return candidate if candidate.is_absolute() else REFERENCE / candidate


def _source_url(manifest: dict[str, Any]) -> str:
    for key in ("catalog_record", "source_page", "source_url", "source_file_url", "catalog_resource_url"):
        value = manifest.get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        parsed = urllib.parse.urlparse(value.strip())
        if parsed.scheme in {"http", "https"} and parsed.netloc and not (parsed.query or parsed.fragment or parsed.username or parsed.password):
            return value.strip()
    raise ValueError("no public HTTP(S) source page without query, fragment, or credentials")


def _build_asset(path: Path, manifest_path: Path, manifest: dict[str, Any]) -> Asset:
    relative_path = path.relative_to(REFERENCE).as_posix()
    if relative_path in HELD_OUTPUTS:
        raise ValueError("held output must not enter the import asset list")
    registry = manifest.get("registry_import")
    if isinstance(registry, dict):
        entity_type = str(registry.get("entity_type") or "")
        key_field = str(registry.get("source_key_field") or "source_key")
        name_field = registry.get("name_field")
    else:
        mapped = LEGACY_MAPPINGS.get(relative_path)
        if mapped is None:
            raise ValueError("no explicit Registry entity/key mapping")
        entity_type, key_field, name_field = mapped
    entity_type = validate_entity_type(entity_type)
    if not key_field or not isinstance(key_field, str):
        raise ValueError("source key field is missing")
    if name_field is not None and not isinstance(name_field, str):
        raise ValueError("name field must be text or null")

    license_name = manifest.get("license") or manifest.get("terms_label")
    publisher = manifest.get("publisher") or ""
    if not isinstance(license_name, str) or not license_name.strip():
        raise ValueError("manifest does not document reuse terms")
    terms_label = f"{license_name.strip()}; source: {publisher.strip()}".strip("; ")
    if len(terms_label) > 240:
        short_publisher = publisher.strip()[:35]
        terms_label = f"{license_name.strip()}; source: {short_publisher}"
    if len(terms_label) > 240:
        raise ValueError("licence and attribution do not fit Registry terms field")

    explicit_registry_name = manifest.get("registry_name")
    if explicit_registry_name is not None:
        if not isinstance(explicit_registry_name, str) or not explicit_registry_name.strip():
            raise ValueError("registry_name must be a nonempty string when supplied")
        dataset_name = explicit_registry_name.strip()
    else:
        source_name = str(manifest.get("dataset") or manifest.get("family") or path.stem)
        dataset_name = f"{source_name[:96]} — {path.name}"
        if len(dataset_name) > 160:
            dataset_name = f"{source_name[:60]} — {relative_path}"
    if len(dataset_name) > 160:
        raise ValueError("dataset display name exceeds the Registry's 160-character limit")

    data_as_of_value = manifest.get("data_as_of")
    if data_as_of_value is not None:
        if not isinstance(data_as_of_value, str):
            raise ValueError("manifest data_as_of must be an ISO YYYY-MM-DD string")
        try:
            data_as_of = date.fromisoformat(data_as_of_value).isoformat()
        except ValueError:
            raise ValueError("manifest data_as_of must be an ISO YYYY-MM-DD string") from None
    else:
        data_as_of = None

    content = path.read_bytes()
    file_sha256 = hashlib.sha256(content).hexdigest()
    expected_hash = manifest.get("output_sha256") or manifest.get("geojson_sha256")
    if expected_hash and file_sha256.casefold() != str(expected_hash).casefold():
        raise ValueError(f"output SHA-256 mismatch: expected {expected_hash}, got {file_sha256}")
    if len(content) > 100 * 1024 * 1024:
        raise ValueError("file exceeds the Registry's 100 MiB upload limit")

    row_count = 0
    error_count = 0
    missing_count = 0
    seen: set[str] = set()
    duplicate_count = 0
    first_error = None
    for row in iter_registry_rows(path.name, content, key_field, name_field):
        row_count += 1
        if row.parse_error:
            error_count += 1
            first_error = first_error or row.parse_error
            continue
        if not row.source_key:
            missing_count += 1
            continue
        if row.source_key in seen:
            duplicate_count += 1
        else:
            seen.add(row.source_key)
    if error_count or missing_count or duplicate_count:
        reasons = [f"parse_rejects={error_count}", f"missing_keys={missing_count}", f"duplicate_keys={duplicate_count}"]
        if first_error:
            reasons.append(f"first_error={first_error}")
        raise ValueError(", ".join(reasons))

    expected_rows = manifest.get("record_count")
    if expected_rows is None and isinstance(manifest.get("counts"), dict):
        expected_rows = manifest["counts"].get("texas_plant_rows")
    if expected_rows is not None and int(expected_rows) != row_count:
        raise ValueError(f"manifest row count {expected_rows} does not match parsed rows {row_count}")

    return Asset(
        path=path,
        relative_path=relative_path,
        manifest_path=manifest_path,
        manifest=manifest,
        entity_type=entity_type,
        key_field=key_field,
        name_field=name_field,
        source_url=_source_url(manifest),
        dataset_name=dataset_name,
        terms_label=terms_label,
        data_as_of=data_as_of,
        rows=row_count,
        sha256=file_sha256,
    )


def discover_assets() -> tuple[list[Asset], list[tuple[str, str]]]:
    assets: list[Asset] = []
    held: list[tuple[str, str]] = []
    mapped_legacy = set(LEGACY_MAPPINGS)
    for manifest_path in REFERENCE.rglob("*.manifest.json"):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        path = _output_path(manifest_path, manifest)
        if path is None:
            continue
        if not path.is_file():
            raise FileNotFoundError(f"manifest output is missing: {path}")
        relative_path = path.relative_to(REFERENCE).as_posix()
        if relative_path in HELD_OUTPUTS:
            held.append((relative_path, HELD_OUTPUTS[relative_path]))
            continue
        assets.append(_build_asset(path, manifest_path, manifest))

    for relative_path in sorted(mapped_legacy):
        if any(asset.relative_path == relative_path for asset in assets):
            continue
        path = REFERENCE / relative_path
        if not path.is_file():
            raise FileNotFoundError(f"legacy mapped artifact is missing: {path}")
        sidecar = path.with_name(path.name.replace(".geojson", ".manifest.json").replace(".csv", ".manifest.json"))
        if not sidecar.is_file():
            raise FileNotFoundError(f"legacy mapped artifact has no rights/provenance sidecar: {sidecar}")
        manifest = json.loads(sidecar.read_text(encoding="utf-8"))
        assets.append(_build_asset(path, sidecar, manifest))

    names = [asset.dataset_name for asset in assets]
    if len(names) != len(set(names)):
        raise ValueError("generated Registry dataset names are not unique")
    assets.sort(key=lambda asset: asset.relative_path.casefold())
    return assets, sorted(set(held))


def _multipart(fields: dict[str, str], file_path: Path, content: bytes) -> tuple[str, bytes]:
    boundary = "----OpenEnergyRegistry" + uuid.uuid4().hex
    pieces: list[bytes] = []
    for key, value in fields.items():
        pieces.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n".encode("ascii")
            + value.encode("utf-8") + b"\r\n"
        )
    safe_filename = file_path.name.replace('"', "_")
    pieces.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{safe_filename}\"\r\n"
        f"Content-Type: {'text/csv' if file_path.suffix.casefold()=='.csv' else 'application/geo+json'}\r\n\r\n".encode("ascii")
        + content + b"\r\n"
    )
    pieces.append(f"--{boundary}--\r\n".encode("ascii"))
    return boundary, b"".join(pieces)


def _request_json(url: str, method: str = "GET", body: bytes | None = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
    request = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(4000).decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from None


def run_imports(assets: list[Asset], api_base: str) -> list[dict[str, Any]]:
    health = _request_json(f"{api_base}/api/v1/health")
    if health.get("status") != "ok" or health.get("database") != "ok":
        raise RuntimeError(f"Registry health is not ready: {health}")
    current = _request_json(f"{api_base}/api/v1/registry/datasets")
    existing = {row["name"]: row for row in current.get("items", [])}
    results: list[dict[str, Any]] = []
    for index, asset in enumerate(assets, start=1):
        prior = existing.get(asset.dataset_name)
        if prior:
            if prior.get("sha256") == asset.sha256:
                results.append({
                    "relative_path": asset.relative_path,
                    "dataset_id": prior.get("dataset_id"),
                    "name": asset.dataset_name,
                    "entity_type": asset.entity_type,
                    "entity_count": int(prior.get("entity_count") or 0),
                    "sha256": asset.sha256,
                    "state": "already-imported-identical-hash",
                })
                continue
            raise RuntimeError(f"existing Registry dataset has changed content under the same name: {asset.dataset_name}")

        print(f"[{index}/{len(assets)}] importing {asset.relative_path} ({asset.rows} rows)", flush=True)
        content = asset.path.read_bytes()
        fields = {
            "name": asset.dataset_name,
            "entity_type": asset.entity_type,
            "source_key_field": asset.key_field,
            "name_field": asset.name_field or "",
            "source_url": asset.source_url,
            "rights_state": "documented",
            "terms_label": asset.terms_label,
        }
        if asset.data_as_of:
            fields["data_as_of"] = asset.data_as_of
        boundary, body = _multipart(fields, asset.path, content)
        result = _request_json(
            f"{api_base}/api/v1/registry/import",
            method="POST",
            body=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        if result.get("sha256") != asset.sha256 or result.get("total_rows") != asset.rows:
            raise RuntimeError(f"Registry response does not match the preflighted artifact: {result}")
        if result.get("rejected_rows") != 0 or result.get("accepted_rows") != asset.rows:
            raise RuntimeError(f"Registry rejected rows from {asset.relative_path}: {result}")
        saved = {
            "relative_path": asset.relative_path,
            "dataset_id": result.get("dataset_id"),
            "import_id": result.get("import_id"),
            "name": asset.dataset_name,
            "entity_type": asset.entity_type,
            "entity_count": result.get("accepted_rows"),
            "sha256": result.get("sha256"),
            "state": "imported",
        }
        results.append(saved)
        existing[asset.dataset_name] = {"sha256": asset.sha256, **saved}
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="import preflighted datasets to the local Registry")
    parser.add_argument("--api-base", default="http://127.0.0.1:4173", help="local app base URL")
    args = parser.parse_args()

    assets, held = discover_assets()
    print(f"preflight_datasets={len(assets)} rows={sum(asset.rows for asset in assets)} bytes={sum(asset.path.stat().st_size for asset in assets)}")
    print(f"held_out={len(held)}")
    for relative_path, reason in held:
        print(f"HOLD {relative_path}: {reason}")
    for asset in assets:
        print(f"READY {asset.relative_path} rows={asset.rows} entity={asset.entity_type} sha256={asset.sha256}")
    if not args.apply:
        print("PREVIEW ONLY: pass --apply to import the preflighted open data")
        return 0

    results = run_imports(assets, args.api_base.rstrip("/"))
    imported = sum(row["state"] == "imported" for row in results)
    rows = sum(int(row["entity_count"]) for row in results)
    print(f"IMPORT COMPLETE datasets={len(results)} newly_imported={imported} accepted_rows={rows} rejected_rows=0")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
