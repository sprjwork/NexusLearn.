# NexusLearn - Personal Teaching Desktop App

A dark-themed desktop application for learning, built with Python, CustomTkinter, and Matplotlib. Integrates with your Obsidian vault for knowledge management.

## Features

- **Dashboard**: Overview of progress, stats, spaced repetition schedule, and recent activity
- **Knowledge Graph**: Interactive force-directed graph showing concept dependencies and mastery levels
- **Quiz Mode**: Practice quizzes with random questions from your vault
- **Exam Mode**: Simulated exams with scoring and progress tracking
- **Flashcards**: Spaced repetition flashcards with automatic review scheduling
- **Progress Tracking**: Detailed analytics with charts and mastery breakdowns
- **Teach Mode**: AI teacher integration (placeholder)

## Installation

Requires Python 3.10+. Install dependencies:

```bash
pip install customtkinter matplotlib
```

## Usage

Run the app:

```bash
python main.py
```

Or use the launcher:

```bash
python launcher.py
```

## Vault Integration

By default, NexusLearn reads from:
```
C:\Users\sprje\Hermes_Work\Obsidian Vault\RW\Teacher Files\
```

Place your study materials in this directory:
- `*.md` files are parsed as topics
- `03 Knowledge Map.md` contains dependency information
- Topic mastery levels: green (mastered), yellow (developing), red (struggling), white (not started)

## Project Structure

```
NexusLearn/
├── main.py              # Main application window
├── launcher.py          # Simple launcher
├── data/
│   ├── vault_reader.py  # Obsidian vault parser
│   └── db.py            # SQLite database layer
├── ui/
│   ├── dashboard.py     # Dashboard view
│   ├── knowledge_graph.py # Knowledge graph view
│   ├── quiz.py          # Quiz mode view
│   ├── exam.py          # Exam mode view
│   ├── flashcards.py    # Flashcard view
│   └── progress.py      # Progress tracking view
└── requirements.txt     # Dependencies
```

## Database

The app uses SQLite to store:
- Flashcards with spaced repetition data
- Quiz attempts and scores
- Exam attempts and scores
- Study activity history

## Color Theme

- Background: `#0F172A` (Dark slate)
- Card: `#1E293B` (Slate)
- Accent: `#7C3AED` (Purple-violet)
- Text: `#F1F5F9` (Light) / `#94A3B8` (Secondary)

## Future Features

- AI teacher integration (Teacher Mode)
- More quiz question types
- Study streaks and rewards
- Cross-subject analytics
- Export/import study progress
- Plugin system for custom question types
