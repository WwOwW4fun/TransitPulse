DO $$
BEGIN
    IF EXISTS (SELECT FROM incoming i JOIN evidence e USING (source, record_number)
               WHERE i.body <> e.body) THEN
        RAISE EXCEPTION 'Existing source record differs from replay input';
    END IF;
END $$;
INSERT INTO evidence SELECT * FROM incoming ON CONFLICT DO NOTHING;
INSERT INTO predictions
SELECT body->'key', (body->>'predicted_at')::timestamptz, (body->>'scheduled_arrival')::timestamptz,
       'route1-timetable-v1', source, record_number
FROM incoming WHERE body->>'kind' = 'prediction' ON CONFLICT DO NOTHING;
INSERT INTO arrivals
SELECT body->'key', (body->>'source_arrived_at')::timestamptz,
       coalesce(body->>'received_at', body->>'first_seen_at')::timestamptz
FROM incoming WHERE body->>'kind' = 'arrival'
UNION ALL
SELECT body->'key', event::timestamptz, (body->>'received_at')::timestamptz
FROM incoming CROSS JOIN LATERAL jsonb_array_elements_text(body->'arrivals') event
WHERE body->>'kind' = 'arrival_check'
ON CONFLICT DO NOTHING;
DO $$
BEGIN
    IF EXISTS (
        SELECT FROM incoming i JOIN predictions p
          ON p.target = i.body->'key' AND p.predicted_at = (i.body->>'predicted_at')::timestamptz
        WHERE i.body->>'kind' = 'prediction'
          AND p.scheduled_arrival <> (i.body->>'scheduled_arrival')::timestamptz
    ) THEN
        RAISE EXCEPTION 'Conflicting timetable for an existing prediction decision';
    END IF;
END $$;

-- Commit validation revisions with their input batch. API readers see a complete snapshot.
REFRESH MATERIALIZED VIEW CONCURRENTLY validation_history;
