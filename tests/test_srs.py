"""Tests for SM-2 scheduling logic in data.srs."""
from datetime import date
from data.srs import CardState, schedule, AGAIN, HARD, GOOD, EASY, quality_from_credit, make_card_key

D = date(2026, 1, 1)


def test_first_two_intervals():
    s, d = schedule(CardState(), GOOD, D)
    assert s.interval == 1 and s.reps == 1
    s, d = schedule(s, GOOD, D)
    assert s.interval == 6


def test_lapse_resets_and_counts():
    s = CardState(interval=20, ease=2.5, reps=5, lapses=0)
    s, d = schedule(s, AGAIN, D)
    assert s.reps == 0 and s.interval == 1 and s.lapses == 1


def test_ease_floor():
    s = CardState(ease=1.3, reps=3, interval=10)
    s, _ = schedule(s, AGAIN, D)
    assert s.ease == 1.3


def test_hints_cap_rating():
    assert quality_from_credit(1.0, hints=1) == HARD
    assert quality_from_credit(1.0, hints=0) == GOOD
    assert quality_from_credit(0.0) == AGAIN
    assert quality_from_credit(0.5, hints=0) == HARD
    assert quality_from_credit(0.5, hints=1) == HARD


def test_stable_card_key():
    k1 = make_card_key("Physics", "What is force?")
    k2 = make_card_key("Physics", "What is force?")
    assert k1 == k2
    k3 = make_card_key("Physics", "What is force?")
    assert len(k3) == 16
