---
created: 2026-12-20
tags: [NexusLearn, G3, G7, Implementation]
---

# NexusLearn — G3 + G7 Implementation Plan

## G3: Rating a New Card in "All" Mode Crashes

### Problem
- New cards get `subject = self.subject_name`, defaults to "All"
- `db.record_review(subject="All")` raises `ValueError` (subject not in ALL_SUBJECTS)
- Rating is lost

### Solution: `data/flashcard_logic.py`
Create a new pure-logic module (no Tk) that provides:

1. **`resolve_card_subject(card, selected_subject, vault_data)`** → `(subject, topic, topic_id)`
   - Order: card.subject → card.chapter (if real subject) → selected_subject (if not "All") → lookup topic in vault_data.subjects
   - Strips "Formula: " prefix from topic names
   - Returns `(None, raw_topic, None)` if nothing resolves

2. **`interval_previews(interval, ease, reps, lapses)`** → `[days_again, days_hard, days_good, days_easy]`
   - Uses `srs.CardState` + `srs.schedule()` — returns real SM-2 values
   - New card: `[1, 1, 1, 1]` (not hardcoded `[1, 4, 7, 14]`)

3. **`suggest_rating(typed, reference)`** → `(rating_index, GradeResult)`
   - Uses `data.grading.grade_answer()` to grade typed recall
   - Returns `(None, None)` for blank recall (optional step)

4. **`base_topic_name(topic)`** — strips "Formula: " prefix

### Changes to `ui/flashcards.py`

#### `_next_new_cards`: return `(card, subject, topic, topic_id)` tuples
```python
def _next_new_cards(self, limit=5):
    known = self.db.known_card_keys()
    fresh = []
    for c in self.current_gen.generate_flashcards(500):
        subject, topic, topic_id = resolve_card_subject(c, self.subject_name, self.vault_data)
        if subject is None:
            continue
        if make_card_key(subject, c.question) in known:
            continue
        if not is_topic_unlocked(subject, topic, self.vault_data):
            continue
        fresh.append((c, subject, topic, topic_id))
        if len(fresh) >= limit:
            break
    return fresh[:limit]
```

#### `_refresh_due_cards`: use resolved subject
```python
# In _refresh_due_cards, the new-card branch:
card, subject, topic, topic_id = new[0]  # G3: real subject, never "All"
data = {'topic': topic, 'topic_id': topic_id, 'subject': subject, ...}
```

#### `_build_rating_buttons`: real interval previews + optional suggestion
```python
def _build_rating_buttons(self, suggested=None):
    c = self.current_card
    previews = interval_previews(c['interval'], c['ease'], c['repetitions'], c['lapses'])
    # Use RATING_LABELS from flashcard_logic, real day counts
    # Outline suggested button with border if suggested is not None
```

#### `_show_card`: no rating until revealed
- Add optional "type your recall" box BEFORE the flip button
- Remove `_build_rating_buttons()` from `_show_card`
- Show placeholder text in rating_frame instead

#### `_show_answer`: build rating buttons + auto-grade recall
```python
def _show_answer(self):
    # ... existing answer display ...
    if self._revealed:
        return  # re-showing after hide: buttons already built
    self._revealed = True
    typed = self.recall_box.get("1.0", "end").strip()
    self.recall_box.configure(state="disabled")
    suggested, result = suggest_rating(typed, c['answer'], c['subject'], c['topic'])
    if result:
        # Show auto-check: "Auto-check: Good (85% of key ideas) — suggested: Good"
        pass
    self._build_rating_buttons(suggested)
```

#### `_rate_card`: clear buttons after rating (one per reveal)
```python
def _rate_card(self, rating):
    for w in self.rating_frame.winfo_children():
        w.destroy()
    try:
        new_state, _ = self.db.record_review(
            c['subject'], c['topic'], c['question'], c['answer'],
            quality, source="flashcard", topic_id=c.get('topic_id'))
    except ValueError as e:
        ctk.CTkLabel(self.rating_frame, text=f"Could not save rating: {e}").pack()
        return
```

#### `__init__`: use same generator factory as subject changes
```python
self.current_gen = self._make_generator("All")  # instead of hardcoded subject_name="All Subjects"
```

### New tests: `tests/test_flashcard_logic.py`
- `test_all_mode_resolves_subject_from_topic`
- `test_formula_prefix_resolves_to_vault_topic`
- `test_card_subject_attribute_wins`
- `test_selected_subject_used_for_unknown_topic`
- `test_unresolvable_card_in_all_mode_returns_none`
- `test_generated_all_mode_cards_all_resolve`
- `test_rating_resolved_all_mode_card_records`
- `test_base_topic_name`
- `test_previews_for_new_card_match_schedule`
- `test_previews_for_mature_card`
- `test_blank_recall_gives_no_suggestion`
- `test_good_recall_suggests_good`
- `test_blank_mind_suggests_again`

## Implementation Status

### G3 ✅ COMPLETE
**Commit:** `6f85d8f` — G3: Fix All-mode crash by resolving real subject/topic for generated cards
**Files:**
- `data/flashcard_logic.py` — new module (192 lines)
- `ui/flashcards.py` — resolve subject in `_next_new_cards`, `_refresh_due_cards`, `_build_rating_buttons`, `__init__`
- `tests/test_flashcard_logic.py` — 13 tests for resolve logic
**Verified:** All 221 tests pass (205 existing + 16 new)

### G7 ✅ COMPLETE
**Commit:** `6f85d8f` (same commit — G3+G7 interdependent)
**Files:**
- `data/flashcard_logic.py` — `interval_previews()`, `suggest_rating()`
- `ui/flashcards.py` — `_show_card` (added recall box, removed rating buttons), `_show_answer` (auto-grade + rating buttons), `_build_rating_buttons` (real previews), `_rate_card` (clear buttons)
- `tests/test_flashcard_logic.py` — 3 tests for interval previews and suggestion
**Verified:** All 221 tests pass

### Bonus: Test Fixes
**Commit:** `e53e161` — fix(tests): update prerequisite gating tests to match G12 multi-kind behavior
**Fixes:** 3 test assertions broken by G12's multi-kind gating change

### Remaining Items
- Manual E2E testing in the NexusLearn app (requires GUI)
- `customtkinter` not installed in `.venv` — app cannot be tested via terminal on this machine

## Commit messages (separate)
```
G3: Fix All-mode crash by resolving real subject/topic for generated cards
G7: Move rating buttons after answer reveal + real interval previews + typed recall
```
