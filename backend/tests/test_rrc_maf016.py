import hashlib
import json

import pytest

from backend.app.rrc_maf016 import (
    REPOSITORY_ROOT,
    Maf016FormatError,
    Maf016Record,
    Oga049mFormatError,
    _parse_args,
    _oga049m_parse_args,
    join_well_features,
    main_oga049m,
    match_maf016_permit_candidates,
    normalize_texas_api,
    parse_maf016,
    parse_oga049m_permit_records,
)


def _maf016_row(**fields):
    row = bytearray(b" " * 240)
    layout = {
        "quad_number": (0, 7),
        "api_number": (7, 15),
        "survey": (15, 70),
        "block": (70, 80),
        "section": (80, 88),
        "abstract": (88, 94),
        "operator": (94, 126),
        "total_depth": (126, 131),
        "well_number": (131, 137),
        "lease_name": (137, 169),
        "permit_number": (169, 175),
        "rrc_lease_id": (175, 181),
        "field_name": (181, 213),
        "completion_date": (213, 221),
        "plug_date": (221, 229),
        "refer_to_api": (229, 237),
        "on_off_schedule": (237, 238),
        "oil_gas_code": (238, 239),
    }
    for key, value in fields.items():
        start, end = layout[key]
        encoded = value.encode("ascii")
        assert len(encoded) <= end - start
        row[start:end] = encoded.ljust(end - start, b" ")
    return bytes(row)


def _record(api_number="00134567", row_number=1, permit_number="123456"):
    return Maf016Record(
        row_number=row_number,
        api_number=api_number,
        survey="SURVEY A",
        block="1",
        section="4",
        abstract="A-12",
        operator="Example Operator",
        total_depth="00800",
        well_number="1",
        lease_name="Lease A",
        permit_number=permit_number,
        rrc_lease_id="000001",
        field_name="Field A",
        completion_date="20240131",
        plug_date="00000000",
        refer_to_api="00000000",
        on_off_schedule="N",
        oil_gas_code="O",
        quad_number="1234567",
    )


def _oga049m_record(**fields):
    row = bytearray(b" " * 510)
    row[0:2] = b"02"
    row[2:4] = b"02"
    layout = {
        "permit_number": (4, 11),
        "sequence_number": (11, 13),
        "county_code": (13, 16),
        "lease_name": (16, 48),
        "district": (48, 50),
        "well_number": (50, 56),
    }
    for key, value in fields.items():
        start, end = layout[key]
        encoded = value.encode("ascii")
        assert len(encoded) <= end - start
        row[start:end] = encoded.ljust(end - start, b" ")
    return bytes(row)


def test_maf016_parses_fixed_width_ascii_and_preserves_zero_padded_keys():
    row = _maf016_row(
        quad_number="1234567",
        api_number="00134567",
        survey="SURVEY A",
        block="BLOCK 1",
        section="SEC4",
        abstract="A-12",
        operator="Example Operator",
        total_depth="00800",
        well_number="1",
        lease_name="Lease A",
        permit_number="123456",
        rrc_lease_id="000001",
        field_name="Field A",
        completion_date="20240131",
        plug_date="00000000",
        refer_to_api="00000000",
        on_off_schedule="N",
        oil_gas_code="O",
    )

    records, issues = parse_maf016(row + b"\r\n")

    assert issues == []
    assert len(records) == 1
    assert records[0].api_number == "00134567"
    assert records[0].operator == "Example Operator"
    assert records[0].permit_number == "123456"
    assert records[0].completion_date == "20240131"
    assert records[0].refer_to_api == "00000000"


def test_maf016_rejects_bad_api_rows_and_non_ascii_without_dropping_counts():
    valid = _maf016_row(api_number="00134567")
    bad_api = _maf016_row(api_number="00000000")
    non_ascii = bytearray(_maf016_row(api_number="00134568"))
    non_ascii[20] = 0xFF

    records, issues = parse_maf016(valid + b"\n" + bad_api + b"\n" + bytes(non_ascii))

    assert [record.api_number for record in records] == ["00134567"]
    assert [(issue.row_number, issue.reason) for issue in issues] == [
        (2, "API number must be a nonzero 8-digit value"),
        (3, "record contains non-ASCII bytes"),
    ]


def test_maf016_requires_exact_fixed_record_lengths():
    with pytest.raises(Maf016FormatError, match="multiple of 240"):
        parse_maf016(b"too short")
    with pytest.raises(Maf016FormatError, match="expected 240"):
        parse_maf016(_maf016_row() + b"\nshort\n")


@pytest.mark.parametrize(("raw", "expected"), [
    ("00134567", "00134567"),
    ("42-001-34567-0000", "00134567"),
    ("42001345670000", "00134567"),
    ("4200134567", "00134567"),
    ("bad-api", None),
    ("52001345670000", None),
])
def test_texas_api_values_normalize_only_supported_shapes(raw, expected):
    assert normalize_texas_api(raw) == expected


def test_join_enriches_only_one_to_one_api_matches_and_reports_other_cases():
    features = [
        {"type": "Feature", "id": "one", "properties": {"API": "42001345670000"},
         "geometry": {"type": "Point", "coordinates": [-102, 31]}},
        {"type": "Feature", "id": "no-match", "properties": {"API": "42001345680000"},
         "geometry": {"type": "Point", "coordinates": [-102, 31]}},
        {"type": "Feature", "id": "missing", "properties": {"name": "No API"},
         "geometry": {"type": "Point", "coordinates": [-102, 31]}},
    ]

    joined, counts = join_well_features(features, [_record()])

    assert joined[0]["properties"]["openenergy_rrc_api_join"]["status"] == "matched"
    assert joined[0]["properties"]["openenergy_rrc_api_join"]["maf016"]["permit_number"] == "123456"
    assert joined[1]["properties"]["openenergy_rrc_api_join"]["status"] == "no_maf016_match"
    assert joined[2]["properties"]["openenergy_rrc_api_join"]["status"] == "missing_or_unsupported_api"
    assert counts["map_features_matched_one_to_one"] == 1
    assert counts["map_features_without_maf016_match"] == 1
    assert counts["map_features_missing_or_unsupported_api"] == 1


def test_join_marks_duplicate_api_keys_ambiguous_instead_of_picking_a_row():
    features = [
        {"type": "Feature", "properties": {"API": "00134567"}},
        {"type": "Feature", "properties": {"API": "42-001-34567-0000"}},
    ]

    joined, counts = join_well_features(features, [_record()])

    assert [feature["properties"]["openenergy_rrc_api_join"]["status"] for feature in joined] == [
        "ambiguous_api_match", "ambiguous_api_match"
    ]
    assert all("maf016" not in feature["properties"]["openenergy_rrc_api_join"] for feature in joined)
    assert counts["map_features_ambiguous"] == 2
    assert counts["maf016_records_ambiguous"] == 1


def test_join_reports_duplicate_attribute_records_as_ambiguous():
    feature = {"type": "Feature", "properties": {"API": "00134567"}}

    joined, counts = join_well_features([feature], [_record(row_number=1), _record(row_number=2)])

    assert joined[0]["properties"]["openenergy_rrc_api_join"]["status"] == "ambiguous_api_match"
    assert counts["map_features_ambiguous"] == 1
    assert counts["maf016_records_ambiguous"] == 2


def test_maf016_permit_number_returns_a_unique_review_candidate_and_flags_no_match():
    permit_rows = [{
        "row_number": 4,
        "source_key": "123456:01",
        "permit_number": "123456",
        "sequence_number": "01",
        "attributes": {"operator": "Example Operator", "lease": "Lease A"},
    }]

    results, counts = match_maf016_permit_candidates(
        [_record(row_number=1), _record(row_number=2, permit_number="999999"),
         _record(row_number=3, permit_number="")],
        permit_rows,
    )

    assert [row["status"] for row in results] == [
        "unique_permit_candidate", "no_permit_candidate", "missing_well_permit_number",
    ]
    assert results[0]["permit_candidates"][0]["permit_key"] == "123456:01"
    assert results[0]["permit_candidates"][0]["attributes"]["operator"] == "Example Operator"
    assert all(row["assigned_permit"] is None for row in results)
    assert counts["wells_unique_candidates"] == 1
    assert counts["wells_without_permit_match"] == 1
    assert counts["wells_missing_permit_number"] == 1


def test_maf016_permit_number_with_multiple_sequences_is_ambiguous_not_assigned():
    permit_rows = [
        {"source_key": "123456:01", "permit_number": "123456", "sequence_number": "01", "attributes": {"operator": "A"}},
        {"source_key": "123456:02", "permit_number": "123456", "sequence_number": "02", "attributes": {"operator": "B"}},
    ]

    results, counts = match_maf016_permit_candidates([_record()], permit_rows)

    assert results[0]["status"] == "ambiguous_permit_candidates"
    assert [row["permit_key"] for row in results[0]["permit_candidates"]] == ["123456:01", "123456:02"]
    assert results[0]["assigned_permit"] is None
    assert counts["wells_with_ambiguous_permit_candidates"] == 1
    assert counts["wells_unique_candidates"] == 0


def test_maf016_permit_candidate_with_missing_sequence_is_reported_not_assigned():
    results, counts = match_maf016_permit_candidates(
        [_record()],
        [{"source_key": "123456", "permit_number": "123456", "sequence_number": "", "attributes": {}}],
    )

    assert results[0]["status"] == "invalid_permit_candidate"
    assert results[0]["permit_candidates"][0]["permit_key"] is None
    assert results[0]["assigned_permit"] is None
    assert counts["permit_rows_with_issues"] == 1
    assert counts["wells_with_invalid_permit_candidate"] == 1


def test_oga049m_parses_synthetic_type_02_permit_fields_and_candidate_row():
    record = _oga049m_record(
        permit_number="0012345",
        sequence_number="99",
        county_code="001",
        lease_name="SYNTHETIC LEASE",
        district="07",
        well_number="A-1",
    )

    records, issues = parse_oga049m_permit_records(record)

    assert issues == []
    assert len(records) == 1
    assert records[0].permit_number == "0012345"
    assert records[0].sequence_number == "99"
    assert records[0].county_code == "001"
    assert records[0].lease_name == "SYNTHETIC LEASE"
    assert records[0].district == "07"
    assert records[0].well_number == "A-1"
    assert records[0].source_key == "0012345:99"
    assert records[0].as_candidate_row()["attributes"]["lease_name"] == "SYNTHETIC LEASE"

    candidates, counts = match_maf016_permit_candidates(
        [_record(permit_number="0012345")],
        [records[0].as_candidate_row()],
    )
    assert candidates[0]["status"] == "unique_permit_candidate"
    assert candidates[0]["permit_candidates"][0]["permit_key"] == "0012345:99"
    assert candidates[0]["assigned_permit"] is None
    assert counts["wells_unique_candidates"] == 1


def test_oga049m_skips_other_known_segments_and_rejects_malformed_permit_rows():
    other_segment = bytearray(b" " * 510)
    other_segment[0:2] = b"01"
    invalid_permit = _oga049m_record(
        permit_number="00A2345",
        sequence_number="99",
        county_code="001",
        district="07",
    )
    invalid_embedded_id = bytearray(_oga049m_record(
        permit_number="0012345",
        sequence_number="99",
        county_code="001",
        district="07",
    ))
    invalid_embedded_id[2:4] = b"03"

    records, issues = parse_oga049m_permit_records(
        bytes(other_segment) + b"\n" + invalid_permit + b"\n" + bytes(invalid_embedded_id)
    )

    assert records == []
    assert [(issue.row_number, issue.reason, issue.disposition) for issue in issues] == [
        (1, "known non-permit record type '01' skipped", "skipped"),
        (2, "permit_number contains nonnumeric characters", "rejected"),
        (3, "type-02 row has embedded record ID '03'; expected '02'", "rejected"),
    ]


def test_oga049m_rejects_wrong_record_lengths():
    with pytest.raises(Oga049mFormatError, match="multiple of 510"):
        parse_oga049m_permit_records(b"too short")
    with pytest.raises(Oga049mFormatError, match="expected 510"):
        parse_oga049m_permit_records(_oga049m_record() + b"\nshort\n")


def test_cli_refuses_unverified_rights_state():
    with pytest.raises(SystemExit):
        _parse_args([
            "--well-points", "wells.geojson",
            "--maf016", "api.txt",
            "--well-source-url", "https://example.org/wells",
            "--api-source-url", "https://example.org/api",
            "--rights-state", "public-record-terms-unverified",
            "--terms-note", "terms not reviewed",
            "--output", "joined.geojson",
        ])


def test_oga049m_cli_accounts_for_every_synthetic_row_and_writes_provenance(tmp_path):
    source = tmp_path / "synthetic-oga049m.txt"
    output = tmp_path / "parsed-permits.json"
    valid = _oga049m_record(
        permit_number="0012345",
        sequence_number="99",
        county_code="001",
        lease_name="SYNTHETIC LEASE",
        district="07",
        well_number="A-1",
    )
    non_permit = bytearray(b" " * 510)
    non_permit[0:2] = b"01"
    malformed = _oga049m_record(
        permit_number="00A2345",
        sequence_number="99",
        county_code="001",
        district="07",
    )
    source_bytes = valid + b"\n" + bytes(non_permit) + b"\n" + malformed
    source.write_bytes(source_bytes)

    assert main_oga049m([
        "--permit-master", str(source),
        "--source-url", "https://example.org/rrc/",
        "--data-as-of", "2026-11-29",
        "--rights-state", "synthetic",
        "--terms-note", "Hand-built parser fixture; not regulator data.",
        "--output", str(output),
    ]) == 0

    result = json.loads(output.read_text(encoding="utf-8"))
    manifest = json.loads(output.with_suffix(".manifest.json").read_text(encoding="utf-8"))
    assert result["source"]["rights_state"] == "synthetic"
    assert result["source"]["file_sha256"] == hashlib.sha256(source_bytes).hexdigest()
    assert result["counts"] == {
        "total_input_rows": 3,
        "accepted_permit_rows": 1,
        "skipped_non_permit_rows": 1,
        "rejected_rows": 1,
    }
    assert (result["counts"]["accepted_permit_rows"]
            + result["counts"]["skipped_non_permit_rows"]
            + result["counts"]["rejected_rows"]) == 3
    assert result["records"][0]["source_key"] == "0012345:99"
    assert [(issue["row_number"], issue["disposition"]) for issue in result["issues"]] == [
        (2, "skipped"), (3, "rejected"),
    ]
    assert manifest["rights_state_is_user_attested_not_a_legal_determination"] is True
    assert manifest["accepted_source_rows"] == [1]
    assert manifest["source"]["sha256"] == hashlib.sha256(source_bytes).hexdigest()
    assert manifest["output_sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()


def test_oga049m_cli_refuses_unverified_rights_and_repository_outputs(tmp_path):
    with pytest.raises(SystemExit):
        _oga049m_parse_args([
            "--permit-master", str(tmp_path / "synthetic.txt"),
            "--source-url", "https://example.org/rrc/",
            "--rights-state", "public-record-terms-unverified",
            "--terms-note", "Terms are unresolved.",
            "--output", str(tmp_path / "parsed.json"),
        ])

    source = tmp_path / "synthetic.txt"
    source.write_bytes(_oga049m_record(
        permit_number="0012345", sequence_number="01", county_code="001", district="07"
    ))
    refused_output = REPOSITORY_ROOT / f"refuse-{tmp_path.name}.json"
    with pytest.raises(SystemExit, match="inside the repository"):
        main_oga049m([
            "--permit-master", str(source),
            "--source-url", "https://example.org/rrc/",
            "--rights-state", "synthetic",
            "--terms-note", "Synthetic fixture only.",
            "--output", str(refused_output),
        ])
    assert not refused_output.exists()
