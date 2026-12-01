"""Capture live Registry overlap and audit Iteration 13 application fit."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import calendar
import math
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "reference" / "downloads"
ITERATION = CACHE / "iteration13"
INSPECTION = ITERATION / "iteration13-source-inspection.json"
GATES = ITERATION / "iteration13-output-gates.csv"
API_URL = "http://127.0.0.1:4173/api/v1/registry/datasets"
BASELINE_CACHE = CACHE / "iteration13-baseline-api.json"
BASELINE_EVIDENCE = ROOT / "docs" / "research" / "iteration-13-registry-baseline-overlap.json"
FIT_MATRIX = ROOT / "docs" / "research" / "iteration-13-application-fit-overlap.csv"
IMPORT_STATUS = ROOT / "docs" / "research" / "iteration-13-import-status.json"
REVIEW_BUNDLE = ROOT / "docs" / "research" / "iteration-13-plan-review-bundle.json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_baseline() -> dict[str, Any]:
    request = urllib.request.Request(API_URL, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload.get("items"), list):
        raise ValueError("Registry dataset endpoint did not return an items array")
    payload["observed_at_utc"] = datetime.now(timezone.utc).isoformat()
    payload["endpoint"] = API_URL
    return payload


def classify(output: dict[str, Any]) -> tuple[str, str, str, str]:
    name = output["dataset_name"]
    related = ""
    if name.startswith("USGS Permian"):
        related = "USGS Energy Geochemistry Database v2.0 (Texas samples); USGS Energy Geochemistry Database v2.0 (Texas analyses); USGS Produced Waters Geochemical Database v3, Texas samples, 2026-11-30 snapshot; USGS Critical Mineral Deposits v3, 2026; Principal Mineral Areas, Producing Mines, and Oil and Gas Fields (900A)"
        if "assessment units" in name:
            return (
                "Hydrocarbons / upstream: basin and assessment-unit spatial screening",
                "Map published Permian assessment-unit polygons for spatial screening; join only to this release's table rows by its assessment-unit identifier.",
                related,
                "Related USGS geology/geochemistry layers are different source products and feature grains; no existing Permian Woodford/Barnett 2025 assessment output has the same file hash.",
            )
        if "Tbl_FS_Results" in name:
            return (
                "Hydrocarbons / upstream: basin assessment results review",
                "Inspect published assessment-result rows by assessment area alongside source assumptions; not proved reserves or well production.",
                related,
                "Existing USGS samples, analyses, produced-water chemistry and mineral deposits are different observations and do not duplicate these assessment results.",
            )
        if "Tbl_ConvContInput" in name or "Tbl_FS_" in name:
            return (
                "Hydrocarbons / upstream: basin assessment assumptions",
                "Review the USGS assessment's published conventional/continuous input assumptions by assessment unit.",
                related,
                "Existing USGS observations and deposit inventory are different data products; assessment-unit keys are scoped to this release and are not well, lease, or company identifiers.",
            )
        return (
            "Hydrocarbons / upstream: assessment-unit allocation context",
            "Review the USGS release's land, ecosystem, state, province, or federal allocation table by assessment unit.",
            related,
            "Existing USGS point/sample/layer holdings differ in source and grain; allocation rows add no title ownership or parcel rights.",
        )
    if "EIA Natural Gas Gross Withdrawals" in name:
        return (
            "Upstream and market analysis: monthly gas supply context",
            "Compare U.S. gross withdrawals by source series and month while preserving missing values and roll-up levels.",
            "EIA Texas marketed natural gas production, monthly state estimates (1989-01 to 2026-08); EIA dry shale-gas play production estimates, 2009-01 to 2026-10 (STEO November 2026)",
            "Related EIA records are Texas marketed production or play estimates; this source is a broader gross-withdrawals series, a different measure and geography.",
        )
    if "maximum_capacity_summary" in name:
        return (
            "Midstream: pipeline system capacity context",
            "Compare EIA maximum-capacity metrics by pipeline, segment, direction label, and year as summary measures.",
            "EIA U.S. natural gas pipeline projects, Texas-including tracker rows (October 2026); Major Canadian Oil and Natural Gas Pipelines: Key Attributes",
            "Related baseline project and attribute records describe project inventory/reference features; this output is a separate summary-metric grain and is not a state-pair edge.",
        )
    if "EIA U.S. natural-gas pipeline capacity" in name:
        return (
            "Midstream: state-to-state market-access network screening",
            "Screen published annual capacity by pipeline segment and source/destination state pair; not route geometry or available service.",
            "EIA U.S. natural gas pipeline projects, Texas-including tracker rows (October 2026); Major Canadian Oil and Natural Gas Pipelines: Key Attributes",
            "Baseline projects and attributes are different grains; no current Registry dataset records this EIA state-pair/year capacity table.",
        )
    if "CER Pipeline Throughput and Capacity" in name:
        systems = "Foothills, Alliance, and Trans Quebec & Maritimes (TQM)"
        return (
            "Midstream: regulated system flow and throughput history",
            f"Compare reported key-point time series for {systems} as published flow/capacity context; not nominations, routes, or parcel access.",
            "Pipeline Throughput and Capacity Data — enbridge_mainline_throughput_and_capacity.csv; Pipeline Throughput and Capacity Data — trans_mountain_throughput_and_capacity.csv",
            "Same CER catalog family as two existing Canadian pipelines, but separate pipeline CSVs and distinct systems; the selected pipeline data files/hash values do not match the Enbridge or Trans Mountain files.",
        )
    if "Financial Information" in name:
        return (
            "Midstream: regulated pipeline financial trend review",
            "Inspect CER-reported pipeline/year/period/measure observations with the CER's comparability limitations attached.",
            "Major Canadian Oil and Natural Gas Pipelines: Key Attributes; Pipeline Throughput and Capacity Data — enbridge_mainline_throughput_and_capacity.csv; Pipeline Throughput and Capacity Data — trans_mountain_throughput_and_capacity.csv",
            "Baseline pipeline records contain attributes or operating time series, not this financial-measure grain; no existing pipeline financial output is present.",
        )
    if "Pipeline Tolls" in name:
        pipeline = "TQM" if name.endswith("TQM") else "Foothills"
        return (
            "Midstream: published pipeline toll schedule context",
            f"Search published {pipeline} path/service toll observations for dated market-access cost context.",
            "Pipeline Throughput and Capacity Data — enbridge_mainline_throughput_and_capacity.csv; Pipeline Throughput and Capacity Data — trans_mountain_throughput_and_capacity.csv; Major Canadian Oil and Natural Gas Pipelines: Key Attributes",
            f"Baseline throughput and attribute data are not toll schedules. The CER catalog page is shared with existing throughput records, but this is a different toll resource/file and does not provide customer-specific rates or live quotes.",
        )
    if "Statistics Canada Table 25-10-0086-01" in name:
        return (
            "Market analysis: Canadian monthly gas supply/disposition balance",
            "Search monthly gross withdrawals, marketable production, imports, and exports by published geography and unit; keep status and suppression markers.",
            "Historical Canadian Provincial Marketable Natural Gas Production — marketable_natural_gas_by_province.csv; EIA Texas marketed natural gas production, monthly state estimates (1989-01 to 2026-08)",
            "Partial metric overlap: marketable-production is also present in the existing CER provincial series, but source, geography coverage, units and values differ. Gross withdrawals/imports/exports add separate supply-balance measures. Do not sum the two marketable-production series.",
        )
    raise ValueError(f"No application-fit mapping for output: {name}")


def canonical_row_hashes(inspection: dict[str, Any]) -> tuple[int, int]:
    seen: set[str] = set()
    duplicate_count = 0
    total_rows = 0
    for output in inspection["registry_output_files"]:
        path = ITERATION / output["output_file"]
        if output["logical_output_file"].endswith(".geojson"):
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                feature_collection = json.load(stream)
            rows = [
                {**feature.get("properties", {}), "geometry": feature.get("geometry")}
                for feature in feature_collection.get("features", [])
            ]
        else:
            with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
        for row in rows:
            total_rows += 1
            # Exclude only importer lineage. Preserve all published fields and values.
            core = {key: value for key, value in row.items() if key not in {"source_key", "source_file_row"}}
            digest = sha256(json.dumps(core, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            if digest in seen:
                duplicate_count += 1
            else:
                seen.add(digest)
    return total_rows, duplicate_count


def compare_existing_marketable_gas() -> dict[str, Any]:
    """Quantify shared CER/Statistics Canada province-month concept coverage."""
    cer_path = CACHE / "cer_marketable_natural_gas_by_province.csv"
    statcan_path = ITERATION / "generated" / "statcan" / "statcan_25100086_monthly_gas_supply_disposition_core_registry.csv.gz"
    cer_rows: dict[tuple[str, str], float] = {}
    with cer_path.open("r", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["Unit"].strip() != "Thousand cubic metres per day" or not row["Value"].strip():
                continue
            month = datetime.strptime(row["Date"], "%m/%d/%Y").strftime("%Y-%m")
            cer_rows[(month, row["Region"].strip())] = float(row["Value"])
    statcan_rows: dict[tuple[str, str], float] = {}
    with gzip.open(statcan_path, "rt", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["Supply and disposition"] != "Marketable production, supply" or row["Unit of measure"] != "Cubic metres" or not row["VALUE"].strip():
                continue
            year, month = map(int, row["REF_DATE"].split("-"))
            # StatCan supplies monthly thousands of cubic metres; CER's selected
            # comparison unit is thousands of cubic metres per day.
            statcan_rows[(row["REF_DATE"], row["GEO"])] = float(row["VALUE"]) / calendar.monthrange(year, month)[1]
    common = sorted(cer_rows.keys() & statcan_rows.keys())
    relative_differences = [
        abs(cer_rows[key] - statcan_rows[key]) / max(abs(cer_rows[key]), abs(statcan_rows[key]))
        for key in common
        if max(abs(cer_rows[key]), abs(statcan_rows[key])) > 0
    ]
    if len(common) != 769 or not relative_differences:
        raise ValueError(f"CER/StatCan marketable production overlap changed: {len(common)} common province-month pairs")
    median = sorted(relative_differences)[len(relative_differences) // 2]
    return {
        "existing_dataset": "Historical Canadian Provincial Marketable Natural Gas Production — marketable_natural_gas_by_province.csv",
        "candidate_dataset": "Statistics Canada Table 25-10-0086-01 — Monthly Canadian Natural Gas Supply and Disposition (core flow measures)",
        "overlap_type": "same marketable-production concept with different source/table, unit/aggregation and series vintage; not an exact data duplicate",
        "common_numeric_province_month_pairs": len(common),
        "comparison_dates": [common[0][0], common[-1][0]],
        "normalization": "StatCan monthly thousand-cubic-metre amount divided by days in its reference month; compare to CER thousand cubic metres per day.",
        "median_absolute_relative_difference_pct": round(median * 100, 2),
        "max_absolute_relative_difference_pct": round(max(relative_differences) * 100, 2),
        "handling": "Retain source identity and units, do not sum or silently reconcile the two marketable-production series; use the StatCan gross-withdrawal/import/export rows as additional supply-balance measures.",
    }


def main() -> int:
    inspection = json.loads(INSPECTION.read_text(encoding="utf-8"))
    with GATES.open("r", encoding="utf-8-sig", newline="") as stream:
        gates = list(csv.DictReader(stream))
    baseline = fetch_baseline()
    items = baseline["items"]
    if len(items) != 71 or inspection["registry_output_count"] != 20:
        raise ValueError(f"baseline/output scope drift: baseline={len(items)}, outputs={inspection['registry_output_count']}")

    baseline_names = {str(item["name"]) for item in items}
    baseline_hashes = {str(item.get("sha256", "")) for item in items}
    gate_by_name = {row["dataset_name"]: row for row in gates}
    if len(gate_by_name) != len(gates) or len(gates) != 20:
        raise ValueError("output-gate names are not unique or there are not exactly 20 gates")

    outputs = inspection["registry_output_files"]
    output_name_count = Counter(item["dataset_name"] for item in outputs)
    output_hash_count = Counter(item["logical_output_sha256"] for item in outputs)
    if any(count != 1 for count in output_name_count.values()) or any(count != 1 for count in output_hash_count.values()):
        raise ValueError("candidate output names or logical content hashes repeat")

    total_rows, duplicate_rows = canonical_row_hashes(inspection)
    if total_rows != inspection["registry_output_rows"] or duplicate_rows:
        raise ValueError(f"cross-output exact record duplicate check failed: rows={total_rows}, duplicates={duplicate_rows}")

    matrix_rows: list[dict[str, Any]] = []
    for output in outputs:
        name = output["dataset_name"]
        gate = gate_by_name[name]
        if name in baseline_names:
            raise ValueError(f"candidate dataset name already exists in baseline: {name}")
        if output["logical_output_sha256"] in baseline_hashes:
            raise ValueError(f"candidate logical output hash already exists in baseline: {name}")
        if output["unique_native_keys"] != output["output_rows"]:
            raise ValueError(f"native key uniqueness mismatch for {name}")
        scenario, use_case, related, overlap = classify(output)
        if "Statistics Canada Table 25-10-0086-01" in name:
            marketable_comparison = compare_existing_marketable_gas()
            overlap += (
                f" Cross-source check: {marketable_comparison['common_numeric_province_month_pairs']} shared province-months; "
                f"after monthly-to-daily conversion, median absolute relative difference is "
                f"{marketable_comparison['median_absolute_relative_difference_pct']}% (max "
                f"{marketable_comparison['max_absolute_relative_difference_pct']}%)."
            )
        matrix_rows.append({
            "dataset_name": name,
            "application_scenario": scenario,
            "intended_use": use_case,
            "baseline_related_datasets": related,
            "baseline_overlap_assessment": overlap,
            "exact_baseline_name_match": "no",
            "exact_baseline_content_hash_match": "no",
            "native_grain": output["grain"],
            "native_key_fields": json.dumps(output["native_key_fields"], ensure_ascii=False),
            "native_key_unique_count": output["unique_native_keys"],
            "output_rows": output["output_rows"],
            "date_as_of": output["data_as_of"],
            "source_direct_file_url": output["direct_file_url"],
            "reuse_terms": output["rights"],
            "within_batch_check": "20 unique dataset names and logical hashes; zero identical published-field rows across outputs. Shared assessment-unit identifiers and different capacity grains are intentional, source-defined relationships.",
            "logical_output_sha256": output["logical_output_sha256"],
            "gate_source_file": gate["source_file"],
        })

    baseline_snapshot = {
        "observed_at_utc": baseline["observed_at_utc"],
        "endpoint": baseline["endpoint"],
        "count": len(items),
        "candidate_output_count": len(outputs),
        "candidate_exact_name_matches": 0,
        "candidate_exact_logical_hash_matches": 0,
        "candidate_unique_logical_hashes": len(output_hash_count),
        "candidate_canonical_identical_source_rows_across_outputs": duplicate_rows,
        "candidate_rows_checked": total_rows,
        "candidate_unique_native_keys_checked": sum(item["unique_native_keys"] for item in outputs),
        "marketable_production_overlap": compare_existing_marketable_gas(),
        "items": sorted(({
            key: item.get(key)
            for key in ("dataset_id", "name", "source_url", "data_as_of", "rights_state", "terms_label", "sha256", "entity_count", "entity_types")
        } for item in items), key=lambda item: item["name"] or ""),
        "method": "Live registry metadata was compared against all 20 candidate names and logical output hashes. Candidate outputs were decompressed and their full published-field rows were hashed for exact cross-output duplicates, excluding only generated source_key and source_file_row lineage fields. Partial thematic overlap is documented per row in the application-fit matrix.",
    }
    BASELINE_CACHE.write_text(json.dumps(baseline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    BASELINE_EVIDENCE.write_text(json.dumps(baseline_snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with FIT_MATRIX.open("w", encoding="utf-8", newline="") as stream:
        fields = list(matrix_rows[0])
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(matrix_rows)

    now = datetime.now(timezone.utc).isoformat()
    total_baseline_records = sum(int(item.get("entity_count", 0)) for item in items)
    imported_candidate_names = sorted(baseline_names & set(output_name_count))
    imported_candidate_hashes = sorted(baseline_hashes & set(output_hash_count))
    if imported_candidate_names or imported_candidate_hashes:
        raise ValueError("candidate outputs appeared in the live Registry before import approval")
    inspection_imported = bool(inspection.get("registry_imported"))
    if inspection_imported:
        raise ValueError("inspection indicates a Registry import already ran")
    status = {
        "schema": "openenergy-iteration13-import-status-v1",
        "plan_revision": inspection["plan_revision"],
        "checked_at_utc": now,
        "check_type": "pre-import local cache inspection plus live Registry GET; this audit makes no POST/import request",
        "registry_api": API_URL,
        "registry_dataset_count": len(items),
        "registry_record_count": total_baseline_records,
        "candidate_output_count": len(outputs),
        "candidate_output_rows": total_rows,
        "candidate_dataset_names_present": imported_candidate_names,
        "candidate_logical_hashes_present": imported_candidate_hashes,
        "candidate_name_matches": len(imported_candidate_names),
        "candidate_hash_matches": len(imported_candidate_hashes),
        "import_requests_issued_by_this_audit": 0,
        "inspection_registry_imported": inspection_imported,
        "iteration13_cache_bytes": inspection["iteration13_cache_bytes"],
        "iteration13_cache_limit_bytes": inspection["iteration13_cache_limit_bytes"],
        "iteration13_cache_headroom_bytes": inspection["iteration13_cache_limit_bytes"] - inspection["iteration13_cache_bytes"],
        "status": "pre-import; no candidate dataset is present in the live Registry",
    }
    IMPORT_STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    plan_path = ROOT / "docs" / "plans" / "open-data-expansion-iteration-13.md"
    scan_path = ROOT / "docs" / "research" / "iteration-13-application-fit-scan.md"
    manifest_path = ITERATION / "iteration13-source-manifest.json"
    plan_lines = plan_path.read_text(encoding="utf-8").splitlines()
    next_steps = [line for line in plan_lines if line.startswith(("7. **Registry import:**", "8. **Independent API readback:**", "9. **Application surface:**"))]
    if len(next_steps) != 3:
        raise ValueError("plan no longer contains the three post-review import/readback/UI gates")
    sha_file = lambda path: sha256(path.read_bytes())
    review_bundle = {
        "schema": "openenergy-iteration13-plan-review-bundle-v1",
        "plan_revision": inspection["plan_revision"],
        "checked_at_utc": now,
        "user_scope": "Search for more real openly reusable data matching the Enverus-like application scenarios, then continue implementation.",
        "pre_import_status": status,
        "application_fit_and_overlap": baseline_snapshot,
        "fit_matrix_rows": matrix_rows,
        "output_gate_rows": gates,
        "iteration_inspection": {
            "registry_output_count": inspection["registry_output_count"],
            "registry_output_rows": inspection["registry_output_rows"],
            "source_file_count": inspection["source_manifest_file_count"],
            "source_cache_bytes": inspection["source_manifest_unique_file_bytes"],
            "iteration13_cache_bytes": inspection["iteration13_cache_bytes"],
            "iteration13_cache_limit_bytes": inspection["iteration13_cache_limit_bytes"],
            "registry_imported": inspection["registry_imported"],
        },
        "additional_search_outcome": {
            "selected": ["USGS Permian Woodford/Barnett assessment", "EIA gross withdrawals and state-to-state gas capacity", "CER Foothills/Alliance/TQM throughput, pipeline financials, and TQM/Foothills toll schedules", "Statistics Canada monthly natural-gas supply/disposition"],
            "high_priority_follow_up": "Alberta petroleum-and-natural-gas public offerings and award results under OGL Alberta, pending exact file and schema audit.",
            "held_out_rights_or_freshness_gates": ["CIRNAC Northern title current validity", "AER well production redistribution rights", "Pennsylvania DEP and Wyoming WSGS exact redistribution terms", "historical Canada-Nova Scotia offshore activity"],
        },
        "post_review_go_steps_from_plan": next_steps,
        "revision_bound_artifact_hashes": {
            "plan_sha256": sha_file(plan_path),
            "application_fit_scan_sha256": sha_file(scan_path),
            "output_gate_csv_sha256": sha_file(GATES),
            "source_inspection_json_sha256": sha_file(INSPECTION),
            "fit_matrix_csv_sha256": sha_file(FIT_MATRIX),
            "baseline_overlap_json_sha256": sha_file(BASELINE_EVIDENCE),
            "import_status_json_sha256": sha_file(IMPORT_STATUS),
            "source_manifest_sha256": sha_file(manifest_path),
        },
    }
    REVIEW_BUNDLE.write_text(json.dumps(review_bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "baseline_datasets": len(items),
        "candidate_outputs": len(outputs),
        "candidate_rows": total_rows,
        "exact_baseline_name_matches": 0,
        "exact_baseline_content_hash_matches": 0,
        "distinct_candidate_output_hashes": len(output_hash_count),
        "identical_canonical_rows_across_candidate_outputs": duplicate_rows,
        "fit_matrix": FIT_MATRIX.relative_to(ROOT).as_posix(),
        "baseline_evidence": BASELINE_EVIDENCE.relative_to(ROOT).as_posix(),
        "import_status": IMPORT_STATUS.relative_to(ROOT).as_posix(),
        "review_bundle": REVIEW_BUNDLE.relative_to(ROOT).as_posix(),
        "baseline_records": total_baseline_records,
        "candidate_imports_present": len(imported_candidate_names),
        "cache_headroom_bytes": status["iteration13_cache_headroom_bytes"],
        "observed_at_utc": baseline["observed_at_utc"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
