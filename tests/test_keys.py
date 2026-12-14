"""Tests for the bad-keys fix: vocabulary, migration, and stats."""
import tempfile, os
import unittest
from pathlib import Path

# Add project to path
_project_root = Path(__file__).parent.parent
import sys
sys.path.insert(0, str(_project_root))

from data.db import ProgressDB
from data.keys import normalize_subject, ALL_SUBJECTS, UNKNOWN_SUBJECT


class TestNormalize(unittest.TestCase):
    def test_all_subjects_alias(self):
        self.assertEqual(normalize_subject("All Topics"), ALL_SUBJECTS)
        self.assertEqual(normalize_subject("all"), ALL_SUBJECTS)
        self.assertEqual(normalize_subject("All"), ALL_SUBJECTS)

    def test_unknown(self):
        self.assertEqual(normalize_subject("  "), UNKNOWN_SUBJECT)
        self.assertEqual(normalize_subject(""), UNKNOWN_SUBJECT)
        self.assertEqual(normalize_subject(None), UNKNOWN_SUBJECT)

    def test_real_subjects(self):
        self.assertEqual(normalize_subject("Physics"), "Physics")
        self.assertEqual(normalize_subject("Chemistry"), "Chemistry")


class TestMigration(unittest.TestCase):
    def test_migration_repairs_legacy_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = ProgressDB(os.path.join(tmp, "t.db"))
            conn = db._get_conn()
            conn.execute(
                "INSERT INTO exam_results (topic, subject, score, total, correct, "
                "time_taken, date) VALUES ('exam-session','Both (MCQ + FRQ)',50,2,1,60,"
                "'2026-01-01 10:00')")
            conn.execute(
                "INSERT INTO quiz_attempts (topic, subject, score, total, correct, date) "
                "VALUES ('quiz-session','All Topics',80,5,4,'2026-01-01 10:00')")
            conn.commit()
            conn.close()

            db._init_db()
            db._init_db()  # running twice must change nothing further

            exam = db.get_exam_history()[0]
            self.assertEqual(
                (exam["subject"], exam["topic"], exam["qtype"]),
                (UNKNOWN_SUBJECT, "Mixed", "Both (MCQ + FRQ)"))

            quiz = db.get_quiz_history()[0]
            self.assertEqual((quiz["subject"], quiz["topic"]),
                             (ALL_SUBJECTS, "Mixed"))


class TestWritesNormalized(unittest.TestCase):
    def test_quiz_writes_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = ProgressDB(os.path.join(tmp, "t.db"))
            db.add_quiz("", "All Topics", 70, 10, 7)
            row = db.get_quiz_history()[0]
            self.assertEqual(row["subject"], ALL_SUBJECTS)
            self.assertEqual(row["topic"], "Mixed")


class TestSubjectStats(unittest.TestCase):
    def test_subject_stats_ignore_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = ProgressDB(os.path.join(tmp, "t.db"))
            db.add_question_results("quiz", 1, [
                {"subject": "Physics", "topic": "Kinematics", "credit": 1.0},
                {"subject": "Physics", "topic": "Kinematics", "credit": 0.0},
                {"subject": "Physics", "topic": "Kinematics", "credit": 0.0, "skipped": True},
            ])
            stats = db.get_subject_stats()
            self.assertEqual(stats[0]["answered"], 2)
            self.assertEqual(stats[0]["avg_pct"], 50.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
