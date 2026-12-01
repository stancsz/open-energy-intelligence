# Iteration 14 — source-key spatial candidate links

**Date:** 2026-11-30  
**Scope:** reported Saskatchewan petroleum incidents to licensed Saskatchewan pipeline segments inside the frozen corridor snapshot.

## Evidence and candidate rule

The candidate routine compares the incident source field `SOURCELICENCENUMBER` with the pipeline source field `LICENCENUMBER` after trimming surrounding whitespace. It does not use distance, names, operators, geometry proximity, or generated IDs. Candidates are returned as suggestions and are never created automatically.

The inspected local snapshot contains 53 incident points. Forty-four supply a `SOURCELICENCENUMBER`; ten of those incident records match one or more of the 44 pipeline lines by exact license value. The matches cover six license values. Two incident records have more than one pipeline-segment candidate under their license. The match establishes only that the published license values agree. It does not attribute an incident to a particular line, establish causation, or validate geometry.

## Review and persistence

- `GET /api/v1/assets/{incident_id}/link-candidates` returns exact-field candidates, the matching license, ambiguity, source provenance and any saved review state. A missing incident license returns a visible no-candidate reason.
- `POST /api/v1/assets/links` accepts only an incident-to-pipeline pair whose source fields still match exactly. It records a `proposed` link and the field-level evidence note. Distance matches are rejected.
- `POST /api/v1/assets/links/{link_id}/review` records a human confirmation or rejection plus a required reviewer note. Review events are append-only; the latest state is shown beside the candidate.
- The Field Desk describes ambiguity and asks for a review note before a decision. Confirm only when additional source evidence identifies the segment; otherwise leave the candidate proposed or reject it.
- Case GeoJSON includes relationship state, evidence note, endpoint keys and hashes, and all review events when both linked endpoints are in the exact selected case.

## Limits

This is one source-backed relationship type in the Saskatchewan pilot, not a general well-to-permit, owner, facility, production, or incident-causation graph. `SOURCELICENCENUMBER` can resolve to several segments. A final review based only on license equality would overstate what the data establish. No external or historical operator validation has occurred, and the open data page's location/incident caveats still apply.

## Verification

Backend tests cover exact-key candidate selection, ambiguity, refusal to accept proximity-only proposals, recorded reviewer notes, and relationship inclusion in case export. The one-command local benchmark checks that at least one publisher-reported license match returns candidates with `automatic_link_created=false`.

An isolated fresh-volume Compose run exercised the live API for `51767|Current` (`SOURCELICENCENUMBER=PL-17022`) and `PL-17022|SK PS 00106113|1` (`LICENCENUMBER=PL-17022`). The API returned one candidate without creating a link; the test then proposed and explicitly rejected that candidate because the source did not independently identify the segment. Case export returned one rejected relationship and its review event. The Field Desk displayed the same candidate, no-auto-link warning, rejected state and review note. Machine evidence and the post-review case file are in the ignored `data/reference/downloads/saskatchewan-corridor-demo/spatial-link-review-acceptance.json` and `data/reference/downloads/saskatchewan-corridor-demo/saskatchewan-corridor-case-with-link-review.geojson`.

This live check demonstrates the review and audit path only. It does not establish a confirmed incident-to-segment link; no link was confirmed by the demo runner.
