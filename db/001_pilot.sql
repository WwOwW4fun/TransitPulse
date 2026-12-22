CREATE TABLE artifact_versions (
    version text PRIMARY KEY,
    description text NOT NULL
);
INSERT INTO artifact_versions VALUES ('route1-timetable-v1', 'Pilot timetable ETA in seconds');

-- Capture filenames and record numbers point back to the original local evidence.
CREATE TABLE evidence (
    source text NOT NULL,
    record_number integer NOT NULL,
    body jsonb NOT NULL,
    PRIMARY KEY (source, record_number)
);
CREATE VIEW observations AS
SELECT source, record_number, (body->>'observed_at')::timestamptz AS observed_at,
       (body->>'received_at')::timestamptz AS received_at, body->'position' AS position
FROM evidence WHERE body->>'kind' = 'vehicle';

-- Route 1 pilot identity: [service date, trip, direction, stop sequence, stop, vehicle].
CREATE TABLE predictions (
    target jsonb NOT NULL CHECK (jsonb_array_length(target) = 6),
    predicted_at timestamptz NOT NULL,
    scheduled_arrival timestamptz NOT NULL,
    version text NOT NULL REFERENCES artifact_versions,
    source text NOT NULL,
    record_number integer NOT NULL,
    PRIMARY KEY (target, predicted_at),
    FOREIGN KEY (source, record_number) REFERENCES evidence
);
CREATE TABLE arrivals (
    target jsonb NOT NULL CHECK (jsonb_array_length(target) = 6),
    arrived_at timestamptz NOT NULL,
    received_at timestamptz NOT NULL,
    PRIMARY KEY (target, arrived_at, received_at)
);
CREATE VIEW evaluation_history AS
WITH first_receipts AS (
    SELECT target, arrived_at, min(received_at) AS first_seen
    FROM arrivals GROUP BY target, arrived_at
), revisions AS (
    SELECT target, predicted_at, predicted_at AS as_of FROM predictions
    UNION
    SELECT p.target, p.predicted_at, greatest(p.predicted_at, a.first_seen)
    FROM predictions p JOIN first_receipts a USING (target)
), candidates AS (
    SELECT r.target, r.predicted_at, r.as_of, count(a.arrived_at) AS matches,
           min(a.arrived_at) AS arrived_at, min(a.first_seen) AS first_seen
    FROM revisions r LEFT JOIN first_receipts a ON a.target = r.target AND a.first_seen <= r.as_of
    GROUP BY r.target, r.predicted_at, r.as_of
)
SELECT target, predicted_at, as_of,
       CASE WHEN matches = 0 THEN 'pending' WHEN matches > 1 THEN 'ambiguous'
            WHEN arrived_at > first_seen THEN 'invalid_event_time'
            WHEN arrived_at <= predicted_at THEN 'already_arrived' ELSE 'matched' END AS status,
       CASE WHEN matches = 1 THEN arrived_at END AS arrived_at,
       CASE WHEN matches = 1 THEN first_seen END AS first_seen
FROM candidates;
CREATE VIEW latest_evaluations AS
SELECT DISTINCT ON (target, predicted_at) * FROM evaluation_history
ORDER BY target, predicted_at, as_of DESC;
