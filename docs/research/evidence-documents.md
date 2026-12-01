# Local evidence documents

This module adds a user controlled evidence layer for land, title, deal, permit, invoice and research tasks. It is a clean-room document utility built around original source text and explicit human review. It does not infer ownership, determine title, underwrite an asset, or copy vendor research.

## Intake and provenance

`POST /api/v1/evidence-documents` accepts one UTF-8 `.txt` or `.md` file or a text-searchable `.pdf`, up to 15 MB. The import computes SHA-256 over the original bytes, extracts page-addressable text, and records a user-entered title/type, optional source page/date and registry entity, rights state, and terms note. Original binary bytes are not stored. Extracted text is stored in the local PostgreSQL database so it can be searched and reviewed without sending it to a remote service.

For PDF files the application extracts text from each PDF page. pypdf documents this page-level method and warns that scanned or image-only PDFs may have little or no extractable text; this implementation rejects files with no extracted text and does not run OCR. PDF table reading order and formatting are not guaranteed. See the [pypdf text extraction guide](https://pypdf.readthedocs.io/en/7.0.0/user/extract-text.html).

## Exact source annotations

An annotation records the document ID, page number, zero-based character offsets, exact quote, category, optional explanatory note, optional registry entity ID, and original file SHA-256. The server checks that the quote exactly matches the stored page at those offsets. A unique quote may omit the offset; repeated quotes require an explicit offset. A newly submitted annotation stays `pending_review` until a user approves or rejects it. Every review action appends a reviewer, decision, note, and timestamp.

An approved annotation means a person accepted the annotation record. It does not establish that the quoted statement is true, legally effective, current, or a complete account of a title or commercial obligation. Reviewers should inspect the source page and check dates, parties, amendments, recording references, and jurisdiction independently.

## Routes

| Route | Purpose |
|---|---|
| `POST /api/v1/evidence-documents` | Upload and locally extract a supported document. |
| `GET /api/v1/evidence-documents` | Search title and extracted text; optionally filter by document type. |
| `GET /api/v1/evidence-documents/{id}` | Read provenance, extracted pages, annotations, and review history. |
| `POST /api/v1/evidence-documents/{id}/annotations` | Add an exact page/character span, category, note and optional entity link. |
| `POST /api/v1/evidence-annotations/{id}/review` | Append an approve/reject decision. |

## Remaining scope

There is no OCR, DOCX parsing, document redaction, clause classification, chain-of-title computation, interest-deck normalization, pooling/curative workflow, payment reconciliation, semantic search, or automatic claim extraction. Source URLs and rights labels are supplied by the user; they are not verified citations or a grant of redistribution permission. This local feature has synthetic fixture tests but has not been validated against a rights-cleared real title, contract, or deal document corpus.
