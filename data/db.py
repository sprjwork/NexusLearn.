"""
SQLite database for local progress tracking.
Stores quiz results, exam scores, flashcard SRS data, and session logs.
"""
import sqlite3
import os
import json
from datetime import datetime, timedelta, date
from typing import Optional, Any, Set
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
        self._migrate(conn)
        conn.close()

    def _migrate(self, conn):
        """Add card_key, question, answer columns and reviews table."""
        cols = {r['name'] for r in conn.execute("PRAGMA table_info(flashcards)").fetchall()}
        for col in ('card_key', 'question', 'answer'):
            if col not in cols:
                conn.execute(f"ALTER TABLE flashcards ADD COLUMN {col} TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_flashcard_key ON flashcards(card_key)")
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                card_key TEXT NOT NULL,
                source TEXT NOT NULL,
                quality INTEGER NOT NULL,
                prev_interval REAL, prev_ease REAL,
                prev_reps INTEGER, prev_lapses INTEGER, prev_next_review TEXT,
                reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_reviews_key ON reviews(card_key);
        ''')
        conn.commit()

    # --- Flashcards ---
    def get_due_cards(self) -> list[dict]:
        """Get all flashcards due for review."""
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        conn = self._get_conn()
        rows = conn.execute(
            'SELECT * FROM flashcards WHERE next_review <= ? AND question IS NOT NULL ORDER BY interval ASC',
            (now,)
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_due_cards_by_subject(self, subject: str) -> list[dict]:
        """Get flashcards due for review, filtered by subject."""
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        conn = self._get_conn()
        rows = conn.execute(
            'SELECT * FROM flashcards WHERE subject = ? AND next_review <= ? AND question IS NOT NULL ORDER BY interval ASC',
            (subject, now)
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def known_card_keys(self) -> Set[str]:
        """Return the set of card_key values stored in flashcards."""
        conn = self._get_conn()
        rows = conn.execute("SELECT card_key FROM flashcards WHERE card_key IS NOT NULL").fetchall()
        conn.close()
        return {r['card_key'] for r in rows}

    def record_review(self, subject, topic, question, answer, quality, source="flashcard"):
        """Create the card on first sight, then schedule it. Returns (state, next_date).

        quality is AGAIN/HARD/GOOD/EASY (2/3/4/5).
        """
        from data.srs import CardState, schedule, make_card_key

        key = make_card_key(subject, question)
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        conn = self._get_conn()
        try:
            row = conn.execute("SELECT * FROM flashcards WHERE card_key=?", (key,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO flashcards (topic, subject, question, answer, card_key, "
                    "interval, ease_factor, repetitions, lapses, next_review) "
                    "VALUES (?, ?, ?, ?, ?, 0, 2.5, 0, 0, ?)",
                    (topic, subject, question, answer, key, now))
                row = conn.execute("SELECT * FROM flashcards WHERE card_key=?", (key,)).fetchone()

            old = CardState(row['interval'], row['ease_factor'], row['repetitions'], row['lapses'])
            new, next_date = schedule(old, quality)

            conn.execute(
                "INSERT INTO reviews (card_key, source, quality, prev_interval, prev_ease, "
                "prev_reps, prev_lapses, prev_next_review) VALUES (?,?,?,?,?,?,?,?)",
                (key, source, quality, old.interval, old.ease, old.reps, old.lapses,
                 row['next_review']))
            conn.execute(
                "UPDATE flashcards SET interval=?, ease_factor=?, repetitions=?, lapses=?, "
                "last_review=?, next_review=? WHERE card_key=?",
                (new.interval, new.ease, new.reps, new.lapses, now,
                 next_date.strftime('%Y-%m-%d 00:00'), key))
            conn.commit()
            return new, next_date
        finally:
            conn.close()

    def review_card(self, card_id: int, quality: int):
        """DEPRECATED — kept for backward compatibility. Uses topic/subject to find card."""
        conn = self._get_conn()
        row = conn.execute('SELECT * FROM flashcards WHERE id = ?', (card_id,)).fetchone()
        if not row:
            conn.close()
            return
        self.record_review(row['subject'], row['topic'],
                           row['question'] or row.get('card_text', ''),
                           row.get('answer', ''), quality, source="flashcard")
        conn.close()

    def review_flashcard_by_topic(self, topic: str, subject: str, quality: int):
        """DEPRECATED — kept for backward compatibility. Uses topic/subject to find card."""
        conn = self._get_conn()
        row = conn.execute(
            'SELECT id, interval, ease_factor, repetitions, question, answer, card_text FROM flashcards WHERE topic=? AND subject=?',
            (topic, subject)
        ).fetchone()
        if not row:
            conn.close()
            return
        q_text = row.get('question') or row.get('card_text', '')
        a_text = row.get('answer', '')
        if q_text:
            self.record_review(subject, topic, q_text, a_text, quality, source="flashcard")
        conn.close()

    def add_flashcard(self, topic: str, subject: str, card_text: str = "",
                      question: str = "", answer: str = "") -> int:
        conn = self._get_conn()
        cur = conn.execute(
            'INSERT INTO flashcards (topic, subject, card_text, question, answer, interval, ease_factor, '
            'repetitions, next_review) VALUES (?, ?, ?, ?, ?, 0, 2.5, 0, ?)',
            (topic, subject, card_text, question, answer, datetime.now().strftime('%Y-%m-%d %H:%M'))
        )
        conn.commit()
        conn.close()
        return cur.lastrowid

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
        cur = conn.execute(
            'INSERT INTO exam_results (topic, subject, score, total, correct, time_taken, date, answers) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (topic, subject, score, total, correct, time_taken,
             datetime.now().strftime('%Y-%m-%d %H:%M'),
             json.dumps(answers) if answers else None)
        )
        conn.commit()
        conn.close()
        return cur.lastrowid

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

    # ── Mastery helpers ──────────────────────────────────────────────

    def get_review_events(self, subject_name: str, topic_name: str):
        """Return review events for one topic (reviews + exam + quiz).

        Returns list of dicts: {quality, source, when}
        """
        try:
            rows = self._get_conn().execute(
                "SELECT quality, source, timestamp FROM reviews "
                "WHERE subject=? AND topic=? ORDER BY timestamp",
                (subject_name, topic_name),
            ).fetchall()
        except Exception:
            rows = []

        events = []
        for row in rows:
            ts = row[2]
            if isinstance(ts, str):
                try:
                    ts = datetime.fromisoformat(ts)
                except Exception:
                    ts = datetime.now()
            elif isinstance(ts, (int, float)):
                ts = datetime.fromtimestamp(ts)
            events.append({
                "quality": row[0],
                "source": row[1] or "flashcard",
                "when": ts,
            })

        # Also pull from exam_results questions (JSON)
        try:
            exam_rows = self._get_conn().execute(
                "SELECT exam_data FROM exam_results "
                "WHERE subject=? ORDER BY date DESC",
                (subject_name,),
            ).fetchall()
        except Exception:
            exam_rows = []

        for erow in exam_rows:
            try:
                data = json.loads(erow[0]) if isinstance(erow[0], str) else erow[0]
            except (json.JSONDecodeError, TypeError):
                continue
            for q in data.get("questions", []):
                if q.get("topic") != topic_name:
                    continue
                is_correct = q.get("is_correct", False)
                quality = 4 if is_correct else 2
                try:
                    when = datetime.fromisoformat(data.get("date", datetime.now().isoformat()))
                except Exception:
                    when = datetime.now()
                events.append({
                    "quality": quality,
                    "source": "exam",
                    "when": when,
                })

        return events
