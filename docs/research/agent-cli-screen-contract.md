# Agent CLI contract: asset screening

**Revision:** `agent-first-cli-screening-r4`  
**Entry point:** `python -m backend.app.cli assets screen`

This read-only workflow lets Codex or another calling agent screen records already imported into the local database and return an artifact with source metadata. The command makes no network requests and does not write to the database. It does not determine legal reuse rights or infer relationships between nearby records.

## Inputs

The caller must provide `--output` and `--receipt`, plus at least one non-empty filter:

| Argument | Meaning |
|---|---|
| `--q TEXT` | Case-insensitive text match. |
| `--county TEXT` | County match. |
| `--operator TEXT` | Operator match. |
| `--record-type TYPE` | Record type, such as `reported_incident`; `all` is treated as no filter. |
| `--bbox WEST,SOUTH,EAST,NORTH` | WGS84 bounding box; the existing API validator checks syntax and coordinate ranges. |
| `--dataset-id UUID` | Restrict results to one imported dataset. |
| `--format csv\|geojson` | Artifact format; defaults to CSV. |
| `--max-rows N` | Result cap from 1 to 1,000; defaults to 1,000. |
| `--output PATH` | New artifact path. Existing paths are never overwritten. |
| `--receipt PATH` | New JSON receipt path. Must differ from the artifact path. |

The command rejects unfiltered requests, invalid UUIDs or bounds, a row-cap overflow, an artifact larger than 1,000,000 bytes, and any mismatch between the screened keys and exported keys. Empty result sets succeed and produce an empty artifact with a successful receipt.

## Results

On success, exit status is `0`, stdout contains one JSON object, and both requested files are written. The receipt's stable top-level fields are:

| Field | Caller use |
|---|---|
| `schema` | Must equal `openenergy.asset-screen/v1`. |
| `status` | Must equal `ok`. |
| `filters` | Echoes the normalized selection criteria. |
| `record_count` | Count of screened records. |
| `artifact.path`, `artifact.format` | Artifact location and serialization. |
| `artifact.bytes`, `artifact.sha256` | Recompute against the saved artifact. |
| `sources[]` | Dataset name, source URL, rights/terms labels, source-data hash, and selected-record count. |
| `location` | Geometry counts and observed datum, reliability, and granularity summaries. |
| `representative_records[]` | One selected record per dataset, with source key and provenance/location fields. |
| `warnings[]` | Interpretive limits, including source-rights and possible centroid caveats. |

`generated_at` and absolute paths are included for traceability but vary by run and machine. A caller should parse JSON fields rather than compare the entire receipt byte-for-byte. Dataset rights fields reproduce source metadata and are not a legal determination.

## Recoverable errors

On a handled failure, exit status is `2`, stdout is empty, and stderr contains a JSON object with `schema`, `status: "error"`, `code`, `message`, and `next_action`. Callers should branch on `code`, present `next_action`, and avoid parsing exception text.

| Code | Meaning | Caller action |
|---|---|---|
| `FILTER_REQUIRED` | No effective filter was supplied. | Add a non-empty filter. |
| `INVALID_FILTER` | Arguments, WGS84 bounds, UUID, format, or cap are invalid. | Correct the inputs and retry. |
| `DATABASE_UNAVAILABLE` | A local database query failed. | Start the local database and check `DATABASE_URL`. |
| `LIMIT_EXCEEDED` | More records match than the requested row cap. | Narrow filters or raise `--max-rows` up to 1,000. |
| `EXPORT_TOO_LARGE` | The serialized artifact exceeds 1,000,000 bytes. | Narrow the selection. |
| `OUTPUT_EXISTS` | An artifact or receipt path already exists. | Choose new paths; do not delete or overwrite caller files automatically. |
| `OUTPUT_WRITE_FAILED` | A destination could not be written. | Check parent-directory permissions and free space, then retry with new paths. |
| `RESULT_CHANGED` | Query count, representative records, or exported keys drifted during the run. | Retry against a stable local snapshot. |
| `SCREENING_FAILED` | An unexpected local API/CLI failure occurred. | Inspect local logs and retry after fixing the cause. |

For a successful run, the calling agent should independently reopen the artifact and receipt, check the expected row count and unique `(dataset_id, source_key)` keys, recompute the artifact SHA-256 and byte size, validate requested filters, and report provenance caveats. The README quickstart contains a worked Codex request and invocation.
