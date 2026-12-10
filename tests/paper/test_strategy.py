from predict.paper.strategy import grid


def test_grid_ids_are_unique_and_stable():
    first = [s.id for s in grid()]
    assert len(first) == len(set(first))
    assert first == [s.id for s in grid()]


def test_kelly_only_with_rules_that_measure_edge():
    from predict.paper.strategy import Accumulator, Kelly, Steam, Threshold

    for s in grid():
        if isinstance(s.stake_rule, Kelly):
            assert not isinstance(s.selection, Threshold | Steam | Accumulator), s.id


def test_families_only_at_their_time_points():
    from predict.paper.strategy import Agreement, LateOver15, LateUnder, NewsDriven, Steam, TimePoint

    for s in grid():
        if isinstance(s.selection, LateUnder | LateOver15):
            assert s.time_point.in_play, s.id
        if isinstance(s.selection, Steam):
            assert not s.time_point.in_play, s.id
        if isinstance(s.selection, Agreement | NewsDriven):
            assert s.time_point is TimePoint.T60M, s.id


def test_headline_strategies_match_the_spec_table():
    from predict.paper.strategy import HEADLINE

    assert {s.headline: s.id for s in HEADLINE} == {
        "H1": "mr+tg15+tg25|edge0.05|T60M|any|best|kelly0.25|stop",
        "H2": "mr+tg15+tg25|edge0.1|T60M|any|best|flat0.02|stop",
        "H3": "mr|thr0.8|T60M|any|best|flat0.02|stop",
        "H4": "tg15:tg15.over|thr0.9|T60M|any|best|flat0.02|stop",
        "H5": "tg25|edge0.05|T3H|any|best|flat0.02|stop",
        "H6": "mr|draw0.05|T60M|any|best|flat0.01|stop",
        "H7": "mr+tg15+tg25|agree0.03|T60M|any|best|flat0.02|stop",
        "H8": "tg25|lateunder1-0.05|M75|any|best|flat0.02|stop",
        "H9": "mr+tg15+tg25|steam0.08|T60M|any|best|flat0.02|stop",
        "H10": "mr+tg15+tg25|acca3x0.8|T60M|any|best|flat0.01|stop",
    }


def test_all_strategies_has_each_headline_once_and_the_grid():
    from predict.paper.strategy import HEADLINE, all_strategies

    everything = all_strategies()
    ids = [s.id for s in everything]
    assert len(ids) == len(set(ids))
    assert {s.id for s in grid()} <= set(ids)
    by_id = {s.id: s for s in everything}
    assert all(by_id[h.id].headline == h.headline for h in HEADLINE)
