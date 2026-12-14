"""
SQLite database for local progress tracking.
Stores quiz results, exam scores, flashcard SRS data, and session logs.

Connection management:
- One short-lived connection per operation (thread-local).
- _db() is a context manager: commits on success, rolls back on error, always closes.
- Nested calls join the outer transaction (thread-local conn).
- PRAGMA journal_mode=WAL runs once during _init_db (persistent per DB file).
"""
import sqlite3
import os
import json
import threading
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, date
from typing import Optional, Any, Set
from dataclasses import dataclass, asdict
from data.keys import normalize_subject, ALL_SUBJECTS, MIXED_TOPIC, UNKNOWN_SUBJECT
from data.activity import build_series, current_streak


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
        self._local = threading.local()      # one active connection per thread
        self._backup_once()
        self._init_db()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10)   # wait up to 10s on busy DB
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _db(self):
        """Commit on success, roll back on error, always close.
        If this thread is already inside a transaction, join it instead."""
        outer = getattr(self._local, "conn", None)
        if outer is not None:
            yield outer
            return

        conn = self._connect()
        self._local.conn = conn
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            self._local.conn = None
            conn.close()

    def transaction(self):
        """Public: make several db calls atomic.

        with db.transaction():
            db.add_quiz(...); db.log_session(...)
        """
        return self._db()

    def close(self):
        """Nothing to close: connections live only inside ``with self._db()`` blocks."""

    def _backup_once(self):
        bak = self.db_path + ".bak"
        if os.path.exists(self.db_path) and not os.path.exists(bak):
            with closing(sqlite3.connect(self.db_path)) as src, \
                 closing(sqlite3.connect(bak)) as dst:
                src.backup(dst)

    def init_db(self):
        """Public interface to initialize database (calls _init_db)."""
        self._init_db()

    def _init_db(self):
        with self._db() as conn:
            conn.execute("PRAGMA journal_mode=WAL")      # persistent, set once
            conn.executescript("""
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
                    qtype TEXT,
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
                    card_key TEXT,
                    question TEXT,
                    answer TEXT,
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
                CREATE INDEX IF NOT EXISTS idx_flashcard_key ON flashcards(card_key);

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

                CREATE TABLE IF NOT EXISTS question_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_type TEXT NOT NULL,
                    session_id INTEGER NOT NULL,
                    subject TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    question TEXT,
                    credit REAL NOT NULL,
                    hints INTEGER DEFAULT 0,
                    skipped INTEGER DEFAULT 0,
                    answered_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_qr_subject ON question_results(subject, topic);
            """)
            self._migrate(conn)

    def _migrate(self, conn):
        """Add card_key, question, answer columns and reviews table."""
        qtypes = ('MCQ Only', 'FRQ Only', 'Both (MCQ + FRQ)')
        marks = ','.join('?' * len(qtypes))

        # Add missing flashcard columns
        cols = {r['name'] for r in conn.execute("PRAGMA table_info(flashcards)").fetchall()}
        for col in ('card_key', 'question', 'answer'):
            if col not in cols:
                conn.execute(f"ALTER TABLE flashcards ADD COLUMN {col} TEXT")

        # Reviews table (idempotent via IF NOT EXISTS)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS _reviews_migrate (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                card_key TEXT NOT NULL,
                source TEXT NOT NULL,
                quality INTEGER NOT NULL,
                prev_interval REAL, prev_ease REAL,
                prev_reps INTEGER, prev_lapses INTEGER, prev_next_review TEXT,
                reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_reviews_key ON _reviews_migrate(card_key);
        """)

        # --- key repair: add qtype column to exam_results if missing ---
        ecols = {r['name'] for r in conn.execute("PRAGMA table_info(exam_results)").fetchall()}
        if 'qtype' not in ecols:
            conn.execute("ALTER TABLE exam_results ADD COLUMN qtype TEXT")

        # Migrate old labels
        conn.execute(f"UPDATE exam_results SET qtype = subject, subject = ? "
                     f"WHERE subject IN ({marks})", (UNKNOWN_SUBJECT, *qtypes))
        conn.execute("UPDATE quiz_attempts SET topic = ? WHERE topic IN ('quiz-session','mixed')",
                     (MIXED_TOPIC,))
        conn.execute("UPDATE exam_results SET topic = ? WHERE topic = 'exam-session'",
                     (MIXED_TOPIC,))
        conn.execute("UPDATE exam_results SET qtype = ? WHERE qtype IS NULL AND subject IS NOT NULL",
                     (MIXED_TOPIC,))
        conn.execute("UPDATE exam_results SET qtype = 'MCQ Only' WHERE qtype IS NULL")
        conn.execute("UPDATE exam_results SET topic = 'Mixed' WHERE topic = 'exam-session'")

        # one label for "everything"
        for table in ('quiz_attempts', 'exam_results', 'session_log'):
            conn.execute(f"UPDATE {table} SET subject = ? "
                         f"WHERE LOWER(subject) IN ('all','all topics','all subjects')",
                         (ALL_SUBJECTS,))
        # session_log: quiz put its subject in `topic`; exam put the question type there
        conn.execute("UPDATE session_log SET subject = topic, topic = NULL "
                     "WHERE type = 'quiz' AND subject IS NULL AND topic IS NOT NULL")
        conn.execute(f"UPDATE session_log SET details = topic, topic = NULL "
                     f"WHERE type = 'exam' AND topic IN ({marks})", qtypes)

    # --- Flashcards ---
    def get_due_cards(self) -> list[dict]:
        """Get all flashcards due for review."""
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        with self._db() as conn:
            rows = conn.execute(
                'SELECT * FROM flashcards WHERE next_review <= ? AND question IS NOT NULL ORDER BY interval ASC',
                (now,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_due_cards_by_subject(self, subject: str) -> list[dict]:
        """Get flashcards due for review, filtered by subject."""
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        with self._db() as conn:
            rows = conn.execute(
                'SELECT * FROM flashcards WHERE subject = ? AND next_review <= ? AND question IS NOT NULL ORDER BY interval ASC',
                (subject, now)
            ).fetchall()
            return [dict(r) for r in rows]

    def known_card_keys(self) -> Set[str]:
        """Return the set of card_key values stored in flashcards."""
        with self._db() as conn:
            rows = conn.execute("SELECT card_key FROM flashcards WHERE card_key IS NOT NULL").fetchall()
            return {r['card_key'] for r in rows}

    def record_review(self, subject, topic, question, answer, quality, source="flashcard"):
        """Create the card on first sight, then schedule it. Returns (state, next_date).

        quality is AGAIN/HARD/GOOD/EASY (2/3/4/5).

        The log insert and card update commit together or not at all.
        """
        if normalize_subject(subject) == ALL_SUBJECTS:
            raise ValueError("record_review needs a real subject, not an 'all' filter label")
        from data.srs import CardState, schedule, make_card_key

        key = make_card_key(subject, question)
        now = datetime.now().strftime('%Y-%m-%d %H:%M')

        with self._db() as conn:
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
            return new, next_date

    def review_card(self, card_id: int, quality: int):
        """DEPRECATED — kept for backward compatibility. Uses topic/subject to find card."""
        with self._db() as conn:
            row = conn.execute('SELECT * FROM flashcards WHERE id = ?', (card_id,)).fetchone()
            if not row:
                return
            self.record_review(row['subject'], row['topic'],
                               row['question'] or row.get('card_text', ''),
                               row.get('answer', ''), quality, source="flashcard")

    def review_flashcard_by_topic(self, topic: str, subject: str, quality: int):
        """DEPRECATED — kept for backward compatibility. Uses topic/subject to find card."""
        with self._db() as conn:
            row = conn.execute(
                'SELECT id, interval, ease_factor, repetitions, question, answer, card_text FROM flashcards WHERE topic=? AND subject=?',
                (topic, subject)
            ).fetchone()
            if not row:
                return
            q_text = row.get('question') or row.get('card_text', '')
            a_text = row.get('answer', '')
            if q_text:
                self.record_review(subject, topic, q_text, a_text, quality, source="flashcard")

    def add_flashcard(self, topic: str, subject: str, card_text: str = "",
                      question: str = "", answer: str = "") -> int:
        with self._db() as conn:
            cur = conn.execute(
                'INSERT INTO flashcards (topic, subject, card_text, question, answer, interval, ease_factor, '
                'repetitions, next_review) VALUES (?, ?, ?, ?, ?, 0, 2.5, 0, ?)',
                (topic, subject, card_text, question, answer, datetime.now().strftime('%Y-%m-%d %H:%M'))
            )
            return cur.lastrowid

    # --- Quiz ---
    def add_quiz(self, topic, subject, score, total, correct, hints=0) -> int:
        topic = (topic or "").strip() or MIXED_TOPIC
        with self._db() as conn:
            cur = conn.execute(
                'INSERT INTO quiz_attempts (topic, subject, score, total, correct, date, hints_used) '
                'VALUES (?, ?, ?, ?, ?, ?, ?)',
                (topic, normalize_subject(subject), score, total, correct,
                 datetime.now().strftime('%Y-%m-%d %H:%M'), hints))
            return cur.lastrowid

    def get_quiz_history(self, topic: Optional[str] = None, limit: int = 20) -> list:  # type: ignore
        with self._db() as conn:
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
            return [dict(r) for r in rows]

    # --- Exams ---
    def add_exam(self, topic, subject, score, total, correct, time_taken,
                 answers=None, qtype=None) -> int:
        topic = (topic or "").strip() or MIXED_TOPIC
        with self._db() as conn:
            cur = conn.execute(
                'INSERT INTO exam_results (topic, subject, score, total, correct, time_taken, '
                'date, answers, qtype) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (topic, normalize_subject(subject), score, total, correct, time_taken,
                 datetime.now().strftime('%Y-%m-%d %H:%M'),
                 json.dumps(answers) if answers else None, qtype))
            return cur.lastrowid

    def get_exam_history(self, topic: Optional[str] = None, limit: int = 20) -> list:  # type: ignore
        with self._db() as conn:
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
            return [dict(r) for r in rows]

    # --- Stats ---

    def get_daily_activity(self, days: int = 14) -> list:
        start = (date.today() - timedelta(days=days - 1)).isoformat()
        with self._db() as conn:
            cards = {r[0]: r[1] for r in conn.execute(
                "SELECT date(reviewed_at, 'localtime') AS day, COUNT(*) FROM reviews "
                "WHERE source = 'flashcard' AND date(reviewed_at, 'localtime') >= ? "
                "GROUP BY day", (start,))}
            questions = {r[0]: r[1] for r in conn.execute(
                "SELECT date(answered_at) AS day, COUNT(*) FROM question_results "
                "WHERE skipped = 0 AND date(answered_at) >= ? GROUP BY day", (start,))}
        return build_series(cards, questions, days)

    def get_active_days(self) -> set:
        """Every day with any activity, including sessions from before this update."""
        with self._db() as conn:
            rows = conn.execute(
                "SELECT date(reviewed_at, 'localtime') FROM reviews "
                "UNION SELECT date(answered_at) FROM question_results "
                "UNION SELECT date(date) FROM quiz_attempts "
                "UNION SELECT date(date) FROM exam_results").fetchall()
            return {date.fromisoformat(r[0]) for r in rows if r[0]}

    def get_streak(self) -> int:
        return current_streak(self.get_active_days())

    def get_overview_stats(self) -> dict:
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        with self._db() as conn:
            quiz = conn.execute('SELECT AVG(score) AS avg, COUNT(*) AS n FROM quiz_attempts').fetchone()
            exam = conn.execute('SELECT AVG(score) AS avg, COUNT(*) AS n FROM exam_results').fetchone()
            cards = conn.execute(
                'SELECT COUNT(*) AS total, COALESCE(SUM(next_review <= ?), 0) AS due '
                'FROM flashcards WHERE card_key IS NOT NULL', (now,)).fetchone()
            reviewed = conn.execute(
                "SELECT COUNT(*) FROM reviews WHERE source = 'flashcard'").fetchone()[0]
        return {
            'quiz_avg': round(quiz['avg'], 1) if quiz['avg'] is not None else None,
            'quiz_count': quiz['n'],
            'exam_avg': round(exam['avg'], 1) if exam['avg'] is not None else None,
            'exam_count': exam['n'],
            'flashcard_total': cards['total'],
            'flashcard_due': cards['due'],
            'flashcards_reviewed': reviewed,
            'streak': self.get_streak(),
        }

    # --- Settings ---
    def get_setting(self, key: str, default=None):
        with self._db() as conn:
            row = conn.execute('SELECT value FROM settings WHERE key = ?', (key,)).fetchone()
            return row['value'] if row else default

    def set_setting(self, key: str, value: str):
        with self._db() as conn:
            conn.execute(
                'INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)',
                (key, value)
            )

    # --- Session logging ---
    def log_session(self, type, topic=None, subject=None, details=None):
        with self._db() as conn:
            conn.execute(
                'INSERT INTO session_log (type, topic, subject, details) VALUES (?, ?, ?, ?)',
                (type, topic, normalize_subject(subject) if subject else None, details))

    # --- Question-level results ---
    def add_question_results(self, session_type, session_id, rows):
        """Store per-question results for stats."""
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        with self._db() as conn:
            conn.executemany(
                "INSERT INTO question_results (session_type, session_id, subject, topic, "
                "question, credit, hints, skipped, answered_at) VALUES (?,?,?,?,?,?,?,?,?)",
                [(session_type, session_id, normalize_subject(r['subject']), r['topic'],
                  r.get('question', ''), float(r['credit']), int(r.get('hints', 0)),
                  int(bool(r.get('skipped'))), now) for r in rows])

    def get_subject_stats(self):
        """Per-subject accuracy."""
        with self._db() as conn:
            rows = conn.execute(
                "SELECT subject, COUNT(*) AS answered, ROUND(100.0 * AVG(credit), 1) AS avg_pct, "
                "COUNT(DISTINCT topic) AS topics, MAX(answered_at) AS last_activity "
                "FROM question_results WHERE skipped = 0 GROUP BY subject ORDER BY subject"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_topic_stats(self, subject=None):
        """Per-topic accuracy, weakest first."""
        with self._db() as conn:
            sql = ("SELECT subject, topic, COUNT(*) AS answered, "
                   "ROUND(100.0 * AVG(credit), 1) AS avg_pct FROM question_results "
                   "WHERE skipped = 0 ")
            args = ()
            if subject:
                sql += "AND subject = ? "
                args = (normalize_subject(subject),)
            rows = conn.execute(sql + "GROUP BY subject, topic ORDER BY avg_pct ASC", args).fetchall()
            return [dict(r) for r in rows]

    # ── Mastery helpers ──────────────────────────────────────────────

    def get_review_events(self, subject_name: str, topic_name: str):
        """Return review events for one topic (reviews + exam + quiz).

        Returns list of dicts: {quality, source, when}
        """
        with self._db() as conn:
            try:
                rows = conn.execute(
                    "SELECT quality, source, reviewed_at FROM reviews "
                    "WHERE subject=? AND topic=? ORDER BY reviewed_at",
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
        with self._db() as conn:
            try:
                exam_rows = conn.execute(
                    "SELECT answers FROM exam_results "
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

    # ── Atomic save helpers ──────────────────────────────────────────

    def save_quiz_session(self, topic, subject, pct, total, correct, hints, results) -> int:
        """Save a quiz session atomically: quiz attempt + session log + per-question results."""
        with self.transaction():
            quiz_id = self.add_quiz(topic, subject, pct, total, correct, hints)
            self.log_session("quiz", topic=topic, subject=subject)
            self.add_question_results("quiz", quiz_id, results)
        return quiz_id

    def save_exam_session(self, topic, subject, pct, total, correct, time_taken,
                          answers, qtype, results) -> int:
        """Save an exam session atomically: exam result + session log + per-question results."""
        with self.transaction():
            exam_id = self.add_exam(topic, subject, pct, total, correct, time_taken,
                                    answers=answers, qtype=qtype)
            self.log_session("exam", topic=topic, subject=subject, details=qtype)
            self.add_question_results("exam", exam_id, results)
        return exam_id
