from __future__ import annotations

from io import BytesIO
from pathlib import PurePath

from pypdf import PdfReader


MAX_DOCUMENT_CHARS = 5_000_000
MAX_DOCUMENT_PAGES = 500
MAX_PDF_PAGE_STREAM_BYTES = 8_000_000
MAX_ANNOTATION_QUOTE_CHARS = 8_000


class EvidenceFormatError(ValueError):
    pass


def extract_document_pages(filename: str, content: bytes) -> tuple[str, list[str]]:
    """Extract locally supplied plain text or searchable PDF into page-addressable text."""
    suffix = PurePath(filename).suffix.lower()
    if suffix not in {".txt", ".md", ".pdf"}:
        raise EvidenceFormatError("evidence documents accept UTF-8 .txt, .md, or searchable .pdf files")
    if not content:
        raise EvidenceFormatError("document is empty")

    if suffix == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise EvidenceFormatError("file extension says PDF but the bytes do not have a PDF signature")
        try:
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise EvidenceFormatError("encrypted PDFs are not supported; provide an authorized, readable copy")
            if not reader.pages or len(reader.pages) > MAX_DOCUMENT_PAGES:
                raise EvidenceFormatError(f"PDF must contain between 1 and {MAX_DOCUMENT_PAGES} pages")
            pages: list[str] = []
            total_chars = 0
            for number, page in enumerate(reader.pages, start=1):
                contents = page.get_contents()
                if contents is not None and len(contents.get_data()) > MAX_PDF_PAGE_STREAM_BYTES:
                    raise EvidenceFormatError(f"PDF page {number} exceeds the content-stream safety limit")
                page_text = page.extract_text() or ""
                total_chars += len(page_text)
                if total_chars > MAX_DOCUMENT_CHARS:
                    raise EvidenceFormatError("extracted document text exceeds the 5 MB character limit")
                pages.append(page_text)
        except EvidenceFormatError:
            raise
        except Exception as exc:
            raise EvidenceFormatError(f"PDF could not be parsed ({type(exc).__name__})") from None
        if not any(page.strip() for page in pages):
            raise EvidenceFormatError("PDF contains no extractable text; scanned pages need a separately reviewed OCR step")
        return "application/pdf", pages

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise EvidenceFormatError("text documents must be UTF-8 encoded") from None
    if "\x00" in text:
        raise EvidenceFormatError("text documents cannot contain NUL characters")
    if len(text) > MAX_DOCUMENT_CHARS:
        raise EvidenceFormatError("document text exceeds the 5 MB character limit")
    pages = text.split("\f")
    if len(pages) > MAX_DOCUMENT_PAGES:
        raise EvidenceFormatError(f"document must contain no more than {MAX_DOCUMENT_PAGES} pages")
    if not any(page.strip() for page in pages):
        raise EvidenceFormatError("document contains no text")
    return ("text/markdown" if suffix == ".md" else "text/plain"), pages


def locate_quote(page_text: str, quote: str, start_offset: int | None = None) -> tuple[int, int]:
    """Return a unique exact quote span, or validate a caller-supplied start offset."""
    if not quote or not quote.strip() or quote != quote.strip():
        raise EvidenceFormatError("quote must contain non-whitespace text without leading or trailing whitespace")
    if len(quote) > MAX_ANNOTATION_QUOTE_CHARS:
        raise EvidenceFormatError(f"quote exceeds {MAX_ANNOTATION_QUOTE_CHARS} characters")
    if start_offset is not None:
        end_offset = start_offset + len(quote)
        if start_offset < 0 or end_offset > len(page_text) or page_text[start_offset:end_offset] != quote:
            raise EvidenceFormatError("quote and character offsets do not match the stored source page")
        return start_offset, end_offset

    first = page_text.find(quote)
    if first < 0:
        raise EvidenceFormatError("quote does not appear verbatim on the selected source page")
    if page_text.find(quote, first + 1) >= 0:
        raise EvidenceFormatError("quote appears more than once on this page; provide its start offset")
    return first, first + len(quote)
