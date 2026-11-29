# Human pilot run sheet

**Status:** Not run. Requires a rights-cleared source snapshot and a real operator.
**Purpose:** Measure the local workflow against the same upstream public-record task without treating technical tests as human evidence.

## Start conditions

Do not begin until every item below is true. If the source terms remain ambiguous, the [RRC rights-request draft](rrc-rights-request-draft.md) is ready to copy and send; it has not been sent.

1. The exact source snapshot is authorized for the planned noncommercial pilot and local transformation. Record the source URL, source-specific terms, retrieval time, date/as-of field, and SHA-256 outside Git. The current RRC map snapshot is not cleared: the site-wide copying policy and the GIS FAQ leave its transformation rights unresolved.
2. The snapshot contains the fields needed by the task. For broader area screening, this means usable county, operator, permit or other task criteria in addition to point geometry.
3. Freeze 12 matched task prompts and a record-level answer key against that snapshot. Keep the raw snapshot, identifiers and answer key outside this repository unless their rights explicitly permit redistribution.
4. Freeze the app candidate and record its source revision or source-tree digest. Do not change the app after holdout tasks are disclosed.
5. Assign eight development tasks and four holdout tasks before measurement. Do not use the four holdouts to tune the workflow.

## Run procedure

1. Use one consenting operator for both arms of each matched task. Record a random operator alias, not a personal name. If only one operator participates, report the result as a one-person pilot.
2. Give the same task prompt and source snapshot to the manual and application arms. The manual arm uses the official source workflow; the application arm uses the frozen local candidate with the same imported snapshot.
3. Counterbalance or randomize which arm runs first. Start the timer when the operator begins reading the prompt. Stop it when the requested list, count and source references are ready to inspect.
4. Record elapsed seconds, completion state, identifiers returned, required-field gaps, mismatches, import rejections and evidence links for both arms. Keep raw identifier lists and source files out of Git.
5. Score both arms against the frozen answer key. Missing records or required fields are not correct. Do not remove failed or incomplete tasks from the results.

## Acceptance calculation

The pilot passes only when:

- all four holdout tasks are completed in both arms;
- the median of the four per-task application/manual time ratios is at most 0.50; and
- application correctness does not fall below manual correctness on any holdout.

Report all 12 task pairs, the four holdout outcomes separately, missing measurements, source coverage limits, and any rights conditions. A one-operator result is exploratory and does not establish broad user value or commercial parity.

## Capture files

Fill one row per matched task in [benchmark-results-template.csv](benchmark-results-template.csv). Keep the exact answer key and any raw identifiers in a rights-controlled location outside Git. Publish only aggregate results and permitted evidence.
