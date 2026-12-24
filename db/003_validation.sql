CREATE MATERIALIZED VIEW validation_history AS SELECT * FROM evaluation_history;
CREATE UNIQUE INDEX validation_decision_revision ON validation_history(target, predicted_at, as_of);
CREATE INDEX evidence_target ON evidence ((body->'key'));
