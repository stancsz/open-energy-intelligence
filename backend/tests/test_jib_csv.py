from __future__ import annotations

import hashlib

import pytest

from backend.app.jib_csv import JibCsvImportError, normalize_jib_csv


COLUMN_MAP = {
    "line_id": "Line #",
    "asset_id": "Property",
    "cost_category": "Account",
    "gross_charge_amount": "Gross",
    "participating_interest": "WI",
    "reported_partner_amount": "Billed",
}
STATEMENT = {
    "statement_id": "USER-STATEMENT-01",
    "partner_id": "USER-PARTNER-03",
    "period": "2026-06",
    "currency_code": "USD",
    "statement_total": "9.99",
    "absolute_tolerance": "0.02",
}


def test_user_mapped_csv_normalizes_to_jib_contract_and_keeps_digest_row_refs():
    content = (
        "Line #,Property,Account,Gross,WI,Billed\n"
        "001,LEASE-9,Field labor,10.00,0.75,7.50\n"
        "002,LEASE-9,Vendor credit,-2.00,0.75,-1.51\n"
    ).encode()
    result = normalize_jib_csv(content, filename="operator-export.csv", column_map=COLUMN_MAP, statement=STATEMENT)
    digest = hashlib.sha256(content).hexdigest()

    assert result["filename"] == "operator-export.csv"
    assert result["source_sha256"] == digest
    assert result["source_refs"] == [f"user-upload:sha256:{digest}"]
    assert result["line_count"] == 2
    assert result["normalized_inputs"]["statement_id"] == "USER-STATEMENT-01"
    assert result["normalized_inputs"]["lines"][0]["source_ref"] == f"user-upload:sha256:{digest}:row:2"
    assert result["normalized_inputs"]["lines"][0]["gross_charge_amount"] == "10.00"
    assert result["normalized_inputs"]["lines"][1]["reported_partner_amount"] == "-1.51"


def test_csv_normalization_accepts_utf8_bom_and_trims_headers_and_values():
    content = (
        "\ufeffLine #,Property,Account,Gross,WI,Billed\n"
        " 001 , LEASE-9 , Field labor , 10.00 , 0.75 , 7.50 \n"
    ).encode("utf-8")
    result = normalize_jib_csv(content, filename="statement.csv", column_map=COLUMN_MAP, statement=STATEMENT)
    line = result["normalized_inputs"]["lines"][0]
    assert line["line_id"] == "001"
    assert line["asset_id"] == "LEASE-9"
    assert line["cost_category"] == "Field labor"


@pytest.mark.parametrize(
    ("content", "column_map", "error"),
    [
        (b"Line #,Line #,Account,Gross,WI,Billed\n1,A,x,1,1,1\n", COLUMN_MAP, "duplicate header"),
        (b"Line #,Property,Account,Gross,WI\n1,A,x,1,1\n", COLUMN_MAP, "mapped CSV columns are missing"),
        (
            b"Line #,Property,Account,Gross,WI,Billed\n1,A,x,1,1,1\n",
            {**COLUMN_MAP, "asset_id": "Line #"},
            "different CSV column",
        ),
        (
            b"Line #,Property,Account,Gross,WI,Billed\n1,A,x,1,1,1\n",
            {**COLUMN_MAP, "unexpected": "Other"},
            "map exactly",
        ),
    ],
)
def test_csv_normalization_rejects_ambiguous_or_incomplete_column_maps(content, column_map, error):
    with pytest.raises(JibCsvImportError, match=error):
        normalize_jib_csv(content, filename="statement.csv", column_map=column_map, statement=STATEMENT)


def test_csv_normalization_rejects_malformed_rows_invalid_decimals_and_non_utf8():
    with pytest.raises(JibCsvImportError, match="more values than the header"):
        normalize_jib_csv(
            b"Line #,Property,Account,Gross,WI,Billed\n1,A,x,1,1,1,extra\n",
            filename="statement.csv", column_map=COLUMN_MAP, statement=STATEMENT,
        )
    with pytest.raises(JibCsvImportError, match="invalid JIB fields"):
        normalize_jib_csv(
            b"Line #,Property,Account,Gross,WI,Billed\n1,A,x,not-money,1,1\n",
            filename="statement.csv", column_map=COLUMN_MAP, statement=STATEMENT,
        )
    with pytest.raises(JibCsvImportError, match="UTF-8"):
        normalize_jib_csv(b"\xff\xfe", filename="statement.csv", column_map=COLUMN_MAP, statement=STATEMENT)


def test_csv_normalization_requires_bounded_csv_file_and_valid_statement():
    with pytest.raises(JibCsvImportError, match=r"\.csv extension"):
        normalize_jib_csv(b"data", filename="statement.xlsx", column_map=COLUMN_MAP, statement=STATEMENT)
    with pytest.raises(JibCsvImportError, match="no JIB line items"):
        normalize_jib_csv(
            b"Line #,Property,Account,Gross,WI,Billed\n",
            filename="statement.csv", column_map=COLUMN_MAP, statement=STATEMENT,
        )
    with pytest.raises(JibCsvImportError, match="invalid JIB statement fields"):
        normalize_jib_csv(
            b"Line #,Property,Account,Gross,WI,Billed\n1,A,x,1,1,1\n",
            filename="statement.csv", column_map=COLUMN_MAP, statement={**STATEMENT, "period": "2026-13"},
        )
