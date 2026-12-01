# Source-aware entity registry

The registry complements the point-based field desk. It stores general non-spatial rows such as companies, projects, market observations, leases, invoices or other records without requiring a latitude/longitude pair. The caller chooses a lower-case entity type, source-key field and display-name field; every original attribute is kept as JSONB with its dataset ID, source URL, as-of date, terms label, file SHA-256 and import run.

CSV, JSON arrays, JSON objects containing a `records` array and GeoJSON FeatureCollections are supported. Registry uploads are capped at 100 MiB and 150,000 records per file. GeoJSON point/feature geometry remains in the raw fields but is not silently converted into a spatial query. CSV field names must be unique. Missing source keys, invalid rows, duplicate source IDs in one upload, unsupported input types and oversize records are rejected with a row-level reason. Re-importing the same bytes under the same dataset name and source URL reuses the dataset ID, upserts records at `(dataset, entity_type, source_key)` and records a new import run.

| Route | Function |
|---|---|
| `POST /api/v1/registry/import` | Multipart import with entity type, key/name fields and dataset provenance. |
| `GET /api/v1/registry/datasets` | List imported registry datasets with entity counts and types. |
| `GET /api/v1/registry/entities` | Search by entity type, source key, display name or raw attributes; filter by dataset; use `attribute_field` with `attribute_value` for case-insensitive exact field equality. Both exact-filter parameters are required together. |
| `GET /api/v1/registry/entities/{id}` | Inspect original fields, dataset evidence and adjacent links. |
| `POST /api/v1/registry/match-candidates` | Compare caller-selected scalar fields across two datasets of the same entity type; return bounded exact-match candidates and provenance. |
| `POST /api/v1/registry/links` | Propose a link between two imported rows with link type, confidence, method and evidence note. |
| `GET /api/v1/registry/links` | Inspect proposed, confirmed or rejected relationships. |
| `POST /api/v1/registry/links/{id}/review` | Confirm or reject a proposed link; append a reviewer, decision, note and timestamp. |

## Relationship semantics

Cross-source identity is not inferred by fuzzy matching. Exact candidate generation requires two different dataset IDs, one entity type and a caller-selected field in each dataset. Scalar values are normalized with Unicode NFKC, surrounding whitespace is removed and text is casefolded; equality is exact after that normalization. Null, empty and structured values are ignored. The API returns each side's stable source key, dataset name, rights state, terms label and file digest. It caps each selected dataset at 10,000 rows per entity type and the response at 500 pairs; key buckets with more than 100 possible pairs are skipped and counted. Duplicate keys in smaller buckets are returned with both row counts so ambiguity remains visible.

Candidate generation creates no persistent link, merge or confidence score. A person must inspect both source records and submit a link separately; it stays `proposed` until an explicit review call confirms or rejects it. Confidence is the submitter's value and is not calibrated. A relationship's source records retain their own dataset provenance. Links that reference a deleted source row are removed by database foreign-key cascade.

## Limits

This is a generic record registry, not a complete energy data model. Candidate matches are only as meaningful as the fields selected by the caller; case and Unicode normalization do not establish identity, and no alias, well/permit, lease, plant or node rule is built in. There are no remote source connectors, merge operations, organization permissions, conflict-resolution workflow or graph query planner. The code does not determine dataset rights; the rights state and terms note are supplied by the user and do not grant permission to share data.

The Workflow Lab currently accepts reference strings but does not enforce a foreign-key relationship to registry records. A future source-aware workflow contract should accept record/dataset IDs, resolve them locally and include the resolved hashes in the run manifest before making any source-backed claim.

The Registry Desk includes source-specific starter searches for utility coverage, ERCOT utility roles and hourly demand, Texas solar generation, interconnection requests, ATB technology assumptions, produced-water samples, critical-mineral deposits, EIA market series and three South Central weekly working-gas series (total, salt and nonsalt). The gas-storage searches filter the exact workbook `Sourcekey` and return regional sample-based inventory observations; they do not associate levels with Texas fields or facilities. Its Texas county power-context view combines EIA-861 county rows with other EIA-861 rows by exact utility number, then displays LBNL queue requests sharing the county. The county overlap is geographic context rather than a facility match or service commitment; the view creates no persistent links and does not forecast queue projects or estimate mineral resources. The exact-field filter compares the selected JSON attribute after trimming whitespace and folding case; it does not perform numeric comparisons or interpret delimited values.


The two newest starter searches are `USGS EGDB Texas samples` (`STATE/Province=Texas`) and `USGS EGDB Texas analyses` (`joined_sample_state=Texas`). They return 6,164 samples and 114,320 linked analyses from a historic geochemistry release, keep the two tables separate, and expose source keys and import lineage. These are subsurface lab records, not current wells or production, reserves, or an automatic spatial join.
