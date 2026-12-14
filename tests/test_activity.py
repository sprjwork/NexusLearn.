"""Tests for activity chart and streak logic."""
from datetime import date, timedelta
from data.activity import build_series, current_streak
from data.db import ProgressDB


T = date(2026, 12, 14)


def test_series_is_ordered_and_zero_filled():
    s = build_series({'2026-12-14': 3}, {'2026-12-12': 5}, 14, T)
    assert len(s) == 14
    assert s[0]['date'] == date(2026, 12, 1) and s[-1]['date'] == T
    assert s[-1]['cards'] == 3 and s[-3]['questions'] == 5
    assert s[5]['cards'] == 0 and s[5]['questions'] == 0


def test_streak_consecutive():
    assert current_streak({T, T - timedelta(1), T - timedelta(2), T - timedelta(4)}, T) == 3


def test_streak_survives_until_end_of_today():
    assert current_streak({T - timedelta(1), T - timedelta(2)}, T) == 2


def test_streak_broken_after_a_missed_day():
    assert current_streak({T - timedelta(2)}, T) == 0
    assert current_streak(set(), T) == 0


def test_daily_activity_uses_real_rows(tmp_path):
    db = ProgressDB(str(tmp_path / "t.db"))
    db.add_question_results("quiz", 1, [
        {'subject': 'Physics', 'topic': 'K', 'credit': 1.0},
        {'subject': 'Physics', 'topic': 'K', 'credit': 0.0, 'skipped': True},
    ])
    db.record_review('Physics', 'K', 'What is K?', 'answer', 4, source='flashcard')
    today = db.get_daily_activity(14)[-1]
    assert today['questions'] == 1 and today['cards'] == 1
    assert db.get_streak() == 1
