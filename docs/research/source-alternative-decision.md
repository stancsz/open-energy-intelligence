# Data-source decision: RRC pilot and USGS demonstrator

**Decision date:** 2026-11-29  
**Decision:** Keep the original Texas RRC 12+4 human-pilot gate unchanged. USGS DOWDB 2026 may be used as a separate, optional orphan-well demonstrator, but its results do not satisfy or count toward the RRC pilot.  
**Advisor review:** `ACTION — Keep USGS DOWDB separate`, consultation `f231ea64c4d14e7b81e2e01b066c0521`.

## Why the USGS source is separate

The [USGS 2026 release](https://www.usgs.gov/data/united-states-documented-orphaned-well-database-2026) identifies the data as **CC0 1.0 Universal** and reports 130,121 documented orphan wells across 28 states. It includes well locations, API or other identifiers, well type and status. The [public API schema](https://energy.usgs.gov/dowdb/api-doc/) exposes county, well name/number, type, status, coordinates, source and data date, plus selected federal ownership fields. It does not document a distinct operator or permit field.

Those fields support a separate task such as screening documented orphan wells by county, status, type and area. The population, task criteria and baseline would differ from the plan's Texas public-regulator area-screening work. A result on DOWDB would validate only that separate user task; it cannot substitute for the same-RRC-source comparison or count toward its four holdouts.

## What is known and unknown about the RRC field gap

The bounded [RRC Public Viewer well-location layer](https://www.rrc.texas.gov/resource-center/research/gis-viewer/) used for the technical exactness check supplies point locations and identifiers but not operator, county, permit or production fields. That observation is limited to this map layer. It does **not** establish that all RRC source files lack the fields.

The RRC [download page](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/) lists county well downloads, statewide API data and drilling-permit files. The [Digital Map Information User Guide](https://www.rrc.texas.gov/media/kmld3uzj/digital-map-information-user-guide.pdf) describes well/API and coordinate fields in its county-map data. The [Drilling Permit Master manual](https://www.rrc.texas.gov/media/zgccdjpi/drillingpermitmasterpluslatitudeslongitudes_oga049m_july1.pdf) describes permit number, sequence, county, operator, lease, well number and coordinates. These publications identify candidate data fields, not a verified cross-file join.

**No RRC county-well-to-permit join has been run on the actual source files.** The source files were not acquired for local transformation because the reuse basis remains unresolved. A future authorized check must preserve the original API and permit-plus-sequence keys, source record IDs, source-file digests and retrieval metadata; report unmatched and many-to-many records; and test field values against the exact source rows. API-based well/permit linkage is only a candidate to verify, not a proven complete key.

## Rights and alternative-source status

| Source | Task coverage | Rights evidence found | Current decision |
|---|---|---|---|
| Texas RRC viewer and downloads | The map layer supports points and basic well identifiers. Manuals describe broader county well and permit fields. Actual file joins remain untested. | Local audit on 2026-11-29 reviewed the [Site Policies Disclaimer, paragraph 1](https://www.rrc.texas.gov/site-policies/railroad-commission-of-texas-site-policies/), which describes conditional noncommercial copying/distribution of unaltered, non-misleading content unless an individual item says otherwise, and the [Digital Map Information GIS Data opening notice](https://www.rrc.texas.gov/about-us/faqs/general-faq/digital-map-information-gis-data/), which says digital map data are intended solely for RRC internal use. The planned local workflow includes bounded retrieval, coordinate/provenance normalization, local display/export, and possible aggregate benchmark publication; the unsent [rights-request draft](rrc-rights-request-draft.md#L9-L20) asks for clarification of those uses and of county, statewide API, and permit-file terms. No item-specific authorization or RRC reply is recorded. | Keep original and derived RRC records out of Git and keep the pilot closed until a source-specific permission or other clear reuse basis covers the planned use. The rights-request draft remains unsent. |
| USGS DOWDB 2026 | County, location, type, status and orphan-well screening; no distinct operator or permit field documented by the API. | Official data-release metadata states CC0 1.0. | Bounded adapter implemented and live-checked through a one-record download/import. A 27-record Andrews County sample and page-hash manifest are tracked as a separate demonstrator; no credit toward the RRC 12+4 gate. |
| Pennsylvania DEP / PASDA well layer | Public layer metadata exposes permit, operator, county and geometry. | PASDA metadata states access constraints `Display and Query`; no explicit local transformation or redistribution permission was located. | Not treated as cleared for this project. |
| Oklahoma OCC files | Public page lists nightly well CSV and GIS downloads, plus daily Intent to Drill files. | No explicit source-specific reuse license was located on the official data-files page. | Candidate for a rights inquiry, not a cleared pilot source. |

## Original pilot remains open

The original plan still requires 12 matched tasks using the same rights-cleared source snapshot in the manual and application arms, with eight development tasks and four prospective holdouts. All four holdouts must finish; median application/manual time ratio must be at most 0.50; and correctness must not regress. A real human operator must execute both arms. No human timing or correctness evidence exists yet.

The completed 12-box RRC comparison is an engineering exactness check on one GIS snapshot. It is not the human pilot. Do not infer that its map-layer gap applies to all RRC files, and do not infer that candidate joins, county coverage or permit coverage work before testing exact source records under a verified reuse basis.

