"""schedule: which Time Points are due now. Pure; the daemon calls it every tick.

Pre-match Time Points fall due at kick-off minus 24 h / 3 h / 60 m and stay due for PRE_MATCH_GRACE. In play each
Time Point has one poll at a fixed wall-clock offset from kick-off (half-time and stoppages included), retried
every IN_PLAY_RETRY until IN_PLAY_GRACE has passed. A Time Point still not done after its grace is returned as
`late`, for the engine to record as Missed.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from predict.paper.strategy import TimePoint

PRE_MATCH_GRACE = timedelta(minutes=10)
IN_PLAY_GRACE = timedelta(minutes=10)
IN_PLAY_RETRY = timedelta(minutes=4)

# wall-clock offset from kick-off of each Time Point's first look
OFFSETS: dict[TimePoint, timedelta] = {
    TimePoint.T24H: -timedelta(hours=24),
    TimePoint.T3H: -timedelta(hours=3),
    TimePoint.T60M: -timedelta(minutes=60),
    TimePoint.HT: timedelta(minutes=50),  # 45' + stoppage, inside the 15-minute break
    TimePoint.M60: timedelta(minutes=78),  # 60' + the break + first-half stoppage
    TimePoint.M75: timedelta(minutes=93),
}


@dataclass(frozen=True)
class ScheduledMatch:
    key: str
    competition: str
    home: str
    away: str
    kickoff: datetime


@dataclass(frozen=True)
class Job:
    match: ScheduledMatch
    time_point: TimePoint
    due: datetime
    late: bool


def due_jobs(
    matches: Iterable[ScheduledMatch],
    now: datetime,
    *,
    done: Iterable[tuple[str, TimePoint]],
    attempts: Mapping[tuple[str, TimePoint], datetime],
) -> list[Job]:
    """`done`: Time Points finished (bets placed or Missed recorded). `attempts`: last in-play poll that found the
    Match not yet at the Time Point."""
    finished = set(done)
    jobs: list[Job] = []
    for match in matches:
        for tp, offset in OFFSETS.items():
            if (match.key, tp) in finished:
                continue
            due = match.kickoff + offset
            if now < due:
                continue
            grace = IN_PLAY_GRACE if tp.in_play else PRE_MATCH_GRACE
            if now > due + grace:
                jobs.append(Job(match, tp, due, late=True))
                continue
            last = attempts.get((match.key, tp))
            if last is None or now >= last + IN_PLAY_RETRY:
                jobs.append(Job(match, tp, due, late=False))
    return sorted(jobs, key=lambda j: (j.due, j.match.key))
