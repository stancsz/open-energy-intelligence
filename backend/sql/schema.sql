CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS datasets (
    id uuid PRIMARY KEY,
    name text NOT NULL,
    source_url text NOT NULL DEFAULT '',
    data_as_of date,
    rights_state text NOT NULL CHECK (rights_state IN ('documented', 'public-record-terms-unverified', 'user-provided', 'synthetic')),
    terms_label text NOT NULL,
    sha256 char(64) NOT NULL,
    first_retrieved_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (name, source_url, sha256)
);

CREATE TABLE IF NOT EXISTS import_runs (
    id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    filename text NOT NULL,
    retrieved_at timestamptz NOT NULL DEFAULT now(),
    total_rows integer NOT NULL DEFAULT 0,
    accepted_rows integer NOT NULL DEFAULT 0,
    rejected_rows integer NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS assets (
    id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    source_key text NOT NULL,
    record_type text NOT NULL,
    name text,
    operator text,
    county text,
    status text,
    geom geometry(Geometry, 4326) NOT NULL,
    location_datum text NOT NULL,
    location_reliability text,
    location_granularity text NOT NULL DEFAULT 'record_point',
    attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (dataset_id, source_key)
);

-- Upgrade existing point-only workspaces and allow the spatial types supported
-- by the importer and field map.
ALTER TABLE assets
    ALTER COLUMN geom TYPE geometry(Geometry, 4326)
    USING geom::geometry(Geometry, 4326);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'assets_geom_supported_type'
          AND conrelid = 'assets'::regclass
    ) THEN
        ALTER TABLE assets
            ADD CONSTRAINT assets_geom_supported_type
            CHECK (GeometryType(geom) IN ('POINT', 'LINESTRING', 'MULTILINESTRING'));
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS assets_geom_gix ON assets USING gist (geom);
CREATE INDEX IF NOT EXISTS assets_county_idx ON assets (county);
CREATE INDEX IF NOT EXISTS assets_operator_idx ON assets (operator);
CREATE INDEX IF NOT EXISTS assets_record_type_idx ON assets (record_type);

-- Spatial cross-source links begin as candidates and remain unconfirmed until
-- a person reviews the cited source-field equality.
CREATE TABLE IF NOT EXISTS spatial_asset_links (
    id uuid PRIMARY KEY,
    from_asset_id uuid NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    to_asset_id uuid NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    link_type text NOT NULL CHECK (link_type = 'incident_source_license_to_pipeline_license'),
    match_value text NOT NULL,
    from_field text NOT NULL,
    to_field text NOT NULL,
    method text NOT NULL,
    evidence_note text NOT NULL,
    state text NOT NULL CHECK (state IN ('proposed', 'confirmed', 'rejected')),
    reviewer text,
    review_note text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewed_at timestamptz,
    CHECK (from_asset_id <> to_asset_id),
    UNIQUE (from_asset_id, to_asset_id, link_type)
);

CREATE INDEX IF NOT EXISTS spatial_asset_links_from_idx ON spatial_asset_links (from_asset_id, state);
CREATE INDEX IF NOT EXISTS spatial_asset_links_to_idx ON spatial_asset_links (to_asset_id, state);

CREATE TABLE IF NOT EXISTS spatial_asset_link_reviews (
    id bigserial PRIMARY KEY,
    spatial_asset_link_id uuid NOT NULL REFERENCES spatial_asset_links(id) ON DELETE CASCADE,
    decision text NOT NULL CHECK (decision IN ('confirmed', 'rejected')),
    reviewer text NOT NULL,
    note text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS entity_records (
    id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    entity_type text NOT NULL,
    source_key text NOT NULL,
    name text,
    attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (dataset_id, entity_type, source_key)
);

CREATE INDEX IF NOT EXISTS entity_records_type_idx ON entity_records (entity_type, source_key);
CREATE INDEX IF NOT EXISTS entity_records_attributes_gin ON entity_records USING gin (attributes);

CREATE TABLE IF NOT EXISTS entity_links (
    id uuid PRIMARY KEY,
    from_record_id uuid NOT NULL REFERENCES entity_records(id) ON DELETE CASCADE,
    to_record_id uuid NOT NULL REFERENCES entity_records(id) ON DELETE CASCADE,
    link_type text NOT NULL,
    confidence numeric(5,4) NOT NULL DEFAULT 1 CHECK (confidence >= 0 AND confidence <= 1),
    method text NOT NULL,
    state text NOT NULL CHECK (state IN ('proposed', 'confirmed', 'rejected')),
    evidence_note text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewed_at timestamptz,
    CHECK (from_record_id <> to_record_id),
    UNIQUE (from_record_id, to_record_id, link_type)
);

CREATE INDEX IF NOT EXISTS entity_links_from_idx ON entity_links (from_record_id, state);
CREATE INDEX IF NOT EXISTS entity_links_to_idx ON entity_links (to_record_id, state);

CREATE TABLE IF NOT EXISTS entity_link_reviews (
    id bigserial PRIMARY KEY,
    entity_link_id uuid NOT NULL REFERENCES entity_links(id) ON DELETE CASCADE,
    decision text NOT NULL CHECK (decision IN ('confirmed', 'rejected')),
    reviewer text NOT NULL,
    note text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS import_issues (
    id bigserial PRIMARY KEY,
    import_run_id uuid NOT NULL REFERENCES import_runs(id) ON DELETE CASCADE,
    row_number integer NOT NULL,
    source_key text,
    reason text NOT NULL,
    raw_record jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS workflow_runs (
    id uuid PRIMARY KEY,
    workflow_id text NOT NULL,
    workflow_version text NOT NULL,
    engine_version text NOT NULL,
    state text NOT NULL CHECK (state IN ('pending_review', 'approved', 'rejected')),
    inputs jsonb NOT NULL,
    output jsonb NOT NULL,
    source_refs jsonb NOT NULL DEFAULT '[]'::jsonb,
    input_sha256 char(64) NOT NULL,
    output_sha256 char(64) NOT NULL,
    replay_of uuid REFERENCES workflow_runs(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewed_at timestamptz
);

CREATE INDEX IF NOT EXISTS workflow_runs_created_idx ON workflow_runs (created_at DESC);
CREATE INDEX IF NOT EXISTS workflow_runs_workflow_idx ON workflow_runs (workflow_id, created_at DESC);

CREATE TABLE IF NOT EXISTS workflow_reviews (
    id bigserial PRIMARY KEY,
    workflow_run_id uuid NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
    decision text NOT NULL CHECK (decision IN ('approved', 'rejected')),
    reviewer text NOT NULL,
    note text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS evidence_documents (
    id uuid PRIMARY KEY,
    title text NOT NULL,
    document_type text NOT NULL CHECK (document_type IN ('title', 'deal', 'permit', 'contract', 'invoice', 'research', 'other')),
    original_filename text NOT NULL,
    media_type text NOT NULL,
    source_url text NOT NULL DEFAULT '',
    data_as_of date,
    rights_state text NOT NULL CHECK (rights_state IN ('documented', 'public-record-terms-unverified', 'user-provided', 'synthetic')),
    terms_label text NOT NULL,
    sha256 char(64) NOT NULL,
    extracted_pages jsonb NOT NULL,
    extracted_chars integer NOT NULL CHECK (extracted_chars >= 0),
    entity_record_id uuid REFERENCES entity_records(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS evidence_documents_created_idx ON evidence_documents (created_at DESC);
CREATE INDEX IF NOT EXISTS evidence_documents_entity_idx ON evidence_documents (entity_record_id);

CREATE TABLE IF NOT EXISTS evidence_annotations (
    id uuid PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES evidence_documents(id) ON DELETE CASCADE,
    page_number integer NOT NULL CHECK (page_number >= 1),
    start_offset integer NOT NULL CHECK (start_offset >= 0),
    end_offset integer NOT NULL CHECK (end_offset > start_offset),
    quote text NOT NULL,
    category text NOT NULL CHECK (category IN ('ownership', 'interest', 'obligation', 'financial', 'permit', 'risk', 'research', 'other')),
    note text NOT NULL DEFAULT '',
    entity_record_id uuid REFERENCES entity_records(id) ON DELETE SET NULL,
    source_sha256 char(64) NOT NULL,
    state text NOT NULL CHECK (state IN ('pending_review', 'approved', 'rejected')),
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewed_at timestamptz
);

CREATE INDEX IF NOT EXISTS evidence_annotations_document_idx ON evidence_annotations (document_id, page_number, start_offset);
CREATE INDEX IF NOT EXISTS evidence_annotations_state_idx ON evidence_annotations (state, created_at DESC);

CREATE TABLE IF NOT EXISTS evidence_annotation_reviews (
    id bigserial PRIMARY KEY,
    annotation_id uuid NOT NULL REFERENCES evidence_annotations(id) ON DELETE CASCADE,
    decision text NOT NULL CHECK (decision IN ('approved', 'rejected')),
    reviewer text NOT NULL,
    note text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);
