from predict.paper.select import Quote, select
from predict.paper.strategy import (
    MARKETS,
    TOTAL_2_5,
    EdgeMin,
    FlatPct,
    Strategy,
    TimePoint,
)

MR_H, MR_D, MR_A = ("match_result", "home"), ("match_result", "draw"), ("match_result", "away")
O15, U15 = ("total_goals_1_5", "over"), ("total_goals_1_5", "under")
O25, U25 = ("total_goals_2_5", "over"), ("total_goals_2_5", "under")

PROBS = {MR_H: 0.50, MR_D: 0.25, MR_A: 0.25, O15: 0.80, U15: 0.20, O25: 0.55, U25: 0.45}
PRICES = {MR_H: 2.20, MR_D: 3.40, MR_A: 3.60, O15: 1.30, U15: 3.50, O25: 1.80, U25: 2.05}


def _strategy(selection, markets=MARKETS, *, band=None, limit="best", tp=TimePoint.T60M, answers=None) -> Strategy:
    return Strategy(markets, selection, tp, band, limit, FlatPct(0.02), "stop", answers=answers)


def test_edge_rule_keeps_the_best_edge_per_market():
    # edges: H 0.10, D -0.15, A -0.10, O1.5 0.04, U1.5 -0.30, O2.5 -0.01, U2.5 -0.0775
    chosen = select(_strategy(EdgeMin(0.03)), Quote(probs=PROBS, prices=PRICES))
    assert [(c.answer, round(c.edge, 4)) for c in chosen] == [(MR_H, 0.10), (O15, 0.04)]


def _answers(strategy, quote):
    return [c.answer for c in select(strategy, quote)]


Q = Quote(probs=PROBS, prices=PRICES)


def test_odds_band_includes_low_end_excludes_high_end():
    from predict.paper.strategy import Threshold

    assert _answers(_strategy(Threshold(0.5), band=(1.2, 1.5)), Q) == [O15]
    assert _answers(_strategy(Threshold(0.5), band=(1.3, 1.8)), Q) == [O15]


def test_bet_limit_all_backs_every_qualifying_answer():
    mr = ("match_result",)
    assert _answers(_strategy(EdgeMin(-0.12), mr, limit="all"), Q) == [MR_H, MR_A]
    assert _answers(_strategy(EdgeMin(-0.12), mr, limit="best"), Q) == [MR_H]


def test_threshold_ranks_by_probability():
    from predict.paper.strategy import Threshold

    assert _answers(_strategy(Threshold(0.5), limit="best"), Q) == [MR_H, O15, O25]


def test_answer_without_a_price_is_skipped():
    prices = {k: v for k, v in PRICES.items() if k != MR_H} | {MR_A: None}
    assert _answers(_strategy(EdgeMin(0.03)), Quote(probs=PROBS, prices=prices)) == [O15]


def test_answers_filter_limits_to_named_answers():
    from predict.paper.strategy import TOTAL_1_5, Threshold

    s = _strategy(Threshold(0.1), (TOTAL_1_5,), limit="all", answers=((TOTAL_1_5, "over"),))
    assert _answers(s, Q) == [O15]


def test_red_card_in_play_backs_nothing():
    from predict.paper.select import InPlayState

    q = Quote(probs=PROBS, prices=PRICES, in_play=InPlayState(60, 0, 0, red_card=True))
    assert _answers(_strategy(EdgeMin(0.0), tp=TimePoint.M60), q) == []


def test_agreement_needs_our_pick_and_second_opinion_pick_to_match():
    from predict.paper.strategy import Agreement

    q = Quote(probs=PROBS, prices=PRICES, second_opinion_picks={"match_result": "home", "total_goals_1_5": "under"})
    assert _answers(_strategy(Agreement(0.03)), q) == [MR_H]


def test_news_driven_needs_a_big_enough_nudge():
    from predict.paper.strategy import NewsDriven

    small = Quote(probs=PROBS, prices=PRICES, nudge=(1.05, 0.95))
    big = Quote(probs=PROBS, prices=PRICES, nudge=(1.12, 1.0))
    assert _answers(_strategy(NewsDriven(0.10, 0.0)), small) == []
    assert _answers(_strategy(NewsDriven(0.10, 0.0)), big) == [MR_H, O15]


def test_draw_specialist_compares_with_the_bookmakers_implied_draw():
    from predict.paper.strategy import DrawSpecialist

    mr = ("match_result",)
    # implied Draw from 2.20 / 3.40 / 3.60 = 0.2865
    assert _answers(_strategy(DrawSpecialist(0.05), mr), Q) == []
    likely_draw = Quote(probs=PROBS | {MR_D: 0.35}, prices=PRICES)
    [choice] = select(_strategy(DrawSpecialist(0.05), mr), likely_draw)
    assert choice.answer == MR_D and round(choice.edge, 2) == 0.19


def test_late_under_needs_few_goals_so_far():
    from predict.paper.select import InPlayState
    from predict.paper.strategy import LateUnder

    s = _strategy(LateUnder(1, 0.05), (TOTAL_2_5,), tp=TimePoint.M75)
    probs = PROBS | {U25: 0.85}
    prices = PRICES | {U25: 1.30}  # edge 0.105
    assert _answers(s, Quote(probs, prices, in_play=InPlayState(75, 0, 1))) == [U25]
    assert _answers(s, Quote(probs, prices, in_play=InPlayState(75, 1, 1))) == []


def test_late_over_1_5_only_at_one_nil():
    from predict.paper.select import InPlayState
    from predict.paper.strategy import TOTAL_1_5, LateOver15

    s = _strategy(LateOver15(0.0), (TOTAL_1_5,), tp=TimePoint.M60)
    probs, prices = PROBS | {O15: 0.6}, PRICES | {O15: 1.9}
    assert _answers(s, Quote(probs, prices, in_play=InPlayState(60, 1, 0))) == [O15]
    assert _answers(s, Quote(probs, prices, in_play=InPlayState(60, 1, 1))) == []


def test_steam_follows_a_big_enough_pinnacle_drop():
    from predict.paper.strategy import Steam

    moved = Quote(probs={}, prices=PRICES, pinnacle_t24={O25: 2.00}, pinnacle_now={O25: 1.80})
    barely = Quote(probs={}, prices=PRICES, pinnacle_t24={O25: 2.00}, pinnacle_now={O25: 1.86})
    assert _answers(_strategy(Steam(0.08)), moved) == [O25]
    assert _answers(_strategy(Steam(0.08)), barely) == []
