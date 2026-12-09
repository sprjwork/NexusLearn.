# NexusLearn — Architecture & Integration Design

> Central reference for anyone (or any AI) who needs to understand how NexusLearn works, how it reads Obsidian vault files, and how all the pieces connect. No reverse-engineering required.

## Overview

NexusLearn is a desktop study app (CustomTkinter/Python) that reads your **Obsidian vault** (`RW/`) for study content. It powers 4 main features:

| Feature | How It Works | Data Source |
|---------|-------------|-------------|
| **Flashcards** | SM-2 spaced repetition (20 cards per topic) | Parsed from `*.md` files in `RW/Teacher Files/` and `RW/` physics weeks |
| **Quiz Mode** | Random questions from vault content | Parsed from physics week files (MCQs with options) |
| **Exam Mode** | 10 MCQ + 10 FRQ, one-at-a-time navigation, auto-save | Parsed from physics week files |
| **Knowledge Graph** | Force-directed graph of concept dependencies | `08 Knowledge Graph.md` + `03 Knowledge Map.md` |

---

## File Format Conventions (Obsidian Vault)

### Physics Week Files

These are the source files that content is parsed from. Located in:
```
C:/Users/sprje/Hermes_Work/Obsidian Vault/RW/
```

**Naming:** `PHY 2048-Week NN-Topic.md`

**Structure:**
```yaml
---
title: "Week 5: Newton's Laws"
chapter: 5
---

# Week 5: Newton's Laws

## Concepts
- **Force**: A push or pull on an object.
- **Mass**: The amount of matter in an object.

## Formulas
- Newton's Second Law: F = ma

## Practice Questions

### Question 1
What is the force on a 2 kg object accelerating at 3 m/s²?
a) 6 N
b) 1.5 N
c) 5 N
d) 0 N

Answer: a
```

**How `physics_content.py` parses these files:**

| Section | Method | What It Extracts |
|---------|--------|-----------------|
| `## Concepts` | `_extract_concepts()` | `**Term**: definition` pairs → flashcard Q/A |
| `## Formulas` | regex on formula patterns | Formula name + expression → flashcard Q/A |
| `## Practice Questions` | `_extract_mcq()` | Full MCQ block with options + answer → exam questions |

### Flashcard Output Format

```python
@dataclass
class FlashcardData:
    question: str      # Front of card
    answer: str        # Back of card (source refs stripped)
    topic: str         # Short label for grouping
    chapter: int       # Chapter number
```

**Source reference cleanup:** `_strip_source_refs()` removes lines starting with `Chapter:`, `Part of:`, `Source:` from answers.

### Exam Question Output Format

```python
@dataclass
class MCQData:
    question: str          # Question text
    options: List[str]     # [a, b, c, d] answer choices
    correct: int           # Index of correct answer (0-3)
    explanation: str       # Why the correct answer is right
    topic: str
    chapter: int
```

---

## Database Schema (SQLite)

Located at `data/nexus_learn.db` (or `nexuslearn.db` depending on version)

### `flashcards` table
| Column | Type | Purpose |
|--------|------|---------|
| id | INTEGER PRIMARY KEY | Unique card ID |
| question | TEXT | Front of card |
| answer | TEXT | Back of card (source refs already stripped) |
| topic | TEXT | Grouping label |
| interval | REAL | Days since last review (Sm2) |
| repetition | INTEGER | How many times successfully recalled |
| ease_factor | REAL | Sm2 ease factor (default 2.5) |
| due_date | TEXT | ISO datetime when card is next due |
| next_review | TEXT | When to next review |

### `mcq` table
| Column | Type | Purpose |
|--------|------|---------|
| id | INTEGER PRIMARY KEY | Unique question ID |
| question | TEXT | Question text |
| options | TEXT | JSON array of choices |
| correct | INTEGER | Index of correct answer |
| explanation | TEXT | Why correct |

### `flashcard_logs` table
| Column | Type | Purpose |
|--------|------|---------|
| id | INTEGER PRIMARY KEY | Unique log entry |
| card_id | INTEGER | Foreign key to flashcards |
| rating | INTEGER | 0-4 (hard, okay, easy, etc.) |
| created_at | TEXT | When reviewed |

---

## Code Flow: How Flashcards Are Generated

```
main.py (app start)
  └── ui/flashcards.py (FlashcardSection.__init__)
        └── data/physics_content.py (PhysicsContentGenerator())
              └── _load_physics_files()
                    Reads all PHY 2048-Week*.md files from Obsidian vault
                    Parses YAML frontmatter (title, chapter)
                    Extracts markdown sections (concepts, formulas, questions)
              
              └── generate_flashcards(n)
                    For each week file:
                      1. _extract_concepts() → term/definition cards
                      2. _extract_formulas() → formula cards
                      3. _extract_key_points() → concept cards
                    _strip_source_refs() removes Chapter:/Part of:/Source: lines
                    Returns list[FlashcardData]
              
              └── db.py (add_flashcard_sm2)
                    Inserts cards into SQLite
                    Initializes Sm2 parameters (interval=1, repetition=0, ease=2.5)
```

## Code Flow: How Exam Questions Are Generated

```
main.py (app start)
  └── ui/exam.py (ExamSection.__init__)
        └── data/physics_content.py (PhysicsContentGenerator())
              └── generate_mcqs(n)
                    _extract_mcq() from each week file's "## Practice Questions"
                    Returns list[MCQData]
              
        └── ExamSection._show_question()
                    Displays ONE question at a time
                    Saves user's answer on selection
                    Next/Prev buttons navigate between questions
                    Progress bar shows position (e.g., "3/10")
                    Auto-saves when navigating away
```

---

## Known Quirks & Workarounds

| Issue | Cause | Fix |
|-------|-------|-----|
| UCF domains fail DNS | Browser sandbox can't resolve internal UCF DNS | Use local files or VPN |
| `tag_configure` crash | CustomTkinter bug on some Windows versions | Wrapped in try/except |
| Flashcard text shows source refs | Old code didn't strip them | `_strip_source_refs()` now handles this |
| Exam had no Next button | Original showed all questions | Patched to one-at-a-time with Next/Prev |
| Exam grading used wrong answer | Didn't track saved answer | Now uses `_saved_answer` attribute |

---

## File Locations

| File | Path | Purpose |
|------|------|---------|
| Main entry | `main.py` | App launcher |
| Launcher | `launcher.py` | Simple launcher |
| Vault parser | `data/vault_reader.py` | Generic Obsidian markdown parser |
| Physics parser | `data/physics_content.py` | Physics-specific content extraction |
| Database | `data/db.py` | SQLite + Sm2 logic |
| Flashcards UI | `ui/flashcards.py` | Flashcard review screen |
| Exam UI | `ui/exam.py` | Exam with Next/Prev navigation |
| Quiz UI | `ui/quiz.py` | Quiz mode |
| Dashboard UI | `ui/dashboard.py` | Home screen |
| Knowledge graph | `ui/knowledge_graph.py` | Force-directed graph |
| Progress UI | `ui/progress.py` | Analytics charts |

---

## Obsidian Vault Structure

```
C:/Users/sprje/Hermes_Work/Obsidian Vault/
├── RW/                    # Read/write (AI-accessible)
│   ├── Teacher Files/
│   │   ├── 03 Knowledge Map.md      # Concept dependencies
│   │   ├── 08 Knowledge Graph.md    # Main graph index
│   │   ├── Flashcard UI Design Research.md
│   │   └── Test Question UI Design Research.md
│   ├── PHY 2048-Week 01-Introduction.md
│   ├── PHY 2048-Week 02-1D Motion.md
│   ├── ... (10 week files total)
│   └── @Index.md                    # Vault index
├── RO/                    # Read-only (append only)
└── private/               # No AI access
```

**Three-tier access:**
- `RW/` — Full read/write, AI can read and modify
- `RO/` — Read-only, AI can append but not edit existing files
- `private/` — No AI access at all

---

## Recent Changes

1. **Flashcard text cleanup** — Added `_strip_source_refs()` to remove "Chapter:", "Part of:", "Source:" lines from displayed answers
2. **Exam navigation** — Added one-question-at-a-time view with Next/Prev buttons and progress bar
3. **Physics content parsing** — New `physics_content.py` module that extracts flashcards, MCQs, and FRQs from Obsidian markdown files
4. **Grading fix** — Exam now uses `_saved_answer` for accurate scoring
