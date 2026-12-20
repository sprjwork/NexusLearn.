"""G12: evidence by item kind — weighting, multi-kind green requirement, gating."""
from datetime import datetime, timedelta

import pytest

from data.db import ProgressDB
from data.keys import make_topic_id
from data.mastery import (
    DEFAULT_POLICY, ITEM_TYPE_WEIGHT, EvidencePolicy, ReviewEvent, compute_mastery,
    evidence_by_kind, promotion_blockers, refresh_all_mastery,
)
from data.prerequisite_gating import can_unlock, gate_status, get_locked_topics
from data.vault_reader import SubjectArea, TopicMastery

NOW = datetime(2026, 12, 20, 12, 0)
PHY = "PHY 2048"


def ev(kind, n=1, quality=5, start=0):
    source = {"quiz_mcq": "quiz", "quiz_frq": "quiz"}.get(kind, kind)
    return [ReviewEvent(quality, source, NOW - timedelta(days=start + i), kind) for i in range(n)]


# --- weighting -----------------------------------------------------------------

def test_weights_ordered_exam_over_frq_over_mcq():
    assert ITEM_TYPE_WEIGHT["exam"] > ITEM_TYPE_WEIGHT["quiz_frq"] > ITEM_TYPE_WEIGHT["quiz_mcq"]


@pytest.mark.parametrize("stronger,weaker", [("exam", "quiz_frq"), ("quiz_frq", "quiz_mcq")])
def test_heavier_kind_moves_score_more(stronger, weaker):
    base = ev("flashcard", 4, quality=5)
    s = compute_mastery(base + ev(stronger, quality=2), now=NOW).score
    w = compute_mastery(base + ev(weaker, quality=2), now=NOW).score
    assert s < w      # a failed exam hurts more than a failed FRQ, which hurts more than an MCQ


# --- evidence counting ---------------------------------------------------------

def test_evidence_by_kind_handles_dicts_and_legacy_rows():
    events = ev("exam", 2) + [{"quality": 4, "source": "quiz", "when": NOW},
                              {"quality": 4, "source": "quiz", "item_type": "quiz_frq", "when": NOW}]
    assert evidence_by_kind(events) == {"exam": 2, "quiz_mcq": 1, "quiz_frq": 1}


def test_result_exposes_by_kind_and_blockers():
    r = compute_mastery(ev("quiz_mcq", 6), now=NOW)
    assert r.by_kind == {"quiz_mcq": 6}
    assert r.level == "yellow" and not r.green_ready
    assert "needs 1 more exam" in r.blockers
    assert any("2+ item types" in b for b in r.blockers)


def test_no_events_lists_every_requirement():
    r = compute_mastery([], now=NOW)
    assert r.level == "white" and r.by_kind == {}
    assert len(r.blockers) == 4      # volume, days, exam, distinct kinds


# --- green needs multi-kind evidence ---------------------------------------------

@pytest.mark.parametrize("events", [
    ev("quiz_mcq", 8),               # MCQ only
    ev("exam", 6),                   # exam only: right kind, but one kind
    ev("quiz_mcq", 4) + ev("quiz_frq", 4),   # two kinds, no exam
])
def test_single_kind_or_no_exam_is_not_green(events):
    r = compute_mastery(events, now=NOW)
    assert r.level == "yellow" and r.blockers     # strong answers, but held at yellow


def test_mixed_evidence_with_exam_is_green():
    r = compute_mastery(ev("quiz_mcq", 3) + ev("quiz_frq", 1) + ev("exam", 1, start=1), now=NOW)
    assert r.level == "green" and r.green_ready and r.blockers == []


def test_custom_policy_requires_frq_too():
    policy = EvidencePolicy({"exam": 1, "quiz_frq": 1}, min_distinct_kinds=2)
    events = ev("quiz_mcq", 4) + ev("exam", 2, start=1)
    assert compute_mastery(events, now=NOW).level == "green"
    r = compute_mastery(events, now=NOW, policy=policy)
    assert r.level == "yellow" and r.blockers == ["needs 1 more FRQ"]
    assert compute_mastery(events + ev("quiz_frq"), now=NOW, policy=policy).level == "green"


def test_min_application_evidence_overrides_policy_exam_minimum():
    events = ev("quiz_mcq", 3) + ev("exam", 1) + ev("quiz_frq", 2, start=1)
    assert compute_mastery(events, now=NOW, min_application_evidence=2).blockers == \
        ["needs 1 more exam"]
    assert DEFAULT_POLICY.with_application_minimum(0).min_per_kind == {}
    assert DEFAULT_POLICY.min_per_kind == {"exam": 1}     # original untouched


def test_policy_unmet_messages():
    p = EvidencePolicy({"exam": 3}, min_distinct_kinds=3)
    assert p.unmet({"exam": 1, "quiz_mcq": 0}) == [
        "needs 2 more exam items", "needs evidence from 3+ item types (has 1)"]
    assert p.kind_gaps({"exam": 1}) == {"exam": 2}
    assert p.satisfied({"exam": 3, "quiz_mcq": 1, "flashcard": 1})


def test_promotion_blockers_stale_and_days():
    old = [ReviewEvent(5, k, NOW - timedelta(days=40), k) for k in ("exam", "flashcard")] * 3
    b = promotion_blockers(old, NOW)
    assert "no review in the last 30 days" in b
    assert "needs practice on 2+ different days" in b


def test_vault_green_baseline_not_regated():
    assert compute_mastery(ev("quiz_mcq", 6), baseline="green", now=NOW).level == "green"


# --- refresh writes evidence onto topics ---------------------------------------

def test_refresh_populates_topic_evidence_fields():
    t = TopicMastery("Vectors", "white", topic_id=make_topic_id(PHY, "Vectors"))
    subj = {PHY: SubjectArea(PHY, topics=[t])}
    refresh_all_mastery(subj, lambda s, n: ev("quiz_mcq", 6), now=NOW)
    assert t.evidence_by_kind == {"quiz_mcq": 6}
    assert t.mastery == "yellow" and "needs 1 more exam" in t.green_blockers


# --- gating with evidence policy -----------------------------------------------

@pytest.fixture
def subjects():
    def t(name, level, by_kind=None):
        return TopicMastery(name, level, topic_id=make_topic_id(PHY, name),
                            evidence_by_kind=by_kind or {})
    phy = SubjectArea(PHY, topics=[
        t("Vectors", "green", {"quiz_mcq": 9}),                 # green via vault, MCQs only
        t("Kinematics", "green", {"quiz_mcq": 3, "exam": 1}),    # properly earned
        t("Forces", "white"),
        t("Energy", "white"),
    ], dependencies={"Forces": ["Vectors"], "Energy": ["Kinematics"]})
    return {PHY: phy}


def test_gating_without_policy_is_level_only(subjects):
    assert can_unlock("Forces", subjects)
    assert can_unlock("Energy", subjects)


def test_gating_with_policy_requires_multi_kind_evidence(subjects):
    st = gate_status("Forces", subjects, evidence_policy=DEFAULT_POLICY)
    assert not st.unlocked and st.missing == ["Vectors"]
    assert st.evidence_gaps["Vectors"] == [
        "needs 1 more exam", "needs evidence from 2+ item types (has 1)"]

    assert can_unlock("Energy", subjects, evidence_policy=DEFAULT_POLICY)
    locked = get_locked_topics(PHY, subjects, evidence_policy=DEFAULT_POLICY)
    assert [x.name for x in locked] == ["Forces"]


def test_gating_level_failure_not_reported_as_evidence_gap(subjects):
    subjects[PHY].topics[1].mastery = "yellow"
    st = gate_status("Energy", subjects, evidence_policy=DEFAULT_POLICY)
    assert st.missing == ["Kinematics"] and st.evidence_gaps == {}


def test_gating_uses_get_evidence_callback(subjects):
    calls = []

    def get_evidence(subj, topic):
        calls.append((subj, topic))
        return {"exam": 2, "quiz_frq": 1}

    assert can_unlock("Forces", subjects, evidence_policy=DEFAULT_POLICY,
                      get_evidence=get_evidence)
    assert calls == [(PHY, "Vectors")]


# --- db --------------------------------------------------------------------------

def test_db_evidence_matrix_and_lookup(tmp_path, subjects):
    db = ProgressDB(str(tmp_path / "t.db"))
    db.record_review(PHY, "Vectors", "Q1?", "A", 4, source="quiz")
    db.record_review(PHY, "Vectors", "Q2?", "A", 4, source="quiz", item_type="quiz_frq")
    db.record_review(PHY, "Vectors", "Q3?", "A", 4, source="exam")
    db.record_review(PHY, "Kinematics", "Q4?", "A", 4, source="flashcard")
    db.record_review("CHM 2045", "Moles", "Q5?", "A", 4, source="exam")

    vid = make_topic_id(PHY, "Vectors")
    m = db.get_evidence_matrix(PHY)
    assert m == {vid: {"quiz_mcq": 1, "quiz_frq": 1, "exam": 1},
                 make_topic_id(PHY, "Kinematics"): {"flashcard": 1}}
    assert len(db.get_evidence_matrix()) == 3
    assert m[vid] == db.get_evidence_by_item_type(PHY, "Vectors")

    lookup = db.evidence_lookup(PHY)
    assert lookup(PHY, "Vectors") == m[vid] and lookup(PHY, "Nope") == {}
    # end-to-end: DB evidence now satisfies the policy for Vectors
    assert can_unlock("Forces", subjects, evidence_policy=DEFAULT_POLICY, get_evidence=lookup)
