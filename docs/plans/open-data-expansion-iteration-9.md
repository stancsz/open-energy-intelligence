# Public energy data expansion — iteration 9

**Decision:** Extend the Registry with data-center/power-site context and critical-minerals screening using official datasets with explicit public-domain or CC0 terms. Add useful in-product searches so the sources can be explored by application question.

**Baseline:** 59 Registry datasets / 334,111 records after iteration 8. The 674-row BCER well-application artifact remains held out under its unresolved item/licence conflict.

## Application-focused source research

### EIA Form 861, 2025 Texas utility data

The official EIA page provides final 2025 annual detailed ZIP data. Its service-territory table names counties and states where a utility reports equipment to distribute electricity; other sheets report annual sales/revenue/customer counts, utility activity/RTO fields and distribution reliability metrics. EIA information products are public domain with attribution, subject to its stated exclusions for third-party protected items and EIA marks.

The script [`acquire_eia861_texas_siting_data.py`](../../scripts/acquire_eia861_texas_siting_data.py) downloads the exact source ZIP (4,756,816 bytes, SHA-256 `f59f6c732bf685fe0a1591b32227f5ce572dc0dfd26bb5caaeed128ac4e3a396`), selects all Texas records from five named tables, retains flattened source columns and sidecar hashes, and writes outputs only under the ignored cache.

| Texas extract | Rows | Application use | Important limit |
|---|---:|---|---|
| Utility service territory by county | 978 | Search which utilities report distribution equipment in a county | County names are not service polygons or proof that every address is served. |
| Utility sales, revenue and customers by sector | 195 | Historical demand/customer and utility context | Annual values are not hourly load, peak capacity or a current tariff. Multiple BA rows stay distinct. |
| Delivery-company sales, revenue and customers | 7 | Compare Texas delivery-utility sector totals | No nodal/substation constraints or individual-site commitments. |
| Utility grid roles and RTO affiliations | 208 | Filter reported ERCOT/other grid roles | Organizational reporting is not a transmission path or interconnection right; repeated withheld rows keep source-row lineage. |
| Utility-reported distribution reliability | 72 | Screen annual reported SAIDI/SAIFI/CAIDI context | Standards and event definitions vary; missing values remain missing and metrics are not site-specific guarantees. |

### USGS Critical Mineral Deposits v3, 2026

The USGS data release is marked CC0 1.0. Its official energy-minerals FeatureServer returned the complete national v3 layer: 1,271 point records with deposit name, state, mineral system/type, critical minerals, category/rank, cited production/resource text, links and references. Source `fid` values remain record keys and the output requests EPSG:4326.

The release is a compilation of cited deposits/resources, not an independent assay, parcel boundary, reserve certification, prospect recommendation or permit. The extractor [`acquire_usgs_critical_mineral_deposits.py`](../../scripts/acquire_usgs_critical_mineral_deposits.py) verifies the official layer schema/count, pages every feature, hashes source responses and stores GeoJSON/manifests under the ignored cache.

## Product continuation

The Registry search now supports an optional dataset selector and case-insensitive exact attribute-field equality alongside free-text search. Eight quick scenario searches cover Harris County utility listings, reported ERCOT utility affiliation and hourly demand, Texas PV generation, Utility PV ATB capacity factors, lithium-bearing deposit records, Smackover produced-water records and ERCOT interconnection queue entries. A Texas county power-context view adds cross-dataset evidence: EIA utility rows join by exact reported utility number, while LBNL queue rows are selected independently by the same county name. Results keep dataset source links and original raw attributes visible; no links are persisted. This remains county-level source context and does not claim mapped service-territory geometry, address-level service or project-to-utility relationships.

## Results and acceptance evidence

- The five EIA extracts add 1,460 rows; the USGS critical-minerals layer adds 1,271. Registry moves from 59 / 334,111 to **65 datasets / 336,842 records** with 65 unique file hashes and zero rejected rows.
- Live Registry searches returned 7 rows for the substring `Harris` before exact-field filtering; this included `Harrison`. The rebuilt API exact-field query `county=Harris` returns 3 rows. Exact `operating_in_these_rtos_ercot=Y` returns 138 utility rows; `technology=UtilityPV` returns 30 ATB capacity-factor rows; `respondent=ERCO` returns all 8,760 ERCOT demand hours; `prime_mover=PV` returns 1,632 Texas EIA-923 rows; the exact USGS `critmin=lithium` value returns 18 deposit records. Free-text `Smackover` returns 95 Texas water samples and `ERCOT` returns 2,903 queue rows. Earlier broad substring searches can return larger counts because they search all raw fields.
- `South Plains Electric Coop Inc` matched two distinct EIA-861 sales rows, one for each reported balancing authority; the source key preserves the BA code rather than collapsing them.
- The initial free-text search `lithium` returned 39 source records; exact `critmin=lithium` field equality returns 18. Texas PWGD text search `Smackover` returned 95 samples. These are source-data search counts, not resource estimates.
- The county context example for Harris returned 3 EIA-861 service-territory rows, matched their 3 utility numbers to 3 ERCOT-role rows, 2 sales/customer rows and 3 reliability rows, and returned 75 same-county LBNL queue requests. One utility had no row in the selected sales extract. The query does not assign queue requests to utilities or imply service at a particular address.
- Registry API query results and all dataset IDs/counts/hashes are in [`public-data-import-results.csv`](../research/public-data-import-results.csv); full current registry state is in [`public-data-import-results.md`](../research/public-data-import-results.md).

## Next application data priorities

1. Verify a lawful, current transmission/substation layer suitable for spatial screening. The researched HIFLD transmission-lines catalog is public-domain federal work but the reviewed feature is dated 2022; refresh and validate its geometry and exact fields before acquisition.
2. Select an individual DOE Geothermal Data Repository dataset with explicit terms and a reproducible download; the repository is large and heterogeneous.
3. Recover and validate the official USGS Energy Geochemistry Database file package, dictionary and relational joins before selecting a basin extract.
4. Keep RRC well/permit fixed-width data closed pending source-specific rights; EIA/USGS/DOE sources do not replace that Texas gate.
