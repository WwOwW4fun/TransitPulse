CREATE TABLE model_runs (
    run_id text PRIMARY KEY,
    model_version text NOT NULL REFERENCES artifact_versions,
    calibrator_version text REFERENCES artifact_versions,
    finished_at timestamptz NOT NULL,
    metrics jsonb NOT NULL
);
