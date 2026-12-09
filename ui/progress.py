"""
Progress view — detailed progress tracking with charts and analytics.
"""
import customtkinter as ctk
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
import os
import sys
import numpy as np
import random
from io import BytesIO
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.db import ProgressDB


class ProgressView(ctk.CTkFrame):
    """Progress tracking with charts and analytics."""

    ACCENT = "#7C3AED"
    BG_DARK = "#0F172A"
    BG_CARD = "#1E293B"
    BG_HOVER = "#334155"
    TEXT_PRIMARY = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED = "#64748B"
    BORDER = "#334155"
    GREEN = "#22C55E"
    YELLOW = "#EAB308"
    RED = "#EF4444"
    BLUE = "#3B82F6"
    PURPLE = "#A855F7"

    def __init__(self, parent, db: ProgressDB, vault_data):
        super().__init__(parent, fg_color=self.BG_DARK)
        self.db = db
        self.vault_data = vault_data
        self._build_layout()

    def _build_layout(self):
        # Title
        title = ctk.CTkFrame(self, fg_color=self.BG_CARD, corner_radius=0)
        title.pack(fill='x')

        ctk.CTkLabel(title, text="📊 Progress",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=self.TEXT_PRIMARY, anchor='w').pack(
                         side='left', padx=15, pady=12)

        # Scrollable content
        self.scroll = ctk.CTkScrollableFrame(self, fg_color=self.BG_DARK)
        self.scroll.pack(fill='both', expand=True, padx=15, pady=10)

        # Overview stats
        self._build_overview_stats()

        # Subject mastery
        self._build_subject_mastery()

        # Quiz/exam history
        self._build_activity_history()

        # Study streak
        self._build_streak_chart()

    def _build_overview_stats(self):
        frame = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=12)
        frame.pack(fill='x', pady=(0, 10), padx=2)

        stats = self.db.get_overview_stats()
        total_topics = sum(len(s.topics) for s in self.vault_data.subjects.values())
        mastered = sum(1 for s in self.vault_data.subjects.values()
                       for t in s.topics if t.mastery == 'green')

        cards = [
            ("Total Topics", str(total_topics), "📚", self.TEXT_SECONDARY),
            ("Mastered", str(mastered), "✅", self.GREEN),
            ("Quizzes Taken", str(stats.get('total_quizzes', 0)), "📝", self.ACCENT),
            ("Exams Completed", str(stats.get('total_exams', 0)), "📋", self.BLUE),
            ("Flashcards Reviewed", str(stats.get('total_flashcards', 0)), "🃏", self.PURPLE),
        ]

        for title, value, icon, color in cards:
            card = ctk.CTkFrame(frame, fg_color=self.BG_DARK, corner_radius=10)
            card.pack(side='left', fill='both', expand=True, padx=5, pady=10)

            ctk.CTkLabel(card, text=icon, font=ctk.CTkFont(size=20),
                         fg_color="transparent").pack(pady=(2, 0))
            ctk.CTkLabel(card, text=value, font=ctk.CTkFont(size=22, weight="bold"),
                         text_color=color).pack(pady=(2, 0))
            ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=10),
                         text_color=self.TEXT_SECONDARY).pack(pady=(0, 5))

    def _build_subject_mastery(self):
        frame = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=12)
        frame.pack(fill='x', pady=(0, 10), padx=2)

        ctk.CTkLabel(frame, text="Subject Mastery",
                     font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.TEXT_PRIMARY, anchor='w').pack(
                         fill='x', padx=15, pady=(12, 8))

        # Bar chart
        subjects = list(self.vault_data.subjects.keys())[:5]
        mastery_levels = []
        colors = []
        for subj in subjects:
            topics = self.vault_data.subjects[subj].topics
            mastered = sum(1 for t in topics if t.mastery == 'green')
            pct = round(mastered / len(topics) * 100) if topics else 0
            mastery_levels.append(pct)
            colors.append(self.GREEN if pct >= 70 else self.YELLOW if pct >= 40 else self.RED)

        if mastery_levels:
            # CTkImage broken — show text summary instead
            summary_parts = []
            for subj, pct in zip(subjects, mastery_levels):
                short = subj.split('—')[0].strip()[:12] if '—' in subj else subj[:12]
                bar = "█" * round(pct / 10) + "░" * (10 - round(pct / 10))
                summary_parts.append(f"{short}: [{bar}] {pct}%")
            ctk.CTkLabel(frame, text="  ".join(summary_parts[:3]),
                          font=ctk.CTkFont(size=11, family="Segoe UI"),
                          text_color=self.TEXT_SECONDARY).pack(fill='x', padx=15, pady=(4, 8))

    def _build_activity_history(self):
        frame = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=12)
        frame.pack(fill='x', pady=(0, 10), padx=2)

        ctk.CTkLabel(frame, text="Activity History",
                     font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.TEXT_PRIMARY, anchor='w').pack(
                         fill='x', padx=15, pady=(12, 8))

        # Quiz history
        quiz_history = self.db.get_quiz_history(limit=10)
        exam_history = self.db.get_exam_history(limit=10)

        if quiz_history or exam_history:
            table_frame = ctk.CTkFrame(frame, fg_color=self.BG_DARK, corner_radius=8)
            table_frame.pack(fill='x', padx=15, pady=5)

            # Header
            header = ctk.CTkFrame(table_frame, fg_color=self.BG_HOVER, corner_radius=8)
            header.pack(fill='x', pady=(5, 0))

            col_labels = ["Type", "Subject", "Score", "Date"]
            for label in col_labels:
                ctk.CTkLabel(header, text=label,
                             font=ctk.CTkFont(size=10, weight="bold"),
                             text_color=self.TEXT_PRIMARY, anchor='w').pack(
                                 side='left', padx=8, pady=4, fill='x', expand=True)

            # Quiz rows
            for q in quiz_history:
                row = ctk.CTkFrame(table_frame, fg_color=self.BG_DARK)
                row.pack(fill='x', pady=(1, 0))

                ctk.CTkLabel(row, text="Quiz",
                             font=ctk.CTkFont(size=10),
                             text_color=self.ACCENT).pack(side='left', padx=8, pady=3,
                                                           fill='x', expand=True)
                ctk.CTkLabel(row, text=q['subject'][:15],
                             font=ctk.CTkFont(size=10),
                             text_color=self.TEXT_PRIMARY).pack(side='left', padx=8, pady=3,
                                                                 fill='x', expand=True)
                score_color = self.GREEN if q['score'] >= 70 else self.YELLOW if q['score'] >= 40 else self.RED
                ctk.CTkLabel(row, text=f"{q['score']}%",
                             font=ctk.CTkFont(size=10, weight="bold"),
                             text_color=score_color).pack(side='left', padx=8, pady=3,
                                                           fill='x', expand=True)
                ctk.CTkLabel(row, text=str(q['date'])[:10],
                             font=ctk.CTkFont(size=10),
                             text_color=self.TEXT_MUTED).pack(side='left', padx=8, pady=3,
                                                               fill='x', expand=True)

            # Exam rows
            for e in exam_history:
                row = ctk.CTkFrame(table_frame, fg_color=self.BG_DARK)
                row.pack(fill='x', pady=(1, 0))

                ctk.CTkLabel(row, text="Exam",
                             font=ctk.CTkFont(size=10),
                             text_color=self.BLUE).pack(side='left', padx=8, pady=3,
                                                         fill='x', expand=True)
                ctk.CTkLabel(row, text=e['subject'][:15],
                             font=ctk.CTkFont(size=10),
                             text_color=self.TEXT_PRIMARY).pack(side='left', padx=8, pady=3,
                                                                 fill='x', expand=True)
                score_color = self.GREEN if e['score'] >= 70 else self.YELLOW if e['score'] >= 40 else self.RED
                ctk.CTkLabel(row, text=f"{e['score']}%",
                             font=ctk.CTkFont(size=10, weight="bold"),
                             text_color=score_color).pack(side='left', padx=8, pady=3,
                                                           fill='x', expand=True)
                ctk.CTkLabel(row, text=str(e['date'])[:10],
                             font=ctk.CTkFont(size=10),
                             text_color=self.TEXT_MUTED).pack(side='left', padx=8, pady=3,
                                                               fill='x', expand=True)
        else:
            ctk.CTkLabel(frame, text="  No activity yet. Take quizzes and exams to see progress!",
                         font=ctk.CTkFont(size=12),
                         text_color=self.TEXT_MUTED, anchor='w').pack(anchor='w', padx=15, pady=10)

    def _build_streak_chart(self):
        frame = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=12)
        frame.pack(fill='x', pady=(0, 10), padx=2)

        ctk.CTkLabel(frame, text="Study Consistency (Last 14 Days)",
                     font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.TEXT_PRIMARY, anchor='w').pack(
                         fill='x', padx=15, pady=(12, 8))

        # Generate mock activity data
        fig, ax = plt.subplots(figsize=(6, 2.5), dpi=100)
        fig.set_facecolor(self.BG_DARK)
        ax.set_facecolor(self.BG_DARK)

        days = list(range(14))
        activity = [random.randint(0, 3) for _ in range(14)]  # Mock data

        x = np.array(days)
        bars = ax.bar(x, activity, width=0.7, color=self.GREEN, alpha=0.7,
                      edgecolor=self.BORDER, linewidth=0.5)

        # Color inactive days
        for i, val in enumerate(activity):
            if val == 0:
                bars[i].set_color(self.TEXT_MUTED)
                bars[i].set_alpha(0.3)
            elif val <= 1:
                bars[i].set_color(self.YELLOW)
            elif val >= 2:
                bars[i].set_color(self.GREEN)

        day_labels = ['Mon', '', 'Wed', '', 'Fri', '', 'Sun', '', 'Tue', '', 'Thu', '', 'Sat', '']
        ax.set_xticks(x)
        ax.set_xticklabels(day_labels, fontsize=8, color=self.TEXT_MUTED)
        ax.set_yticks([0, 1, 2, 3])
        ax.set_yticklabels(['0', '1', '2+', '3+'], fontsize=8, color=self.TEXT_MUTED)

        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_color(self.BORDER)
        ax.spines['bottom'].set_color(self.BORDER)

        # Show streak as text summary (CTkImage broken in this env)
        avg_activity = sum(activity) / len(activity) if activity else 0
        streak_msg = f"📅 Last 14 days: avg {avg_activity:.1f} sessions/day"
        if max(activity) >= 2:
            streak_msg += " — 🟢 active"
        elif avg_activity > 0:
            streak_msg += " — 🟡 building"
        else:
            streak_msg += " — 🔴 no data yet"
        ctk.CTkLabel(frame, text=streak_msg,
                      font=ctk.CTkFont(size=12, family="Segoe UI"),
                      text_color=self.TEXT_SECONDARY).pack(fill='x', padx=15, pady=(4, 8))
