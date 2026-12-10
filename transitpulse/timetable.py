"""Features available from a published Route 1 timetable at decision time."""

from datetime import datetime
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
HORIZON = (60, 360)
FEATURES = (
    "scheduled_remaining_s",
    "target_stop_sequence",
    "direction_id",
    "local_minute",
    "weekend",
)


def timetable_features(
    decision_at: datetime,
    scheduled_arrival: datetime,
    published_at: datetime,
    stop_sequence: int,
    direction_id: int,
) -> tuple[float, int, int, int, int]:
    if published_at > decision_at:
        raise ValueError("Timetable was published after the decision")
    remaining = (scheduled_arrival - decision_at).total_seconds()
    if not HORIZON[0] <= remaining <= HORIZON[1]:
        raise ValueError("Scheduled arrival is outside the timetable horizon")
    local = decision_at.astimezone(EASTERN)
    return remaining, stop_sequence, direction_id, local.hour * 60 + local.minute, int(local.weekday() >= 5)
