"""Acquire reproducible extracts from NLR's open 2025 ATB workbook.

The exact source workbook and derived CSV/manifests stay under the ignored
data/reference/downloads/ directory. No regional or project-specific costs are
inferred from the national technology scenarios.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "data" / "reference" / "downloads"
SOURCE_PAGE = "https://data.openei.org/submissions/8759"
SOURCE_FILE_URL = "https://data.openei.org/files/8759/2025_v2_Workbook_11-11-2026.xlsx"
ATB_DOCS = "https://atb.nlr.gov/electricity/2025/definitions"
OUTPUTS = (
    ("Summary_CAPEX", "capital_expenditure", "USD_2023_per_kW", "Capital expenditure, including construction period financing and applicable technology costs."),
    ("Summary_OCC", "overnight_capital_cost", "USD_2023_per_kW", "Overnight capital cost; excludes construction-period financing. ATB documentation describes included switchyard and nominal-distance spur-line assumptions."),
    ("Summary_FOM", "fixed_operations_maintenance", "USD_2023_per_MW_year", "Annual fixed operations and maintenance expenditure per MW-year."),
    ("Summary_VOM", "variable_operations_maintenance", "USD_2023_per_MWh", "Variable operations and maintenance expenditure per MWh."),
    ("Summary_CF", "capacity_factor", "fraction", "ATB capacity-factor assumption, stored as the source fraction."),
    ("Summary_LCOE", "levelized_cost_of_energy", "USD_2023_per_MWh", "ATB levelized cost of energy. The 2025 ATB does not calculate LCOE for fossil-fueled technologies."),
    ("Summary_FCR", "fixed_charge_rate", "fraction", "Fixed charge rate financial assumption; dimensions in this source tab are not necessarily technology-specific."),
)
DIMENSION_FIELDS = (
    "financial_case",
    "cost_case",
    "capital_recovery_period_years",
    "technology",
    "technology_detail",
    "display_name",
)
MAX_SOURCE_BYTES = 32 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (NLR ATB 2025 extractor)"


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def download_source(path: Path, refresh: bool) -> tuple[bytes, str]:
    if path.is_file() and not refresh:
        content = path.read_bytes()
        retrieval = "used cached official NLR/OEDI workbook"
    else:
        request = urllib.request.Request(SOURCE_FILE_URL, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                content = response.read(MAX_SOURCE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"source download failed with HTTP {exc.code}") from None
        if len(content) > MAX_SOURCE_BYTES:
            raise ValueError(f"source workbook exceeds {MAX_SOURCE_BYTES}-byte cap")
        if len(content) < 1024 * 1024:
            raise ValueError(f"source workbook is unexpectedly small: {len(content)} bytes")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        retrieval = "downloaded official NLR/OEDI workbook"
    if not content.startswith(b"PK\x03\x04"):
        raise ValueError("source file is not an XLSX ZIP workbook")
    if len(content) > MAX_SOURCE_BYTES:
        raise ValueError(f"cached source exceeds {MAX_SOURCE_BYTES}-byte cap")
    return content, retrieval


def stable_scenario_key(values: tuple[Any, ...]) -> str:
    basis = json.dumps(values, ensure_ascii=False, separators=(",", ":"), default=str)
    return "NLR-ATB-2025-v2:" + hashlib.sha256(basis.encode("utf-8")).hexdigest()


def normalize_records(sheet: Any, sheet_name: str) -> tuple[list[dict[str, Any]], list[int]]:
    rows = sheet.iter_rows(values_only=True)
    header = next(rows, None)
    if not header or tuple(header[:7]) != (
        "Key", "FinancialCase", "CostCase", "CRPYears", "Technology", "TechDetail", "DisplayName"
    ):
        raise ValueError(f"unexpected summary header in {sheet_name}: {header[:7] if header else None}")
    year_columns = [(idx, int(value)) for idx, value in enumerate(header) if isinstance(value, int)]
    years = [year for _, year in year_columns]
    if years != list(range(2023, 2061)):
        raise ValueError(f"unexpected projection years in {sheet_name}: {years}")

    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for excel_row_number, row in enumerate(rows, start=2):
        if not row or row[0] in (None, ""):
            continue
        dimensions = tuple(row[:7])
        if any(value in (None, "") for value in dimensions):
            raise ValueError(f"missing scenario dimension at {sheet_name} Excel row {excel_row_number}")
        source_key = stable_scenario_key(dimensions)
        if source_key in seen:
            raise ValueError(f"duplicate scenario dimensions in {sheet_name} row {excel_row_number}")
        seen.add(source_key)
        record: dict[str, Any] = {
            "source_key": source_key,
            "source_worksheet": sheet_name,
            "source_row_number": excel_row_number,
            "source_model_key": row[0],
        }
        record.update(dict(zip(DIMENSION_FIELDS, row[1:7], strict=True)))
        for column_index, year in year_columns:
            record[str(year)] = row[column_index] if column_index < len(row) else None
        records.append(record)
    if not records:
        raise ValueError(f"no scenario records found in {sheet_name}")
    return records, years


def write_extract(
    sheet_name: str,
    metric: str,
    units: str,
    definition: str,
    rows: list[dict[str, Any]],
    years: list[int],
    source_bytes: bytes,
    retrieval: str,
    source_path: Path,
    force: bool,
) -> tuple[Path, dict[str, Any]]:
    filename = f"nlr_atb_2025_v2_{metric}.csv"
    output_path = DOWNLOADS / filename
    manifest_path = output_path.with_suffix(".manifest.json")
    if not force and (output_path.exists() or manifest_path.exists()):
        raise FileExistsError(f"refusing to overwrite {output_path}; pass --force to replace generated outputs")

    fieldnames = [
        "source_key", "source_worksheet", "source_row_number", "source_model_key",
        *DIMENSION_FIELDS, *(str(year) for year in years),
    ]
    from io import StringIO

    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    writer.writerows(rows)
    output_bytes = buffer.getvalue().encode("utf-8")

    metric_year_values = [row[str(year)] for row in rows for year in years]
    manifest: dict[str, Any] = {
        "family": "nlr_atb_2025_v2_summary_scenarios",
        "dataset": f"NLR 2025 Annual Technology Baseline v2: {metric}",
        "registry_name": f"NLR 2025 ATB v2 {metric.replace('_', ' ')} scenarios, 2023-2060",
        "publisher": "National Laboratory of the Rockies (NLR), distributed by the Open Energy Data Initiative (OEDI)",
        "license": "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "Mirletz et al., 2025 Annual Technology Baseline (ATB) Cost and Performance Data for Electricity Generation Technologies, NLR, distributed by OEDI; source workbook v2 updated 2026-11-13. This extract is derived from the named summary worksheet.",
        "source_url": SOURCE_PAGE,
        "source_page": "https://atb.nlr.gov/electricity/2025/data",
        "source_file_url": SOURCE_FILE_URL,
        "documentation_url": ATB_DOCS,
        "source_filename": source_path.name,
        "source_sha256": digest(source_bytes),
        "source_bytes": len(source_bytes),
        "source_revision": "2025 v2 workbook, file named 2025_v2_Workbook_11-11-2026.xlsx; OEDI record updated 2026-11-13",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_worksheet": sheet_name,
        "metric": metric,
        "value_units": units,
        "metric_definition": definition,
        "projection_years": years,
        "record_count": len(rows),
        "fields": fieldnames,
        "source_key_basis": "SHA-256 of the exact published Key, financial case, cost case, capital-recovery period, technology, technology detail, and display-name tuple. The published Key field is retained but may repeat across dimensions.",
        "output_file": f"downloads/{filename}",
        "output_sha256": digest(output_bytes),
        "output_bytes": len(output_bytes),
        "registry_import": {
            "entity_type": "technology_cost_scenario",
            "source_key_field": "source_key",
            "name_field": "display_name",
            "status": "ready for documented-rights Registry import",
        },
        "limitations": [
            "This is a national technology baseline and scenario set, not a Texas or site-specific estimate, bid, current market quote, project IRR, annual cash flow or bankable forecast.",
            "All ATB monetary values are in 2023 U.S. dollars. Projections span 2023-2060 and represent technology cost/performance cases rather than market-price forecasts.",
            "The ATB does not apply regional capital-cost variation; site resource, project-specific transmission distance and costs beyond stated nominal spur assumptions are not included.",
            "ATB documentation states that fossil-fueled technologies do not have LCOE or related financial parameters calculated in the 2025 edition.",
            "Blank workbook cells are preserved as empty CSV fields; no missing value is inferred to be zero.",
            "Source model keys can repeat; the derived scenario key includes all seven source dimensions and is identical across matching summary tabs.",
        ],
    }
    if units.startswith("USD_"):
        manifest["currency_year"] = 2023
    if all(value is None for value in metric_year_values):
        raise ValueError(f"all values are empty in {sheet_name}")

    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output_bytes)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return output_path, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download the current source workbook again")
    parser.add_argument("--force", action="store_true", help="replace generated CSV and manifest outputs")
    args = parser.parse_args()

    source_path = DOWNLOADS / "nlr_atb_2025_v2_11-11-2026.xlsx"
    source_bytes, retrieval = download_source(source_path, args.refresh)
    workbook = load_workbook(source_path, read_only=True, data_only=True)
    output_sheets = {name for name, *_ in OUTPUTS}
    missing_sheets = output_sheets - set(workbook.sheetnames)
    if missing_sheets:
        workbook.close()
        raise ValueError(f"source workbook is missing expected summary sheets: {sorted(missing_sheets)}")

    results = []
    for sheet_name, metric, units, definition in OUTPUTS:
        records, years = normalize_records(workbook[sheet_name], sheet_name)
        output_path, manifest = write_extract(
            sheet_name, metric, units, definition, records, years,
            source_bytes, retrieval, source_path, args.force,
        )
        results.append((metric, output_path, manifest))
    workbook.close()
    print(f"source={SOURCE_FILE_URL} bytes={len(source_bytes)} sha256={digest(source_bytes)} retrieval={retrieval}")
    for metric, path, manifest in results:
        print(f"output={path.relative_to(ROOT)} rows={manifest['record_count']} bytes={manifest['output_bytes']} sha256={manifest['output_sha256']} metric={metric}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
