"""Lightweight answer grading: compares a typed answer to a reference answer.

Keyword-overlap grader with typo tolerance. No extra dependencies.
"""
import re
from dataclasses import dataclass, field

STOPWORDS = frozenset("""
a an the and or but if then of to in on at by for with from as is are was were be been
being this that these those it its into than so such can could should would will may
might do does did has have had not no which who whom what when where why how also about
""".split())


def _stem(word: str) -> str:
    """Very crude stemmer so 'forces' matches 'force', 'accelerating' matches 'accelerat'."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def keywords(text: str) -> set:
    """Extract meaningful (non-stopword) stems from text."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {
        _stem(w) for w in words
        if w not in STOPWORDS and (len(w) > 2 or any(c.isdigit() for c in w))
    }


from data.mastery import ITEM_TYPES  # noqa: E402  (re-exported for callers)


@dataclass
class GradeResult:
    verdict: str                      # 'correct' | 'partial' | 'incorrect'
    coverage: float                   # 0.0 - 1.0 share of reference keywords found
    matched: list = field(default_factory=list)
    missed: list = field(default_factory=list)
    # G8: misconception-aware grading
    misconceptions: list[str] = field(default_factory=list)   # matched misconception IDs
    miss_reasons: list[str] = field(default_factory=list)     # see misconceptions.MISS_REASONS
    partial_scores: dict[str, float] = field(default_factory=dict)  # rubric point -> 0..1
    # G10: evidence kind, so the result can be logged as mastery evidence
    item_type: str = ""               # one of ITEM_TYPES, "" if unknown

    @property
    def suggested_credit(self) -> float:
        return {"correct": 1.0, "partial": 0.5}.get(self.verdict, 0.0)

    @property
    def suggested_quality(self) -> int:
        """SM-2 rating (2-5) for logging this result as a review."""
        from data.srs import quality_from_credit
        return quality_from_credit(self.suggested_credit)

    @property
    def has_misconception(self) -> bool:
        return bool(self.misconceptions)


def _verdict(coverage: float, correct_at: float, partial_at: float) -> str:
    if coverage >= correct_at:
        return "correct"
    if coverage >= partial_at:
        return "partial"
    return "incorrect"


def grade_answer(user_answer: str, reference: str,
                 correct_at: float = 0.6, partial_at: float = 0.3, *,
                 catalog=None, subject: str = None, topic: str = None,
                 item_type: str = "", detect: bool = True) -> GradeResult:
    """Grade *user_answer* against *reference* using keyword overlap.

    Args:
        user_answer:    What the student typed.
        reference:      The model/reference answer to grade against.
        correct_at:     Coverage threshold for 'correct' (default 0.6).
        partial_at:     Coverage threshold for 'partial' (default 0.3).
        catalog:        MisconceptionCatalog (default: built-in catalog).
        subject, topic: Narrow misconception detection to this topic.
        item_type:      Evidence kind recorded on the result.
        detect:         Set False to skip misconception detection / miss classification.

    Misconceptions are detected on every answer; an answer that would be
    'correct' by keyword coverage but states a misconception is capped at
    'partial'. Miss reasons are only computed for non-correct answers.
    """
    from data.misconceptions import classify_miss, match_keywords

    ref_keys = keywords(reference)
    user_keys = keywords(user_answer)

    if not ref_keys or not user_keys:
        return GradeResult("incorrect", 0.0, [], sorted(ref_keys),
                           miss_reasons=["missing_keyword"] if ref_keys else [],
                           item_type=item_type)

    matched, missed = match_keywords(ref_keys, user_keys)
    coverage = len(matched) / len(ref_keys)
    verdict = _verdict(coverage, correct_at, partial_at)
    result = GradeResult(verdict, coverage, matched, missed, item_type=item_type)

    if detect:
        miss = classify_miss(reference, user_answer, catalog,
                             subject=subject, topic=topic, partial_at=partial_at)
        result.misconceptions = miss.misconceptions
        if result.misconceptions and verdict == "correct":
            result.verdict = "partial"
        if result.verdict != "correct":
            result.miss_reasons = miss.reasons
    return result


def grade_rubric(user_answer: str, rubric, correct_at: float = 0.6,
                 partial_at: float = 0.3, *,
                 catalog=None, subject: str = None, topic: str = None,
                 item_type: str = "") -> GradeResult:
    """Grade each rubric point independently.

    ``rubric`` is a list of point texts (ids become "p1", "p2", ...) or a
    dict ``{point_id: text}``. Each point scores its own keyword coverage
    (``partial_scores``); overall coverage is the mean point score.
    """
    from data.misconceptions import classify_miss

    points = dict(rubric) if isinstance(rubric, dict) else {
        f"p{i}": text for i, text in enumerate(rubric, 1)}
    if not points:
        return grade_answer(user_answer, "", correct_at, partial_at,
                            catalog=catalog, subject=subject, topic=topic, item_type=item_type)

    scores, matched, missed = {}, set(), set()
    for pid, text in points.items():
        r = grade_answer(user_answer, text, detect=False)
        scores[pid] = round(r.coverage, 3)
        matched.update(r.matched)
        missed.update(r.missed)
    missed -= matched

    miss = classify_miss(" ".join(points.values()), user_answer, catalog,
                         subject=subject, topic=topic, partial_at=partial_at)
    coverage = sum(scores.values()) / len(scores)
    verdict = _verdict(coverage, correct_at, partial_at)
    if miss.misconceptions and verdict == "correct":
        verdict = "partial"
    return GradeResult(verdict, coverage, sorted(matched), sorted(missed),
                       misconceptions=miss.misconceptions,
                       miss_reasons=miss.reasons if verdict != "correct" else [],
                       partial_scores=scores, item_type=item_type)
