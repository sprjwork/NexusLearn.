"""G10: evidence by item kind (mastery + db) and prerequisite gating."""
from datetime import datetime, timedelta

import pytest

from data.db import ProgressDB
from data.keys import make_topic_id
from data.mastery import ReviewEvent, compute_mastery, item_type_for, refresh_all_mastery
from data.prerequisite_gating import (
    build_prerequisite_map, can_unlock, gate_status, get_locked_topics,
    get_unlocked_topics, missing_prerequisites,
)
from data.vault_reader import SubjectArea, TopicMastery

NOW = datetime(2026, 12, 20, 12, 0)
PHY = "PHY 2048"


def _t(name, level):
    return TopicMastery(name, level, topic_id=make_topic_id(PHY, name))


@pytest.fixture
def subjects():
    phy = SubjectArea(PHY, topics=[
        _t("Vectors", "green"),
        _t("Kinematics", "yellow"),
        _t("Newton's Laws", "white"),
        _t("Free Fall", "white"),
        _t("Work", "white"),
    ], dependencies={
        "Kinematics": {"prerequisites": ["Vectors"], "unlocks": []},
        "Newton's Laws": ["Vectors", "Kinematics"],
        "Free Fall": "Kinematics, None",
        "Work": ["Newton's Laws", "Some Typo Topic"],
    })
    return {PHY: phy}


# --- gating -----------------------------------------------------------------

def test_build_prerequisite_map_shapes():
    m = build_prerequisite_map({"A": ["B"], "C": {"prerequisites": ["D"]}, "E": "F, None"})
    assert m == {"a": ["B"], "c": ["D"], "e": ["F"]}


def test_no_prereqs_and_green_prereqs_unlock(subjects):
    assert can_unlock("Vectors", subjects)
    assert can_unlock("Kinematics", subjects)            # Vectors is green


def test_non_green_prereq_locks(subjects):
    assert not can_unlock("Newton's Laws", subjects)
    assert missing_prerequisites("Newton's Laws", subjects) == ["Kinematics"]
    assert not can_unlock("Free Fall", subjects)


def test_lookup_by_object_and_topic_id(subjects):
    t = subjects[PHY].topics[2]
    assert gate_status(t, subjects).missing == ["Kinematics"]
    assert gate_status(make_topic_id(PHY, "Newton's Laws"), subjects).topic == "Newton's Laws"


def test_unknown_prereq_reported_not_blocking(subjects):
    s = gate_status("Work", subjects)
    assert s.unknown == ["Some Typo Topic"]
    assert s.missing == ["Newton's Laws"]
    subjects[PHY].topics[2].mastery = "green"
    assert can_unlock("Work", subjects)


def test_unlock_follows_mastery_changes(subjects):
    subjects[PHY].topics[1].mastery = "green"
    assert can_unlock("Newton's Laws", subjects) and can_unlock("Free Fall", subjects)


def test_required_levels_override(subjects):
    assert can_unlock("Newton's Laws", subjects, required_levels={"green", "yellow"})


def test_explicit_map_overrides_vault(subjects):
    assert can_unlock("Newton's Laws", subjects, prerequisites={"Newton's Laws": ["Vectors"]})
    assert not can_unlock("Vectors", subjects, prerequisites={"vectors": ["Kinematics"]})


def test_topic_prerequisites_attribute_fallback():
    t = _t("B", "white")
    t.prerequisites = ["A"]
    subjects = {PHY: SubjectArea(PHY, topics=[_t("A", "red"), t])}
    assert missing_prerequisites("B", subjects) == ["A"]


def test_cycles_and_self_reference_do_not_hang(subjects):
    deps = {"Vectors": ["Kinematics", "Vectors"], "Kinematics": ["Vectors"]}
    assert not can_unlock("Vectors", subjects, prerequisites=deps)   # Kinematics yellow
    assert can_unlock("Kinematics", subjects, prerequisites=deps)    # Vectors green


def test_unlocked_and_locked_partition(subjects):
    unlocked = [t.name for t in get_unlocked_topics(PHY, subjects)]
    locked = [t.name for t in get_locked_topics(subjects[PHY], subjects)]
    assert unlocked == ["Vectors", "Kinematics"]
    assert locked == ["Newton's Laws", "Free Fall", "Work"]
    assert get_unlocked_topics("No Such Subject", subjects) == []


# --- evidence by item kind (mastery.py) --------------------------------------

def _events(n, item_type="flashcard", source="flashcard", quality=5):
    return [ReviewEvent(quality, source, NOW - timedelta(days=i), item_type) for i in range(n)]


def test_item_type_fallback_from_source():
    assert item_type_for("exam") == "exam"
    assert item_type_for("quiz") == "quiz_mcq"
    assert item_type_for("quiz", "quiz_frq") == "quiz_frq"
    assert item_type_for("") == "flashcard"


def test_green_requires_application_evidence():
    flash_only = compute_mastery(_events(6), now=NOW)
    assert flash_only.level == "yellow"       # high score, but no exam evidence yet

    with_exam = compute_mastery(_events(5) + _events(1, "exam", "exam"), now=NOW)
    assert with_exam.level == "green"

    relaxed = compute_mastery(_events(6), now=NOW, min_application_evidence=0)
    # dropping the exam minimum still leaves G12's multi-kind requirement
    assert relaxed.level == "yellow"
    mixed = _events(5) + _events(1, "quiz_mcq", "quiz")
    assert compute_mastery(mixed, now=NOW, min_application_evidence=0).level == "green"


def test_green_baseline_not_demoted_for_missing_exam():
    assert compute_mastery(_events(6), baseline="green", now=NOW).level == "green"


def test_item_type_weights_frq_above_mcq():
    # one bad answer of each kind diluting identical good flashcard history
    good = _events(4)
    bad_mcq = compute_mastery(good + [ReviewEvent(2, "quiz", NOW, "quiz_mcq")],
                              now=NOW, min_application_evidence=0)
    bad_frq = compute_mastery(good + [ReviewEvent(2, "quiz", NOW, "quiz_frq")],
                              now=NOW, min_application_evidence=0)
    assert bad_frq.score < bad_mcq.score


def test_dict_events_without_item_type_still_work():
    events = [{"quality": 5, "source": "exam", "when": NOW - timedelta(days=i)} for i in range(4)]
    events.append({"quality": 5, "source": "quiz", "when": NOW})
    assert compute_mastery(events, now=NOW).level == "green"


def test_refresh_all_mastery_passes_min_application_evidence(subjects):
    from data.mastery import ReviewEvent
    subj = {PHY: SubjectArea(PHY, topics=[_t("Vectors", "white")])}
    refresh_all_mastery(subj, lambda s, t: _events(6), now=NOW)
    assert subj[PHY].topics[0].mastery == "yellow"
    # min_application_evidence=0 alone doesn't bypass multi-kind gating
    refresh_all_mastery(subj, lambda s, t: _events(6), now=NOW, min_application_evidence=0)
    assert subj[PHY].topics[0].mastery == "yellow"
    # need at least 2 evidence kinds
    events = list(_events(6)) + [ReviewEvent(quality=5, source="quiz", when=NOW,
                                            item_type="quiz_mcq")]
    refresh_all_mastery(subj, lambda s, t: events, now=NOW, min_application_evidence=0)
    assert subj[PHY].topics[0].mastery == "green"


# --- evidence by item kind (db.py) -------------------------------------------

def test_db_stores_and_returns_item_type(tmp_path):
    db = ProgressDB(str(tmp_path / "t.db"))
    db.record_review(PHY, "Vectors", "Q1?", "A", 4, source="flashcard")
    db.record_review(PHY, "Vectors", "Q2?", "A", 4, source="quiz")                 # legacy-style
    db.record_review(PHY, "Vectors", "Q3?", "A", 4, source="quiz", item_type="quiz_frq")
    db.record_review(PHY, "Vectors", "Q4?", "A", 4, source="exam")

    kinds = [e["item_type"] for e in db.get_review_events(PHY, "Vectors")]
    assert kinds == ["flashcard", "quiz_mcq", "quiz_frq", "exam"]
    assert db.get_evidence_by_item_type(PHY, "Vectors") == {
        "flashcard": 1, "quiz_mcq": 1, "quiz_frq": 1, "exam": 1}

    with pytest.raises(ValueError):
        db.record_review(PHY, "Vectors", "Q5?", "A", 4, item_type="essay")


def test_db_migration_adds_item_type_to_old_reviews_table(tmp_path):
    import sqlite3
    path = str(tmp_path / "old.db")
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE reviews (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                     "card_key TEXT NOT NULL, source TEXT NOT NULL, quality INTEGER NOT NULL, "
                     "prev_interval REAL, prev_ease REAL, prev_reps INTEGER, prev_lapses INTEGER, "
                     "prev_next_review TEXT, reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        conn.execute("INSERT INTO reviews (card_key, source, quality) VALUES ('k', 'exam', 4)")
    db = ProgressDB(path)
    ProgressDB(path)  # idempotent
    with db.transaction() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(reviews)")}
        assert "item_type" in cols
        assert conn.execute("SELECT item_type FROM reviews").fetchone()[0] is None
