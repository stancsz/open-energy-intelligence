# Area-screening pilot protocol

## Question and decision

Does a local evidence-first map reduce the time to answer a fixed upstream area-screening task without reducing correctness against the same public RRC records?

Continue the direction only if all four holdout tasks complete, median holdout completion time is at most half the manual baseline, and correctness is no worse than baseline. Otherwise inspect source coverage/linkage and revise the workflow before adding another module.

## Matched task

Each task supplies a named Texas county or drawn bounding box, an optional operator and record-type filter, a date/status criterion where the source supports it, and asks the user to produce a list/count of candidate wells or permits with source references. The manual arm uses the same RRC source snapshot and official map/download workflow; the application arm uses the same records imported locally.

## Assignment and measures

- Twelve tasks total: eight used to refine the UI and four held out until the candidate is frozen.
- Record start/finish time, answer completeness, identifier agreement, coordinate/record mismatches, missing-link cases and whether the source evidence is inspectable.
- Score accuracy against a prepared record-level answer key from the exact source snapshot. Missing data are not counted as correct.
- Report all 12 tasks, including failures and missing measurements. Do not generalize the small pilot to all energy workflows or to commercial-vendor coverage.

## Engineering exactness check (completed 2026-11-29)

To check the first implementation before asking a user to spend time on a human study, twelve fixed WGS84 boxes were selected from one bounded RRC Public Viewer response. The source response has 167 points and SHA-256 `23a7d95f1f4d2975f7a745e16fda695f1da099b36eaa3ecf21f4b620ac2a7567`; the local imported dataset was created from those exact bytes. The boxes are recorded in [`rrc-map-pilot-tasks.json`](rrc-map-pilot-tasks.json) and the aggregate record-level checks are in [`rrc-map-technical-results.csv`](rrc-map-technical-results.csv). Source IDs used as answer keys stay in the system temporary directory and are not committed.

For every box, the fixed source-ID set matched the dataset-scoped API filter, CSV export and GeoJSON export. All 12 boxes passed; all 69 records selected by those boxes retained the tested source fields and point geometries. The larger 167-feature snapshot was imported in full. The frozen task-manifest SHA-256 is `9f06cf609655ab3125bbcc8eacdc8a3878c4800f3a3e9f475a3f9f578afa956e`. The boxes avoid the previously observed approximately 0.3 m service-edge tolerance case.

The browser UI was also used with the `RRC-MAP-01` box entered into the exact-bounds field. With the RRC dataset selected, the application displayed three points, matching that task's fixed-snapshot count. A zero-width box was rejected with a validation message and left the previous result intact.

This is an engineering exactness check only. It is not a portal-versus-app workflow comparison, does not measure human time, and does not establish county, operator, permit, production or ownership coverage. The boxes were prepared after the current implementation, so the `technical_holdout` label in the manifest is not a blind acceptance holdout.

## Current human-pilot state

The original twelve matched portal tasks, manual timing baseline and four prospective human holdouts have not been run. The current RRC map layer provides well-location points and source fields, but not the operator, county or permit criteria in the broader matched-task definition; its terms also do not clearly authorize transformed records. Do not infer a time-saving result from the engineering exactness check. First obtain a rights-cleared snapshot with fields suitable for the selected task, then use the [human pilot run sheet](human-pilot-run-sheet.md) and [results template](benchmark-results-template.csv) to freeze the prompts, answer key and four prospective holdouts before running the comparison.
