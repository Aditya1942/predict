from datetime import UTC, datetime, timedelta

from predict.paper.schedule import OFFSETS, Job, ScheduledMatch, due_jobs
from predict.paper.strategy import TimePoint

KO = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
M = ScheduledMatch(key="PL|Arsenal FC|Chelsea FC|x", competition="PL", home="Arsenal FC", away="Chelsea FC", kickoff=KO)


ORDER = list(OFFSETS)


def _before(tp):
    """Every Time Point earlier than `tp`, as done."""
    return {(M.key, t) for t in ORDER[: ORDER.index(tp)]}


def _due(now, done=None, attempts=None, *, upto=TimePoint.T24H):
    done = _before(upto) if done is None else done
    return [(j.time_point, j.late) for j in due_jobs([M], now, done=done, attempts=attempts or {})]


def test_pre_match_time_points_fall_due_at_their_offsets():
    assert _due(KO - timedelta(hours=24)) == [(TimePoint.T24H, False)]
    assert _due(KO - timedelta(hours=3, seconds=-30), upto=TimePoint.T3H) == [(TimePoint.T3H, False)]
    assert _due(KO - timedelta(minutes=55), upto=TimePoint.T60M) == [(TimePoint.T60M, False)]
    assert _due(KO - timedelta(hours=2), upto=TimePoint.T60M) == []


def test_a_time_point_found_after_its_deadline_is_late():
    assert _due(KO - timedelta(minutes=45), upto=TimePoint.T60M) == [(TimePoint.T60M, True)]
    assert _due(KO - timedelta(minutes=45), done=_before(TimePoint.HT)) == []


def test_every_unfinished_earlier_time_point_is_late():
    assert _due(KO - timedelta(minutes=55), done=set()) == [
        (TimePoint.T24H, True),
        (TimePoint.T3H, True),
        (TimePoint.T60M, False),
    ]


def test_in_play_polls_once_then_retries_after_four_minutes():
    first = KO + timedelta(minutes=50)
    ht = TimePoint.HT
    assert _due(first, upto=ht) == [(ht, False)]
    tried = {(M.key, ht): first}
    assert _due(first + timedelta(minutes=2), attempts=tried, upto=ht) == []
    assert _due(first + timedelta(minutes=4), attempts=tried, upto=ht) == [(ht, False)]
    assert _due(first + timedelta(minutes=11), attempts=tried, upto=ht) == [(ht, True)]


def test_in_play_windows_for_60_and_75_minutes():
    assert _due(KO + timedelta(minutes=78), upto=TimePoint.M60) == [(TimePoint.M60, False)]
    assert _due(KO + timedelta(minutes=93), upto=TimePoint.M75) == [(TimePoint.M75, False)]


def test_jobs_are_sorted_by_due_time():
    other = ScheduledMatch(key="b", competition="PL", home="X", away="Y", kickoff=KO - timedelta(minutes=5))
    done = {(k, t) for k in ("b", M.key) for t in (TimePoint.T24H, TimePoint.T3H)}
    jobs = due_jobs([M, other], KO - timedelta(minutes=58), done=done, attempts={})
    assert [j.match.key for j in jobs] == ["b", M.key]
    assert isinstance(jobs[0], Job)
