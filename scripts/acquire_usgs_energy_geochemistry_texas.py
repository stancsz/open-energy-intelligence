"""Acquire, validate and extract the CC0 USGS EGDB v2 Texas subset.

Source archives, deterministic CSV outputs, dictionary tables and manifests are
kept under the ignored data/reference/downloads/ cache. The Samples and
Analysis tables remain separate and retain source member/row lineage.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, TextIO


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "data" / "reference"
DOWNLOADS = REFERENCE / "downloads"
DICTIONARY_OUTPUT = DOWNLOADS / "usgs_egdb_v2_data_dictionary"

RELEASE = "Energy Geochemistry Database v2.0 (September 2026)"
SOURCE_PAGE = "https://www.usgs.gov/data/energy-geochemistry-database-ver-20-september-2026"
SOURCE_ITEM = "https://www.sciencebase.gov/catalog/item/68a8a28fd4be026335793f26"
SOURCE_DOI = "https://doi.org/10.5066/P1WNUHWO"
RIGHTS_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
CSV_URL = (
    "https://www.sciencebase.gov/catalog/file/get/68a8a28fd4be026335793f26"
    "?f=__disk__83%2F29%2Fa4%2F8329a4f84ca481ddada4204568a2cfcd138034b6"
)
DICTIONARY_URL = (
    "https://www.sciencebase.gov/catalog/file/get/68a8a28fd4be026335793f26"
    "?f=__disk__40%2F53%2Ff6%2F4053f60dc6ad96975f9b2af653956a333af5be49"
)
CSV_ARCHIVE = DOWNLOADS / "usgs_egdb_v2_csv.zip"
DICTIONARY_ARCHIVE = DOWNLOADS / "usgs_egdb_v2_data_dictionary_csv.zip"
CSV_SHA256 = "cf07eeede8d8fed82088950bb762ff236f27a83cfd7659492a6e5c5e8d4aeb29"
DICTIONARY_SHA256 = "2e069ee0b43f2a24f6fe9fdb8426ada1ea18b48b412702e1b4dc57636f84753f"
CSV_MD5 = "253fc4a4073434c0d0a49eca18c564a5"
DICTIONARY_MD5 = "8c4691fbf6a26e71f0c700efb4174d4d"

CSV_PREFIX = "EnergyGeoChemDB-CSV Files/"
SAMPLES_MEMBER = CSV_PREFIX + "Samples.csv"
ANALYSIS_MEMBERS = (
    CSV_PREFIX + "Analysis_OrderIDs 00003-99043.csv",
    CSV_PREFIX + "Analysis_OrderIDs A89-BH83.csv",
    CSV_PREFIX + "Analysis_OrderIDs BJ01-ERP-00410.csv",
    CSV_PREFIX + "Analysis_OrderIDs E0709005-E240102.csv",
    CSV_PREFIX + "Analysis_OrderIDs F384-X1812.csv",
)
EXPECTED_SAMPLE_MEMBER_ROWS = 116_777
EXPECTED_EMPTY_SAMPLE_ROWS = [109_559]
EXPECTED_EMPTY_SAMPLE_PHYSICAL_END_LINES = [109_604]
EXPECTED_VALID_SAMPLES = 116_776
EXPECTED_ANALYSIS_ROWS = 3_771_996
EXPECTED_NATIONAL_UNASSIGNABLE_KEYS = 1_122
EXPECTED_TEXAS_SAMPLES = 6_164
EXPECTED_TEXAS_SAMPLES_WITH_ANALYSIS = 6_129
EXPECTED_TEXAS_SAMPLES_WITHOUT_ANALYSIS = 35
EXPECTED_TEXAS_ANALYSES = 114_320
EXPECTED_ANALYSIS_FALLBACK_ROWS = 382
EXPECTED_ANALYSIS_FALLBACK_BYTES = 551
EXPECTED_TEXAS_FALLBACK_ROWS = 23
EXPECTED_TEXAS_FALLBACK_BYTES = 46
EXPECTED_FALLBACK_BYTE_COUNTS = {
    0x93: 168,
    0x94: 168,
    0xB0: 34,
    0xB5: 176,
    0xC5: 5,
}
PAGE_SAMPLES = 111_791
PAGE_ANALYSES = 3_619_149
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
USER_AGENT = "OpenEnergyPublicDataResearch/1.0 (USGS EGDB v2 Texas extract)"

SAMPLE_OUTPUT = DOWNLOADS / "usgs_egdb_v2_texas_samples.csv"
ANALYSIS_OUTPUT = DOWNLOADS / "usgs_egdb_v2_texas_analysis.csv"
SAMPLE_MANIFEST = SAMPLE_OUTPUT.with_name("usgs_egdb_v2_texas_samples.manifest.json")
ANALYSIS_MANIFEST = ANALYSIS_OUTPUT.with_name("usgs_egdb_v2_texas_analysis.manifest.json")
EXTRACTION_MANIFEST = DOWNLOADS / "usgs_egdb_v2_texas_extraction.manifest.json"

COMMON_EXTRA_FIELDS = (
    "source_key",
    "sample_composite_key",
    "source_zip_member",
    "source_row_number",
    "source_record_number",
    "source_physical_line_number",
    "source_release",
)
ANALYSIS_EXTRA_FIELDS = (
    "source_key",
    "sample_composite_key",
    "sample_source_key",
    "joined_sample_state",
    "source_zip_member",
    "source_row_number",
    "source_record_number",
    "source_physical_line_number",
    "source_release",
)


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ensure_archive(path: Path, url: str, expected_sha256: str, *, refresh: bool) -> dict[str, Any]:
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    retrieval = "used hash-verified local cache"
    if path.is_file() and not refresh:
        actual = file_sha256(path)
        if actual != expected_sha256:
            raise ValueError(f"cached source digest mismatch for {path.name}: {actual}")
    else:
        retrieval = "downloaded from the official ScienceBase file URL"
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        temp_path: Path | None = None
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                descriptor, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".part", dir=DOWNLOADS)
                temp_path = Path(temp_name)
                digest = hashlib.sha256()
                with os.fdopen(descriptor, "wb") as target:
                    while True:
                        block = response.read(1024 * 1024)
                        if not block:
                            break
                        target.write(block)
                        digest.update(block)
            actual = digest.hexdigest()
            if actual != expected_sha256:
                raise ValueError(f"downloaded digest mismatch for {path.name}: {actual}")
            temp_path.replace(path)
        except urllib.error.HTTPError as exc:
            detail = exc.read(1000).decode("utf-8", errors="replace")
            raise RuntimeError(f"ScienceBase download HTTP {exc.code}: {detail}") from None
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink()

    with zipfile.ZipFile(path) as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ValueError(f"ZIP CRC failed in {path.name}: {bad_member}")
    actual_md5 = file_md5(path)
    expected_md5 = CSV_MD5 if path == CSV_ARCHIVE else DICTIONARY_MD5
    if actual_md5 != expected_md5:
        raise ValueError(f"ScienceBase MD5 mismatch for {path.name}: {actual_md5}")
    return {
        "file": path.name,
        "url": url,
        "bytes": path.stat().st_size,
        "sha256": expected_sha256,
        "sciencebase_md5": expected_md5,
        "zip_crc": "pass",
        "retrieval": retrieval,
    }


def mapped_analysis_text(text: str, *, row_label: str) -> tuple[str, Counter[int]]:
    """Decode UTF-8 and map invalid UTF-8 bytes only through CP1252."""
    output: list[str] = []
    fallback_counts: Counter[int] = Counter()
    for char in text:
        codepoint = ord(char)
        if 0xDC80 <= codepoint <= 0xDCFF:
            byte_value = codepoint - 0xDC00
            try:
                output.append(bytes((byte_value,)).decode("cp1252", errors="strict"))
            except UnicodeDecodeError:
                raise ValueError(f"unmapped CP1252 fallback byte 0x{byte_value:02X} in {row_label}") from None
            fallback_counts[byte_value] += 1
        else:
            output.append(char)
    decoded = "".join(output)
    if "\ufffd" in decoded:
        raise ValueError(f"replacement character U+FFFD found in {row_label}")
    return decoded, fallback_counts


def composite_key(order_id: str, sample_number: str) -> tuple[str, str]:
    if not order_id or not sample_number:
        raise ValueError("blank (OrderID, SampleNumber) composite key")
    if order_id != order_id.strip() or sample_number != sample_number.strip():
        raise ValueError("composite key contains surrounding whitespace; refusing to normalize source identifiers")
    return order_id, sample_number


def composite_key_text(key: tuple[str, str]) -> str:
    return json.dumps(list(key), ensure_ascii=False, separators=(",", ":"))


def sample_registry_key(key: tuple[str, str]) -> str:
    return "USGS-EGDB-v2-SAMPLE:" + composite_key_text(key)


def analysis_registry_key(member: str, source_row_number: int) -> str:
    return f"USGS-EGDB-v2-ANALYSIS:{member}:{source_row_number}"


def assert_extra_fields_available(headers: list[str], extras: tuple[str, ...], member: str) -> None:
    duplicate = sorted(set(headers) & set(extras))
    if duplicate:
        raise ValueError(f"source member {member} already contains reserved provenance fields: {duplicate}")


def ensure_unique_header(headers: list[str], member: str) -> None:
    if not headers or len(headers) != len(set(headers)):
        raise ValueError(f"source header is empty or has duplicate column names: {member}")


def exact_members(archive: zipfile.ZipFile, expected_csvs: set[str], *, label: str) -> list[str]:
    actual_csvs = {name for name in archive.namelist() if name.casefold().endswith(".csv")}
    if actual_csvs != expected_csvs:
        missing = sorted(expected_csvs - actual_csvs)
        unexpected = sorted(actual_csvs - expected_csvs)
        raise ValueError(f"unexpected CSV member set in {label}; missing={missing}; unexpected={unexpected}")
    return sorted(actual_csvs)


def dictionary_outputs(archive: zipfile.ZipFile, members: list[str], *, force: bool) -> list[dict[str, Any]]:
    DICTIONARY_OUTPUT.mkdir(parents=True, exist_ok=True)
    outputs: list[dict[str, Any]] = []
    basenames: set[str] = set()
    for member in members:
        posix = PurePosixPath(member)
        if posix.is_absolute() or ".." in posix.parts:
            raise ValueError(f"unsafe dictionary member path: {member}")
        filename = posix.name
        if not filename or filename in basenames:
            raise ValueError(f"dictionary archive has an empty or duplicate output filename: {member}")
        basenames.add(filename)
        output = DICTIONARY_OUTPUT / filename
        content = archive.read(member)
        expected_hash = sha256_bytes(content)
        if output.exists() and not force:
            if file_sha256(output) != expected_hash:
                raise FileExistsError(f"dictionary output exists with different bytes: {output}")
        else:
            descriptor, temp_name = tempfile.mkstemp(prefix=filename + ".", suffix=".part", dir=DICTIONARY_OUTPUT)
            temp_path = Path(temp_name)
            try:
                with os.fdopen(descriptor, "wb") as target:
                    target.write(content)
                temp_path.replace(output)
            finally:
                if temp_path.exists():
                    temp_path.unlink()
        outputs.append({
            "source_member": member,
            "output_file": output.relative_to(REFERENCE).as_posix(),
            "bytes": len(content),
            "sha256": expected_hash,
        })
    if len(outputs) != 7:
        raise ValueError(f"expected seven official dictionary CSVs, found {len(outputs)}")
    return outputs


def _temporary_output(path: Path, *, force: bool) -> tuple[Path, TextIO]:
    if path.exists() and not force:
        raise FileExistsError(f"refusing to overwrite generated output: {path}; pass --force to replace it")
    descriptor, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".part", dir=DOWNLOADS)
    return Path(temp_name), os.fdopen(descriptor, "w", encoding="utf-8", newline="")


def _write_manifest(path: Path, payload: dict[str, Any], *, force: bool) -> None:
    if path.exists() and not force:
        raise FileExistsError(f"refusing to overwrite manifest: {path}; pass --force to replace it")
    content = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    descriptor, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".part", dir=DOWNLOADS)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as target:
            target.write(content)
        temp_path.replace(path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="re-download both exact official archives; hashes must remain pinned")
    parser.add_argument("--force", action="store_true", help="replace generated outputs and manifests after full validation")
    args = parser.parse_args()

    for output in (SAMPLE_OUTPUT, ANALYSIS_OUTPUT, SAMPLE_MANIFEST, ANALYSIS_MANIFEST, EXTRACTION_MANIFEST):
        if output.exists() and not args.force:
            raise FileExistsError(f"refusing to overwrite generated artifact: {output}; pass --force after review")

    archive_records = {
        "csv": ensure_archive(CSV_ARCHIVE, CSV_URL, CSV_SHA256, refresh=args.refresh),
        "dictionary": ensure_archive(DICTIONARY_ARCHIVE, DICTIONARY_URL, DICTIONARY_SHA256, refresh=args.refresh),
    }

    all_empty_sample_lines: list[int] = []
    all_empty_sample_physical_lines: list[int] = []
    sample_member_rows = 0
    valid_sample_rows = 0
    texas_sample_count = 0
    national_sample_keys: set[tuple[str, str]] = set()
    texas_samples: dict[tuple[str, str], dict[str, str]] = {}
    texas_sample_source_keys: dict[tuple[str, str], str] = {}
    sample_fallback_bytes: Counter[int] = Counter()
    csv_members: list[str] = []
    analysis_member_counts: dict[str, dict[str, int]] = {}
    analysis_fallback_bytes: Counter[int] = Counter()
    analysis_fallback_rows = 0
    texas_fallback_bytes: Counter[int] = Counter()
    texas_fallback_rows = 0
    national_unassignable_keys: set[tuple[str, str]] = set()
    texas_analysis_rows = 0
    texas_joined_sample_keys: set[tuple[str, str]] = set()
    analysis_source_keys: set[str] = set()
    analysis_source_fields: list[str] | None = None
    sample_source_fields: list[str] | None = None
    output_sample_path: Path | None = None
    output_analysis_path: Path | None = None
    sample_writer = None
    analysis_writer = None
    temp_paths: list[Path] = []

    try:
        with zipfile.ZipFile(CSV_ARCHIVE) as csv_archive:
            expected_source_csvs = {SAMPLES_MEMBER, *ANALYSIS_MEMBERS}
            csv_members = exact_members(csv_archive, expected_source_csvs, label=CSV_ARCHIVE.name)
            sample_temp, sample_stream = _temporary_output(SAMPLE_OUTPUT, force=args.force)
            temp_paths.append(sample_temp)
            sample_file = sample_stream
            with sample_file as output:
                with csv_archive.open(SAMPLES_MEMBER) as binary:
                    text = io.TextIOWrapper(binary, encoding="cp1252", errors="strict", newline="")
                    reader = csv.reader(text)
                    try:
                        headers = next(reader)
                    except StopIteration:
                        raise ValueError("Samples.csv has no header") from None
                    ensure_unique_header(headers, SAMPLES_MEMBER)
                    assert_extra_fields_available(headers, COMMON_EXTRA_FIELDS, SAMPLES_MEMBER)
                    if not {"OrderID", "SampleNumber", "STATE/Province"}.issubset(headers):
                        raise ValueError("Samples.csv no longer contains the documented composite-key/state columns")
                    sample_source_fields = headers
                    output_fields = [*headers, *COMMON_EXTRA_FIELDS]
                    sample_writer = csv.DictWriter(output, fieldnames=output_fields, extrasaction="raise", lineterminator="\n")
                    sample_writer.writeheader()
                    for record_number, row_values in enumerate(reader, start=1):
                        source_row_number = record_number + 1
                        physical_line_number = reader.line_num
                        sample_member_rows += 1
                        if not row_values or all(value == "" for value in row_values):
                            all_empty_sample_lines.append(source_row_number)
                            all_empty_sample_physical_lines.append(physical_line_number)
                            continue
                        if len(row_values) != len(headers):
                            raise ValueError(f"Samples.csv CSV row {source_row_number} (physical end line {physical_line_number}) has {len(row_values)} fields; expected {len(headers)}")
                        row = dict(zip(headers, row_values))
                        key = composite_key(row["OrderID"], row["SampleNumber"])
                        if key in national_sample_keys:
                            raise ValueError(f"duplicate sample composite key in source row {source_row_number}: {key!r}")
                        national_sample_keys.add(key)
                        valid_sample_rows += 1
                        if row["STATE/Province"].strip().casefold() != "texas":
                            continue
                        texas_sample_count += 1
                        key_text = composite_key_text(key)
                        stable_key = sample_registry_key(key)
                        if stable_key in analysis_source_keys:
                            raise ValueError("internal source-key namespace collision")
                        texas_samples[key] = row
                        texas_sample_source_keys[key] = stable_key
                        sample_writer.writerow({
                            **row,
                            "source_key": stable_key,
                            "sample_composite_key": key_text,
                            "source_zip_member": SAMPLES_MEMBER,
                            "source_row_number": source_row_number,
                            "source_record_number": record_number,
                            "source_physical_line_number": physical_line_number,
                            "source_release": RELEASE,
                        })

            if sample_member_rows != EXPECTED_SAMPLE_MEMBER_ROWS:
                raise ValueError(f"sample member row count changed: expected {EXPECTED_SAMPLE_MEMBER_ROWS}, got {sample_member_rows}")
            if all_empty_sample_lines != EXPECTED_EMPTY_SAMPLE_ROWS:
                raise ValueError(f"empty Samples.csv logical row numbers changed: expected {EXPECTED_EMPTY_SAMPLE_ROWS}, got {all_empty_sample_lines}")
            if all_empty_sample_physical_lines != EXPECTED_EMPTY_SAMPLE_PHYSICAL_END_LINES:
                raise ValueError(f"empty Samples.csv physical end lines changed: expected {EXPECTED_EMPTY_SAMPLE_PHYSICAL_END_LINES}, got {all_empty_sample_physical_lines}")
            if valid_sample_rows != EXPECTED_VALID_SAMPLES or len(national_sample_keys) != EXPECTED_VALID_SAMPLES:
                raise ValueError(f"valid sample count/key uniqueness changed: rows={valid_sample_rows}, keys={len(national_sample_keys)}")
            if texas_sample_count != EXPECTED_TEXAS_SAMPLES:
                raise ValueError(f"Texas sample count changed: expected {EXPECTED_TEXAS_SAMPLES}, got {texas_sample_count}")

            analysis_temp, analysis_stream = _temporary_output(ANALYSIS_OUTPUT, force=args.force)
            temp_paths.append(analysis_temp)
            analysis_total_rows = 0
            with analysis_stream as output:
                for member in ANALYSIS_MEMBERS:
                    member_count = 0
                    fallback_member_bytes: Counter[int] = Counter()
                    fallback_member_rows = 0
                    with csv_archive.open(member) as binary:
                        text = io.TextIOWrapper(binary, encoding="utf-8-sig", errors="surrogateescape", newline="")
                        reader = csv.reader(text)
                        try:
                            headers = next(reader)
                        except StopIteration:
                            raise ValueError(f"analysis member has no header: {member}") from None
                        ensure_unique_header(headers, member)
                        assert_extra_fields_available(headers, ANALYSIS_EXTRA_FIELDS, member)
                        if not {"OrderID", "SampleNumber"}.issubset(headers):
                            raise ValueError(f"analysis member lost documented join columns: {member}")
                        if analysis_source_fields is None:
                            analysis_source_fields = headers
                            analysis_writer = csv.DictWriter(
                                output,
                                fieldnames=[*headers, *ANALYSIS_EXTRA_FIELDS],
                                extrasaction="raise",
                                lineterminator="\n",
                            )
                            analysis_writer.writeheader()
                        elif headers != analysis_source_fields:
                            raise ValueError(f"analysis source columns differ across members: {member}")

                        for record_number, raw_values in enumerate(reader, start=1):
                            source_row_number = record_number + 1
                            physical_line_number = reader.line_num
                            if len(raw_values) != len(headers):
                                raise ValueError(f"analysis row {source_row_number} (physical end line {physical_line_number}) in {member} has {len(raw_values)} fields; expected {len(headers)}")
                            row_values: list[str] = []
                            row_fallback: Counter[int] = Counter()
                            for column_index, value in enumerate(raw_values, start=1):
                                decoded, fallback = mapped_analysis_text(value, row_label=f"{member}:csvrow{source_row_number}:physical-end{physical_line_number}:column{column_index}")
                                row_values.append(decoded)
                                row_fallback.update(fallback)
                            row = dict(zip(headers, row_values))
                            key = composite_key(row["OrderID"], row["SampleNumber"])
                            member_count += 1
                            analysis_total_rows += 1
                            analysis_fallback_bytes.update(row_fallback)
                            fallback_member_bytes.update(row_fallback)
                            if row_fallback:
                                analysis_fallback_rows += 1
                                fallback_member_rows += 1
                            if key not in national_sample_keys:
                                national_unassignable_keys.add(key)
                            sample_row = texas_samples.get(key)
                            if sample_row is None:
                                continue
                            stable_key = analysis_registry_key(member, source_row_number)
                            if stable_key in analysis_source_keys:
                                raise ValueError(f"duplicate analysis Registry source key: {stable_key}")
                            analysis_source_keys.add(stable_key)
                            texas_analysis_rows += 1
                            texas_joined_sample_keys.add(key)
                            texas_fallback_bytes.update(row_fallback)
                            if row_fallback:
                                texas_fallback_rows += 1
                            key_text = composite_key_text(key)
                            analysis_writer.writerow({
                                **row,
                                "source_key": stable_key,
                                "sample_composite_key": key_text,
                                "sample_source_key": texas_sample_source_keys[key],
                                "joined_sample_state": "Texas",
                                "source_zip_member": member,
                                "source_row_number": source_row_number,
                                "source_record_number": record_number,
                                "source_physical_line_number": physical_line_number,
                                "source_release": RELEASE,
                            })
                    analysis_member_counts[member] = {
                        "rows": member_count,
                        "fallback_rows": fallback_member_rows,
                        "fallback_bytes": sum(fallback_member_bytes.values()),
                    }

            if analysis_total_rows != EXPECTED_ANALYSIS_ROWS:
                raise ValueError(f"analysis row count changed: expected {EXPECTED_ANALYSIS_ROWS}, got {analysis_total_rows}")
            if len(national_unassignable_keys) != EXPECTED_NATIONAL_UNASSIGNABLE_KEYS:
                raise ValueError(f"national unassignable analysis-key count changed: expected {EXPECTED_NATIONAL_UNASSIGNABLE_KEYS}, got {len(national_unassignable_keys)}")
            if texas_analysis_rows != EXPECTED_TEXAS_ANALYSES:
                raise ValueError(f"Texas analysis row count changed: expected {EXPECTED_TEXAS_ANALYSES}, got {texas_analysis_rows}")
            if len(texas_joined_sample_keys) != EXPECTED_TEXAS_SAMPLES_WITH_ANALYSIS:
                raise ValueError(f"Texas samples with analysis changed: expected {EXPECTED_TEXAS_SAMPLES_WITH_ANALYSIS}, got {len(texas_joined_sample_keys)}")
            if EXPECTED_TEXAS_SAMPLES - len(texas_joined_sample_keys) != EXPECTED_TEXAS_SAMPLES_WITHOUT_ANALYSIS:
                raise ValueError("Texas linked/unlinked sample accounting does not close")
            if analysis_fallback_rows != EXPECTED_ANALYSIS_FALLBACK_ROWS or sum(analysis_fallback_bytes.values()) != EXPECTED_ANALYSIS_FALLBACK_BYTES:
                raise ValueError("national UTF-8/CP1252 fallback counts changed")
            if texas_fallback_rows != EXPECTED_TEXAS_FALLBACK_ROWS or sum(texas_fallback_bytes.values()) != EXPECTED_TEXAS_FALLBACK_BYTES:
                raise ValueError("Texas UTF-8/CP1252 fallback counts changed")
            if dict(sorted(analysis_fallback_bytes.items())) != dict(sorted(EXPECTED_FALLBACK_BYTE_COUNTS.items())):
                raise ValueError(f"CP1252 fallback byte distribution changed: {dict(analysis_fallback_bytes)}")
            if len(analysis_source_keys) != EXPECTED_TEXAS_ANALYSES:
                raise ValueError("analysis Registry source keys are not unique")

            with zipfile.ZipFile(DICTIONARY_ARCHIVE) as dictionary_archive:
                dictionary_members = exact_members(
                    dictionary_archive,
                    {name for name in dictionary_archive.namelist() if name.casefold().endswith(".csv")},
                    label=DICTIONARY_ARCHIVE.name,
                )
                if len(dictionary_members) != 7:
                    raise ValueError(f"expected seven dictionary CSVs; archive contains {len(dictionary_members)}")
                dictionaries = dictionary_outputs(dictionary_archive, dictionary_members, force=args.force)

        sample_temp_size = sample_temp.stat().st_size
        analysis_temp_size = analysis_temp.stat().st_size
        if sample_temp_size > MAX_UPLOAD_BYTES or analysis_temp_size > MAX_UPLOAD_BYTES:
            raise ValueError(f"a normalized table exceeds the Registry's 100 MiB per-file upload cap: samples={sample_temp_size}, analysis={analysis_temp_size}")

        source_counts = {
            "page_reported_samples": PAGE_SAMPLES,
            "page_reported_analyses": PAGE_ANALYSES,
            "samples_member_rows_including_empty": sample_member_rows,
            "empty_sample_row_count": len(all_empty_sample_lines),
            "empty_sample_csv_record_numbers_including_header": all_empty_sample_lines,
            "empty_sample_physical_end_line_numbers": all_empty_sample_physical_lines,
            "valid_sample_rows": valid_sample_rows,
            "unique_sample_composite_keys": len(national_sample_keys),
            "analysis_rows": analysis_total_rows,
            "unique_analysis_source_keys_selected_texas": len(analysis_source_keys),
            "distinct_analysis_keys_unassignable_nationally": len(national_unassignable_keys),
        }
        texas_counts = {
            "sample_selection_rule": 'Samples.STATE/Province.strip().casefold() == "texas"',
            "sample_composite_key": ["OrderID", "SampleNumber"],
            "sample_rows": texas_sample_count,
            "samples_with_analysis": len(texas_joined_sample_keys),
            "samples_without_analysis": texas_sample_count - len(texas_joined_sample_keys),
            "analysis_rows": texas_analysis_rows,
            "analysis_join_failures": 0,
        }
        fallback_counts = {
            "national_rows_with_cp1252_fallback": analysis_fallback_rows,
            "national_cp1252_fallback_bytes": sum(analysis_fallback_bytes.values()),
            "national_cp1252_byte_counts": {f"0x{key:02X}": value for key, value in sorted(analysis_fallback_bytes.items())},
            "texas_rows_with_cp1252_fallback": texas_fallback_rows,
            "texas_cp1252_fallback_bytes": sum(texas_fallback_bytes.values()),
        }
        sample_output_hash = file_sha256(sample_temp)
        analysis_output_hash = file_sha256(analysis_temp)

        sample_temp.replace(SAMPLE_OUTPUT)
        analysis_temp.replace(ANALYSIS_OUTPUT)
        temp_paths.clear()
        generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        common_manifest = {
            "family": "usgs_energy_geochemistry_database_v2",
            "publisher": "U.S. Geological Survey",
            "license": "CC0 1.0 Universal",
            "license_url": RIGHTS_URL,
            "source_url": SOURCE_PAGE,
            "source_page": SOURCE_PAGE,
            "source_item": SOURCE_ITEM,
            "source_doi": SOURCE_DOI,
            "source_release": RELEASE,
            "data_as_of": "2023-12-31",
            "retrieved_at_utc": generated_at,
            "source_archives": archive_records,
            "published_summary_counts": {"samples": PAGE_SAMPLES, "analysis_rows": PAGE_ANALYSES},
            "source_counts": source_counts,
            "source_row_provenance": {
                "source_row_number": "One-based logical CSV record number including the header row.",
                "source_record_number": "One-based data-record ordinal after the header row.",
                "source_physical_line_number": "csv.reader.line_num when the logical CSV record ends; quoted multiline fields can span several physical lines.",
            },
            "texas_selection": texas_counts,
            "analysis_encoding": {
                "policy": "UTF-8 with surrogateescape; only invalid bytes are decoded through CP1252; unmapped bytes and U+FFFD stop extraction.",
                **fallback_counts,
            },
            "analysis_partition_counts": analysis_member_counts,
            "dictionaries": dictionaries,
            "limitations": [
                "Historic subsurface laboratory evidence only; not current production, a proved reserve, a well-condition record, asset value or forecast.",
                "Methods, units, censoring/result codes and original publication provenance vary; consult the included USGS dictionaries and source fields.",
                "Coordinates and location qualifiers remain as published; this extract does not perform a spatial join to a well, lease, permit or operating asset.",
                "The source landing-page counts differ from the downloaded package counts. This manifest records both without reconciling the discrepancy.",
                "The 1,122 national Analysis keys without Samples records cannot be assigned a state using the documented composite key and are excluded from the Texas output.",
            ],
        }
        sample_manifest = {
            **common_manifest,
            "dataset": "USGS Energy Geochemistry Database v2.0 Texas samples",
            "registry_name": "USGS Energy Geochemistry Database v2.0 (Texas samples)",
            "scope": "All source Samples rows whose STATE/Province, stripped and case-folded, equals Texas; preserves samples without analysis rows.",
            "record_count": texas_sample_count,
            "source_key_basis": "Exact JSON composite of (OrderID, SampleNumber), prefixed by the USGS EGDB v2 sample namespace.",
            "output_file": SAMPLE_OUTPUT.relative_to(REFERENCE).as_posix(),
            "output_sha256": sample_output_hash,
            "output_bytes": SAMPLE_OUTPUT.stat().st_size,
            "registry_import": {"entity_type": "geochemistry_sample", "source_key_field": "source_key", "name_field": "Site"},
        }
        analysis_manifest = {
            **common_manifest,
            "dataset": "USGS Energy Geochemistry Database v2.0 Texas analyses",
            "registry_name": "USGS Energy Geochemistry Database v2.0 (Texas analyses)",
            "scope": "All Analysis rows whose exact (OrderID, SampleNumber) key matches exactly one retained Texas Samples row; includes an explicit source sample key and joined sample state.",
            "record_count": texas_analysis_rows,
            "source_key_basis": "Release namespace + original ZIP member path + one-based logical CSV row number including the header; unique per analysis source record.",
            "output_file": ANALYSIS_OUTPUT.relative_to(REFERENCE).as_posix(),
            "output_sha256": analysis_output_hash,
            "output_bytes": ANALYSIS_OUTPUT.stat().st_size,
            "registry_import": {"entity_type": "geochemistry_analysis", "source_key_field": "source_key", "name_field": "OrderID"},
        }
        _write_manifest(SAMPLE_MANIFEST, sample_manifest, force=args.force)
        _write_manifest(ANALYSIS_MANIFEST, analysis_manifest, force=args.force)
        extraction_manifest = {
            **common_manifest,
            "outputs": [
                {"file": SAMPLE_OUTPUT.relative_to(REFERENCE).as_posix(), "rows": texas_sample_count, "sha256": sample_output_hash, "bytes": SAMPLE_OUTPUT.stat().st_size},
                {"file": ANALYSIS_OUTPUT.relative_to(REFERENCE).as_posix(), "rows": texas_analysis_rows, "sha256": analysis_output_hash, "bytes": ANALYSIS_OUTPUT.stat().st_size},
            ],
            "rejected_rows": 0,
            "status": "extraction complete; Registry preflight/import and full API readback remain to be run",
        }
        _write_manifest(EXTRACTION_MANIFEST, extraction_manifest, force=args.force)

        print(f"source_csv_sha256={archive_records['csv']['sha256']} crc={archive_records['csv']['zip_crc']} source_dictionary_sha256={archive_records['dictionary']['sha256']} crc={archive_records['dictionary']['zip_crc']}")
        print(f"source_samples={sample_member_rows} empty={len(all_empty_sample_lines)} csv_record_numbers_including_header={all_empty_sample_lines} physical_end_lines={all_empty_sample_physical_lines} keyed={valid_sample_rows} analysis={analysis_total_rows} national_unassignable_keys={len(national_unassignable_keys)}")
        print(f"texas_samples={texas_sample_count} with_analysis={len(texas_joined_sample_keys)} without_analysis={texas_sample_count - len(texas_joined_sample_keys)} texas_analyses={texas_analysis_rows} join_failures=0 rejected_rows=0")
        print(f"analysis_cp1252_rows={analysis_fallback_rows} bytes={sum(analysis_fallback_bytes.values())} texas_rows={texas_fallback_rows} texas_bytes={sum(texas_fallback_bytes.values())}")
        print(f"samples_output={SAMPLE_OUTPUT.relative_to(ROOT)} bytes={SAMPLE_OUTPUT.stat().st_size} sha256={sample_output_hash}")
        print(f"analysis_output={ANALYSIS_OUTPUT.relative_to(ROOT)} bytes={ANALYSIS_OUTPUT.stat().st_size} sha256={analysis_output_hash}")
        print(f"dictionary_tables={len(dictionaries)} manifest={EXTRACTION_MANIFEST.relative_to(ROOT)}")
        return 0
    finally:
        for temp_path in temp_paths:
            if temp_path.exists():
                temp_path.unlink()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
