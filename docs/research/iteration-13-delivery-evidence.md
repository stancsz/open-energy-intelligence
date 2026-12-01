# Iteration 13 data delivery evidence

**Accepted plan:** `iter13-plan-r3` · **Delivery revision:** `iter13-delivery-r2` · **Delivery date:** 2026-11-30 · **Scope:** local Registry import, independent readback, Registry Desk application searches, and a follow-on search for additional public data. The r3 20-dataset import set remains unchanged.

## Import and Registry state

- Imported all **20/20** r3 outputs: **123,008 records**, **0 rejected**, **0 already-identical** before import.
- Registry totals changed from **71 datasets / 501,541 records** to **91 datasets / 624,549 records**.
- Two complete independently paginated reads were performed for each dataset (40 full dataset reads; page size 1,000). Dataset metadata, source keys, counts, logical hashes, and full record hashes matched on both passes; each dataset has a `pass` result.
- The entire local Iteration 13 acquisition folder currently uses **19,092,493 / 20,971,520 bytes**, including the retained UI screenshots, leaving **1,879,027 bytes** of headroom.
- Live health check returned `status=ok`, `database=ok`; API and database containers were healthy and the web container was running.
- Importer preflight found one retained USGS GeoJSON feature of 274,115 bytes, above the former 250,000-byte Registry record limit. `MAX_REGISTRY_RECORD_BYTES` is now 300,000 bytes; the API was rebuilt and restarted before import. Source feature content remains intact and record size remains bounded.

Evidence: [final verification receipt](iteration-13-final-verification-receipt.md); [hash-bound delivery manifest](iteration-13-delivery-manifest.json); [per-dataset import IDs, counts, hashes and rights metadata](iteration-13-import-results.json) ([CSV](iteration-13-import-results.csv)); [two-pass API readback report](iteration-13-registry-readback.json); [accepted r3 review](iteration-13-plan-review-evidence.md); [exact source and row gates](iteration-13-output-gates.csv).

## Registry Desk application searches

Searches were run against the local Registry Desk after import. Counts below are the UI's full match counts; where noted, a second source-key/date search narrowed to a representative record for inspection.

| Application workflow | Registry Desk search | UI matches | Representative record opened and checked |
|---|---|---:|---|
| Upstream assessment area and resource case | USGS Permian assessment units / `Tbl_FS_Results`; source key `50440129` | 9 assessment units; 1 result for the selected source key | Woodford Central Basin Platform Conventional Oil; source row 10, assessment year 2025, source link, documented CC0 rights, and original assessment fields shown. |
| U.S. production history | EIA gross withdrawals, `series_label = U.S. Natural Gas Gross Withdrawals (MMcf)` | 644 | `Data1:N9010US2:1973-01-15`; unit MMcf, day-15 month marker, source cell `B4`, and `observation_state=blank`. Blank remains distinct from zero. |
| Cross-state pipeline capacity | Registry-wide search `Algonquin Gas Trans Co` | 171 across the Registry | `EIA-SS-edge-10-2007`: Massachusetts → Rhode Island, 2007, 0 MMcf/d, explicitly marked `reported_zero`, source cell `X10`. This is a published state-pair capacity observation. |
| Pipeline maximum-capacity summary | EIA `maximum_capacity_summary`, pipeline Algonquin | 19 | `EIA-SS-maximum_capacity_summary-14-2007`: Main Line, 1,150 MMcf/d, `Max Capacity`, source cell `X14`. Kept as a summary metric, separate from state-pair edges. |
| Alliance border throughput | CER Alliance, `Key Point = Border` | 7,578; adding `Date = 2006-01-01` narrows to 1 | `CER-alliance-row-00002`: 2006-01-01 export; throughput 48,884.199 in 1,000 m³/d and 1,973,513.811 GJ/d; source key and coordinates preserved. |
| Foothills border/access context | CER Foothills, `Key Point = Kingsgate`, `Date = 2006-01-01` | 1 | `CER-foothills-row-00002`: throughput 37,257 in 1,000 m³/d and 1,408,314.6 GJ/d, southbound export; source key and coordinates preserved. Dataset has 15,156 records. |
| TQM border/access context | CER TQM, `Key Point = East Hereford`, `Date = 2006-01-01` | 1 | `CER-tqm-row-00002`: throughput 3,342.3 in 1,000 m³/d and 127,007.4 GJ/d, southbound export; source key and coordinates preserved. Dataset has 15,156 records. |
| Pipeline financial context | CER Financial Information, Alliance pipeline, source key `CER-FIN-row-0002` | 1 | 2016 revenue row: 519.2999878 million dollars, period `Jan - Dec 2016`; reported measure and source lineage preserved. |
| TQM published toll schedule | TQM tolls, `Service = T-1`, source key beginning `CER-TQM-TOLL-2015-03-25` | 1 | 2015-03-25 natural-gas toll 7,361,250 `$/month`, source REGDOCS links retained. This is a published schedule observation, not a customer quote. |
| Foothills published toll schedule | Foothills tolls, `Path = Zone 6`, source date 2013-11-09 | 1 | Natural-gas FT demand rate 0.0072 `$/GJ/Km/Month`; date, path, unit, and REGDOCS link retained. This is not a customer-specific negotiated rate. |
| Monthly Canadian gas balance | Statistics Canada Table 25-10-0086-01, exact measure filters | 3,612 each for Gross withdrawals; Marketable production, supply; Total imports, supply; and Total exports, disposition | `v1864626241:2016-01`: Canada, 2016-01, raw `VALUE=7309705.0`, unit Cubic metres, `SCALAR_FACTOR=thousands`; geography, vector, scale, source key and status fields preserved. |

Visible UI screenshots are saved in the ignored local acquisition folder: [USGS assessment units](../../data/reference/downloads/iteration13/ui-usgs-assessment-units.png), [EIA gross withdrawals](../../data/reference/downloads/iteration13/ui-eia-gross-withdrawals.png), [Algonquin state-pair search](../../data/reference/downloads/iteration13/registry-search-algonquin-applied.png), [Algonquin state-pair record](../../data/reference/downloads/iteration13/registry-record-algonquin-2.png), [Algonquin maximum-capacity search](../../data/reference/downloads/iteration13/registry-search-capacity-summary-2.png), [maximum-capacity record](../../data/reference/downloads/iteration13/registry-record-capacity-summary.png), [Alliance border search](../../data/reference/downloads/iteration13/ui-cer-alliance-border.png), and [Foothills Kingsgate search](../../data/reference/downloads/iteration13/ui-cer-foothills-kingsgate.png). Detail panels were also inspected in the Registry Desk for the representative records listed above.

## Additional application-fit data search

The follow-on official-source scan found more data aligned to asset mapping, event-risk screening, permit footprints, acreage bids, and market benchmarks: Saskatchewan licensed pipeline/flowline layers (4,489 / 95,577 features), Saskatchewan incident/version observations (51,788), BC area permits (33,640 polygons), Alberta public-offering statistics and accepted-offer packages, and EIA Henry Hub / Cushing WTI benchmarks. The source-by-source licence, scope, and next checks are in [the additional application-fit scan](iteration-13-additional-application-fit-scan-2026-11-30.md).

These leads were **not downloaded or imported** into the accepted r3 batch. They need their own frozen files, exact keys, source/terms review, and measured cache budget before a subsequent import. In particular, Saskatchewan regulator well/disposition layers remain out because exact layer reuse terms were not established; public URLs alone are not treated as an open licence.

## Acceptance and limits

| Gate | Result | Evidence |
|---|---|---|
| Advisor review of exact r3 plan before import | Pass — r3 accepted | [Review evidence](iteration-13-plan-review-evidence.md) and [r3 verification digest](iteration-13-r3-local-verification-digest.md) |
| Exact-source, rights, keys, hashes, and size gate | Pass — the whole local acquisition folder remains below the 20 MiB cap, including UI screenshots | [Output gates](iteration-13-output-gates.csv), [source inspection](iteration-13-source-inspection.json), [pre-import status](iteration-13-import-status.json) |
| Import count and rejected rows | Pass — 20 datasets, 123,008 records, 0 rejected | [Import results](iteration-13-import-results.json) |
| Independent API readback | Pass — two full reads per dataset, 0 mismatches | [Readback report](iteration-13-registry-readback.json) |
| Application surface and representative record inspection | Pass — all r3 search families exercised in Registry Desk | Search table above; local screenshots linked above |
| `git diff --check` and delivery-document link check | Pass — no whitespace errors; 21 local links resolve, 0 broken | Working-tree diff and the local link scan for this document |
| General test suite | Not run — excluded by the accepted data-acquisition plan | Plan step 10 |

Keep the source boundaries in product behavior: a capacity observation is not throughput; reported flow is not a live nomination; pipeline nodes do not establish route or access rights; a toll schedule is not a negotiated charge; assessment estimates are not proved reserves; a permit is not title or current surface access; published event records are not a complete loss, liability, or emissions inventory. The 769 province-month conceptual overlap between CER and Statistics Canada marketable-production series remains separately sourced and must not be summed.
