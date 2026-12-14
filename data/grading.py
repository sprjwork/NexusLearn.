"""Lightweight answer grading: compares a typed answer to a reference answer.

Keyword-overlap grader with typo tolerance. No extra dependencies.
"""
import re
from dataclasses import dataclass, field
from difflib import get_close_matches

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


@dataclass
class GradeResult:
    verdict: str                      # 'correct' | 'partial' | 'incorrect'
    coverage: float                   # 0.0 - 1.0 share of reference keywords found
    matched: list = field(default_factory=list)
    missed: list = field(default_factory=list)

    @property
    def suggested_credit(self) -> float:
        return {"correct": 1.0, "partial": 0.5}.get(self.verdict, 0.0)


def grade_answer(user_answer: str, reference: str,
                 correct_at: float = 0.6, partial_at: float = 0.3) -> GradeResult:
    """Grade *user_answer* against *reference* using keyword overlap.

    Args:
        user_answer:    What the student typed.
        reference:      The model/reference answer to grade against.
        correct_at:     Coverage threshold for 'correct' (default 0.6).
        partial_at:     Coverage threshold for 'partial' (default 0.3).

    Returns a :class:`GradeResult` with verdict, coverage, matched/missed terms.
    """
    ref_keys = keywords(reference)
    user_keys = keywords(user_answer)

    if not ref_keys or not user_keys:
        return GradeResult("incorrect", 0.0, [], sorted(ref_keys))

    matched, missed = [], []
    for key in ref_keys:
        # exact stem match, or a close match to allow small typos
        if key in user_keys or get_close_matches(key, user_keys, n=1, cutoff=0.85):
            matched.append(key)
        else:
            missed.append(key)

    coverage = len(matched) / len(ref_keys)
    if coverage >= correct_at:
        verdict = "correct"
    elif coverage >= partial_at:
        verdict = "partial"
    else:
        verdict = "incorrect"
    return GradeResult(verdict, coverage, sorted(matched), sorted(missed))
