from __future__ import annotations

import json

import pytest

from backend.app.registry import (
    RegistryFormatError,
    build_exact_match_candidates,
    iter_registry_rows,
    normalize_exact_match_value,
    validate_entity_type,
)


def test_csv_registry_keeps_arbitrary_entity_fields_and_name():
    content = b"id,company_name,basin,active\nCO-1,Example Operator,Permian,true\n"
    rows = list(iter_registry_rows("companies.csv", content, source_key_field="id"))
    assert len(rows) == 1
    assert rows[0].source_key == "CO-1"
    assert rows[0].name == "Example Operator"
    assert rows[0].attributes["basin"] == "Permian"


def test_csv_registry_reports_missing_keys_and_preserves_duplicate_ids_for_import_guard():
    content = b"id,name\n1,first\n,missing\n1,duplicate\n"
    rows = list(iter_registry_rows("records.csv", content))
    assert rows[0].parse_error is None
    assert "missing required source key" in rows[1].parse_error
    assert rows[2].source_key == "1"
    assert rows[2].parse_error is None


def test_csv_registry_rejects_file_level_header_errors():
    with pytest.raises(RegistryFormatError, match="unique"):
        list(iter_registry_rows("duplicate.csv", b"id,id\n1,2\n"))
    with pytest.raises(RegistryFormatError, match="missing selected source key"):
        list(iter_registry_rows("wrong.csv", b"key,name\n1,A\n", source_key_field="id"))


def test_json_registry_accepts_records_array_with_nested_values():
    content = json.dumps({"records": [{"record_id": "X-1", "name": "Project X", "capacity": {"mw": 80}}]}).encode()
    rows = list(iter_registry_rows("records.json", content, source_key_field="record_id"))
    assert rows[0].source_key == "X-1"
    assert rows[0].attributes["capacity"] == {"mw": 80}


def test_geojson_registry_preserves_geometry_and_uses_feature_id():
    content = json.dumps({
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "id": "PROJECT-7", "geometry": {"type": "Point", "coordinates": [-100, 32]}, "properties": {"name": "Solar Seven", "mw": 40}}],
    }).encode()
    rows = list(iter_registry_rows("projects.geojson", content, source_key_field="id"))
    assert rows[0].source_key == "PROJECT-7"
    assert rows[0].name == "Solar Seven"
    assert rows[0].attributes["_geojson_geometry"]["coordinates"] == [-100, 32]


def test_registry_parser_rejects_invalid_json_and_unsupported_files():
    with pytest.raises(RegistryFormatError, match="invalid JSON"):
        list(iter_registry_rows("records.json", b"{bad"))
    with pytest.raises(RegistryFormatError, match="accepts CSV"):
        list(iter_registry_rows("records.xlsx", b"not a supported format"))


def test_entity_type_is_normalized_and_restricted_to_safe_identifiers():
    assert validate_entity_type("Power_Project") == "power_project"
    with pytest.raises(RegistryFormatError):
        validate_entity_type("Power Project")
    with pytest.raises(RegistryFormatError):
        validate_entity_type("../../datasets")


def _match_record(record_id: str, source_key: str, dataset_id: str, value: object) -> dict:
    return {
        "id": record_id,
        "dataset_id": dataset_id,
        "entity_type": "company",
        "source_key": source_key,
        "name": source_key,
        "attributes": {"external_id": value},
        "dataset_name": dataset_id,
        "source_url": "https://example.test/source",
        "rights_state": "user-provided",
        "terms_label": "test input",
        "sha256": "0" * 64,
    }


def test_exact_match_normalization_is_unicode_case_insensitive_and_trim_only():
    assert normalize_exact_match_value("  ＡＰＩ-42 ") == "api-42"
    assert normalize_exact_match_value("API 42") == "api 42"
    assert normalize_exact_match_value({"id": "42"}) is None
    assert normalize_exact_match_value(["42"]) is None
    assert normalize_exact_match_value("   ") is None


def test_exact_match_candidates_are_cross_dataset_pairs_with_source_provenance():
    left = [
        _match_record("l1", "well-1", "left", "  ＡＰＩ-42 "),
        _match_record("l2", "well-2", "left", "not-the-same"),
        _match_record("l3", "well-3", "left", "  "),
    ]
    right = [_match_record("r1", "permit-1", "right", "api-42")]

    result = build_exact_match_candidates(left, right, left_field="external_id", right_field="external_id")

    assert result["total_candidate_pairs"] == 1
    assert result["more_candidates"] is False
    assert result["excluded_ambiguous_key_count"] == 0
    assert result["items"][0]["left"]["source_key"] == "well-1"
    assert result["items"][0]["right"]["source_key"] == "permit-1"
    assert result["items"][0]["matched_values"] == {"left": "  ＡＰＩ-42 ", "right": "api-42"}
    assert result["items"][0]["ambiguity"] == {
        "left_record_count": 1,
        "right_record_count": 1,
        "pair_count": 1,
    }


def test_exact_match_candidates_report_duplicate_buckets_and_bound_output():
    left = [_match_record(f"l{i}", f"well-{i}", "left", "API-42") for i in range(2)]
    right = [_match_record(f"r{i}", f"permit-{i}", "right", "api-42") for i in range(2)]

    result = build_exact_match_candidates(left, right, left_field="external_id", right_field="external_id", limit=2)

    assert result["total_candidate_pairs"] == 4
    assert result["more_candidates"] is True
    assert len(result["items"]) == 2
    assert result["items"][0]["ambiguity"]["pair_count"] == 4

    refused = build_exact_match_candidates(
        left,
        right,
        left_field="external_id",
        right_field="external_id",
        max_pairs_per_value=3,
    )
    assert refused["items"] == []
    assert refused["total_candidate_pairs"] == 0
    assert refused["excluded_ambiguous_key_count"] == 1
