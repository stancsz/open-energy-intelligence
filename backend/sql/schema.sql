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
    geom geometry(Point, 4326) NOT NULL,
    location_datum text NOT NULL,
    location_reliability text,
    location_granularity text NOT NULL DEFAULT 'record_point',
    attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (dataset_id, source_key)
);

CREATE INDEX IF NOT EXISTS assets_geom_gix ON assets USING gist (geom);
CREATE INDEX IF NOT EXISTS assets_county_idx ON assets (county);
CREATE INDEX IF NOT EXISTS assets_operator_idx ON assets (operator);
CREATE INDEX IF NOT EXISTS assets_record_type_idx ON assets (record_type);

CREATE TABLE IF NOT EXISTS import_issues (
    id bigserial PRIMARY KEY,
    import_run_id uuid NOT NULL REFERENCES import_runs(id) ON DELETE CASCADE,
    row_number integer NOT NULL,
    source_key text,
    reason text NOT NULL,
    raw_record jsonb NOT NULL DEFAULT '{}'::jsonb
);
