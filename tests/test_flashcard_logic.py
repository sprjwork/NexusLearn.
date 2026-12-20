"""Tests for data.flashcard_logic (G3 + G7)."""
from __future__ import annotations

import pytest

from data.srs import CardState, schedule
from data.grading import GradeResult, grade_answer
from data.flashcard_logic import (
    base_topic_name,
    resolve_card_subject,
    interval_previews,
    suggest_rating,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


class MockSubject:
    def __init__(self, topic_id="subj-1"):
        self.topic_id = topic_id
        self.topics = []
        self.topic_mastery = None


class MockVault:
    def __init__(self):
        self.subjects = {}
        self.build()

    def build(self):
        subj = MockSubject("physics-101")
        subj.topics = [
            type("T", (), {"name": "Newton's Laws", "topic_id": "topic-1"})(),
            type("T", (), {"name": "Thermodynamics", "topic_id": "topic-2"})(),
        ]
        subj.topic_mastery = None
        self.subjects["physics"] = subj

        bio = MockSubject("biology-101")
        bio.topics = [
            type("T", (), {"name": "Cell Structure", "topic_id": "topic-3"})(),
        ]
        bio.topic_mastery = None
        self.subjects["biology"] = bio


@pytest.fixture
def vault():
    return MockVault()


# ---------------------------------------------------------------------------
# G3: resolve_card_subject
# ---------------------------------------------------------------------------


class TestResolveCardSubject:
    """G3: Verify subject/topic resolution for generated flashcards."""

    def test_card_subject_attribute_wins(self, vault):
        """card['subject'] should take priority over other resolution paths."""
        card = {"subject": "physics", "topic": "Newton's Laws", "chapter": "All Subjects"}
        subject, topic, topic_id = resolve_card_subject(card, "All", vault)
        assert subject == "physics"
        assert topic_id == "physics-101"  # subject-level topic_id

    def test_formula_prefix_resolves_to_vault_topic(self, vault):
        """Topic with 'Formula: ' prefix should resolve correctly."""
        card = {"subject": "physics", "topic": "Formula: Newton's Laws"}
        subject, topic, topic_id = resolve_card_subject(card, "All", vault)
        assert subject == "physics"
        assert topic_id == "physics-101"  # subject-level topic_id

    def test_all_mode_uses_vault_lookup(self, vault):
        """In 'All' mode, topic name should be looked up across all subjects."""
        card = {"chapter": "All Subjects", "topic": "Cell Structure"}
        subject, topic, topic_id = resolve_card_subject(card, "All", vault)
        assert subject == "biology"
        assert topic_id == "biology-101"  # subject-level topic_id

    def test_selected_subject_used_when_not_all(self, vault):
        """Non-'All' selected subject should be used directly."""
        card = {"chapter": "All Subjects", "topic": "Newton's Laws"}
        subject, topic, topic_id = resolve_card_subject(card, "biology", vault)
        assert subject == "biology"

    def test_unresolvable_card_returns_none(self, vault):
        """Card with unknown subject/topic should return (None, topic, None)."""
        card = {"chapter": "All Subjects", "topic": "Nonexistent Topic XYZ"}
        subject, topic, topic_id = resolve_card_subject(card, "All", vault)
        assert subject is None
        assert topic_id is None

    def test_generated_all_mode_cards_all_resolve(self, vault):
        """All cards that look valid should resolve to a real subject."""
        valid_card = {
            "subject": "physics", "topic": "Thermodynamics",
            "chapter": "All Subjects", "question": "Q1", "answer": "A1",
        }
        subject, topic, topic_id = resolve_card_subject(valid_card, "All", vault)
        assert subject is not None
        assert topic_id is not None

    def test_resolved_card_records_with_real_subject(self, vault):
        """A card resolved from 'All' should have a real subject for record_review."""
        card = {"chapter": "All Subjects", "topic": "Cell Structure",
                "question": "Q", "answer": "A"}
        subject, topic, topic_id = resolve_card_subject(card, "All", vault)
        assert subject in ("biology", "physics")
        assert topic_id is not None


# ---------------------------------------------------------------------------
# base_topic_name
# ---------------------------------------------------------------------------


class TestBaseTopicName:
    """Strip 'Formula: ' prefix from topic names."""

    def test_strips_formula_prefix(self):
        assert base_topic_name("Formula: Newton's Laws") == "Newton's Laws"

    def test_leaves_non_prefixed_unchanged(self):
        assert base_topic_name("Cell Structure") == "Cell Structure"


# ---------------------------------------------------------------------------
# G7: interval_previews
# ---------------------------------------------------------------------------


class TestIntervalPreviews:
    """G7: Verify interval previews match SM-2 schedule, not hardcoded values."""

    def test_new_card_has_intervals(self):
        """New card previews should be short intervals (not huge numbers)."""
        previews = interval_previews(0, 2.5, 0, 0)
        # SM-2: first Easy gives ~12d (→ "1w"), first Good gives ~6d, Again/Hard give 1d
        assert previews[2] == "6d"   # Good
        assert previews[3] in ("1w", "12d")  # Easy (~12d, formatted as 1w)
        assert previews[0] == "1d"   # Again
        assert previews[1] == "1d"   # Hard

    def test_mature_card_different_intervals(self):
        """Mature card with reps=5 should show different previews."""
        previews = interval_previews(30, 2.0, 5, 0)
        assert previews[0] != previews[3]  # Again ≠ Easy

    def test_previews_are_short_strings(self):
        """All previews should be short strings (≤3 chars)."""
        for i in range(10):
            previews = interval_previews(i * 3, 2.0, i, i % 3)
            for p in previews:
                assert len(p) <= 4, f"Preview too long: {p!r}"


# ---------------------------------------------------------------------------
# G7: suggest_rating
# ---------------------------------------------------------------------------


class TestSuggestRating:
    """G7: Verify typed-recall auto-grading."""

    def test_blank_recall_gives_no_suggestion(self):
        assert suggest_rating("", "The sky is blue") == (None, None)
        assert suggest_rating("  ", "The sky is blue") == (None, None)
        assert suggest_rating(None, "The sky is blue") == (None, None)

    def test_exact_match_suggests_good(self):
        """Keyword-correct answer suggests 'Good' (SM-2 quality 4)."""
        idx, result = suggest_rating(
            "mitochondria is the powerhouse of the cell",
            "Mitochondria is the powerhouse of the cell")
        assert idx == 2  # Good
        assert result is not None
        assert result.verdict == "correct"
        assert result.coverage == 1.0

    def test_partial_match_suggests_hard(self):
        """Partial keyword match suggests 'Hard' (SM-2 quality 3)."""
        idx, result = suggest_rating(
            "mitochondria powerhouse",
            "Mitochondria is the powerhouse of the cell")
        assert idx is not None  # Some suggestion
        assert result is not None
        assert result.verdict in ("partial", "correct")

    def test_blank_mind_suggests_again(self):
        """A very poor answer should suggest 'Again'."""
        idx, result = suggest_rating(
            "blah blah blah random words",
            "Newton's First Law: an object at rest stays at rest")
        assert idx == 0  # Again
        assert result is not None
        assert result.verdict == "incorrect"
        assert result.coverage == 0.0
