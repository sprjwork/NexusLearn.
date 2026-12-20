"""G6: Static Predict -> Teach -> Check lesson plans built from the proposition graph.

``build_lesson(subject, topic, graph)`` walks the topic's propositions in
dependency order and, for each one, emits

    predict  - an authored "what do you think?" question, asked *before* teaching
               (only when the proposition has one)
    teach    - the proposition, its explanation and a worked example
    check    - a quick question to verify understanding

If the topic builds on propositions from other topics, a single "recap" teach
step listing them comes first.

Checks are author-written. A proposition without one gets a templated FRQ
("In your own words, explain ...") *only if* it passes
``check_format.check_format``; otherwise the proposition is taught without a
check. Nothing is AI-generated.

``LessonSession`` holds a student's progress through a plan, grades answers
with the same graders the quiz/exam views use (``grading.grade_answer`` /
``grade_rubric``), and saves everything in one transaction:

* every predict/check answer -> ``question_results`` (session_type
  ``lesson_predict`` / ``lesson``; predictions are kept out of accuracy stats)
* every check answer -> ``reviews`` via ``db.record_review`` (SRS + mastery
  evidence, item_type ``quiz_mcq`` / ``quiz_frq``)
* misconceptions (tagged MCQ distractors or detected in FRQ text) ->
  ``misconception_events``

Predictions are *not* mastery evidence: a wrong guess before being taught is
expected and must not lower the student's mastery.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from data.check_format import check_format
from data.keys import topic_id_for
from data.propositions import Proposition, PropositionGraph, default_graph, get_prerequisites

STEP_TYPES = ("predict", "teach", "check")
SESSION_TYPE = {"predict": "lesson_predict", "check": "lesson"}
QUESTION_KINDS = ("mcq", "frq")


# ── question helpers ─────────────────────────────────────────────────────

def normalize_question(q: dict, source: str = "authored") -> dict:
    """Validate an authored/generated question dict and fill defaults.

    MCQ: ``question``, ``options`` (>= 2), ``answer_index``.
    FRQ: ``question``, ``answer``; optional ``rubric`` (list of points).
    Both: optional ``explanation``; MCQ optional ``option_misconceptions``
    (``{option index: misconception id}``).
    """
    kind = q.get("kind", "mcq" if q.get("options") else "frq")
    if kind not in QUESTION_KINDS:
        raise ValueError(f"question kind must be one of {QUESTION_KINDS}, got {kind!r}")
    if not (q.get("question") or "").strip():
        raise ValueError("question text is empty")
    out = {"kind": kind, "question": q["question"].strip(),
           "explanation": q.get("explanation", ""), "source": source}
    if kind == "mcq":
        options = list(q.get("options") or [])
        idx = q.get("answer_index")
        if len(options) < 2:
            raise ValueError(f"MCQ needs at least 2 options: {q['question']!r}")
        if not isinstance(idx, int) or not 0 <= idx < len(options):
            raise ValueError(f"MCQ answer_index out of range: {q['question']!r}")
        out.update(options=options, answer_index=idx, answer=options[idx],
                   option_misconceptions={int(k): v for k, v in
                                          (q.get("option_misconceptions") or {}).items()})
    else:
        if not (q.get("answer") or "").strip():
            raise ValueError(f"FRQ needs a reference answer: {q['question']!r}")
        out.update(answer=q["answer"].strip(), rubric=list(q.get("rubric") or []))
    return out


def format_check(subject: str, q: dict) -> tuple[bool, str]:
    """Run ``check_format`` on a normalized question."""
    distractors = None
    if q["kind"] == "mcq":
        distractors = [o for i, o in enumerate(q["options"]) if i != q["answer_index"]]
    return check_format(subject, q["question"], q["answer"], distractors)


def generated_check(p: Proposition) -> Optional[dict]:
    """Templated recall FRQ for a proposition without an authored check.

    Returns None when the proposition has no title (the template would be
    meaningless) or the question fails ``check_format``.
    """
    if not p.title:
        return None
    q = normalize_question({
        "kind": "frq",
        "question": f'In your own words, explain the {p.type} "{p.title}".',
        "answer": p.text,
        "explanation": p.text,
    }, source="generated")
    ok, _ = format_check(p.subject, q)
    return q if ok else None


# ── plan ─────────────────────────────────────────────────────────────────

@dataclass
class LessonStep:
    type: str                                   # "predict" | "teach" | "check"
    content: str                                # prompt (predict/check) or teaching text
    check_question: Optional[dict] = None       # normalized question for predict/check
    prop_id: str = ""
    title: str = ""
    explanation: str = ""                       # teach only
    example: str = ""                           # teach only

    def __post_init__(self):
        if self.type not in STEP_TYPES:
            raise ValueError(f"step type must be one of {STEP_TYPES}, got {self.type!r}")
        if self.type != "teach" and not self.check_question:
            raise ValueError(f"{self.type} step needs a check_question")

    @property
    def is_question(self) -> bool:
        return self.type in ("predict", "check")


@dataclass
class LessonPlan:
    subject: str
    topic: str
    topic_id: Optional[str] = None
    steps: list[LessonStep] = field(default_factory=list)
    proposition_ids: list[str] = field(default_factory=list)   # taught in this lesson
    prerequisite_ids: list[str] = field(default_factory=list)  # from other topics (recap)

    def __len__(self) -> int:
        return len(self.steps)

    def __iter__(self):
        return iter(self.steps)

    def __getitem__(self, i) -> LessonStep:
        return self.steps[i]

    @property
    def is_empty(self) -> bool:
        return not self.steps

    def count(self, step_type: str) -> int:
        return sum(s.type == step_type for s in self.steps)

    @property
    def question_steps(self) -> list[LessonStep]:
        return [s for s in self.steps if s.is_question]


def build_lesson(subject: str, topic: str, graph: Optional[PropositionGraph] = None, *,
                 include_predict: bool = True, include_recap: bool = True,
                 generate_missing_checks: bool = True) -> LessonPlan:
    """Lesson plan for ``topic``; an empty plan if the graph has nothing for it.

    Raises ``ValueError`` if an authored predict/check question is malformed.
    """
    graph = graph if graph is not None else default_graph()
    props = graph.for_topic(subject, topic)
    plan = LessonPlan(subject=subject, topic=topic, topic_id=topic_id_for(subject, topic),
                      proposition_ids=[p.id for p in props])
    if not props:
        return plan

    own = {p.id for p in props}
    external: set[str] = set()
    for p in props:
        external.update(q for q in get_prerequisites(p.id, graph) if q not in own)
    plan.prerequisite_ids = graph.topological_order(external)

    if include_recap and plan.prerequisite_ids:
        lines = [f"\u2022 {graph.get(q).label}: {graph.get(q).text}" for q in plan.prerequisite_ids]
        plan.steps.append(LessonStep(
            "teach", "This lesson builds on ideas you've already met:\n\n" + "\n".join(lines),
            title="Recap: what you need first"))

    for p in props:
        if include_predict and p.predict:
            q = normalize_question(p.predict)
            plan.steps.append(LessonStep("predict", q["question"], q, p.id, p.label))
        plan.steps.append(LessonStep("teach", p.text, None, p.id, p.label,
                                     explanation=p.explanation, example=p.example))
        if p.check:
            q = normalize_question(p.check)
        elif generate_missing_checks:
            q = generated_check(p)
        else:
            q = None
        if q:
            plan.steps.append(LessonStep("check", q["question"], q, p.id, p.label))
    return plan


# ── grading ──────────────────────────────────────────────────────────────

@dataclass
class CheckOutcome:
    credit: float                                # 0.0 / 0.5 / 1.0
    verdict: str                                 # correct | partial | incorrect | skipped
    item_type: str                               # quiz_mcq | quiz_frq
    misconceptions: list[str] = field(default_factory=list)
    grade: object = None                         # GradeResult for FRQs

    @property
    def correct(self) -> bool:
        return self.verdict == "correct"


def grade_check(q: dict, answer, subject: str = None, topic: str = None) -> CheckOutcome:
    """Grade an answer to a normalized question.

    MCQ: ``answer`` is the chosen option index. FRQ: ``answer`` is text, graded
    by the shared keyword/rubric grader (with misconception detection).
    ``None`` / blank counts as skipped.
    """
    if q["kind"] == "mcq":
        if answer is None:
            return CheckOutcome(0.0, "skipped", "quiz_mcq")
        idx = int(answer)
        ok = idx == q["answer_index"]
        mc = [] if ok else [m for m in [q["option_misconceptions"].get(idx)] if m]
        return CheckOutcome(1.0 if ok else 0.0, "correct" if ok else "incorrect",
                            "quiz_mcq", mc)

    from data.grading import grade_answer, grade_rubric
    text = (answer or "").strip()
    if not text:
        return CheckOutcome(0.0, "skipped", "quiz_frq")
    if q.get("rubric"):
        r = grade_rubric(text, q["rubric"], subject=subject, topic=topic, item_type="quiz_frq")
    else:
        r = grade_answer(text, q["answer"], subject=subject, topic=topic, item_type="quiz_frq")
    return CheckOutcome(r.suggested_credit, r.verdict, "quiz_frq", list(r.misconceptions), r)


# ── session ──────────────────────────────────────────────────────────────

@dataclass
class StepResult:
    step_index: int
    step_type: str
    answer: object
    outcome: CheckOutcome


class LessonSession:
    """A student's walk through a ``LessonPlan`` (UI-independent)."""

    def __init__(self, plan: LessonPlan):
        self.plan = plan
        self.index = 0
        self.results: dict[int, StepResult] = {}
        self.saved_session_id: Optional[int] = None

    @property
    def current(self) -> Optional[LessonStep]:
        return self.plan.steps[self.index] if self.index < len(self.plan) else None

    @property
    def finished(self) -> bool:
        return self.index >= len(self.plan)

    @property
    def progress(self) -> float:
        return self.index / len(self.plan) if len(self.plan) else 1.0

    def answer(self, response, credit_override: Optional[float] = None) -> CheckOutcome:
        """Grade ``response`` for the current question step (does not advance).

        ``credit_override`` lets the student correct an FRQ auto-grade, as in
        the quiz view; it must be 0, 0.5 or 1.
        """
        step = self.current
        if step is None or not step.is_question:
            raise RuntimeError("current step is not a question")
        outcome = grade_check(step.check_question, response, self.plan.subject, self.plan.topic)
        if credit_override is not None:
            if credit_override not in (0, 0.5, 1):
                raise ValueError("credit_override must be 0, 0.5 or 1")
            outcome.credit = float(credit_override)
            outcome.verdict = {1: "correct", 0.5: "partial", 0: "incorrect"}[credit_override]
        self.results[self.index] = StepResult(self.index, step.type, response, outcome)
        return outcome

    def override_credit(self, credit: float):
        """Change the credit of the most recently answered step (FRQ self-assessment)."""
        r = self.results.get(self.index)
        if r is None:
            raise RuntimeError("no answer recorded for the current step")
        if credit not in (0, 0.5, 1):
            raise ValueError("credit must be 0, 0.5 or 1")
        r.outcome.credit = float(credit)
        r.outcome.verdict = {1: "correct", 0.5: "partial", 0: "incorrect"}[credit]

    def advance(self):
        """Move to the next step. Unanswered question steps are recorded as skipped."""
        step = self.current
        if step is None:
            return
        if step.is_question and self.index not in self.results:
            self.results[self.index] = StepResult(
                self.index, step.type, None,
                CheckOutcome(0.0, "skipped",
                             "quiz_mcq" if step.check_question["kind"] == "mcq" else "quiz_frq"))
        self.index += 1

    # ── summary / persistence ────────────────────────────────────────────
    def _results_of(self, step_type: str) -> list[StepResult]:
        return [r for i, r in sorted(self.results.items()) if r.step_type == step_type]

    def score(self, step_type: str = "check") -> tuple[float, int]:
        rs = self._results_of(step_type)
        return sum(r.outcome.credit for r in rs), len(rs)

    def question_rows(self) -> list[dict]:
        """Rows for ``db.add_question_results`` (one per answered/skipped question)."""
        rows = []
        for i, r in sorted(self.results.items()):
            step = self.plan.steps[i]
            rows.append({
                "session_type": SESSION_TYPE[r.step_type],
                "subject": self.plan.subject, "topic": self.plan.topic,
                "topic_id": self.plan.topic_id,
                "question": step.check_question["question"],
                "credit": r.outcome.credit, "hints": 0,
                "skipped": r.outcome.verdict == "skipped",
            })
        return rows

    def save(self, db, student_id: str = "default") -> Optional[int]:
        """Persist results atomically; idempotent (second call is a no-op).

        Returns the lesson session id, or None if nothing was answered.
        """
        from data.srs import quality_from_credit
        if self.saved_session_id is not None or not self.results:
            return self.saved_session_id
        p = self.plan
        got, n = self.score("check")
        details = f"{got:g}/{n} checks, {len(self._results_of('predict'))} predictions"
        with db.transaction():
            sid = db.save_lesson_session(p.subject, p.topic, self.question_rows(),
                                         topic_id=p.topic_id, details=details)
            for i, r in sorted(self.results.items()):
                if r.step_type != "check" or r.outcome.verdict == "skipped":
                    continue
                q = p.steps[i].check_question
                db.record_review(p.subject, p.topic, q["question"], q["answer"],
                                 quality_from_credit(r.outcome.credit), source="quiz",
                                 topic_id=p.topic_id, item_type=r.outcome.item_type)
            for i, r in sorted(self.results.items()):
                for mid in r.outcome.misconceptions:
                    db.record_misconception(
                        p.subject, p.topic, mid, student_id=student_id,
                        item_type=r.outcome.item_type, topic_id=p.topic_id,
                        context={"source": SESSION_TYPE[r.step_type],
                                 "prop_id": p.steps[i].prop_id,
                                 "question": p.steps[i].check_question["question"]})
        self.saved_session_id = sid
        return sid
