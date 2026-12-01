# Public data import results

**Checked:** 2026-11-30 UTC  
**Environment:** local Compose app; Registry API reached through the web proxy at `http://127.0.0.1:4173`.

## Readback

The API health route returned `status=ok` and `database=ok`. The Registry dataset list now returns **71 datasets and 501,541 records**, with 71 distinct file SHA-256 values. Iteration 12 added two USGS EGDB v2 Texas datasets (6,164 samples and 114,320 analyses), with zero hash/count mismatches, parser rejects, missing keys, duplicate keys or rejected imports. Dataset IDs, types, row counts, source URLs, rights labels and hashes are in [`public-data-import-results.csv`](public-data-import-results.csv); the complete row-level reconciliation is in [iteration 12 evidence](iteration-12-registry-readback.md).

| Recent Registry dataset (iterations 4–11) | Registry dataset ID | Rows | File SHA-256 |
|---|---|---:|---|
| Texas-including active liquids pipeline projects (October 2026) | `9bd0f5ba-5fd7-46f7-a4a6-e6a4ff3ad6ed` | 22 | `8ad3f101b9a5abcd0c7aa515149e55e8e5eeb54fc7cfa539da2a7ad901c3d23f` |
| Texas-including natural-gas pipeline projects (October 2026) | `88759ebb-1f30-4d84-b2c8-4e13c24d121f` | 43 | `e9fd48f6defba41a9b0aaa954c7977463ed15f430a1695845a48515d1a2295d4` |
| Texas LNG liquefaction capacity (3Q 2026) | `93dcd301-59c9-4734-aaf3-298b293b8e48` | 20 | `2f782503ba3d030af05564184ef15c35f3a21130b9cdd6f963b7d395cd37d772` |
| EIA-191 Texas annual field storage capacity (2024) | `3e9de5b4-3e2e-4a29-962f-9fead3f2401d` | 38 | `a56ba574ec9c7f7465d43689e75613ba6d26a1055aa9416ee3ba5fabd68d3a11` |
| EIA-191 Texas monthly field capacity/status (Jan–Aug 2026) | `c8932bfb-532b-4ccb-8483-badc964a7baf` | 312 | `45893ce91279bde6ddfd5e5ea1aa87fa416d589522316a2a0f2b8dacad01cff4` |
| EIA South Central weekly working-gas inventory: total, salt and nonsalt (to 2026-11-20) | `f223d72b-a1a8-4305-a356-4d27279da899` | 2,646 (882 per series) | `a140882cd9c5fed454c14f8fed9dac422875b8858636e980a85bc687b088b013` |

## Iteration 12: USGS Energy Geochemistry Database v2 Texas subset

The source archives are the official USGS CSV and data-dictionary packages, both hash-pinned and CRC-checked; the release DOI is CC0 1.0. The reproducible extract keeps Samples and Analysis separate and preserves the exact `(OrderID, SampleNumber)` relationship. The source package's 116,776 keyed samples and 3,771,996 analysis rows differ from the public page's 111,791 / 3,619,149 summary counts. Texas selection yields 6,164 samples, of which 6,129 have analyses and 35 do not, plus 114,320 exact-joined analyses. One empty logical CSV row numbered 109,559 including the header ends at physical line 109,604; the extractor records both meanings separately. The 1,122 national analysis keys without a Samples row are unassignable by this join.

| New Registry dataset | Dataset ID | Import ID | Rows | File SHA-256 |
|---|---|---|---:|---|
| USGS EGDB v2 Texas samples | `56bdfd33-d5ba-4f31-b3a8-e6cd9357eb39` | `9bece071-98e5-46f0-b476-94ce3d231fb2` | 6,164 | `4a7bab899995ff83d41544f555db4061cacfaab574b78b1b8a6944b2eddca537` |
| USGS EGDB v2 Texas analyses | `613e3156-b321-4e1c-ad1e-66edd6ac451f` | `2095c053-47f9-4b6c-b8ff-e19a8decd173` | 114,320 | `07ec2f76ad6600772c033532062a43fdd311ad09b594149bdd040bcd77e7997e` |

The independent verifier compared every row's complete attribute hash and lineage across two full paginated API readbacks per dataset: 7 pages per sample pass and 115 pages per analysis pass. All four passes returned the expected count, all row hashes and keys matched, and each dataset's ordered key/hash digest was identical across its two passes. The detailed evidence, source hashes, row digests and limitations are in [`iteration-12-registry-readback.md`](iteration-12-registry-readback.md). Extracts stay in Git-ignored `data/reference/downloads/` because the generated Texas tables exceed the remaining tracked-data budget.

API entity queries returned 43 natural-gas pipeline records, 20 LNG capacity records, all 38 annual storage rows, and all 312 monthly storage rows. Storage detail readback preserved field/reservoir identifiers, operator, county, status and capacity values in Mcf. The monthly EIA-191 table does not contain inventory or injection/withdrawal observations. Each EIA dataset was registered separately with `rights_state=documented`, an official EIA source page, and public-domain attribution.

## Application-focused acquisitions after iteration 5

| Source family | Added rows | Registry IDs and output hashes |
|---|---:|---|
| EIA production/play + ERCOT hourly demand + LBNL queue (iteration 6–7) | 22,572 | See the exact per-dataset ledger in [`public-data-import-results.csv`](public-data-import-results.csv) and scope notes in [iteration 6](../plans/open-data-expansion-iteration-6.md) and [iteration 7](../plans/open-data-expansion-iteration-7.md). |
| NLR ATB seven metrics + USGS Produced Waters Texas sample (iteration 8) | 21,824 | See dataset IDs and output hashes in the CSV ledger and caveats in [iteration 8](../plans/open-data-expansion-iteration-8.md). |
| EIA-861 five Texas tables + USGS Critical Mineral Deposits (iteration 9) | 2,731 | See dataset IDs and output hashes in the CSV ledger and caveats in [iteration 9](../plans/open-data-expansion-iteration-9.md). |
| EIA South Central weekly working-gas storage (iteration 11) | 2,646 | One documented-rights Registry dataset, three separately searchable workbook Sourcekeys, 882 weekly observations each from 2010-01-01 through 2026-11-20; see [iteration 11](../plans/open-data-expansion-iteration-11.md). |

Iteration 11 reconciled each published XLS row to the normalized output by date, value, source worksheet row and cell reference; all 2,646 output rows matched, all three date sets aligned, and blank values, duplicate dates, and unobserved weekly intervals were zero. Exact-field Registry readbacks returned 882 rows for each workbook Sourcekey. The Registry Desk's visible gas-storage, salt-storage and nonsalt-storage chips each returned 882 rows and displayed the corresponding first source key. This is South Central regional survey context, not a Texas field or facility inventory. EIA says changes can include reclassification; these selected files omit the sampling-variability series. Do not sum total with its salt/nonsalt components or interpret level changes as measured flows.

The source files, rights, source/output cell reconciliation, importer logs, exact Registry readback, and three saved browser search screenshots are tied together in the [iteration 11 evidence index](iteration-11-evidence-index.md).

After rebuilding the local API and web service, scenario queries confirmed: `county=Harris` returned 3 EIA-861 utility rows (without substring matches such as Harrison); ERCOT-role `Y` returned 138 utility rows; `critmin=lithium` returned 18 deposit records; `Smackover` returned 95 Produced Waters samples; `technology=UtilityPV` returned 30 ATB capacity-factor rows; `respondent=ERCO` returned all 8,760 ERCOT demand hours; `prime_mover=PV` returned 1,632 Texas EIA-923 rows; and an ERCOT text search returned 2,903 LBNL queue rows. These are source search counts, not forecasts, guaranteed utility service, operating capacity, mineral resources or spatial joins.

## Rights and remaining scope

One 674-feature BCER well-application artifact remains excluded from import while its ArcGIS item restriction conflicts with the open catalogue and BCER licence. The Registry's documented state records the terms found for each imported source; it is not a new licence or rights grant. EIA project data do not provide pipeline geometry, verified construction/in-service observations, live throughput, title, permits, or actual exports. There is no live source synchronization.

The worktree is not committed or published. RRC rights, the actual Texas well-to-permit join, the 12+4 human pilot, hosted current-revision CI, and independent acceptance remain open in the [plan acceptance audit](plan-acceptance-audit.md); this data import does not close those gates.
