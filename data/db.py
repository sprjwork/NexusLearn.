"""
SQLite database for local progress tracking.
Stores quiz results, exam scores, flashcard SRS data, and session logs.
"""
import sqlite3
import os
import json
from datetime import datetime, timedelta
from typing import Optional, Any
from dataclasses import dataclass, asdict


@dataclass
class QuizAttempt:
    topic: str
    subject: str
    score: float  # 0-100
    total: int
    correct: int
    date: str
    hints_used: int = 0

@dataclass
class ExamResult:
    topic: str
    subject: str
    score: float
    total: int
    correct: int
    time_taken: int  # seconds
    date: str
    answers: list = None  # {question, correct_answer, user_answer, is_correct}

@dataclass
class FlashcardState:
    topic: str
    subject: str
    interval: float  # days until next review
    ease_factor: float  # 2.0+ (Sm2 algorithm)
    repetitions: int
    last_review: str
    next_review: str
    lapses: int = 0


class ProgressDB:
    """Manages SQLite database for teaching progress."""

    def __init__(self, db_path: str = None):  # type: ignore
        if db_path is None:
            app_dir = os.path.dirname(os.path.abspath(__file__))
            db_path = os.path.join(app_dir, 'nexus_learn.db')
        self.db_path = db_path
        self._init_db()

    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def init_db(self):
        """Public interface to initialize database (calls _init_db)."""
        self._init_db()

    def _init_db(self):
        conn = self._get_conn()
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                subject TEXT NOT NULL,
                score REAL NOT NULL,
                total INTEGER NOT NULL,
                correct INTEGER NOT NULL,
                date TEXT NOT NULL,
                hints_used INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS exam_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                subject TEXT NOT NULL,
                score REAL NOT NULL,
                total INTEGER NOT NULL,
                correct INTEGER NOT NULL,
                time_taken INTEGER NOT NULL,
                date TEXT NOT NULL,
                answers TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS flashcards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                subject TEXT NOT NULL,
                card_text TEXT,
                interval REAL DEFAULT 0,
                ease_factor REAL DEFAULT 2.5,
                repetitions INTEGER DEFAULT 0,
                lapses INTEGER DEFAULT 0,
                last_review TEXT,
                next_review TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS session_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                topic TEXT,
                subject TEXT,
                details TEXT,
                date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_quiz_date ON quiz_attempts(date);
            CREATE INDEX IF NOT EXISTS idx_exam_date ON exam_results(date);
            CREATE INDEX IF NOT EXISTS idx_flashcard_review ON flashcards(next_review);
        ''')
        conn.commit()
        conn.close()

    # --- Quiz ---
    def add_quiz(self, topic: str, subject: str, score: float,
                 total: int, correct: int, hints: int = 0) -> int:
        conn = self._get_conn()
        cur = conn.execute(
            'INSERT INTO quiz_attempts (topic, subject, score, total, correct, date, hints_used) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (topic, subject, score, total, correct,
             datetime.now().strftime('%Y-%m-%d %H:%M'), hints)
        )
        conn.commit()
        conn.close()
        return cur.lastrowid

    def get_quiz_history(self, topic: Optional[str] = None, limit: int = 20) -> list:  # type: ignore
        conn = self._get_conn()
        if topic:
            rows = conn.execute(
                'SELECT * FROM quiz_attempts WHERE topic = ? ORDER BY date DESC LIMIT ?',
                (topic, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                'SELECT * FROM quiz_attempts ORDER BY date DESC LIMIT ?',
                (limit,)
            ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # --- Exams ---
    def add_exam(self, topic: str, subject: str, score: float,
                 total: int, correct: int, time_taken: int,
                 answers: Optional[list] = None) -> int:  # type: ignore
        conn = self._get_conn()
        conn.execute(
            'INSERT INTO exam_results (topic, subject, score, total, correct, time_taken, date, answers) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (topic, subject, score, total, correct, time_taken,
             datetime.now().strftime('%Y-%m-%d %H:%M'),
             json.dumps(answers) if answers else None)
        )
        conn.commit()
        conn.close()
        return conn.execute('SELECT last_insert_rowid()').fetchone()[0]

    def get_exam_history(self, topic: Optional[str] = None, limit: int = 20) -> list:  # type: ignore
        conn = self._get_conn()
        if topic:
            rows = conn.execute(
                'SELECT * FROM exam_results WHERE topic = ? ORDER BY date DESC LIMIT ?',
                (topic, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                'SELECT * FROM exam_results ORDER BY date DESC LIMIT ?',
                (limit,)
            ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # --- Flashcards ---
    def get_due_cards(self) -> list[dict]:
        """Get all flashcards due for review."""
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        conn = self._get_conn()
        rows = conn.execute(
            'SELECT * FROM flashcards WHERE next_review <= ? ORDER BY interval ASC',
            (now,)
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def review_card(self, card_id: int, quality: int):
        """
        Review a flashcard with Sm2 quality (0-5):
        0=blackout, 1=hard, 2=pass, 3=easy, 4=perfect, 5=easiest
        """
        conn = self._get_conn()
        row = conn.execute('SELECT * FROM flashcards WHERE id = ?', (card_id,)).fetchone()
        if not row:
            conn.close()
            return

        row = dict(row)
        ease = row['ease_factor']
        reps = row['repetitions']
        interval = row['interval']

        # Sm2 algorithm
        if quality < 3:
            reps = 0
            interval = 0
        else:
            reps += 1
            if reps == 1:
                interval = 1
            elif reps == 2:
                interval = 6
            else:
                interval = round(interval * ease)

        # Adjust ease factor
        ease = max(1.3, ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)))

        # Calculate next review
        next_date = datetime.now() + timedelta(days=interval)
        if interval == 0:
            next_date = datetime.now()  # Review immediately

        conn.execute(
            'UPDATE flashcards SET interval=?, ease_factor=?, repetitions=?, lapses=?, '
            'last_review=?, next_review=? WHERE id=?',
            (interval, ease, reps,
             row['lapses'] if quality < 3 else row['lapses'],
             datetime.now().strftime('%Y-%m-%d %H:%M'),
             next_date.strftime('%Y-%m-%d %H:%M'),
             card_id)
        )
        conn.commit()
        conn.close()

    def close(self):
        """Close any open database connections."""
        pass  # Connections are created/closed per operation

    def add_flashcard(self, topic: str, subject: str, card_text: str = "") -> int:
        conn = self._get_conn()
        cur = conn.execute(
            'INSERT INTO flashcards (topic, subject, card_text, interval, ease_factor, '
            'repetitions, next_review) VALUES (?, ?, ?, 0, 2.5, 0, ?)',
            (topic, subject, card_text, datetime.now().strftime('%Y-%m-%d %H:%M'))
        )
        conn.commit()
        conn.close()
        return cur.lastrowid

    def review_flashcard_by_topic(self, topic: str, subject: str, quality: int):
        """Review a flashcard by topic/subject (for spaced repetition)."""
        conn = self._get_conn()
        row = conn.execute(
            'SELECT id, interval, ease_factor, repetitions FROM flashcards WHERE topic=? AND subject=?',
            (topic, subject)
        ).fetchone()

        if not row:
            conn.close()
            return

        card_id = row['id']
        interval = row['interval']
        ease = row['ease_factor']
        reps = row['repetitions']

        if quality < 3:
            interval = 1
            reps = 0
            ease = max(1.3, ease - 0.2)
        else:
            reps += 1
            if reps == 1:
                interval = 1
            elif reps == 2:
                interval = 6
            else:
                interval = max(1, int(interval * ease))

        ease += (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
        ease = max(1.3, ease)

        today = datetime.now().date()
        next_date = today + timedelta(days=max(1, interval))

        conn.execute(
            'UPDATE flashcards SET interval=?, ease_factor=?, repetitions=?, last_review=?, next_review=? WHERE id=?',
            (interval, ease, reps,
             datetime.now().strftime('%Y-%m-%d %H:%M'),
             next_date.strftime('%Y-%m-%d %H:%M'),
             card_id)
        )
        conn.commit()
        conn.close()

    def get_all_flashcards(self) -> list[dict]:
        conn = self._get_conn()
        rows = conn.execute('SELECT * FROM flashcards ORDER BY next_review ASC').fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def delete_flashcard(self, card_id: int):
        conn = self._get_conn()
        conn.execute('DELETE FROM flashcards WHERE id = ?', (card_id,))
        conn.commit()
        conn.close()

    # --- Stats ---
    def get_overview_stats(self) -> dict:
        conn = self._get_conn()

        # Quiz stats
        quiz_row = conn.execute(
            'SELECT AVG(score) as avg_score, COUNT(*) as total_quizzes '
            'FROM quiz_attempts'
        ).fetchone()

        # Exam stats
        exam_row = conn.execute(
            'SELECT AVG(score) as avg_score, COUNT(*) as total_exams '
            'FROM exam_results'
        ).fetchone()

        # Flashcard stats
        flash_row = conn.execute(
            'SELECT COUNT(*) as total, SUM(CASE WHEN next_review <= datetime("now") THEN 1 ELSE 0 END) as due '
            'FROM flashcards'
        ).fetchone()

        # Streak: days with any activity
        streak = conn.execute(
            'SELECT COUNT(DISTINCT DATE(date)) as streak FROM ( '
            'SELECT DISTINCT DATE(date) as date FROM quiz_attempts '
            'UNION '
            'SELECT DISTINCT DATE(date) as date FROM exam_results) '
            'ORDER BY date DESC'
        ).fetchone()

        # Recent activity (last 7 days)
        week_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        recent = conn.execute(
            "SELECT type, COUNT(*) as count FROM session_log "
            "WHERE date >= ? GROUP BY type",
            (week_ago,)
        ).fetchall()

        conn.close()

        return {
            'quiz_avg': round(quiz_row['avg_score'], 1) if quiz_row and quiz_row['avg_score'] else None,
            'quiz_count': quiz_row['total_quizzes'] if quiz_row else 0,
            'exam_avg': round(exam_row['avg_score'], 1) if exam_row and exam_row['avg_score'] else None,
            'exam_count': exam_row['total_exams'] if exam_row else 0,
            'flashcard_total': flash_row['total'],
            'flashcard_due': flash_row['due'],
            'streak': streak['streak'] if streak else 0,
            'recent_activity': [dict(r) for r in recent],
        }

    # --- Settings ---
    def get_setting(self, key: str, default=None):
        conn = self._get_conn()
        row = conn.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
        conn.close()
        return row['value'] if row else default

    def set_setting(self, key: str, value: str):
        conn = self._get_conn()
        conn.execute(
            'INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)',
            (key, value)
        )
        conn.commit()
        conn.close()

    # --- Session logging ---
    def log_session(self, type: str, topic: Optional[str] = None, subject: Optional[str] = None,  # type: ignore
                    details: Optional[str] = None):  # type: ignore
        conn = self._get_conn()
        conn.execute(
            'INSERT INTO session_log (type, topic, subject, details) VALUES (?, ?, ?, ?)',
            (type, topic, subject, details)
        )
        conn.commit()
        conn.close()
