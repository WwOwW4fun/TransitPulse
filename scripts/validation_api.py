"""Local timetable replay monitoring and source-record audit."""
from datetime import datetime
from urllib.parse import unquote


def alert(matched_trips, mae):
    if matched_trips < 10:
        return "insufficient_trips"
    return "high_mae" if mae > 210 else "ok"


def reliability(params, query):
    window = params.get("window", "7d")
    if params.get("route_id") != "1" or window not in {"1d", "7d", "30d"}:
        return 400, {"status": "invalid_route_or_window"}
    as_of = params.get("as_of", "")
    if as_of:
        try:
            cutoff = datetime.fromisoformat(as_of)
        except ValueError:
            return 400, {"status": "invalid_as_of"}
        if cutoff.utcoffset() is None:
            raise ValueError("timestamp requires offset")
        as_of = cutoff.isoformat()
    sql = """
    WITH boundary AS (
      SELECT coalesce(nullif(:'cutoff','')::timestamptz, greatest(max(as_of),
        (SELECT max((body->>'received_at')::timestamptz) FROM transitpulse.evidence))) AS ending
      FROM transitpulse.validation_history
    ), cohort AS (
      SELECT DISTINCT ON (h.target, h.predicted_at) h.*, p.scheduled_arrival
      FROM transitpulse.validation_history h JOIN transitpulse.predictions p USING(target,predicted_at)
      CROSS JOIN boundary b
      WHERE h.as_of <= ending AND h.predicted_at > ending - :'days'::int * interval '24 hours'
      ORDER BY h.target, h.predicted_at, h.as_of DESC
    )
    SELECT (SELECT ending FROM boundary) AS as_of, count(*) AS predictions,
      count(DISTINCT (target->>0,target->>1,target->>2)) AS trips,
      count(DISTINCT (target->>0,target->>1,target->>2)) FILTER (WHERE status='matched') AS matched_trips,
      count(*) FILTER (WHERE status='matched') AS matched,
      avg(abs(extract(epoch FROM scheduled_arrival-arrived_at))) FILTER (WHERE status='matched') AS mae_seconds,
      avg(extract(epoch FROM first_seen-arrived_at)) FILTER (WHERE status='matched') AS mean_receipt_lag_seconds,
      (SELECT jsonb_object_agg(status,n) FROM (SELECT status,count(*) n FROM cohort GROUP BY status) counts) AS statuses
    FROM cohort"""
    row, = query(sql, cutoff=as_of, days=window[:-1])
    row["statuses"] = row["statuses"] or {}
    row.update(window=window, alert=alert(row["matched_trips"], row["mae_seconds"]),
               unresolved=sum(row["statuses"].get(s, 0) for s in ("pending","ambiguous","invalid_event_time")),
               interval_count=0, coverage=None, mean_width_seconds=None)
    return 200, row


def audit(identifier, query):
    source, _, number = unquote(identifier).rpartition(":")
    if not source or not number.isascii() or not number.isdecimal() or len(number) > 10:
        return 400, {"status": "invalid_prediction_id"}
    rows = query("""
    SELECT p.target, p.version, e.body AS prediction,
      (SELECT jsonb_agg(to_jsonb(h) ORDER BY h.as_of)
       FROM transitpulse.validation_history h WHERE (h.target,h.predicted_at)=(p.target,p.predicted_at)) AS history,
      coalesce((SELECT jsonb_agg(jsonb_build_object('source',x.source,'record_number',x.record_number,'event',x.body)
                                ORDER BY x.source,x.record_number)
       FROM transitpulse.evidence x WHERE x.body->'key'=p.target
       AND x.body->>'kind' IN ('arrival','arrival_check','followup')), '[]') AS arrival_evidence
    FROM transitpulse.predictions p JOIN transitpulse.evidence e USING(source,record_number)
    WHERE p.source=:'source' AND p.record_number=:'number'::bigint""", source=source, number=number)
    return (200, rows[0]) if rows else (404, {"status": "no_recorded_prediction"})
