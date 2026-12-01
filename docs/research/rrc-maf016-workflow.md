# RRC MAF016 local join workflow

**Status:** OGA096/MAF016 parsing, the API-key join, OGA049M permit-row parsing, a guarded OGA049M CLI and the MAF016-to-permit candidate routine are implemented with synthetic-fixture coverage only. No RRC fixed-width file has been processed and no actual well-to-permit join has been run.

## Source format

The RRC [data download page](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/) lists statewide API data in ASCII and links the [MAF016 mapping-well manual](https://www.rrc.texas.gov/media/bkyl5qvx/well-api-manual.pdf). The manual describes 240-character ASCII fixed-block records. The record includes an eight-digit API well-bore number, operator, permit number, well number, lease, field, completion/plug dates and a refer-to API field. It does not contain point coordinates; it is intended to be used with separate well-location data.

The local adapter reads that MAF016 layout and joins it to a GeoJSON or zipped point Shapefile by the Texas API county-plus-well-bore key. It accepts the eight-digit form in MAF016 and common 10- or 14-digit Texas forms in a map file. It retains source attributes and marks one-to-many or duplicate keys as ambiguous without selecting a winner. The MAF016 permit field is retained as supplied; it is not asserted to be an exact join to the current seven-digit drilling-permit master record.

## OGA049M permit-master parser

The RRC [OGA049M manual](https://www.rrc.texas.gov/media/zgccdjpi/drillingpermitmasterpluslatitudesandlongitudes_oga049m_july1.pdf) specifies 510-byte fixed records and identifies record type `02` as the drilling permit master segment. Its DAPERMIT layout (section II.13) lists a record ID at one-based position 1, a second displayed record ID at position 3, the seven-character permit number at position 5, the two-character sequence at position 12, county code at position 14, lease name at position 17, district at position 49, and well number at position 51. The parser treats these published positions as one-based byte offsets and verifies that both displayed record IDs are `02` before accepting a permit row.

`parse_oga049m_permit_records` is a pure byte-to-record function. It records known non-permit segment rows as explicitly `skipped`, rejects unknown record types, invalid embedded IDs and malformed keys, and preserves zero-padded permit and sequence strings. `Oga049mPermitRecord.as_candidate_row()` converts an accepted synthetic or caller-provided record into the input shape used by `match_maf016_permit_candidates`. The separate CLI reads a locally supplied file, writes selected parsed rows and a source-hash manifest outside the repository, and reports accepted, skipped and rejected input-row counts. It performs no network requests and does not assign a well to a permit.

Hand-authored byte fixtures cover a type-02 row, expected key and descriptive fields, a skipped non-permit segment, a malformed numeric field, an invalid embedded ID and invalid record lengths. The CLI fixture verifies that each synthetic row is accepted, skipped or rejected and that the input/output digests are recorded. This checks the implementation against the manual's stated positions only. No actual OGA049M file was available or processed, so the fixture does not establish compatibility with a current RRC export or validate any real well-to-permit match.

## OGA049M local file intake

The entry point is `python -m backend.app.rrc_oga049m`. It requires an explicit source URL, terms note and rights state. The unresolved state is not an allowed choice; `documented` is an operator assertion that the exact source terms permit the planned local transformation, while `user-provided` and `synthetic` are for those respective inputs. These assertions do not grant permission or determine legal status. Both the supplied file and output must resolve outside the repository.

```powershell
.venv\Scripts\python.exe -m backend.app.rrc_oga049m `
  --permit-master "C:\data\authorized-oga049m.txt" `
  --source-url "https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/" `
  --data-as-of 2026-11-29 `
  --rights-state documented `
  --terms-note "Exact source terms permit this local parse; no source records are redistributed." `
  --output "C:\data\parsed-permits.json"
```

The JSON output contains only selected type-02 fields, source URL, selected rights note, source-file SHA-256 and per-row issue dispositions. The sidecar manifest records input/output digests, accepted source row numbers, row counts and limitations. Known non-permit segments are explicitly counted as skipped; malformed or unknown rows are reported as rejected. There is no automatic identity link or permit assignment. Do not run this against an actual RRC source until source-specific terms permit the intended local processing; even then, retain the input, selected output and manifest outside Git.

## Permit-number candidate routine

`match_maf016_permit_candidates` compares the permit number already present in a parsed MAF016 record with caller-supplied permit rows containing `permit_number`, `sequence_number` and `source_key`. It preserves permit number plus sequence as the permit identity. Since MAF016 does not supply the permit-master sequence, permit number alone only narrows candidate rows: one complete row is reported as `unique_permit_candidate`, no row as `no_permit_candidate`, and multiple rows/sequences as `ambiguous_permit_candidates`. Missing or malformed candidate keys stay visible as issues. The routine never assigns a permit automatically. The candidate routine and parser can be chained in memory using fabricated rows; no source file is acquired or opened by either function.

Hand-authored fixtures cover a unique candidate, no candidate, a missing MAF016 permit number, multiple sequences and a permit row missing its sequence. These fixtures verify conservative candidate behavior only; they do not establish the real-world key semantics or join quality of RRC records.

## Rights gate

The RRC site policy gives conditional noncommercial copying permission unless an individual file or page says otherwise. The RRC GIS FAQ says digital map data are intended for RRC internal use. The linked MAF016 file does not state a source-specific transformation license on the download page. These sources do not establish an open-source redistribution or transformation right for this workflow. Keep RRC source data and derived records outside Git. Do not process RRC files with the MAF016 adapter or OGA049M parser until exact source terms or user-provided authorization permit the planned transformation and local validation.

The command requires an explicit rights state and terms note. It refuses `public-record-terms-unverified`; the selected state and note are user assertions, not legal determinations. Output and input paths must stay outside the repository.

## Run against authorized files

```powershell
.venv\Scripts\python.exe -m backend.app.rrc_maf016 `
  --well-points "C:\data\authorized-well-points.zip" `
  --maf016 "C:\data\authorized-maf016.txt" `
  --well-source-url "https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/" `
  --api-source-url "https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/" `
  --data-as-of 2026-11-29 `
  --rights-state documented `
  --terms-note "Source-specific terms permit local transformation; no source data are redistributed." `
  --output "C:\data\authorized-wells-with-maf016.geojson"
```

Use `--rights-state documented` only when the exact source terms permit the planned local transformation; use `user-provided` for a separately authorized user dataset or `synthetic` for fabricated fixtures. The MAF016 join CLI and OGA049M parse CLI remain separate operations. The OGA049M output is a parse result, not a completed well-to-permit join.

The GeoJSON output marks each point `matched`, `no_maf016_match`, `ambiguous_api_match`, or `missing_or_unsupported_api`. The sibling manifest stores both input digests, source URLs, the selected rights state, counts and rejected row numbers. It does not contain raw records. A manifest created from actual records is itself data-sensitive and must remain outside Git.

## Acceptance still required

The parsers and candidate linkage have unit tests built from the public field layouts, not from RRC records. Before claiming the RRC join gate passed, first obtain documented rights for the exact planned use; only then use a rights-cleared exact snapshot and verify source row IDs, exact API values, permit keys, match counts, duplicates, missing keys and output fields against the source files. A MAF016-to-map match is not a human task benchmark. The separate 12 matched tasks and four prospective human holdouts remain required.
