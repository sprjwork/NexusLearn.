# NexusLearn — Improvement TODO

## 🔴 Critical (Fix Before Anything Else)

### 1. ~~Exam save crashes~~ ✅ **FIXED** (2026-12-13)
- **File:** `ui/exam.py` → `submit_exam()` calls `db.add_exam()` which calls `conn.close()` then `conn.execute('SELECT last_insert_rowid()')`
- **Fix:** Use `cur = conn.execute(...)` and return `cur.lastrowid`, same pattern as `add_quiz`
- **Verified:** Tested with temp DB — inserts correctly, returns valid row ID, data stored

### 2. Quiz grading is fake
- **File:** `ui/quiz.py` → `grade_question()` treats any non-empty answer as correct
- **Fix:** Compare against real answers OR switch to self-grading (see #8)

### 3. Hardcoded path in content generator
- **File:** `data/physics_content.py` → fallback vault path `C:\Users\sprje`
- **Fix:** Move vault path into the `settings` SQLite table so it's configurable

## 🟡 High Priority (Content & Data Quality)

### 4. 14-day chart shows random data
- **File:** `ui/progress.py` → `build_progress_chart()` uses `random.randint(0, 5)`
- **Fix:** Query `session_log` for real session counts per day

### 5. Streak SQL is wrong
- **File:** `ui/progress.py` → `get_streak()` counts distinct active days, not consecutive
- **Fix:** Query sorted active days and count consecutive runs

### 6. `unique[:max(n, len(unique))]` bug
- **File:** `data/physics_content.py` → every generator method
- **Fix:** Change `max(n, len(unique))` to `min(n, len(unique))`

### 7. Bad data keys break stats
- **File:** `ui/quiz.py` → saves `topic="quiz-session"` instead of real topic
- **File:** `ui/exam.py` → saves `subject=question_type` (e.g., "MCQ")
- **Fix:** Save real subject and topic in both quiz and exam records

### 8. Add self-grading mode
- **Files:** `ui/quiz.py`, `ui/exam.py`
- **Add:** After answering, show the model answer from the note. Student rates "got it / partly / missed." Feeds honest data into SM-2 and progress tracking

## 🟢 Medium Priority (Feature Upgrades)

### 9. Parse real notes into flashcards
- **File:** `data/physics_content.py` (generalize from physics-specific)
- **Parse:** `term:: definition` lines, **bold terms**, `==highlights==`, Q/A callouts, not just headings
- **Add:** Cloze deletions (`{{c1::answer}}`) from sentences

### 10. Real MCQ distractors
- **File:** `data/physics_content.py`
- **Replace:** "Something unrelated to X" filler with actual answers from other topics in the same subject

### 11. Stable card identity (SM-2 bug)
- **File:** `data/db.py` + `ui/flashcards.py`
- **Issue:** Cards are scheduled by `topic+subject`, but generator picks a random card each time
- **Fix:** Give each card a hash ID (from source note + text), track it in SM-2

### 12. Track card lapses + leeches
- **File:** `data/db.py` → `review_flashcard_by_topic()`
- **Add:** Increment lapses counter, flag cards that fail repeatedly (>3 lapses = "leech")

### 13. Interleaving / weak-spot mode
- **Add to:** quiz and flashcard views
- **Build quizzes** from red/yellow mastery topics and recently failed cards

### 14. Auto-compute mastery from performance
- **File:** `data/vault_reader.py` + `ui/subject_detail.py`
- **Replace:** manual frontmatter mastery with computed from quiz/exam/flashcard data

### 15. Exam review and retake
- **File:** `ui/exam.py`
- **Add:** "Retake missed questions only" button using stored answers JSON

## 🔵 Polish & Usability

### 16. Fix progress charts
- **File:** `ui/progress.py`
- **Replace:** text-based charts with `FigureCanvasTkAgg` for real matplotlib images
- **Add:** mastery-over-time line chart

### 17. Keyboard shortcuts
- **Add to:** `ui/flashcards.py` — Space to flip, 1-4 to rate
- **Add to:** `ui/exam.py` — Enter to submit, arrow keys to navigate

### 18. Daily goal & "Today" button
- **File:** `ui/dashboard.py`
- **Show:** due card count, daily progress bar
- **Add:** "Today" button that mixes due cards + weak topics

### 19. Settings page
- **Add to:** `ui/dashboard.py`
- **Fields:** vault path picker, new cards per day, exam defaults (time, questions), theme toggle

### 20. Vault watching
- **File:** `main.py` + `data/vault_reader.py`
- **Add:** re-scan vault on file change (watchdog or periodic mtime check)

### 21. Deep links to source notes
- **Add to:** `ui/subject_detail.py`, `ui/flashcards.py`
- **Link:** `obsidian://open?vault=...&file=...` from cards back to source markdown

### 22. Export/Import
- **Add to:** `data/db.py`
- **Export:** progress data as JSON (for backup or Anki import)
- **Import:** restore from backup

## ⚪ Code Health

### 23. Centralize theme constants
- **File:** create `ui/theme.py`
- **Move:** all color hex values from every UI file into one place

### 24. DB connection management
- **File:** `data/db.py`
- **Replace:** individual `conn.close()` calls with context manager or pooled connection

### 25. Remove sys.path.insert hacks
- **Files:** `data/__init__.py`, `ui/__init__.py`
- **Replace:** `sys.path.insert(0, ...)` with proper package imports

### 26. Rename physics_content.py
- **File:** rename to `content_generator.py`
- **Update:** all imports and references

### 27. Add pytest tests
- **Create:** `tests/test_sm2.py` — test spaced repetition math
- **Create:** `tests/test_vault_parser.py` — test note parsing edge cases
- **Why:** these are the parts most likely to break silently

## 💡 Nice-to-Have / Future

### 28. Daily plan / "Today" screen
- **Add to:** `ui/dashboard.py`
- **Build:** due flashcards → short quiz on weakest topic → one stretch topic
- **Why:** removes the "what should I study?" decision

### 29. Exam countdown mode
- **Add to:** `data/db.py` + `ui/dashboard.py`
- **Store:** exam date per subject, work backwards weighting cards/quizzes toward weakest topics as date approaches

### 30. Pomodoro/focus timer
- **File:** create `ui/pomodoro.py`
- **Features:** 25/5 timer, logs study minutes per subject, replaces session-count stats with real time studied

### 31. Confidence rating before answering
- **Add to:** `ui/quiz.py`, `ui/flashcards.py`
- **Ask:** "how sure are you?" (1-5) before revealing answer
- **Track:** confidence vs correctness to show overconfidence patterns

### 32. Mistake notebook
- **File:** `data/db.py` — new table `mistake_log`
- **Save:** every missed question and lapsed card automatically
- **Add:** dedicated review mode and a "Mistakes" quiz that reuses these

### 33. Active-recall "blurting" mode
- **File:** create `ui/blurting.py`
- **Pick a topic → write everything remembered → show note side-by-side to spot gaps**

### 34. Formula / equation rendering (LaTeX)
- **Add to:** `ui/flashcards.py`, `ui/exam.py`
- **Render:** `$E=mc^2$` style math — Obsidian notes already use it

### 35. Undo last rating
- **Add to:** `ui/flashcards.py`
- **Keep:** previous SM-2 state, let user undo a wrong tap (Z key)

### 36. Session resume
- **File:** `main.py` + `ui/quiz.py`, `ui/exam.py`
- **Save:** current quiz/exam state to temp DB row on close
- **Restore:** on next launch if an unsubmitted session exists

### 37. Loading states for vault parse
- **File:** `main.py` + `data/vault_reader.py`
- **Parse** vault on background thread, show progress bar instead of freezing window

### 38. Global search (Ctrl+K)
- **File:** create `ui/search.py`
- **Find:** topics, notes, and flashcards, jump straight to them

### 39. Toast messages instead of dialogs
- **File:** create `ui/toast.py`
- **Replace:** modal confirmations with small non-blocking messages ("Card saved", "Quiz recorded")

### 40. Light theme + font-size options
- **Add to:** settings page (#19)
- **Fields:** theme toggle (dark/light), font size slider

### 41. Real streak with calendar heatmap
- **File:** `ui/progress.py`
- **Replace:** simple streak number with GitHub-style heatmap grid using `matplotlib`

### 42. Daily goals + gentle milestones
- **File:** `ui/dashboard.py`
- **Show:** "50 cards reviewed", "7-day streak", etc. — motivational, not childish

### 43. Weekly summary screen
- **File:** `ui/progress.py`
- **Display:** "This week: 140 cards, 3 quizzes, +12% on Physics. Weakest: Thermodynamics."

### 44. Forecast chart
- **File:** `ui/progress.py`
- **Show:** "Cards due over the next 14 days" to help avoid review pile-ups

### 45. Write progress back to Obsidian
- **File:** `data/db.py` + `main.py`
- **Update:** `mastery:` frontmatter in each vault note as knowledge improves
- **So:** Obsidian reflects actual knowledge, not just what you wrote

### 46. Create cards from inside Obsidian
- **Add:** parse `Q:: ... A:: ...` or `#flashcard` tags in vault markdown
- **So:** adding cards while taking notes takes zero extra work

### 47. Image support in cards
- **Add to:** `data/physics_content.py`, `ui/flashcards.py`
- **Show:** diagrams from Obsidian notes on flashcards — huge for science subjects

### 48. Optional AI tutor
- **Add to:** `ui/flashcards.py` — "Explain this" button on any card
- **Grade:** free-response answers against notes via local LLM
- **Keep:** optional, app works fully offline without it

### 49. Question variety
- **Add to:** `data/physics_content.py` → `content_generator.py`
- **Types:** true/false, fill-in-the-blank, matching, "order the steps"

### 50. Anki export/import
- **File:** `data/db.py`
- **Export:** cards in Anki deck format (CSV with Q, A, tags, model)
- **Import:** bring in external Anki decks

### 51. Packaging with PyInstaller
- **File:** create `build.spec`
- **Output:** one-click `.exe` installer with proper app icon

---

**Priority summary:** Fix #1-3 first (crashes and fake data), then #4-8 (data quality), then #9-15 (real content + core upgrades). The AI offered to start with #1 and #9 — those are the best pair.
