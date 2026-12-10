from predict.paper.stake import is_bust, stake
from predict.paper.strategy import BankrollPct, FlatInr, FlatPct, Kelly


def test_flat_inr_stakes_that_many_rupees():
    assert stake(FlatInr(100), free_bankroll=10_000, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 100


def test_stake_rounds_half_up_to_the_nearest_ten_rupees():
    # 14 is nearer 10; 15 and 25 are exact halves and go up.
    assert stake(FlatInr(14), free_bankroll=10_000, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 10
    assert stake(FlatInr(15), free_bankroll=10_000, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 20
    assert stake(FlatInr(25), free_bankroll=10_000, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 30


def test_stake_under_ten_rupees_is_not_placed():
    # 4 rounds to 0, which is below the ₹10 minimum. 5 is a half and rounds up to 10.
    assert stake(FlatInr(4), free_bankroll=10_000, start=10_000, price=2.0, prob=0.5, bust_rule="stop") is None
    assert stake(FlatInr(5), free_bankroll=10_000, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 10


def test_flat_pct_is_a_share_of_the_starting_bankroll():
    # 2% of the ₹10,000 start is ₹200, even though only ₹5,000 is free.
    assert stake(FlatPct(0.02), free_bankroll=5_000, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 200
    # 1% of ₹1,400 is ₹14, which rounds to ₹10.
    assert stake(FlatPct(0.01), free_bankroll=10_000, start=1_400, price=2.0, prob=0.5, bust_rule="stop") == 10


def test_bankroll_pct_is_a_share_of_the_free_bankroll():
    # 2% of ₹7,500 free is ₹150, not 2% of the ₹10,000 start.
    assert stake(BankrollPct(0.02), free_bankroll=7_500, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 150
    # 2% of ₹700 is ₹14, which rounds to ₹10.
    assert stake(BankrollPct(0.02), free_bankroll=700, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 10
    # Stop uses the free Bankroll itself: 20% of ₹50 is ₹10, not 20% of the ₹100 floor.
    assert stake(BankrollPct(0.2), free_bankroll=50, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 10


def test_kelly_stakes_a_fraction_of_full_kelly():
    # Edge = 0.6×2 − 1 = 0.2. Full Kelly = 0.2/(2−1) = 0.2. A quarter of ₹10,000 free is ₹500.
    assert stake(Kelly(0.25), free_bankroll=10_000, start=20_000, price=2.0, prob=0.6, bust_rule="stop") == 500
    # Edge = 0.55×2.1 − 1 = 0.155. 0.25 × 0.155 / 1.1 × 10,000 = 352.27…, which rounds to ₹350.
    assert stake(Kelly(0.25), free_bankroll=10_000, start=10_000, price=2.1, prob=0.55, bust_rule="stop") == 350


def test_kelly_passes_when_the_edge_is_not_positive():
    # 0.4×2 − 1 = −0.2
    assert stake(Kelly(0.25), free_bankroll=10_000, start=10_000, price=2.0, prob=0.4, bust_rule="stop") is None
    # 0.5×2 − 1 = 0
    assert stake(Kelly(0.25), free_bankroll=10_000, start=10_000, price=2.0, prob=0.5, bust_rule="stop") is None


def test_stop_passes_when_the_free_bankroll_cannot_cover_the_stake():
    assert stake(FlatInr(100), free_bankroll=90, start=10_000, price=2.0, prob=0.5, bust_rule="stop") is None
    assert stake(FlatInr(100), free_bankroll=100, start=10_000, price=2.0, prob=0.5, bust_rule="stop") == 100
    assert stake(FlatInr(100), free_bankroll=0, start=10_000, price=2.0, prob=0.5, bust_rule="stop") is None
    assert stake(FlatInr(100), free_bankroll=-50, start=10_000, price=2.0, prob=0.5, bust_rule="stop") is None
    # ₹15 rounds to ₹20, which ₹15 free cannot cover.
    assert stake(FlatInr(15), free_bankroll=15, start=10_000, price=2.0, prob=0.5, bust_rule="stop") is None


def test_negative_bust_still_places_a_flat_stake_with_nothing_left():
    assert stake(FlatInr(100), free_bankroll=0, start=10_000, price=2.0, prob=0.5, bust_rule="negative") == 100
    assert stake(FlatInr(500), free_bankroll=-200, start=10_000, price=2.0, prob=0.5, bust_rule="negative") == 500
    # 2% of the ₹10,000 start is ₹200.
    assert stake(FlatPct(0.02), free_bankroll=-500, start=10_000, price=2.0, prob=0.5, bust_rule="negative") == 200
    # ₹15 rounds up to ₹20, and a negative account places it anyway.
    assert stake(FlatInr(15), free_bankroll=15, start=10_000, price=2.0, prob=0.5, bust_rule="negative") == 20


def test_negative_bust_sizes_a_share_of_bankroll_from_at_least_one_percent_of_the_start():
    # Free ₹-1,000; 1% of ₹10,000 is ₹100, so the base is ₹100. 20% of ₹100 is ₹20.
    assert stake(BankrollPct(0.2), free_bankroll=-1_000, start=10_000, price=2.0, prob=0.5, bust_rule="negative") == 20
    # Free ₹0 uses that same ₹100 floor.
    assert stake(BankrollPct(0.2), free_bankroll=0, start=10_000, price=2.0, prob=0.5, bust_rule="negative") == 20
    # Free ₹50 is below the floor, so the stake is 20% of ₹100, not 20% of ₹50.
    assert stake(BankrollPct(0.2), free_bankroll=50, start=10_000, price=2.0, prob=0.5, bust_rule="negative") == 20
    # Free ₹8,000 is above the floor, so 2% of ₹8,000 is ₹160.
    assert stake(BankrollPct(0.02), free_bankroll=8_000, start=10_000, price=2.0, prob=0.5, bust_rule="negative") == 160
    # Kelly base = max(−5,000, 1% of ₹100,000) = ₹1,000.
    # 0.25 × (0.6×2 − 1) / (2 − 1) × 1,000 = ₹50.
    assert stake(Kelly(0.25), free_bankroll=-5_000, start=100_000, price=2.0, prob=0.6, bust_rule="negative") == 50
    # 2% of the ₹100 floor is ₹2, below ₹10, so there is still no bet.
    assert (
        stake(BankrollPct(0.02), free_bankroll=-1_000, start=10_000, price=2.0, prob=0.5, bust_rule="negative") is None
    )


def test_is_bust_when_less_than_ten_rupees_are_free_and_nothing_is_open():
    assert is_bust(9, 0) is True
    assert is_bust(0, 0) is True
    assert is_bust(-20, 0) is True
    assert is_bust(10, 0) is False
    assert is_bust(9, 1) is False
    assert is_bust(10_000, 0) is False
