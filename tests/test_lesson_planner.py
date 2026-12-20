"""G6: lesson planning, check grading and lesson-session persistence."""
import pytest

from data.db import ProgressDB
from data.keys import make_topic_id
from data.lesson_planner import (
    LessonPlan, LessonSession, LessonStep, build_lesson, format_check, generated_check,
    grade_check, normalize_question,
)
from data.propositions import Proposition, PropositionGraph, default_graph

PHY = "PHY 2048"
NEWTON = "Newton's Laws"

MCQ = {"kind": "mcq", "question": "Which quantity below is measured in newtons?",
       "options": ["Mass", "Force", "Time"], "answer_index": 1,
       "option_misconceptions": {"0": "confuses-force-and-mass"}}
FRQ = {"kind": "frq", "question": "What does Newton's first law say about motion?",
       "answer": "With zero net force an object keeps a constant velocity."}


def _graph():
    return PropositionGraph([
        Proposition("base", "Base idea.", [], "Basics", "PHY", "definition", title="Base"),
        Proposition("p1", "First idea.", ["base"], "Topic", "PHY", "definition", title="First",
                    explanation="why", example="eg", predict=dict(MCQ), check=dict(FRQ)),
        Proposition("p2", "Second idea follows.", ["p1"], "Topic", "PHY", "theorem",
                    title="Second", check=dict(MCQ)),
        Proposition("p3", "Untitled idea.", ["p1"], "Topic", "PHY", "example"),   # no title, no check
    ])


@pytest.fixture
def db(tmp_path):
    return ProgressDB(str(tmp_path / "lesson.db"))


# --- question helpers ---------------------------------------------------------

def test_normalize_mcq_fills_answer_and_int_keys():
    q = normalize_question(MCQ)
    assert q["answer"] == "Force" and q["source"] == "authored"
    assert q["option_misconceptions"] == {0: "confuses-force-and-mass"}


def test_normalize_infers_kind():
    assert normalize_question({"question": "Name it please, okay?", "answer": "x y z"})["kind"] == "frq"


@pytest.mark.parametrize("bad", [
    {"kind": "essay", "question": "q", "answer": "a"},
    {"kind": "mcq", "question": "", "options": ["a", "b"], "answer_index": 0},
    {"kind": "mcq", "question": "q?", "options": ["only"], "answer_index": 0},
    {"kind": "mcq", "question": "q?", "options": ["a", "b"], "answer_index": 5},
    {"kind": "frq", "question": "q?", "answer": "  "},
])
def test_normalize_rejects_malformed(bad):
    with pytest.raises(ValueError):
        normalize_question(bad)


def test_generated_check_requires_title_and_passes_format():
    g = _graph()
    q = generated_check(g.get("base"))
    assert q["source"] == "generated" and q["kind"] == "frq"
    assert q["answer"] == "Base idea." and 'definition "Base"' in q["question"]
    assert format_check("PHY", q) == (True, "OK")
    assert generated_check(g.get("p3")) is None          # untitled -> no check


def test_generated_check_dropped_when_format_check_fails():
    # A proposition whose title leaks its own (long) answer text fails check_format rule 2
    text = "Weight is the gravitational force on an object"
    p = Proposition("w", text, [], "T", "PHY", "definition", title=text)
    assert generated_check(p) is None


# --- build_lesson -------------------------------------------------------------

def test_plan_order_is_predict_teach_check_per_proposition():
    plan = build_lesson(PHY, "Topic", _graph())
    kinds = [(s.type, s.prop_id) for s in plan]
    assert kinds == [
        ("teach", ""),                                    # recap of "base"
        ("predict", "p1"), ("teach", "p1"), ("check", "p1"),
        ("teach", "p2"), ("check", "p2"),
        ("teach", "p3"),                                  # no check could be made
    ]
    assert plan.proposition_ids == ["p1", "p2", "p3"]
    assert plan.prerequisite_ids == ["base"]
    assert plan.topic_id == make_topic_id(PHY, "Topic")
    assert "Base idea." in plan[0].content


def test_plan_teach_step_carries_explanation_and_example():
    step = build_lesson(PHY, "Topic", _graph())[2]
    assert (step.type, step.content, step.explanation, step.example) == \
        ("teach", "First idea.", "why", "eg")


def test_plan_options():
    plan = build_lesson(PHY, "Topic", _graph(), include_predict=False, include_recap=False)
    assert plan.count("predict") == 0 and plan[0].prop_id == "p1"


def test_plan_generates_check_for_titled_proposition_without_one():
    plan = build_lesson(PHY, "Basics", _graph())
    assert [s.type for s in plan] == ["teach", "check"]
    assert plan[1].check_question["source"] == "generated"
    plan = build_lesson(PHY, "Basics", _graph(), generate_missing_checks=False)
    assert [s.type for s in plan] == ["teach"]


def test_unknown_topic_gives_empty_plan():
    plan = build_lesson(PHY, "Thermodynamics", _graph())
    assert plan.is_empty and len(plan) == 0


def test_malformed_authored_question_raises():
    g = PropositionGraph([Proposition("x", "X", [], "T", "PHY", check={"kind": "mcq",
                                      "question": "Broken one?", "options": ["a"],
                                      "answer_index": 0})])
    with pytest.raises(ValueError):
        build_lesson(PHY, "T", g)


def test_step_validation():
    with pytest.raises(ValueError):
        LessonStep("lecture", "x")
    with pytest.raises(ValueError):
        LessonStep("check", "x")                          # needs a question


# --- grading ------------------------------------------------------------------

def test_grade_mcq_correct_wrong_and_skipped():
    q = normalize_question(MCQ)
    assert grade_check(q, 1).credit == 1.0
    wrong = grade_check(q, 0)
    assert (wrong.verdict, wrong.misconceptions, wrong.item_type) == \
        ("incorrect", ["confuses-force-and-mass"], "quiz_mcq")
    assert grade_check(q, 2).misconceptions == []
    assert grade_check(q, None).verdict == "skipped"


def test_grade_frq_uses_shared_grader():
    q = normalize_question(FRQ)
    good = grade_check(q, "With zero net force, an object keeps moving at constant velocity.",
                       PHY, NEWTON)
    assert good.verdict == "correct" and good.credit == 1.0 and good.item_type == "quiz_frq"
    assert good.grade is not None and good.grade.item_type == "quiz_frq"
    assert grade_check(q, "bananas", PHY, NEWTON).verdict == "incorrect"
    assert grade_check(q, "   ").verdict == "skipped"


def test_grade_frq_detects_catalog_misconception():
    q = normalize_question(FRQ)
    out = grade_check(q, "A force is needed to keep moving, otherwise it stops.", PHY, NEWTON)
    assert "force-needed-for-motion" in out.misconceptions
    assert out.verdict != "correct"


def test_grade_frq_rubric():
    q = normalize_question({**FRQ, "rubric": ["zero net force", "constant velocity"]})
    out = grade_check(q, "zero net force means constant velocity", PHY, NEWTON)
    assert out.verdict == "correct" and set(out.grade.partial_scores) == {"p1", "p2"}


# --- session ------------------------------------------------------------------

def _play(plan, answers):
    """Walk a plan; ``answers`` maps step index -> response (missing = advance/skip)."""
    s = LessonSession(plan)
    while not s.finished:
        if s.current.is_question and s.index in answers:
            s.answer(answers[s.index])
        s.advance()
    return s


def test_session_progress_and_skips():
    plan = build_lesson(PHY, "Topic", _graph())
    s = LessonSession(plan)
    assert s.progress == 0 and s.current.type == "teach"
    with pytest.raises(RuntimeError):
        s.answer("x")                                     # teach step isn't a question
    s = _play(plan, {1: 1})                               # only the prediction answered
    assert s.finished and s.progress == 1.0 and s.current is None
    assert s.score("predict") == (1.0, 1)
    assert s.score("check") == (0.0, 2)                   # both checks skipped
    assert all(r.outcome.verdict == "skipped" for r in s.results.values() if r.step_type == "check")


def test_session_credit_override():
    plan = build_lesson(PHY, "Topic", _graph())
    s = LessonSession(plan)
    s.index = 3                                           # p1 FRQ check
    s.answer("bananas")
    s.override_credit(0.5)
    assert s.results[3].outcome.verdict == "partial"
    with pytest.raises(ValueError):
        s.override_credit(0.7)


def test_session_rows_label_predictions_separately():
    s = _play(build_lesson(PHY, "Topic", _graph()), {1: 0, 3: "bananas", 5: 1})
    rows = s.question_rows()
    assert [r["session_type"] for r in rows] == ["lesson_predict", "lesson", "lesson"]
    assert all(r["topic_id"] == make_topic_id(PHY, "Topic") for r in rows)


def test_session_save_persists_everything_atomically(db):
    s = _play(build_lesson(PHY, "Topic", _graph()),
              {1: 0,                                      # wrong prediction (misconception)
               3: "With zero net force an object keeps a constant velocity.",
               5: 0})                                     # wrong check (misconception)
    sid = s.save(db)
    assert sid is not None
    with db.transaction() as conn:
        qr = conn.execute("SELECT session_type, session_id, credit, skipped FROM question_results "
                          "ORDER BY id").fetchall()
        reviews = conn.execute("SELECT source, item_type, topic_id FROM reviews ORDER BY id").fetchall()
        log = conn.execute("SELECT type, topic, details FROM session_log WHERE id=?", (sid,)).fetchone()
        mcs = conn.execute("SELECT misconception_id, item_type FROM misconception_events").fetchall()
    assert [(r[0], r[1], r[2]) for r in qr] == [("lesson_predict", sid, 0.0),
                                                ("lesson", sid, 1.0), ("lesson", sid, 0.0)]
    # only checks are SRS/mastery evidence, never predictions
    assert [(r[0], r[1]) for r in reviews] == [("quiz", "quiz_frq"), ("quiz", "quiz_mcq")]
    assert {r[2] for r in reviews} == {make_topic_id(PHY, "Topic")}
    assert (log[0], log[1]) == ("lesson", "Topic") and "1/2 checks" in log[2]
    assert [tuple(m) for m in mcs] == [("confuses-force-and-mass", "quiz_mcq")] * 2
    # check evidence shows up as mastery events for the topic
    kinds = {e["item_type"] for e in db.get_review_events(PHY, "Topic")}
    assert kinds == {"quiz_frq", "quiz_mcq"}


def test_session_save_is_idempotent_and_noop_when_empty(db):
    assert LessonSession(build_lesson(PHY, "Topic", _graph())).save(db) is None
    s = _play(build_lesson(PHY, "Topic", _graph()), {5: 1})
    sid = s.save(db)
    assert s.save(db) == sid
    with db.transaction() as conn:
        assert conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 1


def test_predictions_excluded_from_accuracy_stats(db):
    # wrong guess (predict), FRQ check skipped, MCQ check right
    s = _play(build_lesson(PHY, "Topic", _graph()), {1: 0, 5: 1})
    s.save(db)
    [subj] = db.get_subject_stats()
    assert (subj["answered"], subj["avg_pct"]) == (1, 100.0)
    [topic] = db.get_topic_stats(PHY)
    assert topic["avg_pct"] == 100.0


# --- bundled content quality --------------------------------------------------

def _authored_questions():
    for p in default_graph(reload=True):
        for role in ("predict", "check"):
            if getattr(p, role):
                yield pytest.param(p, role, id=f"{p.id}:{role}")


@pytest.mark.parametrize("prop, role", list(_authored_questions()))
def test_every_authored_question_is_well_formed_and_passes_check_format(prop, role):
    q = normalize_question(getattr(prop, role))
    assert format_check(prop.subject, q) == (True, "OK")
    for mid in q.get("option_misconceptions", {}).values():
        from data.misconceptions import default_catalog
        assert mid in default_catalog(), f"{prop.id}: unknown misconception {mid}"


def test_bundled_newton_lesson_is_complete():
    plan = build_lesson("PHY 2048 — Physics I", NEWTON, default_graph())
    assert plan.prerequisite_ids                         # recap of Vectors/Kinematics
    assert plan[0].title.startswith("Recap")
    assert plan.count("teach") == len(plan.proposition_ids) + 1
    assert plan.count("check") == len(plan.proposition_ids)   # every proposition is checked
    assert plan.count("predict") >= 3
    assert all(s.check_question["source"] == "authored" for s in plan.question_steps)
    # alias resolves to the same lesson
    assert build_lesson(PHY, "Laws of Motion").proposition_ids == plan.proposition_ids


def test_bundled_newton_lesson_answer_keys_grade_as_correct():
    plan = build_lesson(PHY, NEWTON)
    for step in plan.question_steps:
        q = step.check_question
        key = q["answer_index"] if q["kind"] == "mcq" else q["answer"]
        assert grade_check(q, key, PHY, NEWTON).verdict == "correct", step.content
