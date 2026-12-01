# Iteration 12 — USGS EGDB Texas Registry evidence

**Verified:** 2026-11-30 UTC  
**Reviewed plan baseline:** `688cecbfbafe9ab328c43960e89fa81e73206b33a78281eb3fa52213e8039a66`  
**Source inspection:** [`iteration-12-source-inspection.json`](iteration-12-source-inspection.json), SHA-256 `58c5573b53c46b2cbcd54b7f61a6195942a7a3fb52b3fb5a36144cd21c336cf1`  
**API:** local Compose Registry through `http://127.0.0.1:4173`; health and database both returned `ok`.

## Source and extraction

The [USGS Energy Geochemistry Database v2.0](https://www.usgs.gov/data/energy-geochemistry-database-ver-20-september-2026), DOI [`10.5066/P1WNUHWO`](https://doi.org/10.5066/P1WNUHWO), is marked CC0 1.0. The official CSV archive SHA-256 is `cf07eeede8d8fed82088950bb762ff236f27a83cfd7659492a6e5c5e8d4aeb29`; the official seven-table data-dictionary archive SHA-256 is `2e069ee0b43f2a24f6fe9fdb8426ada1ea18b48b412702e1b4dc57636f84753f`. Both archive CRC checks passed.

The reproducible extractor is [`acquire_usgs_energy_geochemistry_texas.py`](../../scripts/acquire_usgs_energy_geochemistry_texas.py). It produced two separate UTF-8 CSVs in the Git-ignored `data/reference/downloads/` cache:

| Dataset | Rows | Bytes | Output SHA-256 |
|---|---:|---:|---|
| Texas samples | 6,164 | 3,085,986 | `4a7bab899995ff83d41544f555db4061cacfaab574b78b1b8a6944b2eddca537` |
| Texas analyses | 114,320 | 48,472,617 | `07ec2f76ad6600772c033532062a43fdd311ad09b594149bdd040bcd77e7997e` |

The source archive contains 116,777 Samples logical records including one empty record. That blank record is logical CSV record **109,559 including the header**, with physical end line **109,604** because prior quoted fields span multiple physical lines. The archive also contains 116,776 unique populated samples and 3,771,996 analysis rows; the USGS landing page reports 111,791 samples and 3,619,149 analyses. The observed discrepancy is preserved without adjusting either denominator. Nationally, 1,122 distinct analysis keys have no Samples row and therefore remain unassignable by this join.

Texas selection uses `Samples.STATE/Province.strip().casefold() == "texas"`. The retained 6,164 sample keys join exactly to 114,320 analysis rows; 6,129 samples have analyses, 35 do not, and join failures are zero. The output preserves each source member, one-based logical CSV row including the header, data-record ordinal, physical end line, original columns and composite key. Analysis rows retain a separate `sample_source_key` and `joined_sample_state=Texas`.

Analysis text required mapping 551 invalid UTF-8 bytes across 382 rows through CP1252; 23 selected Texas rows contain 46 of those bytes. Extraction stopped on any unexpected bytes, malformed width, duplicate or incomplete key, count change, or failed join. The seven decoded dictionary CSVs total 142,340 bytes and remain in the ignored cache alongside the source archives and extracts. The aggregate generated output is not committed because tracked reference data had only 2,747 bytes of headroom under the 50 MiB limit.

## Registry import and metadata

The public-reference importer preflighted 71 assets / 501,541 rows, with the known BCER well-application artifact still held out by its unresolved terms conflict. It accepted both EGDB files with zero rejected rows. The local Registry moved from 69 datasets / 381,057 records to **71 datasets / 501,541 records**.

| Registry dataset | Dataset ID | Import ID | Rows | Rights | As of | Output SHA-256 |
|---|---|---|---:|---|---|---|
| USGS Energy Geochemistry Database v2.0 (Texas samples) | `56bdfd33-d5ba-4f31-b3a8-e6cd9357eb39` | `9bece071-98e5-46f0-b476-94ce3d231fb2` | 6,164 | `documented`, CC0 1.0 | 2023-12-31 | `4a7bab899995ff83d41544f555db4061cacfaab574b78b1b8a6944b2eddca537` |
| USGS Energy Geochemistry Database v2.0 (Texas analyses) | `613e3156-b321-4e1c-ad1e-66edd6ac451f` | `2095c053-47f9-4b6c-b8ff-e19a8decd173` | 114,320 | `documented`, CC0 1.0 | 2023-12-31 | `07ec2f76ad6600772c033532062a43fdd311ad09b594149bdd040bcd77e7997e` |

The independent verifier is [`verify_usgs_egdb_registry_readback.py`](../../scripts/verify_usgs_egdb_registry_readback.py). It checked each local CSV row against JSON attributes returned by the Registry, including the complete key, source-member, logical-row, record-ordinal and physical-line provenance, and verified dataset ID, type, rights, date and source-file SHA-256. It completed **two full paginated readbacks per dataset** (7 pages per sample pass and 115 pages per analysis pass); every row hash/key matched and each dataset's ordered key/hash digest was identical on both passes. The ignored machine report is `data/reference/downloads/usgs_egdb_v2_registry_readback.json`, SHA-256 `7c60f40eaecc1362006a651453ad7d10c9ca4583edb22ac3a891edb5535be8b7`.

This evidence establishes local source search and faithful Registry storage. It does not create a geographic join to current wells, leases, permits or operating assets, and it does not close the broader RRC-rights, human-pilot or product-coverage gates.

## Source-to-Registry acceptance reconciliation

- **Official terms versus Registry metadata:** the linked USGS release (DOI `10.5066/P1WNUHWO`) labels the data CC0 1.0. Both API readbacks returned `rights_state=documented`, `terms_label=CC0 1.0 Universal; source: U.S. Geological Survey`, and the same official source URL recorded above.
- **Source counts:** the downloaded files contain 116,776 populated unique samples and 3,771,996 analysis rows, plus one all-empty logical sample record. The USGS page's smaller summary counts are retained as a separate, unresolved vintage discrepancy.
- **Texas filter and join:** `STATE/Province.strip().casefold() == "texas"` selects 6,164 sample keys. Exact `(OrderID, SampleNumber)` matching yields 6,129 samples with analyses, 35 without, 114,320 analysis rows and zero selected-row join failures. The 1,122 distinct nationwide analysis keys absent from Samples remain unassignable.
- **Registry comparison:** the Samples and Analysis IDs in the table above returned 6,164 and 114,320 rows, respectively, with their recorded source/output SHA-256 values, documented CC0 metadata and zero rejected rows. Two complete paginated readbacks per dataset matched every local row hash and source key; ordered key/hash digests matched between passes.
- **Check:** USGS DOI `P1WNUHWO` is CC0; Registry is documented/CC0. Source: 116,776 samples / 3,771,996 analyses. Texas filter + OrderID/SampleNumber join: 6,164 samples (6,129+35), 114,320 analyses, zero failures.
