# NexusLearn

A desktop study app for **PHY 2048** (College Physics) that reads from your **Obsidian vault** for flashcards, quizzes, and exams.

## Features

- **Flashcards** — SM-2 spaced repetition, auto-generated from Obsidian physics notes
- **Quiz Mode** — Random questions with immediate feedback
- **Exam Mode** — 10 MCQ + 10 FRQ, one-at-a-time navigation, auto-save
- **Knowledge Graph** — Visual concept dependency map
- **Progress Tracking** — Analytics with mastery breakdowns

## Quick Start

```bash
pip install customtkinter matplotlib Pillow
python main.py
```

## How It Works

NexusLearn reads **markdown files** from your Obsidian vault:
- `PHY 2048-Week NN-Topic.md` files in `RW/` are parsed for concepts, formulas, and questions
- Flashcard Q/A pairs, MCQs, and FRQs are extracted automatically
- Source references ("Chapter 5: Newton's Laws") are stripped from displayed answers
- Results stored in a local SQLite database with Sm2 spaced repetition

## Documentation

| Document | What It Covers |
|----------|---------------|
| [DESIGN.md](DESIGN.md) | **Full API reference** — file format conventions, data models, code flow, DB schema, quirks, file locations |
| [README.md](README.md) | This file — overview, setup, features |

## Architecture Overview

```
Obsidian Vault (RW/)
  └── PHY 2048-Week*.md files
        └── physics_content.py parses → FlashcardData, MCQData, FRQData
              └── db.py stores in SQLite + Sm2
                    └── ui/flashcards.py, ui/exam.py, ui/quiz.py display content
```

## File Structure

```
main.py              # App launcher
launcher.py          # Simple launcher
data/
  physics_content.py # Content parser (vault → Q/A)
  vault_reader.py    # Generic Obsidian markdown parser
  db.py              # SQLite + Sm2 logic
ui/
  flashcards.py      # Flashcard review screen
  exam.py            # Exam with Next/Prev navigation
  quiz.py            # Quiz mode
  dashboard.py       # Home screen
  progress.py        # Analytics charts
  knowledge_graph.py # Force-directed graph
requirements.txt     # Dependencies
```

## Dependencies

```
customtkinter   # UI framework
matplotlib      # Charts/graphs
PIL (Pillow)    # Image handling
sqlite3         # Built-in Python
```

## Obsidian Vault Setup

NexusLearn expects your Obsidian vault at:
```
C:/Users/sprje/Hermes_Work/Obsidian Vault/RW/
```

Physics week files should follow this naming:
```
RW/PHY 2048-Week 01-Introduction.md
RW/PHY 2048-Week 02-1D Motion.md
...
```

Each file uses YAML frontmatter and markdown sections:
```yaml
---
title: "Week 5: Newton's Laws"
chapter: 5
---
```

## Color Theme

- Background: `#0F172A` (Dark slate)
- Card: `#1E293B` (Slate)
- Accent: `#7C3AED` (Purple-violet)
- Text: `#F1F5F9` (Light) / `#94A3B8` (Secondary)

## Development

- All flashcard content is **generated from Obsidian notes** — no hardcoded data
- To add new content, create/update `PHY 2048-Week*.md` files in your vault
- Flashcards are regenerated on app start from the latest vault state
