"""
Quiz view — interactive quizzes with progressive difficulty and instant feedback.
"""
import customtkinter as ctk
import os
import sys
import random
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.db import ProgressDB


class QuizView(ctk.CTkFrame):
    """Interactive quiz system with progressive difficulty."""

    ACCENT = "#7C3AED"
    BG_DARK = "#0F172A"
    BG_CARD = "#1E293B"
    BG_HOVER = "#334155"
    TEXT_PRIMARY = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED = "#64748B"
    GREEN = "#22C55E"
    YELLOW = "#EAB308"
    RED = "#EF4444"
    BLUE = "#3B82F6"

    def __init__(self, parent, db: ProgressDB, vault_data):
        super().__init__(parent, fg_color=self.BG_DARK)
        self.db = db
        self.vault_data = vault_data
        self.current_question = 0
        self.score = 0
        self.total_questions = 0
        self.hints_used = 0
        self.questions = []
        self._build_layout()

    def _build_layout(self):
        # Top bar
        top = ctk.CTkFrame(self, fg_color=self.BG_CARD, corner_radius=0)
        top.pack(fill='x')

        ctk.CTkLabel(top, text="📝 Quiz Mode",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=self.TEXT_PRIMARY, anchor='w').pack(
                         side='left', padx=15, pady=12)

        self.mode_var = ctk.StringVar(value="topic")
        ctk.CTkLabel(top, text="Mode:", text_color=self.TEXT_SECONDARY).pack(
            side='right', padx=15)
        ctk.CTkComboBox(top, values=["topic", "random"], variable=self.mode_var,
                        width=120, fg_color=self.BG_DARK,
                        button_color=self.ACCENT, text_color=self.TEXT_PRIMARY,
                        dropdown_fg_color=self.BG_DARK).pack(side='right', padx=(0, 5))

        # Subject selector
        subj_frame = ctk.CTkFrame(self, fg_color=self.BG_DARK, corner_radius=0)
        subj_frame.pack(fill='x', padx=15, pady=5)

        ctk.CTkLabel(subj_frame, text="Subject:", text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).pack(side='left', padx=5)
        self.subject_var = ctk.StringVar(value="All Topics")
        subjects = ["All Topics"] + list(self.vault_data.subjects.keys())
        ctk.CTkComboBox(subj_frame, values=subjects, variable=self.subject_var,
                        width=200, fg_color=self.BG_CARD,
                        button_color=self.ACCENT, text_color=self.TEXT_PRIMARY,
                        dropdown_fg_color=self.BG_DARK).pack(side='right', padx=5)

        # Difficulty selector
        ctk.CTkLabel(subj_frame, text="Difficulty:", text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).pack(side='left', padx=(20, 5))
        self.difficulty_var = ctk.StringVar(value="all")
        ctk.CTkComboBox(subj_frame, values=["all", "easy", "medium", "hard"],
                        variable=self.difficulty_var, width=120,
                        fg_color=self.BG_CARD, button_color=self.ACCENT,
                        text_color=self.TEXT_PRIMARY,
                        dropdown_fg_color=self.BG_DARK).pack(side='right', padx=5)

        # Quiz area
        self.quiz_scroll = ctk.CTkScrollableFrame(self, fg_color=self.BG_DARK)
        self.quiz_scroll.pack(fill='both', expand=True, padx=15, pady=10)

        # Welcome state
        self._show_welcome()

    def _show_welcome(self):
        for w in self.quiz_scroll.winfo_children():
            w.destroy()

        welcome = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=12)
        welcome.pack(fill='x', pady=20)

        ctk.CTkLabel(welcome, text="📝 Quiz Mode",
                     font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(pady=(15, 5))

        ctk.CTkLabel(welcome, text="Select a subject and difficulty above,\nthen click Start Quiz to begin.",
                     font=ctk.CTkFont(size=13),
                     text_color=self.TEXT_SECONDARY).pack(pady=10)

        btn = ctk.CTkButton(welcome, text="▶ Start Quiz",
                            font=ctk.CTkFont(size=14, weight="bold"),
                            fg_color=self.ACCENT, hover_color="#6D28D9",
                            command=self._start_quiz,
                            height=40, width=200)
        btn.pack(pady=10)

    def _start_quiz(self):
        """Generate quiz questions based on current settings."""
        # For now, create sample questions from vault topics
        subject = self.subject_var.get()
        difficulty = self.difficulty_var.get()

        self.questions = self._generate_questions(subject, difficulty)
        self.current_question = 0
        self.score = 0
        self.hints_used = 0
        self._show_question()

    def _generate_questions(self, subject_filter, difficulty):
        """Generate questions from vault topics. In production, this would
        query a question bank or generate from topic content."""
        questions = []

        # Collect topics
        all_topics = []
        for name, subj in self.vault_data.subjects.items():
            if subject_filter != "All Topics" and name != subject_filter:
                continue
            for t in subj.topics:
                all_topics.append((name, t.name, t.mastery))

        # Generate questions for each topic
        question_templates = {
            'green': [
                ("Explain the key concepts of {topic} in your own words.", None, True),
                ("What's the most important application of {topic}?", None, True),
                ("How does {topic} relate to other concepts you've learned?", None, True),
            ],
            'yellow': [
                ("What is {topic} and when would you use it?", None, True),
                ("Give an example of {topic} in action.", None, True),
                ("What's the difference between {topic} and similar concepts?", None, True),
            ],
            'red': [
                ("What does {topic} mean? Let's break it down.", None, True),
                ("Can you describe what you know about {topic}?", None, True),
                ("What's the first thing you remember about {topic}?", None, True),
            ],
            'white': [
                ("What do you already know about {topic}?", None, True),
                ("Have you heard of {topic} before? What comes to mind?", None, True),
            ],
        }

        for subj_name, topic_name, mastery in all_topics[:15]:
            templates = question_templates.get(mastery, question_templates['white'])
            template = random.choice(templates)
            questions.append({
                'subject': subj_name,
                'topic': topic_name,
                'question': template[0].format(topic=topic_name),
                'answer': None,  # Would be filled from question bank
                'is_correct': template[2],
            })

        # Shuffle and limit
        random.shuffle(questions)
        return questions[:min(10, len(questions))]

    def _show_question(self):
        for w in self.quiz_scroll.winfo_children():
            w.destroy()

        if self.current_question >= len(self.questions):
            self._show_results()
            return

        q = self.questions[self.current_question]

        # Progress bar
        progress = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=8)
        progress.pack(fill='x', pady=(0, 10))

        pct = (self.current_question / len(self.questions)) * 100
        ctk.CTkLabel(progress,
                     text=f"Question {self.current_question + 1} / {len(self.questions)} ({pct:.0f}%)",
                     text_color=self.TEXT_SECONDARY).pack(side='left', padx=10)

        # Score display
        ctk.CTkLabel(progress, text=f"Score: {self.score}/{len(self.questions)}",
                     text_color=self.GREEN).pack(side='right', padx=10)

        # Question card
        card = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', pady=5)

        ctk.CTkLabel(card, text=q['topic'],
                     font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=self.ACCENT).pack(anchor='w', padx=15, pady=(10, 0))

        ctk.CTkLabel(card, text=q['question'],
                     font=ctk.CTkFont(size=16),
                     text_color=self.TEXT_PRIMARY).pack(anchor='w', padx=15, pady=10)

        # Text input for answer
        self.answer_entry = ctk.CTkEntry(card, height=80, font=ctk.CTkFont(size=13),
                                          placeholder_text="Type your answer here...")
        self.answer_entry.pack(fill='x', padx=15, pady=5)
        self.answer_entry.focus_set()

        # Answer text area
        self.answer_text = ctk.CTkTextbox(card, height=120, font=ctk.CTkFont(size=12),
                                           fg_color=self.BG_DARK, text_color=self.TEXT_PRIMARY)
        self.answer_text.pack(fill='x', padx=15, pady=5)

        # Buttons
        btn_frame = ctk.CTkFrame(self.quiz_scroll, fg_color="transparent")
        btn_frame.pack(fill='x', pady=10)

        ctk.CTkButton(btn_frame, text="💡 Hint", fg_color=self.YELLOW,
                      hover_color="#CA8A04",
                      command=self._show_hint, height=35).pack(side='left', padx=5)

        ctk.CTkButton(btn_frame, text="✓ Submit Answer", fg_color=self.ACCENT,
                      hover_color="#6D28D9",
                      command=self._submit_answer, height=35).pack(side='left', padx=5)

        ctk.CTkButton(btn_frame, text="Skip →", fg_color=self.BG_CARD,
                      hover_color=self.BG_HOVER,
                      command=self._next_question, height=35).pack(side='right', padx=5)

    def _show_hint(self):
        self.hints_used += 1
        q = self.questions[self.current_question]
        hint = f"💡 Hint about {q['topic']}: Think about the fundamental principles involved."
        self.answer_text.delete("1.0", "end")
        self.answer_text.insert("1.0", hint)

    def _submit_answer(self):
        answer = self.answer_text.get("1.0", "end-1c").strip()
        if not answer:
            answer = self.answer_entry.get().strip()

        q = self.questions[self.current_question]
        # Auto-grade: for demo, always mark correct (in production, check against answer)
        if answer:
            self.score += 1

        self.current_question += 1
        self._show_question()

    def _next_question(self):
        self.current_question += 1
        self._show_question()

    def _show_results(self):
        for w in self.quiz_scroll.winfo_children():
            w.destroy()

        pct = round(self.score / len(self.questions) * 100) if self.questions else 0

        card = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', pady=20, padx=10)

        # Score display
        score_label = ctk.CTkLabel(card,
                                    text=f"{self.score} / {len(self.questions)} ({pct}%)",
                                    font=ctk.CTkFont(size=36, weight="bold"),
                                    text_color=self.GREEN if pct >= 70 else self.YELLOW if pct >= 40 else self.RED)
        score_label.pack(pady=10)

        # Grade
        if pct >= 90:
            grade = "Excellent! 🌟"
        elif pct >= 70:
            grade = "Good job! 👍"
        elif pct >= 50:
            grade = "Keep practicing! 📚"
        else:
            grade = "Let's review this topic again 🔄"

        ctk.CTkLabel(card, text=grade,
                     font=ctk.CTkFont(size=18),
                     text_color=self.TEXT_PRIMARY).pack(pady=5)

        # Stats
        stats = f"Hints used: {self.hints_used} | Questions: {len(self.questions)}"
        ctk.CTkLabel(card, text=stats,
                     font=ctk.CTkFont(size=12),
                     text_color=self.TEXT_SECONDARY).pack(pady=5)

        # Save to database
        self.db.add_quiz("quiz-session", self.subject_var.get(), pct,
                         len(self.questions), self.score, self.hints_used)
        self.db.log_session("quiz", topic=self.subject_var.get())

        # Buttons
        btn_frame = ctk.CTkFrame(card, fg_color="transparent")
        btn_frame.pack(pady=15)

        ctk.CTkButton(btn_frame, text="🔄 Retry Quiz", fg_color=self.ACCENT,
                      hover_color="#6D28D9", command=self._start_quiz,
                      height=35, width=140).pack(side='left', padx=5)

        ctk.CTkButton(btn_frame, text="📊 View Progress", fg_color=self.BG_DARK,
                      hover_color=self.BG_HOVER,
                      command=lambda: None, height=35, width=140).pack(side='left', padx=5)
