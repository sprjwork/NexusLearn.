"""Format validation for AI-generated questions.

Authored questions (written by hand) pass through automatically.
AI-generated questions are checked for:
  1. No trailing "Answer:" text that leaks the answer
  2. Answer key doesn't match the question verbatim
  3. No instruction phrases that give away the solution
  4. Reasonable distractor quality

Returns (pass: bool, reason: str).
"""
import re
from typing import Optional

# Common "answer-revealing" phrases
_ANSWER_LEAK_PHRASES = [
    r"answer:\s*\S",
    r"solution:\s*\S",
    r"the answer is",
    r"the correct answer is",
    r"the right option is",
]

# Common "tell the student how to solve it" instructions
_SOLUTION_LEAK_PHRASES = [
    r"just multiply",
    r"just divide",
    r"just add",
    r"just subtract",
    r"simply multiply",
    r"simply divide",
    r"you just need to",
    r"all you have to do is",
    r"the key is to",
    r"the trick is",
]


def check_format(subject: str, question: str, answer_key: str,
                 distractors: Optional[list[str]] = None) -> tuple[bool, str]:
    """Check if an AI-generated question passes format validation.

    Args:
        subject: Subject key (e.g. "PHY", "MTH").
        question: The question text.
        answer_key: The answer key text.
        distractors: Optional list of incorrect options (for MCQ quality check).

    Returns:
        (pass, reason) where reason explains any failure.
    """
    q_lower = question.lower()
    a_lower = answer_key.lower()

    # 1. No answer leaking in question text
    for phrase in _ANSWER_LEAK_PHRASES:
        if re.search(phrase, question, re.IGNORECASE):
            return False, f"Question contains answer-revealing phrase: '{phrase}'"

    # 2. Answer key shouldn't match question text verbatim (at least 20 chars)
    if len(answer_key) > 20 and answer_key.strip().lower() in q_lower:
        return False, "Answer key text appears inside the question"

    # 3. No solution-leaking instructions
    for phrase in _SOLUTION_LEAK_PHRASES:
        if re.search(phrase, question, re.IGNORECASE):
            return False, f"Question tells the student how to solve: '{phrase}'"

    # 4. Distractor quality check (for MCQ)
    if distractors:
        for d in distractors:
            dl = d.lower().strip()
            al = a_lower.strip()
            # Distractor shouldn't be identical to answer (case-insensitive)
            if dl == al:
                return False, "A distractor is identical to the answer"
            # Distractor shouldn't be a single word that's too short
            if len(dl) < 3 and len(dl) > 0:
                pass  # allow short options like "a" or "0"

    # 5. Question should be at least 15 characters (not just a word)
    if len(question.strip()) < 15:
        return False, f"Question too short ({len(question.strip())} chars)"

    # 6. Answer key should be at least 3 characters
    if len(answer_key.strip()) < 3:
        return False, f"Answer key too short ({len(answer_key.strip())} chars)"

    # 7. Question should contain at least one complete sentence or meaningful clause
    has_verb = bool(re.search(r'\b(is|are|was|were|has|have|had|do|does|did|can|could|will|would|should|must|has|have|be|been)\b', q_lower))
    if not has_verb and len(question.split()) < 5:
        return False, "Question lacks a clear predicate or is too fragmented"

    return True, "OK"
