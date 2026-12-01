# Open-data expansion iteration 5

**Status:** Completed for research, EIA-191 acquisition, Registry import and local readback.  
**Checked:** 2026-11-30 UTC  
**Question:** Can a documented-rights, field-level gas-storage dataset improve asset and market-context search without exceeding the 50 MiB tracked-reference-data limit?

## Baseline and acceptance rule

The preceding local Registry state contained 42 documented-rights datasets and 287,653 entities. The tracked reference-data directory occupied 52,424,798 of its 52,428,800-byte cap, leaving 4,002 bytes. The user asked for additional data that fit OpenEnergy's upstream, midstream, gas market, LNG and asset-search use cases, then to keep implementing the repository.

Accept a candidate only when an official source publishes useful records, the source reuse rule is explicit, a bounded extraction preserves period, grain, units, fields and identifiers, and the source/output hashes are reproducible. This iteration passes only if the Registry preflight has no parser/key/hash/count problems, the local import accepts all rows, live API readback matches the exact hashes/counts, and acquisition does not raise the tracked-data cap.

## Candidate search and source decision

Primary-source research covered EIA storage, production and pipeline data, FERC natural-gas forms, BOEM/BSEE offshore mapping and asset records, Alberta regulator data, New Mexico OCD and Texas RRC. Public availability was kept separate from redistribution rights. FERC legacy Form 2 downloads use a Visual FoxPro viewer; current automation and exact reuse terms need further review. BOEM exposes offshore GIS downloads, but layer-level terms, coordinate reference and official-record caveats must be checked before republishing features. Alberta and New Mexico portals list useful regulator records, but the reviewed pages did not establish a broad open redistribution licence. Texas RRC remains behind the existing rights gate.

EIA's government-data reuse page explicitly treats its information products as public domain with attribution, excluding protected third-party content and EIA marks. The EIA Natural Gas Annual describes field-level Form EIA-191 capacity, type and maximum deliverability as of December 31; the Natural Gas Query System exposes annual RP7 and monthly RP8 tables. This is a direct match for gas storage asset search, capacity context, and field status history. It does not supply geospatial coordinates, verified pipeline interconnections, live inventory or observed injection/withdrawal flows.

| Official product | Full query response | Texas extraction | Application use |
|---|---:|---:|---|
| EIA-191 RP7 annual, report year 2024 | 414 rows | 38 field/reservoir records | Operator, field/reservoir, county, type/status, base gas, capacity and maximum daily delivery. |
| EIA-191 RP8 monthly, report year 2026 | 3,264 rows | 312 field-month records across months 1–8 | Preserve the reported field capacity/status attributes and month for history search; not a flow, withdrawal, injection or inventory series. |

## Acquisition and integration

[`scripts/acquire_eia_storage_field_data.py`](../../scripts/acquire_eia_storage_field_data.py) calls the official EIA NGQS endpoints, caches the exact JSON responses, keeps all Texas records including inactive facilities, derives month-scoped source keys, validates the expected column/year/state contract, and writes CSV/JSON manifest pairs. Generated data stays under ignored `data/reference/downloads/`: the tracked-data cap is preserved without loosening it. `scripts/import_public_reference_data.py` discovers the manifest-backed generated CSVs, validates hashes, counts, terms, key uniqueness and source metadata, and remains preview-only unless passed `--apply`.

| Registry dataset | Rows | SHA-256 | Registry ID |
|---|---:|---|---|
| EIA-191 annual Texas field capacity 2024 | 38 | `a56ba574ec9c7f7465d43689e75613ba6d26a1055aa9416ee3ba5fabd68d3a11` | `3e9de5b4-3e2e-4a29-962f-9fead3f2401d` |
| EIA-191 monthly Texas field capacity/status, Jan–Aug 2026 | 312 | `45893ce91279bde6ddfd5e5ea1aa87fa416d589522316a2a0f2b8dacad01cff4` | `c8932bfb-532b-4ccb-8483-badc964a7baf` |

## Results and limits

- `python scripts/acquire_eia_storage_field_data.py` generated the 38-row annual CSV (7,114 bytes) and 312-row monthly CSV (59,450 bytes), with distinct output hashes and a sidecar for each. Source query responses and outputs remain in the ignored cache.
- `python scripts/import_public_reference_data.py` preflighted 44 datasets / 288,003 records with zero hash/count mismatches, parser rejects, missing keys or duplicate keys. The BCER well-application item remains the single deliberate held artifact.
- `python scripts/import_public_reference_data.py --apply` reported 44 datasets, 288,003 accepted rows and zero rejects. The local API at `127.0.0.1:4173` reported healthy application/database status, 44 dataset hashes and exact EIA entity counts (38 and 312); direct entity queries returned all rows.
- The annual and monthly EIA records were imported as separate entity types and dataset vintages with EIA public-domain attribution. The full API dataset/hash/count ledger is [`../research/public-data-import-results.csv`](../research/public-data-import-results.csv).
- Tracked reference data remain at 52,424,798 of 52,428,800 bytes. The storage extract itself adds zero tracked-data bytes.

The Registry contains source-reported reference records, not verified gas-storage capacity available to a specific customer, rights/ownership conclusions, reserve estimates, actual injection/withdrawal observations or market forecasts. No data feed, map layer or field-to-pipeline join was created. The project does not claim Enverus product parity. This iteration does not resolve BCER source restrictions, Texas RRC use rights, the real Texas well-to-permit join, the matched 12-task plus 4-holdout pilot, hosted CI on this tree, or independent product acceptance; plan gates 76 and 77 remain open/partial.

## Next data steps

1. Inspect EIA tight-oil production-by-play workbook and drilling-activity series for a separate basin-level backtesting input; preserve its aggregate estimation method and never relabel it as well-level production.
2. Recheck FERC Form 2/2A and Form 552 download automation, identifiers and file-level reuse terms before writing an adapter.
3. Review one BOEM/BSEE offshore layer's metadata, licence, NAD27/CRS, and official-record limits before selecting a bounded extract.
4. Keep AER, New Mexico OCD, PHMSA incident and Texas RRC assets in research/hold states until exact reuse terms are documented.

