"""G11: prerequisite-ordered interleaved queue + lapse propagation."""
from datetime import datetime

import pytest

from data.db import ProgressDB
from data.keys import make_topic_id
from data.prerequisite_queue import (
    build_queue, count_locked_due, find_prerequisites, get_prerequisite_ordered_queue,
    is_lapse, is_topic_unlocked, next_lesson_topic, prerequisite_depth, propagate_lapse,
    subjects_of,
)
from data.srs import AGAIN, GOOD, HARD
from data.vault_reader import SubjectArea, TeachingData, TopicMastery

PHY = "PHY 2048"
FUTURE = "2099-01-01 00:00"
PAST = "2000-01-01 00:00"


def _t(name, level, prereqs=()):
    return TopicMastery(name, level, topic_id=make_topic_id(PHY, name),
                        prerequisites=list(prereqs))


@pytest.fixture
def vault():
    # Vectors(green) -> Kinematics(green) -> Newton(red) -> Work(white)
    #                \-> Units(yellow, root)          Energy needs Work + Units
    return TeachingData(subjects={PHY: SubjectArea(PHY, topics=[
        _t("Vectors", "green"),
        _t("Units", "yellow"),
        _t("Kinematics", "green", ["Vectors"]),
        _t("Newton's Laws", "red", ["Kinematics", "Vectors"]),
        _t("Work", "white", ["Newton's Laws"]),
        _t("Energy", "white", ["Work", "Units"]),
    ])})


@pytest.fixture
def db(tmp_path):
    return ProgressDB(str(tmp_path / "q.db"))


def _card(db, topic, q, next_review=PAST, subject=PHY, ease=2.5):
    cid = db.add_flashcard(topic, subject, question=q, answer="a")
    with db.transaction() as conn:
        conn.execute("UPDATE flashcards SET next_review=?, ease_factor=? WHERE id=?",
                     (next_review, ease, cid))
    return cid


def _next_review(db, cid):
    with db.transaction() as conn:
        return conn.execute("SELECT next_review FROM flashcards WHERE id=?", (cid,)).fetchone()[0]


# --- depth / gating helpers ---------------------------------------------------

def test_subjects_of_accepts_teachingdata_dict_and_reader(vault):
    class FakeReader:
        def parse_all(self):
            return vault
    assert subjects_of(vault) is vault.subjects
    assert subjects_of(vault.subjects) is vault.subjects
    assert subjects_of(FakeReader()) is vault.subjects
    assert subjects_of(None) == {}


def test_prerequisite_depth(vault):
    s = vault.subjects
    assert prerequisite_depth("Vectors", s) == 0
    assert prerequisite_depth("Kinematics", s) == 1
    assert prerequisite_depth("Newton's Laws", s) == 2       # longest chain wins
    assert prerequisite_depth("Energy", s) == 4
    assert prerequisite_depth("Not A Topic", s) == 0


def test_depth_survives_cycles():
    a, b = _t("A", "white", ["B"]), _t("B", "white", ["A"])
    s = {PHY: SubjectArea(PHY, topics=[a, b])}
    # the back-edge is cut, so A -> B -> (A cut) gives a finite depth
    assert prerequisite_depth("A", s) <= 2


def test_is_topic_unlocked(vault):
    assert is_topic_unlocked(PHY, "Newton's Laws", vault)      # prereqs green
    assert not is_topic_unlocked(PHY, "Work", vault)           # Newton is red
    assert is_topic_unlocked("All", "Unknown Topic", vault)    # unknown never blocks


# --- queue ----------------------------------------------------------------------

def test_queue_filters_locked_topics(db, vault):
    _card(db, "Newton's Laws", "n1")
    _card(db, "Work", "w1")
    _card(db, "Energy", "e1")
    topics = [c["topic"] for c in get_prerequisite_ordered_queue(PHY, db, vault)]
    assert topics == ["Newton's Laws"]
    assert count_locked_due(PHY, db, vault) == 2

    locked = {c["topic"]: c for c in build_queue(PHY, db, vault, include_locked=True)}
    assert locked["Work"]["locked"] and locked["Work"]["missing_prereqs"] == ["Newton's Laws"]


def test_queue_orders_prereqs_first_then_weakest(db, vault):
    _card(db, "Newton's Laws", "n1")
    _card(db, "Kinematics", "k1")
    _card(db, "Vectors", "v1")
    _card(db, "Units", "u1")
    q = get_prerequisite_ordered_queue(PHY, db, vault)
    # depth 0: Units (yellow) before Vectors (green); then depth 1, then depth 2
    assert [c["topic"] for c in q] == ["Units", "Vectors", "Kinematics", "Newton's Laws"]
    assert [c["depth"] for c in q] == [0, 0, 1, 2]


def test_queue_interleaves_topics_within_depth(db, vault):
    for i in range(3):
        _card(db, "Units", f"u{i}", next_review=f"2000-01-0{i + 1} 00:00")
        _card(db, "Vectors", f"v{i}", next_review=f"2000-01-0{i + 1} 00:00")
    q = get_prerequisite_ordered_queue(PHY, db, vault)
    assert [c["topic"] for c in q] == ["Units", "Vectors"] * 3
    assert [c["question"] for c in q[:2]] == ["u0", "v0"]       # most overdue first

    blocked = get_prerequisite_ordered_queue(PHY, db, vault, interleave=False)
    assert [c["topic"] for c in blocked] == ["Units"] * 3 + ["Vectors"] * 3


def test_queue_limit_and_not_due_excluded(db, vault):
    for i in range(5):
        _card(db, "Vectors", f"v{i}")
    _card(db, "Units", "later", next_review=FUTURE)
    assert len(get_prerequisite_ordered_queue(PHY, db, vault, limit=3)) == 3
    assert len(get_prerequisite_ordered_queue(PHY, db, vault, limit=None)) == 5


def test_queue_all_subjects_and_unknown_topics(db, vault):
    _card(db, "Mystery Topic", "m1", subject="CHM 1045")
    _card(db, "Work", "w1")
    q = get_prerequisite_ordered_queue("All", db, vault)
    assert [c["topic"] for c in q] == ["Mystery Topic"]
    assert q[0]["depth"] == 0 and not q[0]["locked"]
    assert get_prerequisite_ordered_queue(PHY, db, vault) == []


def test_queue_follows_mastery_changes(db, vault):
    _card(db, "Work", "w1")
    assert get_prerequisite_ordered_queue(PHY, db, vault) == []
    vault.subjects[PHY].topics[3].mastery = "green"             # Newton's Laws mastered
    assert [c["topic"] for c in get_prerequisite_ordered_queue(PHY, db, vault)] == ["Work"]


# --- lapse propagation ------------------------------------------------------------

def test_is_lapse():
    assert is_lapse(AGAIN, prev_reps=3)                  # forgot a learned card
    assert not is_lapse(AGAIN, prev_reps=0, lapses=1)    # first miss on a new card
    assert is_lapse(AGAIN, prev_reps=0, lapses=2)        # repeated failure
    assert not is_lapse(HARD, prev_reps=3)
    assert not is_lapse(GOOD, prev_reps=3, lapses=5)


def test_find_prerequisites_bfs_and_depth_limit(vault):
    got = [(t.name, lvl) for _, t, lvl in find_prerequisites(PHY, "Energy", vault)]
    assert got == [("Work", 1), ("Units", 1), ("Newton's Laws", 2)]
    deep = [t.name for _, t, _ in find_prerequisites(PHY, "Energy", vault, propagate_depth=4)]
    assert deep == ["Work", "Units", "Newton's Laws", "Kinematics", "Vectors"]   # each once
    assert find_prerequisites(PHY, "Vectors", vault) == []
    assert find_prerequisites(PHY, "Energy", vault, propagate_depth=0) == []
    assert find_prerequisites(PHY, "No Such Topic", vault) == []


def test_propagate_lapse_pulls_weakest_prereq_card_forward(db, vault):
    now = datetime(2026, 12, 20, 9, 30)
    strong = _card(db, "Kinematics", "k-strong", FUTURE, ease=2.8)
    weak = _card(db, "Kinematics", "k-weak", FUTURE, ease=1.6)
    vec = _card(db, "Vectors", "v1", FUTURE)

    report = propagate_lapse(PHY, "Newton's Laws", db, vault, now=now)
    assert [(r["topic"], r["level"]) for r in report] == [("Kinematics", 1), ("Vectors", 1)]
    assert report[0]["card_ids"] == [weak]
    assert _next_review(db, weak) == "2026-12-20 09:30"
    assert _next_review(db, strong) == FUTURE            # only one spot-check per topic
    assert _next_review(db, vec) == "2026-12-20 09:30"


def test_propagate_lapse_respects_depth_and_skips_already_due(db, vault):
    now = datetime(2026, 12, 20, 9, 30)
    _card(db, "Newton's Laws", "n-due", PAST)
    n_later = _card(db, "Newton's Laws", "n-later", FUTURE)
    kin = _card(db, "Kinematics", "k1", FUTURE)          # depth 2 from Work

    one = propagate_lapse(PHY, "Work", db, vault, propagate_depth=1, now=now)
    assert [r["topic"] for r in one] == ["Newton's Laws"]
    assert one[0]["already_due"] == 1 and one[0]["card_ids"] == []
    assert _next_review(db, n_later) == FUTURE
    assert _next_review(db, kin) == FUTURE

    two = propagate_lapse(PHY, "Work", db, vault, now=now)
    assert two[1]["topic"] == "Kinematics" and two[1]["card_ids"] == [kin]


def test_propagate_lapse_preserves_srs_state(db, vault):
    db.record_review(PHY, "Kinematics", "k1", "a", GOOD)
    with db.transaction() as conn:
        before = dict(conn.execute("SELECT * FROM flashcards WHERE question='k1'").fetchone())
    now = datetime.now()                 # record_review scheduled k1 for tomorrow
    propagate_lapse(PHY, "Newton's Laws", db, vault, now=now)
    with db.transaction() as conn:
        after = dict(conn.execute("SELECT * FROM flashcards WHERE question='k1'").fetchone())
    assert after["next_review"] == now.strftime('%Y-%m-%d %H:%M')
    for k in ("interval", "ease_factor", "repetitions", "lapses"):
        assert after[k] == before[k]


def test_propagated_cards_appear_in_queue(db, vault):
    _card(db, "Kinematics", "k1", FUTURE)
    assert get_prerequisite_ordered_queue(PHY, db, vault) == []
    propagate_lapse(PHY, "Newton's Laws", db, vault)
    assert [c["question"] for c in get_prerequisite_ordered_queue(PHY, db, vault)] == ["k1"]


# --- lesson view helper -------------------------------------------------------------

def test_next_lesson_topic(vault):
    # Unlocked & not green: Units (depth 0, yellow), Newton's Laws (depth 2, red)
    assert next_lesson_topic(PHY, vault).name == "Units"
    vault.subjects[PHY].topics[1].mastery = "green"
    assert next_lesson_topic(PHY, vault).name == "Newton's Laws"
    for t in vault.subjects[PHY].topics:
        t.mastery = "green"
    assert next_lesson_topic(PHY, vault) is None
