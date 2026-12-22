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
from data.keys import (normalize_subject, ALL_SUBJECTS, MIXED_TOPIC, UNKNOWN_SUBJECT,
                       make_topic_id, topic_id_for)
from data.activity import build_series, current_streak

# G10: a review's evidence kind; legacy rows (item_type NULL) fall back to their source.
_ITEM_TYPE_SQL = ("COALESCE(r.item_type, CASE r.source WHEN 'exam' THEN 'exam' "
                  "WHEN 'quiz' THEN 'quiz_mcq' ELSE 'flashcard' END)")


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
                    topic_id TEXT,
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
                    topic_id TEXT,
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
                    topic_id TEXT,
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
                    topic_id TEXT,
                    source TEXT NOT NULL,
                    quality INTEGER NOT NULL,
                    prev_interval REAL, prev_ease REAL,
                    prev_reps INTEGER, prev_lapses INTEGER, prev_next_review TEXT,
                    item_type TEXT,
                    reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_reviews_key ON reviews(card_key);

                CREATE TABLE IF NOT EXISTS misconception_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT NOT NULL DEFAULT 'default',
                    subject TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    topic_id TEXT,
                    misconception_id TEXT NOT NULL,
                    item_type TEXT,
                    context TEXT,
                    occurred_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_mc_student
                    ON misconception_events(student_id, misconception_id);
                CREATE INDEX IF NOT EXISTS idx_mc_topic ON misconception_events(topic_id);

                CREATE TABLE IF NOT EXISTS question_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_type TEXT NOT NULL,
                    session_id INTEGER NOT NULL,
                    subject TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    topic_id TEXT,
                    question TEXT,
                    credit REAL NOT NULL,
                    hints INTEGER DEFAULT 0,
                    skipped INTEGER DEFAULT 0,
                    answered_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_qr_subject ON question_results(subject, topic);

                CREATE TABLE IF NOT EXISTS prober_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    subject TEXT NOT NULL,
                    floor_topic TEXT,
                    ceiling_topic TEXT,
                    ordered_topics TEXT DEFAULT '[]',
                    probe_count INTEGER DEFAULT 0,
                    probe_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS lessons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_id TEXT NOT NULL UNIQUE,
                    subject TEXT NOT NULL,
                    topics TEXT DEFAULT '[]',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS lesson_turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_id TEXT NOT NULL,
                    turn_number INTEGER NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'tool')),
                    content TEXT NOT NULL,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS pending_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_id TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    question TEXT NOT NULL,
                    correct_answer TEXT NOT NULL,
                    proposition_id TEXT,
                    explanation TEXT,
                    misconception_id TEXT,
                    quality INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    approved INTEGER DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_pending_lesson ON pending_checks(lesson_id);

                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    level TEXT DEFAULT 'beginner',
                    status TEXT DEFAULT 'draft',
                    teach_list TEXT,
                    research_list TEXT,
                    notes TEXT DEFAULT '',
                    provider TEXT DEFAULT 'manual',
                    raw_research TEXT,
                    researched_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS project_topics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    kind TEXT DEFAULT 'concept',
                    order_index INTEGER DEFAULT 0,
                    summary TEXT DEFAULT '',
                    role_in_project TEXT DEFAULT '',
                    key_points TEXT DEFAULT '',
                    glossary TEXT DEFAULT '',
                    prerequisites TEXT DEFAULT '',
                    sources TEXT,
                    confidence TEXT DEFAULT '',
                    origin TEXT DEFAULT '',
                    state TEXT DEFAULT 'draft',
                    user_edited INTEGER DEFAULT 0,
                    linked_subject TEXT DEFAULT '',
                    linked_topic TEXT DEFAULT '',
                    concept_id INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS project_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    topic_id INTEGER,
                    item_type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata_json TEXT,
                    card_key TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)
            self._migrate(conn)

    def _migrate(self, conn):
        """Add card_key, question, answer, topic_id columns and reviews table."""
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

        # --- G2: Add topic_id columns to every table that records topic activity ---
        for tbl in ('quiz_attempts', 'exam_results', 'question_results', 'flashcards', 'reviews'):
            tc = {r['name'] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
            if 'topic_id' not in tc:
                conn.execute(f"ALTER TABLE {tbl} ADD COLUMN topic_id TEXT")
        # indexes must come after the ALTERs (older DBs don't have the column yet)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_qr_topic_id ON question_results(topic_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reviews_topic_id ON reviews(topic_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_flashcard_topic_id ON flashcards(topic_id)")

        # --- G10: evidence kind per review. Legacy rows stay NULL and are
        # resolved at read time from `source` (see _ITEM_TYPE_SQL), so we never
        # guess whether an old quiz review was an MCQ or an FRQ.
        rcols = {r['name'] for r in conn.execute("PRAGMA table_info(reviews)").fetchall()}
        if 'item_type' not in rcols:
            conn.execute("ALTER TABLE reviews ADD COLUMN item_type TEXT")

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

        self._migrate_topic_ids(conn)
        self._migrate_projects(conn)

    # Columns every project table must have; older DBs may be missing some.
    _PROJECT_COLUMNS = {
        'projects': {
            'description': "TEXT DEFAULT ''", 'level': "TEXT DEFAULT 'beginner'",
            'status': "TEXT DEFAULT 'draft'", 'teach_list': 'TEXT', 'research_list': 'TEXT',
            'notes': "TEXT DEFAULT ''", 'provider': "TEXT DEFAULT 'manual'",
            'raw_research': 'TEXT', 'researched_at': 'TEXT',
            'created_at': 'TEXT', 'updated_at': 'TEXT',
        },
        'project_topics': {
            'kind': "TEXT DEFAULT 'concept'", 'order_index': 'INTEGER DEFAULT 0',
            'summary': "TEXT DEFAULT ''", 'role_in_project': "TEXT DEFAULT ''",
            'key_points': "TEXT DEFAULT ''", 'glossary': "TEXT DEFAULT ''",
            'prerequisites': "TEXT DEFAULT ''", 'sources': 'TEXT',
            'confidence': "TEXT DEFAULT ''", 'origin': "TEXT DEFAULT ''",
            'state': "TEXT DEFAULT 'draft'", 'user_edited': 'INTEGER DEFAULT 0',
            'linked_subject': "TEXT DEFAULT ''", 'linked_topic': "TEXT DEFAULT ''",
            'concept_id': 'INTEGER', 'created_at': 'TEXT',
        },
        'project_items': {
            'topic_id': 'INTEGER', 'metadata_json': 'TEXT', 'card_key': 'TEXT',
            'created_at': 'TEXT',
        },
    }

    def _migrate_projects(self, conn):
        """Add any project columns missing from tables created by older builds."""
        for tbl, wanted in self._PROJECT_COLUMNS.items():
            have = {r['name'] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
            for col, decl in wanted.items():
                if col not in have:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {decl}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_projects_name ON projects(name)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ptopics_project "
                     "ON project_topics(project_id, order_index)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pitems_topic ON project_items(topic_id)")

    def _migrate_topic_ids(self, conn):
        """Backfill topic_id on legacy rows (idempotent: only touches NULLs).

        Runs after the label repairs above so 'all'/'Mixed' rows stay NULL.
        """
        for tbl in ('quiz_attempts', 'exam_results', 'question_results', 'flashcards'):
            rows = conn.execute(
                f"SELECT DISTINCT subject, topic FROM {tbl} WHERE topic_id IS NULL").fetchall()
            for r in rows:
                tid = topic_id_for(r['subject'], r['topic'])
                if tid:
                    conn.execute(
                        f"UPDATE {tbl} SET topic_id = ? "
                        f"WHERE topic_id IS NULL AND subject = ? AND topic = ?",
                        (tid, r['subject'], r['topic']))
        # reviews have no subject/topic of their own: inherit from their card
        conn.execute(
            "UPDATE reviews SET topic_id = (SELECT f.topic_id FROM flashcards f "
            "WHERE f.card_key = reviews.card_key AND f.topic_id IS NOT NULL LIMIT 1) "
            "WHERE topic_id IS NULL")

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

    def record_review(self, subject, topic, question, answer, quality, source="flashcard",
                      topic_id=None, item_type=None, **kwargs):
        """Create the card on first sight, then schedule it. Returns (state, next_date).

        quality is AGAIN/HARD/GOOD/EASY (2/3/4/5).
        topic_id defaults to topic_id_for(subject, topic).
        item_type is one of mastery.ITEM_TYPES; when omitted it's inferred from
        an unambiguous source ('flashcard', 'exam') and left NULL for 'quiz'.

        The log insert and card update commit together or not at all.
        """
        if normalize_subject(subject) == ALL_SUBJECTS:
            raise ValueError("record_review needs a real subject, not an 'all' filter label")
        from data.srs import CardState, schedule, make_card_key
        from data.mastery import ITEM_TYPES

        if item_type is None:
            item_type = source if source in ("flashcard", "exam") else None
        elif item_type not in ITEM_TYPES:
            raise ValueError(f"item_type must be one of {ITEM_TYPES}, got {item_type!r}")

        topic_id = topic_id or topic_id_for(subject, topic)
        key = make_card_key(subject, question)
        now = datetime.now().strftime('%Y-%m-%d %H:%M')

        with self._db() as conn:
            row = conn.execute("SELECT * FROM flashcards WHERE card_key=?", (key,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO flashcards (topic, topic_id, subject, question, answer, card_key, "
                    "interval, ease_factor, repetitions, lapses, next_review) "
                    "VALUES (?, ?, ?, ?, ?, ?, 0, 2.5, 0, 0, ?)",
                    (topic, topic_id, subject, question, answer, key, now))
                row = conn.execute("SELECT * FROM flashcards WHERE card_key=?", (key,)).fetchone()

            old = CardState(row['interval'], row['ease_factor'], row['repetitions'], row['lapses'])
            new, next_date = schedule(old, quality)

            conn.execute(
                "INSERT INTO reviews (card_key, topic_id, source, quality, prev_interval, prev_ease, "
                "prev_reps, prev_lapses, prev_next_review, item_type) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (key, topic_id, source, quality, old.interval, old.ease, old.reps, old.lapses,
                 row['next_review'], item_type))
            conn.execute(
                "UPDATE flashcards SET interval=?, ease_factor=?, repetitions=?, lapses=?, "
                "last_review=?, next_review=?, topic_id=COALESCE(topic_id, ?) WHERE card_key=?",
                (new.interval, new.ease, new.reps, new.lapses, now,
                 next_date.strftime('%Y-%m-%d 00:00'), topic_id, key))
            return new, next_date

    def review_card(self, card_id: int, quality: int):
        """DEPRECATED — kept for backward compatibility. Uses topic/subject to find card."""
        with self._db() as conn:
            row = conn.execute('SELECT * FROM flashcards WHERE id = ?', (card_id,)).fetchone()
            if not row:
                return
            row = dict(row)   # sqlite3.Row has no .get()
            q_text = row.get('question') or row.get('card_text') or ''
            if q_text:
                self.record_review(row['subject'], row['topic'], q_text,
                                   row.get('answer') or '', quality, source="flashcard",
                                   topic_id=row.get('topic_id'))

    def review_flashcard_by_topic(self, topic: str, subject: str, quality: int):
        """DEPRECATED — kept for backward compatibility. Uses topic/subject to find card."""
        with self._db() as conn:
            row = conn.execute(
                'SELECT id, interval, ease_factor, repetitions, question, answer, card_text, '
                'topic_id FROM flashcards WHERE topic=? AND subject=?',
                (topic, subject)
            ).fetchone()
            if not row:
                return
            row = dict(row)   # sqlite3.Row has no .get()
            q_text = row.get('question') or row.get('card_text') or ''
            a_text = row.get('answer') or ''
            if q_text:
                self.record_review(subject, topic, q_text, a_text, quality, source="flashcard",
                                   topic_id=row.get('topic_id'))

    def add_flashcard(self, topic: str, subject: str, card_text: str = "",
                      question: str = "", answer: str = "") -> int:
        from data.srs import make_card_key
        # Same key record_review uses, so reviewing this card updates it instead of duplicating it
        key = make_card_key(subject, question) if question else None
        with self._db() as conn:
            cur = conn.execute(
                'INSERT INTO flashcards (topic, topic_id, subject, card_text, question, answer, card_key, '
                'interval, ease_factor, repetitions, next_review) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 2.5, 0, ?)',
                (topic, topic_id_for(subject, topic), subject, card_text, question, answer, key,
                 datetime.now().strftime('%Y-%m-%d %H:%M'))
            )
            return cur.lastrowid

    # --- Quiz ---
    def add_quiz(self, topic, subject, score, total, correct, hints=0, topic_id=None) -> int:
        topic = (topic or "").strip() or MIXED_TOPIC
        topic_id = topic_id or topic_id_for(subject, topic)
        with self._db() as conn:
            cur = conn.execute(
                'INSERT INTO quiz_attempts (topic, topic_id, subject, score, total, correct, date, hints_used) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (topic, topic_id, normalize_subject(subject), score, total, correct,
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
                 answers=None, qtype=None, topic_id=None) -> int:
        topic = (topic or "").strip() or MIXED_TOPIC
        topic_id = topic_id or topic_id_for(subject, topic)
        with self._db() as conn:
            cur = conn.execute(
                'INSERT INTO exam_results (topic, topic_id, subject, score, total, correct, time_taken, '
                'date, answers, qtype) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (topic, topic_id, normalize_subject(subject), score, total, correct, time_taken,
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
    def add_question_results(self, session_type, session_id, rows, topic_id=None):
        """Store per-question results for stats.

        Each row's topic_id is, in order: the row's own 'topic_id', one derived
        from the row's subject/topic, or the session-level ``topic_id`` fallback.
        """
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        with self._db() as conn:
            conn.executemany(
                "INSERT INTO question_results (session_type, session_id, subject, topic, topic_id, "
                "question, credit, hints, skipped, answered_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                [(session_type, session_id, normalize_subject(r['subject']), r['topic'],
                  r.get('topic_id') or topic_id_for(r['subject'], r['topic']) or topic_id,
                  r.get('question', ''), float(r['credit']), int(r.get('hints', 0)),
                  int(bool(r.get('skipped'))), now) for r in rows])

    def get_subject_stats(self):
        """Per-subject accuracy."""
        with self._db() as conn:
            rows = conn.execute(
                "SELECT subject, COUNT(*) AS answered, ROUND(100.0 * AVG(credit), 1) AS avg_pct, "
                "COUNT(DISTINCT COALESCE(topic_id, topic)) AS topics, MAX(answered_at) AS last_activity "
                "FROM question_results WHERE skipped = 0 AND session_type != 'lesson_predict' "
                "GROUP BY subject ORDER BY subject"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_topic_stats(self, subject=None):
        """Per-topic accuracy, weakest first."""
        with self._db() as conn:
            sql = ("SELECT subject, MIN(topic) AS topic, MIN(topic_id) AS topic_id, "
                   "COUNT(*) AS answered, "
                   "ROUND(100.0 * AVG(credit), 1) AS avg_pct FROM question_results "
                   # G6: pre-teaching predictions aren't accuracy evidence
                   "WHERE skipped = 0 AND session_type != 'lesson_predict' ")
            args = ()
            if subject:
                sql += "AND subject = ? "
                args = (normalize_subject(subject),)
            rows = conn.execute(sql + "GROUP BY subject, COALESCE(topic_id, topic) "
                                      "ORDER BY avg_pct ASC", args).fetchall()
            return [dict(r) for r in rows]

    # ── Mastery helpers ──────────────────────────────────────────────

    def get_review_events(self, subject_name: str, topic_name: str, topic_id: str = None):
        """Return review events for one topic (flashcard, quiz and exam reviews).

        Matches on topic_id (derived from subject_name/topic_name if not given).
        Legacy reviews without their own topic_id fall back to their card's topic_id.
        Quiz and exam answers are already logged via record_review(source=...),
        so the reviews table alone is the complete, non-duplicated event stream.

        Returns list of dicts: {quality, source, item_type, when}
        """
        tid = topic_id or make_topic_id(subject_name, topic_name)
        with self._db() as conn:
            rows = conn.execute(
                f"SELECT r.quality, r.source, {_ITEM_TYPE_SQL} AS item_type, r.reviewed_at "
                "FROM reviews r LEFT JOIN flashcards f ON f.card_key = r.card_key "
                "WHERE COALESCE(r.topic_id, f.topic_id) = ? ORDER BY r.reviewed_at, r.id",
                (tid,),
            ).fetchall()

        events = []
        for quality, source, item_type, ts in rows:
            try:
                when = datetime.fromisoformat(ts) if ts else datetime.now()
            except ValueError:
                when = datetime.now()
            events.append({"quality": quality, "source": source or "flashcard",
                           "item_type": item_type, "when": when})
        return events

    def get_evidence_by_item_type(self, subject_name: str, topic_name: str,
                                  topic_id: str = None) -> dict:
        """Count of reviews per item_type for one topic, e.g. {'flashcard': 7, 'exam': 1}."""
        tid = topic_id or make_topic_id(subject_name, topic_name)
        with self._db() as conn:
            rows = conn.execute(
                f"SELECT {_ITEM_TYPE_SQL} AS item_type, COUNT(*) AS n FROM reviews r "
                "LEFT JOIN flashcards f ON f.card_key = r.card_key "
                "WHERE COALESCE(r.topic_id, f.topic_id) = ? GROUP BY 1", (tid,)).fetchall()
            return {r['item_type']: r['n'] for r in rows}

    def get_evidence_matrix(self, subject: str = None) -> dict:
        """G12: per-topic evidence counts in one query.

        Returns ``{topic_id: {item_type: count}}``, optionally limited to one subject.
        """
        sql = (f"SELECT COALESCE(r.topic_id, f.topic_id) AS tid, {_ITEM_TYPE_SQL} AS item_type, "
               "COUNT(*) AS n FROM reviews r LEFT JOIN flashcards f ON f.card_key = r.card_key "
               "WHERE COALESCE(r.topic_id, f.topic_id) IS NOT NULL ")
        args = ()
        if subject:
            prefix = make_topic_id(subject, "")
            sql += "AND substr(COALESCE(r.topic_id, f.topic_id), 1, ?) = ? "
            args = (len(prefix), prefix)
        out: dict = {}
        with self._db() as conn:
            for r in conn.execute(sql + "GROUP BY 1, 2", args).fetchall():
                out.setdefault(r['tid'], {})[r['item_type']] = r['n']
        return out

    def evidence_lookup(self, subject: str = None):
        """G12: a ``get_evidence(subject, topic_name)`` callable for gating, backed
        by a single ``get_evidence_matrix`` snapshot (avoids one query per topic)."""
        matrix = self.get_evidence_matrix(subject)
        return lambda subj, topic: matrix.get(make_topic_id(subj, topic), {})

    # ── G8: misconception evidence ───────────────────────────────────

    def record_misconception(self, subject, topic, misconception_id, *,
                             student_id="default", context=None, item_type=None,
                             topic_id=None, when=None) -> int:
        """Log one occurrence of a misconception. ``context`` may be a str or a dict."""
        if isinstance(context, (dict, list)):
            context = json.dumps(context)
        ts = (when or datetime.now()).strftime('%Y-%m-%d %H:%M:%S')
        with self._db() as conn:
            cur = conn.execute(
                "INSERT INTO misconception_events (student_id, subject, topic, topic_id, "
                "misconception_id, item_type, context, occurred_at) VALUES (?,?,?,?,?,?,?,?)",
                (student_id, normalize_subject(subject), topic,
                 topic_id or topic_id_for(subject, topic), misconception_id, item_type,
                 context, ts))
            return cur.lastrowid

    def get_misconception_events(self, student_id="default", subject=None, topic=None,
                                 topic_id=None, misconception_id=None) -> list[dict]:
        """Raw misconception events, oldest first. ``when`` is a datetime."""
        sql, args = "SELECT * FROM misconception_events WHERE student_id = ?", [student_id]
        tid = topic_id or (topic_id_for(subject, topic) if subject and topic else None)
        if tid:
            sql += " AND topic_id = ?"
            args.append(tid)
        elif subject:
            sql += " AND subject = ?"
            args.append(normalize_subject(subject))
        if misconception_id:
            sql += " AND misconception_id = ?"
            args.append(misconception_id)
        with self._db() as conn:
            rows = [dict(r) for r in conn.execute(sql + " ORDER BY occurred_at, id", args)]
        for r in rows:
            r['when'] = datetime.fromisoformat(r['occurred_at'])
        return rows

    def get_misconception_counts(self, student_id="default", subject=None, topic=None,
                                 topic_id=None) -> dict:
        """{misconception_id: count} for a student, optionally scoped to subject/topic."""
        counts: dict = {}
        for e in self.get_misconception_events(student_id, subject, topic, topic_id):
            counts[e['misconception_id']] = counts.get(e['misconception_id'], 0) + 1
        return counts

    def get_mastery_by_misconception(self, student_id="default", subject=None) -> list[dict]:
        """Per misconception: how often it fired and how well its topics are going.

        Returns one dict per misconception, most frequent first:
            {misconception_id, count, topics: [topic_id...], last_seen,
             review_count, avg_quality}   # avg_quality over those topics' reviews, or None
        """
        sql = ("SELECT misconception_id, COUNT(*) AS count, MAX(occurred_at) AS last_seen, "
               "GROUP_CONCAT(DISTINCT topic_id) AS topics FROM misconception_events "
               "WHERE student_id = ?")
        args = [student_id]
        if subject:
            sql += " AND subject = ?"
            args.append(normalize_subject(subject))
        with self._db() as conn:
            rows = conn.execute(sql + " GROUP BY misconception_id "
                                      "ORDER BY count DESC, misconception_id", args).fetchall()
            out = []
            for r in rows:
                topics = sorted(t for t in (r['topics'] or "").split(",") if t)
                stats = {'n': 0, 'avg': None}
                if topics:
                    marks = ",".join("?" * len(topics))
                    s = conn.execute(
                        "SELECT COUNT(*) AS n, AVG(r.quality) AS avg FROM reviews r "
                        "LEFT JOIN flashcards f ON f.card_key = r.card_key "
                        f"WHERE COALESCE(r.topic_id, f.topic_id) IN ({marks})",
                        topics).fetchone()
                    stats = {'n': s['n'], 'avg': s['avg']}
                out.append({
                    'misconception_id': r['misconception_id'],
                    'count': r['count'],
                    'topics': topics,
                    'last_seen': r['last_seen'],
                    'review_count': stats['n'],
                    'avg_quality': round(stats['avg'], 2) if stats['avg'] is not None else None,
                })
        return out

    # ── Atomic save helpers ──────────────────────────────────────────

    def save_quiz_session(self, topic, subject, pct, total, correct, hints, results, topic_id=None) -> int:
        """Save a quiz session atomically: quiz attempt + session log + per-question results."""
        topic_id = topic_id or topic_id_for(subject, topic)
        with self.transaction():
            quiz_id = self.add_quiz(topic, subject, pct, total, correct, hints, topic_id=topic_id)
            self.log_session("quiz", topic=topic, subject=subject)
            self.add_question_results("quiz", quiz_id, results, topic_id=topic_id)
        return quiz_id

    def save_exam_session(self, topic, subject, pct, total, correct, time_taken,
                          answers, qtype, results, topic_id=None) -> int:
        """Save an exam session atomically: exam result + session log + per-question results."""
        topic_id = topic_id or topic_id_for(subject, topic)
        with self.transaction():
            exam_id = self.add_exam(topic, subject, pct, total, correct, time_taken,
                                    answers=answers, qtype=qtype, topic_id=topic_id)
            self.log_session("exam", topic=topic, subject=subject, details=qtype)
            self.add_question_results("exam", exam_id, results, topic_id=topic_id)
        return exam_id

    def save_lesson_session(self, subject, topic, rows, topic_id=None, details=None) -> int:
        """G6: log a lesson (session_log type 'lesson') plus its per-step results.

        Each row may carry its own ``session_type`` ('lesson' for checks,
        'lesson_predict' for predictions); the default is 'lesson'. Returns the
        session_log id, which is the ``session_id`` of every stored row.
        """
        topic_id = topic_id or topic_id_for(subject, topic)
        with self.transaction() as conn:
            sid = conn.execute(
                'INSERT INTO session_log (type, topic, subject, details) VALUES (?, ?, ?, ?)',
                ('lesson', topic, normalize_subject(subject), details)).lastrowid
            by_type: dict = {}
            for r in rows:
                by_type.setdefault(r.get('session_type') or 'lesson', []).append(r)
            for session_type, group in by_type.items():
                self.add_question_results(session_type, sid, group, topic_id=topic_id)
        return sid

    # ── Prober results (G14) ─────────────────────────────────────────────

    def insert_prober_result(self, subject, floor_topic, ceiling_topic,
                             ordered_topics, probe_count=0):
        """Store or update the latest prober result for a subject."""
        with self._db() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO prober_results
                   (subject, floor_topic, ceiling_topic, ordered_topics, probe_count)
                   VALUES (?, ?, ?, ?, ?)""",
                (subject, floor_topic, ceiling_topic,
                 json.dumps(ordered_topics), probe_count)
            )

    def get_prober_result(self, subject):
        """Return latest prober result for a subject, or None."""
        with self._db() as conn:
            row = conn.execute(
                "SELECT * FROM prober_results WHERE subject = ? ORDER BY probe_date DESC LIMIT 1",
                (subject,)
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["ordered_topics"] = json.loads(result.get("ordered_topics", "[]"))
        return result

    def delete_prober_result(self, subject):
        """Clear prober result for a subject."""
        with self._db() as conn:
            conn.execute("DELETE FROM prober_results WHERE subject = ?", (subject,))

    # ── Tutor lesson turns (G17) ─────────────────────────────────────

    def start_lesson(self, subject: str, topics: list) -> str:
        """Create a new lesson and return a unique lesson_id."""
        import uuid
        lesson_id = str(uuid.uuid4())[:8]
        with self._db() as conn:
            conn.execute(
                "INSERT INTO lessons (lesson_id, subject, topics) VALUES (?, ?, ?)",
                (lesson_id, subject, json.dumps(topics))
            )
        return lesson_id

    def add_turn(self, lesson_id: str, turn_number: int, role: str, content: str):
        """Add a single turn to the lesson transcript."""
        with self._db() as conn:
            conn.execute(
                "INSERT INTO lesson_turns (lesson_id, turn_number, role, content) "
                "VALUES (?, ?, ?, ?)",
                (lesson_id, turn_number, role, content)
            )

    def get_transcript(self, lesson_id: str) -> list:
        """Return all turns ordered by turn_number."""
        with self._db() as conn:
            rows = conn.execute(
                "SELECT turn_number, role, content FROM lesson_turns "
                "WHERE lesson_id = ? ORDER BY turn_number",
                (lesson_id,)
            ).fetchall()
        return [{"turn_number": r[0], "role": r[1], "content": r[2]} for r in rows]

    def get_held_propositions(self) -> set:
        """Return proposition IDs with at least one passing review (quality >= 3).

        Reviews are linked to propositions via the card_key column.
        """
        with self._db() as conn:
            rows = conn.execute(
                "SELECT DISTINCT card_key FROM reviews WHERE quality >= 3"
            ).fetchall()
        return {r[0] for r in rows}

    def checks_have_passing(self, checks: list) -> bool:
        """Return True if every check in the list has a passing review.

        Parameters
        ----------
        checks : list
            List of check dicts (each has an 'id' or 'content' key).

        Returns
        -------
        bool
        """
        if not checks:
            return True
        card_keys = set()
        for check in checks:
            if "id" in check and check["id"]:
                card_keys.add(check["id"])
            elif "content" in check and check["content"]:
                card_keys.add(check["content"])
        if not card_keys:
            return False
        placeholders = ",".join("?" for _ in card_keys)
        with self._db() as conn:
            count = conn.execute(
                f"SELECT COUNT(DISTINCT card_key) FROM reviews WHERE quality >= 3 "
                f"AND card_key IN ({placeholders})",
                list(card_keys)
            ).fetchone()[0]
        return count >= len(card_keys)

    def get_learner_profile(self, subject: str, topic: str) -> dict:
        """Return the learner's knowledge profile for one topic.

        Returns dict with keys: held, developing, not_held,
        active_misconceptions, teaching_preferences.
        """
        tid = topic_id_for(subject, topic)
        events = self.get_review_events(subject, topic, tid or "")
        misconceptions = self.get_misconception_counts(student_id="default",
                                                        subject=subject, topic=topic)
        mc_details: dict = {}
        for mid, count in misconceptions.items():
            rows = self.get_misconception_events(student_id="default",
                                                  subject=subject, topic=topic,
                                                  misconception_id=mid)
            mc_details[mid] = {"count": count, "context": rows[0].get('context', '') if rows else ''}
        # Map event qualities to mastery levels
        held_ids = set()
        with self._db() as conn:
            rows = conn.execute(
                "SELECT DISTINCT card_key FROM reviews WHERE quality >= 4").fetchall()
            held_ids = {r[0] for r in rows}
        return {
            "held": list(held_ids),
            "developing": [e for e in events if e['quality'] == 3],
            "not_held": [e for e in events if e['quality'] < 3],
            "active_misconceptions": mc_details,
            "teaching_preferences": {
                "learning_style": self.get_setting('learning_style', 'mixed'),
                "difficulty_level": self.get_setting('difficulty_level', 'intermediate'),
            }
        }

    # ── G20.3: pending checks (AI-generated, awaiting approval) ────────

    def save_pending_check(self, lesson_id, subject, topic, question,
                           correct_answer, proposition_id=None,
                           explanation=None, misconception_id=None, quality=None):
        """Save an AI-generated check for later approval."""
        with self._db() as conn:
            cur = conn.execute(
                "INSERT INTO pending_checks (lesson_id, subject, topic, question, "
                "correct_answer, proposition_id, explanation, misconception_id, quality) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (lesson_id, normalize_subject(subject), topic, question,
                 correct_answer, proposition_id, explanation, misconception_id, quality))
            return cur.lastrowid

    def get_pending_checks(self, lesson_id=None, subject=None, topic=None) -> list[dict]:
        """Return pending checks, optionally filtered."""
        sql = "SELECT * FROM pending_checks WHERE approved = 0"
        args: list = []
        if lesson_id:
            sql += " AND lesson_id = ?"
            args.append(lesson_id)
        if subject:
            sql += " AND subject = ?"
            args.append(normalize_subject(subject))
        if topic:
            sql += " AND topic = ?"
            args.append(topic)
        with self._db() as conn:
            rows = conn.execute(sql + " ORDER BY created_at DESC", args).fetchall()
        return [dict(r) for r in rows]

    def approve_pending_check(self, check_id: int) -> bool:
        """Mark a pending check as approved (approved = 1)."""
        with self._db() as conn:
            cur = conn.execute(
                "UPDATE pending_checks SET approved = 1 WHERE id = ? AND approved = 0",
                (check_id,))
            return cur.rowcount > 0

    # ── Projects ─────────────────────────────────────────────────────

    @staticmethod
    def _sql_value(value):
        """SQLite can't bind lists/dicts: store them as JSON text."""
        if isinstance(value, (list, dict, tuple)):
            return json.dumps(list(value) if isinstance(value, tuple) else value)
        return value

    def list_projects(self, include_archived: bool = False) -> list:
        """All projects (oldest first) as ``Project`` objects; archived ones only on request."""
        from data.projects import Project
        sql = "SELECT * FROM projects"
        if not include_archived:
            sql += " WHERE COALESCE(status, '') != 'archived'"
        with self._db() as conn:
            rows = conn.execute(sql + " ORDER BY id").fetchall()
        return [Project.from_row(dict(r)) for r in rows]

    def get_project_by_name(self, name: str):
        """Return the ``Project`` with this name (case-insensitive), or None."""
        from data.projects import Project
        with self._db() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE LOWER(TRIM(name)) = LOWER(TRIM(?)) ORDER BY id LIMIT 1",
                (name or "",)).fetchone()
        return Project.from_row(dict(row)) if row else None

    def create_project(self, project=None, **fields) -> int:
        """Insert a project and return its new id.

        Accepts a ``Project`` (``db.create_project(project)``) or plain fields
        (``db.create_project(name="X", description="...")``).
        """
        from data.projects import Project
        if project is None:
            project = Project(**fields)
        elif isinstance(project, str):
            project = Project(name=project, **fields)
        if not (project.name or "").strip():
            raise ValueError("A project needs a name")
        row = {k: self._sql_value(v) for k, v in project.to_row().items()}
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        row['created_at'] = row['updated_at'] = now
        cols = ", ".join(row)
        marks = ", ".join("?" * len(row))
        with self._db() as conn:
            cur = conn.execute(f"INSERT INTO projects ({cols}) VALUES ({marks})",
                               tuple(row.values()))
            project.id = cur.lastrowid
            return cur.lastrowid

    def update_project(self, project) -> None:
        """Persist every editable field of an existing ``Project`` (matched by id)."""
        if project.id is None:
            raise ValueError("update_project needs a project with an id")
        row = {k: self._sql_value(v) for k, v in project.to_row().items()}
        row['updated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M')
        assignments = ", ".join(f"{k} = ?" for k in row)
        with self._db() as conn:
            conn.execute(f"UPDATE projects SET {assignments} WHERE id = ?",
                         (*row.values(), project.id))

    def archive_project(self, project_id: int) -> None:
        """Mark a project archived. Its topics, items and review history are kept."""
        with self._db() as conn:
            conn.execute(
                "UPDATE projects SET status = 'archived', updated_at = ? WHERE id = ?",
                (datetime.now().strftime('%Y-%m-%d %H:%M'), project_id))

    def add_project_topic(self, project_id: int, topic) -> int:
        """Insert one ``ProjectTopic`` (or an equivalent dict) and return its id."""
        if isinstance(topic, dict):
            from data.projects import ProjectTopic
            known = ProjectTopic.__dataclass_fields__
            topic = ProjectTopic(**{k: v for k, v in topic.items() if k in known})
        row = {k: self._sql_value(v) for k, v in topic.to_row().items()}
        row['project_id'] = project_id
        cols = ", ".join(row)
        marks = ", ".join("?" * len(row))
        with self._db() as conn:
            cur = conn.execute(f"INSERT INTO project_topics ({cols}) VALUES ({marks})",
                               tuple(row.values()))
            topic.id = cur.lastrowid
            topic.project_id = project_id
            return cur.lastrowid

    def add_project_items(self, project_id: int, topic_id: int, items, item_type: str,
                          fields=None) -> int:
        """Store study items (flashcards / MCQs / short answers) for a project topic.

        Each item is saved as JSON in ``content``; ``fields`` optionally limits
        which keys are kept. Returns the number of items inserted.
        """
        if not items:
            return 0
        from data.srs import make_card_key
        now = datetime.now().strftime('%Y-%m-%d %H:%M')
        rows = []
        for item in items:
            data = item if isinstance(item, dict) else {"q": str(item)}
            if fields:
                data = {k: data[k] for k in fields if k in data}
            question = str(data.get("q") or data.get("question") or "")
            key = make_card_key(f"project:{project_id}", question) if question else None
            rows.append((project_id, topic_id, item_type, json.dumps(data), key, now))
        with self._db() as conn:
            conn.executemany(
                "INSERT INTO project_items (project_id, topic_id, item_type, content, "
                "card_key, created_at) VALUES (?, ?, ?, ?, ?, ?)", rows)
        return len(rows)

    def get_active_project_topic_count(self, project_id: int) -> tuple:
        """``(total, accepted)`` topic counts for a project; rejected topics don't count."""
        with self._db() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total, COALESCE(SUM(state = 'accepted'), 0) AS accepted "
                "FROM project_topics WHERE project_id = ? AND COALESCE(state, '') != 'rejected'",
                (project_id,)).fetchone()
        return row['total'], row['accepted']

    def get_review_signature(self) -> tuple:
        """Cheap fingerprint of the reviews table; changes whenever a review is logged."""
        with self._db() as conn:
            row = conn.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM reviews").fetchone()
        return (row[0], row[1])

