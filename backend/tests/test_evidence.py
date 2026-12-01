from __future__ import annotations

from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend.app.evidence import EvidenceFormatError, extract_document_pages, locate_quote


def text_pdf(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
    })
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = stream
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def blank_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_text_and_markdown_keep_form_feed_page_boundaries():
    media_type, pages = extract_document_pages("title-abstract.txt", b"Grantor conveys 80 acres.\fReserved minerals: 12.5%.")
    assert media_type == "text/plain"
    assert pages == ["Grantor conveys 80 acres.", "Reserved minerals: 12.5%."]

    media_type, pages = extract_document_pages("memo.md", b"# Deal note\nOperator: Example")
    assert media_type == "text/markdown"
    assert pages == ["# Deal note\nOperator: Example"]


def test_searchable_pdf_extraction_is_page_addressable():
    media_type, pages = extract_document_pages("abstract.pdf", text_pdf("Grantor conveys 80 acres"))
    assert media_type == "application/pdf"
    assert len(pages) == 1
    assert "Grantor conveys 80 acres" in pages[0]


def test_document_parser_rejects_unsupported_malformed_and_unsearchable_inputs():
    with pytest.raises(EvidenceFormatError, match="accept UTF-8"):
        extract_document_pages("scan.png", b"binary")
    with pytest.raises(EvidenceFormatError, match="signature"):
        extract_document_pages("fake.pdf", b"plain text")
    with pytest.raises(EvidenceFormatError, match="UTF-8"):
        extract_document_pages("bad.txt", b"\xff")
    with pytest.raises(EvidenceFormatError, match="no text"):
        extract_document_pages("blank.txt", b" \n\t")
    with pytest.raises(EvidenceFormatError, match="scanned pages"):
        extract_document_pages("blank.pdf", blank_pdf())


def test_quote_location_requires_exact_unique_text_or_valid_offsets():
    page = "Lease term: 20 years. Royalty: 18.75%."
    start = page.index("Royalty: 18.75%.")
    assert locate_quote(page, "Royalty: 18.75%.") == (start, start + len("Royalty: 18.75%."))
    assert locate_quote("same / same", "same", 7) == (7, 11)
    with pytest.raises(EvidenceFormatError, match="appears more than once"):
        locate_quote("same / same", "same")
    with pytest.raises(EvidenceFormatError, match="do not match"):
        locate_quote(page, "Lease term", 1)
    with pytest.raises(EvidenceFormatError, match="verbatim"):
        locate_quote(page, "Lease: 20 years")
