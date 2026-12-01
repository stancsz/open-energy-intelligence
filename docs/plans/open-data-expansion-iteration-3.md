# Open-data expansion iteration 3

**Status:** Acquisition and offline Registry-format review complete; application import remains pending because the local API was unavailable.  
**Checked:** 2026-11-29  
**Question:** Which additional public regulator records improve upstream asset and midstream network screening while offering clear reuse terms?

## Baseline and constraints

- Iteration 2 had 32 tracked CSV/GeoJSON assets across 14 source families, 219,364 parsed rows, and 51,885,964 tracked reference-data bytes.
- The acquisition script caps tracked reference data at 50 MiB (52,428,800 bytes). It caches raw service responses under the Git-ignored `data/reference/downloads/` directory.
- The Texas RRC fixed-width rights gate remains unresolved. Canadian and federal public data may broaden clean-room workflows but cannot substitute for Texas-specific rights or well-to-permit evidence.
- Local Registry import requires the application API. The final availability check found that `127.0.0.1:8000` refused the connection; this iteration therefore stops at reproducible files and offline parser evidence.

## Candidate search and source decision

The BC Energy Regulator Data Centre identifies a dormant-sites geographic dataset and permitted pipeline-segment centre-lines. The regulator's [Open Data Licence](https://www.bc-er.ca/files/gis/BCER-Open-Data-Licence.pdf) permits copying, modification and redistribution with attribution, including commercial use, while expressly excluding personal information and third-party rights. The [Data Centre](https://www.bc-er.ca/data-reports/data-centre/) identifies these layers as public geographic datasets. Both candidates passed the acquisition rule: official publisher, public unauthenticated service, explicit source licence, bounded extract, useful application fields, and output small enough to fit the existing data budget.

| Dataset | Acquired scope | Application use | Reuse and interpretation boundary |
|---|---|---|---|
| [Dormant Well Location](https://www.bc-er.ca/data-reports/data-centre/) | 54 point features from WGS84 bbox `[-120.90, 56.10, -120.70, 56.30]` around Fort St. John. The service returned 10,506 total rows at retrieval. | Well status, activity type, dormancy dates/class, priority flag and permit-holder-declared decommissioning, assessment and restoration stages support legacy-well and closure-work triage. | BCER Open Data Licence. `OPERATOR` and `WELL_NAME` were omitted because the licence excludes personal information. Stage gates reflect permit-holder declarations and may lag actual field activity. This does not establish ownership, liability, restoration cost or compliance. |
| [Pipeline Segments (Permitted)](https://data-bc-er.opendata.arcgis.com/datasets/359b7e14fafa4abc84ff873bc55015fb_0/explore) | 125 line features from the same WGS84 bbox. The service returned 6,210 total rows at retrieval. | Permitted centre-line geometry, segment type, declared physical length, status, approval number and date support spatial midstream context. | BCER Open Data Licence. Proponent and legacy file-number fields were omitted. The layer covers approved features collected from July 11, 2016 onward and is refreshed nightly; it has no throughput, tariff, capacity, integrity or parcel-access guarantee. |

## Acquisition and implementation

- Added `bc_dormant_wells` and `bc_pipeline_segments` source families to `scripts/acquire_open_energy_reference_data.py`.
- Each acquisition checks the published licence link and PDF, preserves the source response in the ignored cache, records the exact spatial query, generates unique `source_key` values, validates WGS84 geometry and writes a per-file manifest.
- The pipeline service returned 125 features only after first obtaining object IDs inside the bbox and querying those IDs with `outSR=4326`. Querying the same bbox and projecting in one request returned an inconsistent subset; the two-step query avoids that service behavior and retains the expected 125 IDs.
- Refreshed acquisition commands:

```powershell
python scripts/acquire_open_energy_reference_data.py --dataset bc_dormant_wells --force --refresh
python scripts/acquire_open_energy_reference_data.py --dataset bc_pipeline_segments --force --refresh
```

## Decision and evidence

Both sources were accepted for bounded sample inclusion. The combined open-data inventory now contains 34 CSV/GeoJSON artifacts across 16 source families and 219,543 rows.

- Both new manifests retain their source query, terms URL, attribution, source response digest, output digest, row count, fields, Registry contract and limitations.
- The 34 family manifests match their output file sizes and SHA-256 digests.
- The offline Registry parser processed 219,543 rows with zero file/hash errors, row-count mismatches, parse rejects, missing keys or duplicate keys.
- Tracked reference data, including manifests, total 52,368,228 bytes, leaving 60,572 bytes below the 50 MiB cap.
- The final API request to `127.0.0.1:8000` was refused. No rows were imported into the app database and no new UI behavior is claimed.

Evidence and import settings are recorded in [`data/reference/README.md`](../../data/reference/README.md), [`open-data-import-guide.md`](../research/open-data-import-guide.md), [`open-data-expansion-inventory.md`](../research/open-data-expansion-inventory.md), and [`open-energy-data-catalog.md`](../research/open-energy-data-catalog.md).

## Next actions and remaining gates

1. When the app API is available, import these samples as separate datasets through Data Registry and confirm source keys, terms labels and retained line/point geometries.
2. Keep the BC well-surface application sample out until its source restriction note is reconciled with the catalogue licence.
3. Reference-data storage is almost at the 50 MiB cap. Further bulk acquisitions need a deliberately smaller sample, an obsolete extract replacement, or an explicit budget change.
4. Continue verifying official USGS routes for Produced Waters v3, Texas historical well logs v2.1 and Energy Geochemistry v2. Acquire only after confirming actual file availability, rights and relational structure.
5. This iteration does not close RRC transformation rights, a Texas well-to-permit join, the 12+4 human pilot, hosted CI for the current revision or independent QA. These remain open in the project acceptance audit.

## Follow-up after this iteration

The `127.0.0.1:8000` refusal above was the observed result for iteration 3 and remains part of that audit trail. The API was later reached through the host-published web proxy at `127.0.0.1:4173`. Iteration 4 imported the documented-rights 42-dataset/287,653-row baseline; iteration 5 raised the local Registry to 44 datasets and 288,003 rows, including two EIA-191 Texas storage snapshots. See [current import evidence](../research/public-data-import-results.md) and the [iteration-5 plan](open-data-expansion-iteration-5.md). These later data imports do not close the human-pilot or RRC rights gates.
