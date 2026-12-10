from predict.paper.settle import FINISHED, VOID, accumulator, outcome, payout
from predict.paper.strategy import MATCH_RESULT, TOTAL_1_5, TOTAL_2_5


def test_home_wins_when_the_full_time_score_has_home_ahead():
    assert outcome((MATCH_RESULT, "home"), "FT", 2, 0) == "won"
    assert outcome((MATCH_RESULT, "home"), "FT", 3, 1) == "won"


def test_home_loses_a_draw_or_an_away_win():
    assert outcome((MATCH_RESULT, "home"), "FT", 1, 1) == "lost"
    assert outcome((MATCH_RESULT, "home"), "FT", 0, 0) == "lost"
    assert outcome((MATCH_RESULT, "home"), "FT", 0, 2) == "lost"


def test_draw_wins_only_when_the_ninety_minute_score_is_level():
    assert outcome((MATCH_RESULT, "draw"), "FT", 1, 1) == "won"
    assert outcome((MATCH_RESULT, "draw"), "FT", 0, 0) == "won"
    assert outcome((MATCH_RESULT, "draw"), "FT", 2, 0) == "lost"
    assert outcome((MATCH_RESULT, "draw"), "FT", 0, 3) == "lost"


def test_away_wins_only_when_the_away_side_leads_at_ninety_minutes():
    assert outcome((MATCH_RESULT, "away"), "FT", 0, 2) == "won"
    assert outcome((MATCH_RESULT, "away"), "FT", 1, 3) == "won"
    assert outcome((MATCH_RESULT, "away"), "FT", 1, 1) == "lost"
    assert outcome((MATCH_RESULT, "away"), "FT", 2, 0) == "lost"


def test_total_goals_settle_on_the_ninety_minute_sum():
    # 0 and 1 goals: under both lines
    assert outcome((TOTAL_1_5, "under"), "FT", 0, 0) == "won"
    assert outcome((TOTAL_1_5, "over"), "FT", 0, 0) == "lost"
    assert outcome((TOTAL_2_5, "under"), "FT", 0, 0) == "won"
    assert outcome((TOTAL_2_5, "over"), "FT", 0, 0) == "lost"
    assert outcome((TOTAL_1_5, "under"), "FT", 1, 0) == "won"
    assert outcome((TOTAL_1_5, "over"), "FT", 0, 1) == "lost"
    assert outcome((TOTAL_2_5, "under"), "FT", 1, 0) == "won"
    assert outcome((TOTAL_2_5, "over"), "FT", 0, 1) == "lost"
    # 2 goals: over 1.5, under 2.5
    assert outcome((TOTAL_1_5, "over"), "FT", 1, 1) == "won"
    assert outcome((TOTAL_1_5, "under"), "FT", 2, 0) == "lost"
    assert outcome((TOTAL_2_5, "under"), "FT", 1, 1) == "won"
    assert outcome((TOTAL_2_5, "over"), "FT", 0, 2) == "lost"
    # 3 and 4 goals: over both lines
    assert outcome((TOTAL_1_5, "over"), "FT", 2, 1) == "won"
    assert outcome((TOTAL_1_5, "under"), "FT", 0, 3) == "lost"
    assert outcome((TOTAL_2_5, "over"), "FT", 2, 1) == "won"
    assert outcome((TOTAL_2_5, "under"), "FT", 3, 0) == "lost"
    assert outcome((TOTAL_2_5, "over"), "FT", 3, 1) == "won"
    assert outcome((TOTAL_1_5, "over"), "FT", 1, 3) == "won"


def test_postponed_cancelled_abandoned_awarded_and_walkover_are_void():
    for status in ("PST", "CANC", "ABD", "AWD", "WO"):
        assert outcome((MATCH_RESULT, "home"), status, 2, 0) == "void"
        assert outcome((TOTAL_2_5, "over"), status, 0, 0) == "void"
        assert outcome((TOTAL_1_5, "under"), status, None, None) == "void"


def test_a_match_still_in_progress_is_not_settled():
    for status in ("NS", "1H", "HT", "2H", "ET", "P", "SUSP", "INT", "TBD", "LIVE"):
        assert outcome((MATCH_RESULT, "home"), status, 2, 0) is None
        assert outcome((TOTAL_1_5, "over"), status, 3, 1) is None
        assert outcome((MATCH_RESULT, "draw"), status, None, None) is None


def test_a_finished_match_without_a_ninety_minute_score_is_not_settled():
    assert outcome((MATCH_RESULT, "home"), "FT", None, None) is None
    assert outcome((TOTAL_1_5, "over"), "AET", None, 1) is None
    assert outcome((TOTAL_2_5, "under"), "PEN", 0, None) is None


def test_finished_and_void_statuses_are_the_fixture_codes_settlement_uses():
    assert FINISHED == frozenset({"FT", "AET", "PEN"})
    assert VOID == frozenset({"PST", "CANC", "ABD", "AWD", "WO"})


def test_extra_time_settles_on_the_ninety_minute_score():
    # 1-1 after 90'. Anything scored after that is not in the score we settle on.
    assert outcome((MATCH_RESULT, "draw"), "AET", 1, 1) == "won"
    assert outcome((MATCH_RESULT, "home"), "AET", 1, 1) == "lost"
    assert outcome((MATCH_RESULT, "away"), "AET", 0, 0) == "lost"
    assert outcome((TOTAL_1_5, "over"), "AET", 1, 1) == "won"
    assert outcome((TOTAL_1_5, "under"), "AET", 1, 0) == "won"
    assert outcome((TOTAL_2_5, "under"), "AET", 1, 1) == "won"
    assert outcome((TOTAL_2_5, "over"), "AET", 2, 1) == "won"


def test_a_penalty_shootout_settles_on_the_ninety_minute_score():
    # 0-0 after 90'. The shootout does not turn this into a home or away win, or into goals.
    assert outcome((MATCH_RESULT, "draw"), "PEN", 0, 0) == "won"
    assert outcome((MATCH_RESULT, "home"), "PEN", 0, 0) == "lost"
    assert outcome((MATCH_RESULT, "away"), "PEN", 1, 1) == "lost"
    assert outcome((TOTAL_2_5, "over"), "PEN", 1, 1) == "lost"
    assert outcome((TOTAL_2_5, "under"), "PEN", 2, 0) == "won"
    assert outcome((TOTAL_1_5, "over"), "PEN", 2, 0) == "won"


def test_a_winning_payout_rounds_half_up_to_the_rupee():
    assert payout(100, 2.0, "won") == 200
    assert payout(10, 1.25, "won") == 13  # 12.5
    assert payout(3, 1.5, "won") == 5  # 4.5
    assert payout(7, 1.25, "won") == 9  # 8.75
    assert payout(5, 1.5, "won") == 8  # 7.5


def test_a_void_returns_the_stake_and_a_loss_returns_nothing():
    assert payout(100, 2.5, "void") == 100
    assert payout(50, 1.25, "void") == 50
    assert payout(100, 2.5, "lost") == 0
    assert payout(1, 8.5, "lost") == 0


def test_a_void_leg_drops_out_of_an_accumulator():
    assert accumulator([(1.5, "won"), (2.0, "void"), (2.5, "won")]) == ("won", 3.75)


def test_an_accumulator_of_only_void_legs_is_void_at_even_money():
    assert accumulator([(1.8, "void"), (2.4, "void")]) == ("void", 1.0)
    assert accumulator([(3.0, "void")]) == ("void", 1.0)


def test_a_lost_leg_settles_the_accumulator_while_another_leg_is_pending():
    assert accumulator([(2.0, "lost"), (1.5, None)]) == ("lost", 3.0)
    assert accumulator([(2.0, "lost"), (1.5, None), (4.0, "void")]) == ("lost", 12.0)


def test_an_accumulator_stays_open_until_every_leg_is_settled():
    assert accumulator([(2.0, None), (1.5, "won"), (4.0, "void")]) == (None, 12.0)
    assert accumulator([(2.0, None), (1.5, "won")]) == (None, 3.0)
