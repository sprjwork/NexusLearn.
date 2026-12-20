"""G8: per-student misconception frequency, risk and prediction (+ db queries)."""
from datetime import datetime, timedelta

import pytest

from data.db import ProgressDB
from data.grading import grade_answer
from data.student_model import StudentMisconceptionProfile

NOW = datetime(2026, 12, 20, 12, 0)
PHY = "PHY 2048"


@pytest.fixture
def db(tmp_path):
    return ProgressDB(str(tmp_path / "t.db"))


@pytest.fixture
def model(db):
    return StudentMisconceptionProfile(db, now=NOW)


def test_record_and_frequency(model):
    model.record_misconception("s1", PHY, "Circuits", "current-used-up", "q1", when=NOW)
    model.record_misconception("s1", PHY, "Circuits", "current-used-up", "q2", when=NOW)
    model.record_misconception("s1", PHY, "Capacitors", "capacitor-passes-dc", when=NOW)
    model.record_misconception("s2", PHY, "Circuits", "current-used-up", when=NOW)

    assert model.get_misconception_frequency("s1", PHY) == {
        "current-used-up": 2, "capacitor-passes-dc": 1}
    assert model.get_misconception_frequency("s1", PHY, "Circuits") == {"current-used-up": 2}
    assert model.get_misconception_frequency("s2") == {"current-used-up": 1}
    assert model.get_misconception_frequency("nobody") == {}


def test_rejects_non_kebab_id(model):
    with pytest.raises(ValueError):
        model.record_misconception("s1", PHY, "Circuits", "Current Used Up")


def test_risk_grows_with_hits_and_decays_with_age(model):
    assert model.get_misconception_risk("s1", PHY, "Circuits") == {}
    model.record_misconception("s1", PHY, "Circuits", "current-used-up", when=NOW)
    assert model.get_misconception_risk("s1", PHY, "Circuits") == {"current-used-up": 0.5}
    model.record_misconception("s1", PHY, "Circuits", "current-used-up", when=NOW)
    assert model.get_misconception_risk("s1", PHY, "Circuits")["current-used-up"] == 0.75

    model.record_misconception("s1", PHY, "Forces", "force-needed-for-motion",
                               when=NOW - timedelta(days=120))
    old = model.get_misconception_risk("s1", PHY, "Forces")["force-needed-for-motion"]
    assert 0 < old < 0.05


def test_record_grade_logs_detected_misconceptions(model, db):
    g = grade_answer("The current gets used up by the bulb",
                     "Current is the same everywhere in a series loop", item_type="exam")
    assert model.record_grade("s1", PHY, "Circuits", g, {"question": "q"}, when=NOW) \
        == ["current-used-up"]
    ev = db.get_misconception_events("s1", PHY, "Circuits")
    assert len(ev) == 1 and ev[0]["item_type"] == "exam"
    assert '"question"' in ev[0]["context"]


def test_predict_carries_prerequisite_misconceptions(model):
    # struggled with current on the prerequisite topic
    model.record_misconception("s1", PHY, "Ohm's Law", "current-used-up", when=NOW)
    model.record_misconception("s1", PHY, "Ohm's Law", "current-used-up", when=NOW)

    preds = model.predict_next_misconception(
        "s1", PHY, "Ohm's Law", ["DC Circuits", "Capacitors", "Kinematics"])
    by = {(p["topic"], p["misconception_id"]): p for p in preds}

    same = by[("DC Circuits", "current-used-up")]
    assert same["reason"] == "carried-from-prerequisite"
    assert same["risk"] == pytest.approx(0.8 * 0.75)

    related = by[("DC Circuits", "battery-constant-current")]
    assert related["reason"] == "related-to-prerequisite"
    assert related["risk"] == pytest.approx(0.5 * 0.75)

    assert not any(p["topic"] == "Kinematics" for p in preds)   # unrelated topic
    assert preds == sorted(preds, key=lambda p: -p["risk"])


def test_predict_prefers_direct_evidence(model):
    model.record_misconception("s1", PHY, "Capacitors", "capacitor-passes-dc", when=NOW)
    model.record_misconception("s1", PHY, "Capacitors", "capacitor-passes-dc", when=NOW)
    preds = model.predict_next_misconception("s1", PHY, "Ohm's Law", ["Capacitors"])
    assert preds[0] == {"misconception_id": "capacitor-passes-dc", "topic": "Capacitors",
                        "risk": 0.75, "reason": "seen-on-topic"}


def test_predict_empty_for_new_student(model):
    assert model.predict_next_misconception("new", PHY, "Ohm's Law", ["DC Circuits"]) == []


# --- db queries -------------------------------------------------------------

def test_get_mastery_by_misconception(db):
    db.record_review(PHY, "Circuits", "Q1?", "A", 2, source="quiz", item_type="quiz_frq")
    db.record_review(PHY, "Circuits", "Q2?", "A", 4, source="flashcard")
    db.record_misconception(PHY, "Circuits", "current-used-up", student_id="s1")
    db.record_misconception(PHY, "Circuits", "current-used-up", student_id="s1")
    db.record_misconception(PHY, "Forces", "confuses-force-and-mass", student_id="s1")

    rows = db.get_mastery_by_misconception("s1")
    assert [r["misconception_id"] for r in rows] == ["current-used-up", "confuses-force-and-mass"]
    top = rows[0]
    assert top["count"] == 2
    assert top["topics"] == ["phy__circuits"]
    assert top["review_count"] == 2 and top["avg_quality"] == 3.0
    assert rows[1]["review_count"] == 0 and rows[1]["avg_quality"] is None
    assert db.get_misconception_counts("s1", PHY, "Circuits") == {"current-used-up": 2}
    assert db.get_mastery_by_misconception("someone-else") == []
