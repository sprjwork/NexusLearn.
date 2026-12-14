"""
Progress view — detailed progress tracking with charts and analytics.
"""
import tkinter as tk
import customtkinter as ctk
from datetime import date
import os
import sys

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

        self.refresh()

    def refresh(self):
        """Rebuild from current data; called each time the view is shown."""
        for w in self.scroll.winfo_children():
            w.destroy()
        self._build_overview_stats()
        self._build_subject_mastery()
        self._build_activity_history()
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
            ("Quizzes Taken", str(stats['quiz_count']), "📝", self.ACCENT),
            ("Exams Completed", str(stats['exam_count']), "📋", self.BLUE),
            ("Flashcards Reviewed", str(stats['flashcards_reviewed']), "🃏", self.PURPLE),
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

        series = self.db.get_daily_activity(14)
        streak = self.db.get_streak()
        total = sum(d['cards'] + d['questions'] for d in series)
        active = sum(1 for d in series if d['cards'] + d['questions'])

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill='x', padx=15, pady=(12, 4))
        ctk.CTkLabel(header, text="Study Consistency (Last 14 Days)",
                     font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(side='left')
        for text, color in (("■ Quiz / exam", self.BLUE), ("■ Flashcards", self.ACCENT)):
            ctk.CTkLabel(header, text=text, font=ctk.CTkFont(size=11),
                         text_color=color).pack(side='right', padx=(10, 0))

        if total:
            msg = f"🔥 {streak}-day streak  ·  {active} of 14 days active  ·  {total} items studied"
        else:
            msg = ("No activity in the last 14 days yet. "
                   "Review a few flashcards or take a quiz to start your chart.")
            if streak:
                msg = f"🔥 {streak}-day streak  ·  " + msg
        ctk.CTkLabel(frame, text=msg, font=ctk.CTkFont(size=12),
                     text_color=self.TEXT_SECONDARY, anchor='w').pack(
                         fill='x', padx=15, pady=(0, 6))

        canvas = tk.Canvas(frame, height=170, bg=self.BG_CARD, highlightthickness=0)
        canvas.pack(fill='x', padx=15, pady=(0, 12))
        canvas.bind("<Configure>", lambda e: self._draw_activity(canvas, series))

    def _draw_activity(self, canvas, series):
        canvas.delete("all")
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 100:
            return
        left, right, top, bottom = 30, 8, 20, 28
        plot_w, plot_h = w - left - right, h - top - bottom
        base = h - bottom
        peak = max(max(d['cards'] + d['questions'] for d in series), 1)
        slot = plot_w / len(series)
        bar_w = slot * 0.62
        small = ("Segoe UI", 8)

        # gridlines + y labels
        canvas.create_line(left, base, w - right, base, fill=self.BORDER)
        for frac in (0.5, 1.0):
            y = base - plot_h * frac
            canvas.create_line(left, y, w - right, y, fill=self.BORDER, dash=(2, 4))
            canvas.create_text(left - 5, y, text=str(round(peak * frac)),
                               anchor='e', fill=self.TEXT_MUTED, font=small)

        today = date.today()
        for i, d in enumerate(series):
            x0 = left + i * slot + (slot - bar_w) / 2
            x1 = x0 + bar_w
            y = base
            for key, color in (('cards', self.ACCENT), ('questions', self.BLUE)):
                if d[key]:
                    seg = max(2, plot_h * d[key] / peak)
                    canvas.create_rectangle(x0, y - seg, x1, y, fill=color, outline="")
                    y -= seg
            day_total = d['cards'] + d['questions']
            if day_total:
                canvas.create_text((x0 + x1) / 2, y - 8, text=str(day_total),
                                   fill=self.TEXT_SECONDARY, font=small)

            is_today = d['date'] == today
            label = d['date'].strftime('%a') if slot >= 34 else d['date'].strftime('%a')[0]
            canvas.create_text((x0 + x1) / 2, base + 13, text=label,
                               fill=self.TEXT_PRIMARY if is_today else self.TEXT_MUTED,
                               font=("Segoe UI", 8, "bold" if is_today else "normal"))
