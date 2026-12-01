# Iteration 14 — Top-5% product roadmap

**Status:** implementation and local evidence delivered; a top-5% rank is **not yet demonstrated**.  
**Snapshot date:** 2026-11-30.  
**Product:** OpenEnergy Intelligence, an independent clean-room, local-first energy data and workflow application.

## Objective

Build a GitHub product that gives small energy teams a dependable, inspectable path from public or user-supplied source data to a reviewed decision artifact: acquire, normalize, locate, compare, calculate, explain, and export while retaining source identity, rights labels, uncertainty, and reproducible inputs.

The goal is product quality for this open energy-data and workflow category. It is not a claim of feature parity with Enverus or any other proprietary vendor. The implementation must use public descriptions and independently authored code; it must not copy proprietary code, datasets, credentials, or restricted access.

## What this iteration delivered

- GeoJSON import, PostGIS storage, exact WGS84 filtering, the map, record details, and CSV/GeoJSON export now support points, lines, and multilines.
- Added `scripts/import_saskatchewan_corridor.py`, a bounded importer for the Saskatchewan government pipeline and reported-incident ArcGIS layers. It checks the source licence pages, fetches object IDs before paging full records, keeps raw response pages and normalized GeoJSON outside Git, hashes both, validates stable composite source keys, and restricts API imports to loopback.
- The importer applies a local exact-geometry AOI check after retrieval. The ArcGIS ID query selected 45 pipeline and 54 incident candidates; one candidate per layer was outside the specified bbox. The accepted snapshot contains 44 pipeline lines and 53 incident points with zero rejected import rows.
- Added location-quality badges for publisher-described best-fit lines, legacy centroid points, source reliability codes, and records with no precision statement. Map features can now be selected with Enter or Space, and an empty filtered view has a direct clear-filter recovery.
- Added `/api/v1/cases/export`, which returns GeoJSON with the exact normalized filter, matched `(dataset_id, source_key)` set, geometry counts, per-source terms/URLs/hashes, and a location-quality / unverified-rights report. It rejects empty and over-50,000-row selections rather than emitting ambiguous bundles.
- Added a spatial candidate/review workflow that compares Saskatchewan incident `SOURCELICENCENUMBER` to pipeline `LICENCENUMBER`, persists proposed/confirmed/rejected state and reviewer notes, and preserves multi-segment ambiguity. It never treats proximity as link evidence or creates a relationship automatically; case exports include review events for links whose endpoints are both selected. See [`iteration-14-source-key-candidate-links.md`](../research/iteration-14-source-key-candidate-links.md).
- Added `scripts/demo_saskatchewan_corridor.py`, a one-command isolated Compose walkthrough and local six-task harness. It pins the 2026-11-30 normalized source hashes, checks fresh empty-volume startup on first run, source inspection, exact AOI counts, identical CSV/GeoJSON/case keys, output hashes, and one versioned calculation; it writes a replay receipt, case file, and opens a deep link to the pilot area. It never resets another Compose project or volume.
- Both English and Chinese READMEs now explain the new geometry types, the real-data demo, its source limits, and how to run the local importer.
- Added a versioned, date-frozen cohort of 22 active licensed repositories at [`github-peer-benchmark-2026-11-30.csv`](../research/github-peer-benchmark-2026-11-30.csv). It covers direct data-platform references and adjacent energy products; repository adoption counts are recorded only as context, never as a quality score.
- Added local source and runtime receipts at [`iteration-14-saskatchewan-corridor.md`](../research/iteration-14-saskatchewan-corridor.md) and [`iteration-14-local-verification.md`](../research/iteration-14-local-verification.md).

## Top-5% definition and benchmark protocol

### Peer cohort

Use the 22 repositories in the frozen CSV as the initial comparison cohort. Eligibility for future refreshes:

1. Public GitHub repository in energy data, energy assets, energy workflows, or an adjacent user-facing energy application.
2. Not archived and has a commit in the previous 18 months at the benchmark snapshot date.
3. GitHub reports an SPDX software license. CC0-only datasets and repositories with no license declaration or `NOASSERTION` are not scored as open-source software.
4. Keep `direct` data platforms separate from `adjacent` products in analysis; do not imply they are commercial competitors or that one specialty product substitutes for another.
5. Limit any one organization to three scored repositories in the primary comparison cohort. Run a sensitivity report with at most one repository per organization so large project families cannot dominate the result.

At refresh time, store the exact repository URL, license, pushed-at date, release/commit tested, and evidence URLs. Stars and forks remain an adoption snapshot only. Do not update the historic CSV in place; add a dated cohort file for each rerun.

### 100-point product scorecard

| Dimension | Points | Evidence required |
|---|---:|---|
| End-to-end task value and correctness | 25 | Complete the same published energy-data tasks; capture source/result mismatches and task completion, not feature claims alone. |
| Data rights, provenance, and uncertainty | 20 | Source and license links, stable keys, raw/normalized hashes, retrieval/as-of dates, explicit missingness and location limitations. |
| Setup and reproducibility | 15 | Fresh-environment startup, deterministic bounded data, declared dependencies, clean reset and repeat-run behavior. |
| User workflow and accessibility | 15 | First-result path, filter/discovery, readable details, keyboard/mobile review and recovery from invalid input. |
| API, exports, and interoperability | 10 | Documented interface, useful exports, stable schemas and transparent row limits. |
| Review, replay, and auditability | 10 | Versioned calculations, input/output receipts, replay and human review where decisions need it. |
| Tests, security, and contribution health | 5 | Current CI evidence, vulnerability contact, contributor workflow and public issue handling. |
| **Total** | **100** | |

Test a frozen set of at least six tasks: clean local install; import a rights-documented spatial source; inspect an asset's source/precision; run exact point/line AOI filters; export the same bounded set with provenance; and reproduce one versioned calculation. For each repository, record `pass`, `partial`, `fail`, or `not observable` before assigning points. A README statement without a runnable proof earns documentation credit only, not task-correctness credit. Missing capability in a task that falls within the cohort scope scores zero; truly out-of-scope dimensions are called out and a normalized sensitivity score is published.

Two reviewers who did not build the product independently score the same pinned cohort. Publish both raw score sheets, disagreement notes, command transcripts, task outputs, and the final aggregation rule. Do not show reviewers the project's proposed rank before they submit their scores.

### Acceptance rule

The product may be described as **top 5%** only when all conditions below hold:

- at least 20 eligible peer products plus this project have scores from the same protocol and frozen release window;
- two independent reviewers have scored the exact tested revisions, with material disagreements adjudicated and recorded;
- this project scores at least 90/100 and ranks **first of the 21+ scored products** (the strict rank-one rule is used so a small cohort cannot turn a tied or second-place result into a top-5% claim);
- all six benchmark tasks pass, no reproducible high-severity correctness or security defect remains, and a minimum of three target users complete the field tasks without builder intervention;
- source rights are documented for each shared dataset and records include usable provenance and location-quality notes.

Popularity is reported separately. A high star count cannot offset task failures, and a low star count does not reduce product-quality points.

## Current provisional self-review

The **78/100** builder self-review is the opening estimate from before the local six-task harness, quality badges and case bundle were added; it is not a current recalculated score or peer rank. Its category estimates were: task coverage 17/25; rights/provenance 18/20; setup/reproducibility 12/15; user workflow 10/15; API/exports 9/10; review/replay 8/10; tests/security/contribution 4/5. This is a planning estimate, not an independent evaluation. Re-score only against the frozen common peer tasks and external reviewers. The largest unresolved deductions still include one bounded real spatial pilot, no independently observed end-user task times, no verified real well-to-permit join, and no second reviewer. See the receipts linked above.

The current acceptance state is therefore: implementation is broader than a demo scaffold and is locally verified; **top-5% is still an unmet goal**.

## Next highest-leverage work

### P0 — Close product-value and ranking proof

1. **Local harness implemented:** `scripts/demo_saskatchewan_corridor.py` runs the six published task families against an isolated Compose project, pinned source hashes, exact source keys, output digests, a versioned calculation, and per-task timings. The local receipt is generated under the ignored snapshot directory; browser review remains a separately recorded check.
2. Execute each task against the frozen external cohort. This project has not completed that comparative run; keep all un-runnable projects and evidence gaps visible, and do not impute success from repository popularity or marketing copy.
3. Obtain blind non-builder reviews and a three-user target-customer pilot. Capture task completion, intervention count, error/recovery, perceived trust, and time-to-export.

### P1 — Make a spatial finding auditable end to end

1. **Implemented:** map and record detail show explicit record-quality badges for best-fit pipeline lines, centroid-derived legacy incident points, raw source reliability codes, and missing precision statements.
2. **Implemented for the pilot scope:** exact source-licence candidates, proposed links, required human review notes, append-only review events, and case-export provenance are delivered for reported incidents and pipeline segments. An isolated live run exercised proposal, explicit rejection, and case-export readback; it made no confirmed relationship. Extend only where a source supplies an independently auditable identifier; facility/well/operator/permit relationships are still open. Preserve ambiguity; never promote a name or nearest-geometry guess to a confirmed relationship.
3. **Implemented:** the case GeoJSON export records the exact filter, selected `(dataset_id, source_key)` pairs, per-dataset hashes, rights labels, geometry counts, source URLs, and location-quality report.

### P2 — Expand breadth without weakening rights gates

1. Prioritize license-documented public energy infrastructure sources that add a new task family (facility attributes, pipeline flow/capacity, incidents, minerals, or grid access), not more large CSVs with no usable workflow.
2. Add each source only after a source-specific licensing/terms audit, a stable identifier audit, reproducible bounded acquisition, and full row/field reconciliation.
3. Keep RRC/PHMSA and other unresolved reuse sources out of the bundled snapshots and pilot until the exact planned transformations and distribution rights are confirmed.

### P3 — Remove first-run friction

1. **Implemented:** `python scripts/demo_saskatchewan_corridor.py` starts a separate local workspace, imports the pinned public corridor snapshot, opens the AOI, exports a source-preserving case bundle, and records the six local benchmark tasks.
2. **Partly implemented:** keyboard selection, visible no-data states with recovery, and a deep link to the corridor AOI are available. A dedicated mobile detail usability review is still open.
3. Keep the default path local and keyless; explain data retention and source rights before user uploads.

## Guardrails and stop conditions

- Do not commit the downloaded Saskatchewan raw pages or local PostGIS volume. The files under `data/reference/downloads/` are ignored; README and documentation link to official sources and record hashes/receipts.
- Do not call this an Enverus clone, vendor parity, investment-grade result, engineering map, or incident-completeness product.
- Keep reported incident records distinct from pipeline assets and preserve publisher caveats. A null or missing field is unknown, not proof that an event/property does not exist.
- If a source changes terms, CRS, schema, stable keys, geometry, or row counts, fail the adapter closed and re-audit before updating the snapshot.
- Keep RRC rights unresolved and human benchmark gates open until evidence changes.

## References

- [Open Energy Platform](https://github.com/OpenEnergyPlatform/oeplatform)
- [InfDB](https://github.com/tum-ens/InfDB)
- [OpenElectricity data platform](https://github.com/opennem/opennem)
- [Open Energy Dashboard](https://github.com/OpenEnergyDashboard/OED)
- [PUDL](https://github.com/catalyst-cooperative/pudl)
- [Saskatchewan pipeline source layer](https://gis.saskatchewan.ca/egis/rest/services/Economy/Pipelines_and_Flowlines/FeatureServer/0/iteminfo)
- [Saskatchewan reported incidents source layer](https://gis.saskatchewan.ca/egis/rest/services/Economy/Petroleum/FeatureServer/21/iteminfo)
