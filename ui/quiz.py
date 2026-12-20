"""
Quiz view — interactive quizzes with progressive difficulty and instant feedback.

Supports MCQ (radio buttons, auto-graded) and FRQ (text, keyword-matched).
Each question shows feedback immediately after submission.
Results page shows per-question review with correct answers.
"""
import customtkinter as ctk
import os
import sys
import random
import re
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.db import ProgressDB
from data.content_generator import SubjectContentGenerator
from data.physics_content import PhysicsContentGenerator
from data.grading import grade_answer
from data.srs import quality_from_credit
from data.mastery import refresh_all_mastery
from data.keys import normalize_subject, MIXED_TOPIC, ALL_SUBJECTS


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

    STOP_WORDS = {
        'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
        'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
        'should', 'may', 'might', 'shall', 'can', 'to', 'of', 'in', 'for',
        'on', 'with', 'at', 'by', 'from', 'as', 'into', 'through', 'during',
        'before', 'after', 'above', 'below', 'between', 'out', 'off', 'over',
        'under', 'again', 'further', 'then', 'once', 'and', 'but', 'or',
        'nor', 'so', 'yet', 'both', 'either', 'neither', 'not', 'only',
        'own', 'same', 'than', 'too', 'very', 'just', 'about', 'up', 'down',
        'it', 'its', 'i', 'me', 'my', 'we', 'our', 'you', 'your', 'he',
        'she', 'they', 'them', 'their', 'his', 'her', 'this', 'that',
        'these', 'those', 'what', 'which', 'who', 'whom', 'how', 'when',
        'where', 'why', 'all', 'each', 'every', 'few', 'more', 'most',
        'other', 'some', 'such', 'no', 'any', 'because', 'until', 'while',
        'also', 'like', 'well', 'many', 'much', 'even', 'still', 'new',
        'one', 'two', 'first', 'use', 'used', 'using', 'include', 'includes',
        'including', 'fundamental', 'concept', 'important', 'related',
        'example', 'examples', 'application', 'applications', 'principles',
        'defined', 'definition', 'describes', 'described', 'term', 'terms',
        'knowledge', 'based', 'built', 'key', 'also', 'known', 'call',
        'called', 'means', 'provide', 'provides', 'providing',
    }

    def __init__(self, parent, db: ProgressDB, vault_data):
        super().__init__(parent, fg_color=self.BG_DARK)
        self.db = db
        self.vault_data = vault_data
        self.current_question = 0
        self.score = 0.0
        self.total_questions = 0
        self.hints_used = 0
        self.questions = []
        self.question_results = []
        self.results = []
        self._saved = False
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
        subject = self.subject_var.get()
        difficulty = self.difficulty_var.get()

        self.questions = self._generate_questions(subject, difficulty)
        self.current_question = 0
        self.score = 0.0
        self.hints_used = 0
        self.question_results = []
        self.results = []
        self._saved = False
        self._show_question()

    def _generate_questions(self, subject_filter, difficulty):
        """Generate real MCQ and FRQ questions from flashcards + generators."""
        # --- Gather (subject_name, topics) groups from the selected subject(s) ---
        # Each subject gets its own generator so every question carries the
        # subject it actually came from (not whichever subject was iterated last).
        groups = []
        for name, subj in self.vault_data.subjects.items():
            if subject_filter != "All Topics" and name != subject_filter:
                continue
            if subj.topics:
                groups.append((name, list(subj.topics)))

        if not groups:
            for name, subj in self.vault_data.subjects.items():
                if subj.topics:
                    groups = [(name, list(subj.topics[:15]))]
                    break

        if not groups:
            return []

        questions = []
        for subject_name, topics in groups:
            questions.extend(self._questions_for_subject(subject_name, topics))

        random.shuffle(questions)
        return questions[:min(10, len(questions))]

    @staticmethod
    def _questions_for_subject(subject_name, topics):
        """Build the FRQ + MCQ pool for one subject, tagged with that subject."""
        generator = SubjectContentGenerator(topics, subject_name)
        # vault topic name -> stable topic_id (generator may prefix names, e.g. "Formula: X")
        ids = {t.name: getattr(t, 'topic_id', '') for t in topics}

        def tid(topic):
            return ids.get(topic) or ids.get(topic.removeprefix("Formula: ")) or None

        questions = []
        # --- FRQ pool: from flashcards (real reference answers) ---
        for card in generator.generate_flashcards(50):
            if not card.answer.strip():
                continue
            questions.append({
                'type': 'frq',
                'subject': subject_name,
                'topic': card.topic,
                'topic_id': tid(card.topic),
                'question': card.question,
                'answer': card.answer,   # reference answer to grade against
                'hints': 0,
            })

        # --- MCQ pool: from generator ---
        for mcq in generator.generate_mcqs(n=8):
            questions.append({
                'type': 'mcq',
                'subject': subject_name,
                'topic': mcq.topic,
                'topic_id': tid(mcq.topic),
                'question': mcq.question,
                'options': list(mcq.options),
                'correct_letter': mcq.correct,
                'correct_index': ord(mcq.correct) - ord('A'),
                'explanation': mcq.explanation,
                'chapter': mcq.chapter,
                'answer': mcq.explanation or mcq.correct,
                'hints': 0,
            })
        return questions

    def _show_question(self):
        for w in self.quiz_scroll.winfo_children():
            w.destroy()

        if self.current_question >= len(self.questions):
            self._show_results()
            return

        q = self.questions[self.current_question]
        total = len(self.questions)

        # Progress bar
        progress = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=8)
        progress.pack(fill='x', pady=(0, 10))

        pct = (self.current_question / total) * 100
        ctk.CTkLabel(progress,
                     text=f"Question {self.current_question + 1} / {total} ({pct:.0f}%)",
                     text_color=self.TEXT_SECONDARY).pack(side='left', padx=10)

        ctk.CTkLabel(progress, text=f"Score: {self.score:g}/{total}",
                     text_color=self.GREEN).pack(side='right', padx=10)

        # Question card
        card = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', pady=5)

        # Subject + topic badge
        topic_label = q['topic']
        if q.get('chapter'):
            topic_label = f"{q['chapter']} — {q['topic']}"
        ctk.CTkLabel(card, text=topic_label,
                     font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=self.ACCENT).pack(anchor='w', padx=15, pady=(10, 0))

        ctk.CTkLabel(card, text=q['question'],
                     font=ctk.CTkFont(size=16),
                     text_color=self.TEXT_PRIMARY).pack(anchor='w', padx=15, pady=10)

        # Type-specific widget
        if q['type'] == 'mcq':
            self._render_mcq(card, q)
        elif q['type'] == 'frq':
            self._render_frq(card, q)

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

    def _render_mcq(self, card, q):
        """Render an MCQ with radio-button options."""
        options_frame = ctk.CTkFrame(card, fg_color="transparent")
        options_frame.pack(fill='x', padx=15, pady=10)

        self.mcq_var = ctk.StringVar(value="")
        ctk.CTkLabel(options_frame, text="🔘 Select the best answer:",
                     text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=11)).pack(anchor='w', pady=(0, 5))

        for idx, opt in enumerate(q['options']):
            letter = chr(ord('A') + idx)
            radio = ctk.CTkRadioButton(
                options_frame,
                text=f"{letter}) {opt}",
                variable=self.mcq_var, value=letter,
                text_color=self.TEXT_PRIMARY,
                fg_color=self.BG_DARK,
                button_color=self.ACCENT,
                hover_color=self.BG_HOVER,
                corner_radius=8
            )
            radio.pack(fill='x', pady=2, anchor='w')

    def _render_frq(self, card, q):
        """Render an FRQ with a single text area and labels."""
        ctk.CTkLabel(card, text="\u270f\ufe0f Type your answer below:",
                     text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=11)).pack(anchor='w', padx=15, pady=(0, 5))

        self.answer_text = ctk.CTkTextbox(card, height=140, font=ctk.CTkFont(size=13),
                                          fg_color=self.BG_DARK, text_color=self.TEXT_PRIMARY)
        self.answer_text.pack(fill='x', padx=15, pady=(5, 5))
        self.answer_text.focus_set()

        # Hint display (progressive)
        self.hint_label = ctk.CTkLabel(card, text="", wraplength=700, justify='left',
                                       font=ctk.CTkFont(size=12),
                                       text_color=self.YELLOW)
        self.hint_label.pack(anchor='w', padx=15)

        # Message label (errors, feedback)
        self.msg_label = ctk.CTkLabel(card, text="", text_color=self.RED,
                                      font=ctk.CTkFont(size=12))
        self.msg_label.pack(anchor='w', padx=15, pady=(0, 8))

    def _show_hint(self):
        """Progressive hints that never overwrite the student's answer."""
        q = self.questions[self.current_question]
        q['hints'] += 1
        self.hints_used += 1

        if q['type'] == 'mcq':
            hint = (
                f"\U0001f4a1 Hint: The correct answer relates to "
                f"{q['topic']}. Think about the core definition."
            )
        else:
            answer_words = q.get('answer', '').split()
            if answer_words:
                if q['hints'] == 1:
                    hint = f"Hint 1: the answer is about {len(answer_words)} words and starts with \u201c{answer_words[0]}\u201d."
                elif q['hints'] == 2:
                    keep = max(3, len(answer_words) // 3)
                    hint = f"Hint 2: {' '.join(answer_words[:keep])} \u2026"
                else:
                    hint = "No more hints, give it your best shot."
            else:
                hint = f"\U0001f4a1 Hint: A good answer should mention key terms related to {q['topic']}."

        self.hint_label.configure(text=hint)

    def _submit_answer(self):
        q = self.questions[self.current_question]

        if q['type'] == 'mcq':
            # MCQ: save answer, show self-grade screen (no auto-grade)
            answer = self.mcq_var.get().strip()
            if not answer:
                self.msg_label.configure(text="Select an option first, or press Skip.")
                return
            q['_saved_answer'] = answer
            self._show_mcq_self_grade(q)
            return

        # FRQ: text answer
        answer = self.answer_text.get("1.0", "end-1c").strip()
        if not answer:
            self.msg_label.configure(text="Type an answer first, or press Skip.")
            return

        q['user_answer'] = answer
        result = grade_answer(answer, q['answer'])
        self._show_feedback(q, result)

    def _show_mcq_self_grade(self, q):
        """Show self-grade screen for MCQ (no auto-grade, user decides)."""
        for w in self.quiz_scroll.winfo_children():
            w.destroy()

        card = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', pady=5)

        ctk.CTkLabel(card, text=q['question'], wraplength=700, justify='left',
                     font=ctk.CTkFont(size=16), text_color=self.TEXT_PRIMARY
                     ).pack(anchor='w', padx=15, pady=(12, 8))

        # Show user's answer
        ctk.CTkLabel(card, text=f"You selected: {q['_saved_answer']}",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=self.YELLOW).pack(anchor='w', padx=15, pady=(4, 2))

        # Show correct answer
        ctk.CTkLabel(card, text=f"Correct: {q.get('answer', '(explanation)')}",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=self.GREEN).pack(anchor='w', padx=15, pady=(4, 8))

        if q.get('explanation'):
            ctk.CTkLabel(card, text=f"Explanation: {q['explanation']}",
                         wraplength=700, justify='left',
                         text_color=self.TEXT_SECONDARY).pack(anchor='w', padx=15, pady=(0, 12))

        ctk.CTkLabel(card, text="How solid was your recall?",
                     text_color=self.TEXT_SECONDARY).pack(anchor='w', padx=15, pady=(4, 4))

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(anchor='w', padx=15, pady=(0, 15))
        for label, credit, color in [("✓ Got it", 1.0, self.GREEN),
                                     ("~ Partly", 0.5, self.YELLOW),
                                     ("✕ Missed", 0.0, self.RED)]:
            ctk.CTkButton(btns, text=label, width=110, height=36, fg_color=color,
                          command=lambda c=credit: self._record(c)
                          ).pack(side='left', padx=5)

    def _next_question(self):
        """Skip button — records zero and advances."""
        self._record(0.0, skipped=True)

    def _show_feedback(self, q, result):
        """Show model answer + grade suggestion, then confirm."""
        for w in self.quiz_scroll.winfo_children():
            w.destroy()

        card = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', pady=5)

        ctk.CTkLabel(card, text=q['question'], wraplength=700, justify='left',
                     font=ctk.CTkFont(size=16), text_color=self.TEXT_PRIMARY
                     ).pack(anchor='w', padx=15, pady=(12, 8))

        ctk.CTkLabel(card, text="Your answer", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=self.TEXT_MUTED).pack(anchor='w', padx=15)
        ctk.CTkLabel(card, text=q['user_answer'], wraplength=700, justify='left',
                     text_color=self.TEXT_PRIMARY).pack(anchor='w', padx=15, pady=(0, 8))

        ctk.CTkLabel(card, text="Reference answer", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=self.GREEN).pack(anchor='w', padx=15)
        ctk.CTkLabel(card, text=q['answer'], wraplength=700, justify='left',
                     text_color=self.TEXT_PRIMARY).pack(anchor='w', padx=15, pady=(0, 8))

        verdict_text = {
            'correct': ("Looks correct", self.GREEN),
            'partial': ("Partly there", self.YELLOW),
            'incorrect': ("Looks incomplete", self.RED),
        }[result.verdict]
        ctk.CTkLabel(card, text=f"Auto-check: {verdict_text[0]} "
                                f"({round(result.coverage * 100)}% of key terms)",
                     text_color=verdict_text[1], font=ctk.CTkFont(size=13, weight="bold")
                     ).pack(anchor='w', padx=15, pady=(4, 2))
        if result.missed:
            ctk.CTkLabel(card, text="Missing terms: " + ", ".join(result.missed[:8]),
                         text_color=self.TEXT_SECONDARY, wraplength=700, justify='left'
                         ).pack(anchor='w', padx=15, pady=(0, 8))

        ctk.CTkLabel(card, text="How did you really do?",
                     text_color=self.TEXT_SECONDARY).pack(anchor='w', padx=15, pady=(8, 4))

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(anchor='w', padx=15, pady=(0, 15))
        for label, credit, color in [("✓ Got it", 1.0, self.GREEN),
                                     ("~ Partly", 0.5, self.YELLOW),
                                     ("\u2717 Missed", 0.0, self.RED)]:
            # highlight the auto-suggested choice
            suggested = (credit == result.suggested_credit)
            ctk.CTkButton(btns, text=label, width=110, height=36, fg_color=color,
                          border_width=3 if suggested else 0, border_color=self.TEXT_PRIMARY,
                          command=lambda c=credit: self._record(c)
                          ).pack(side='left', padx=5)

    def _record(self, credit, skipped=False):
        """Record the result for this question, cap at 0.5 if hints used, advance."""
        q = self.questions[self.current_question]
        if q['hints'] > 0 and credit > 0:
            credit = min(credit, 0.5)
        self.score += credit
        self.results.append({
            'subject': q['subject'], 'topic': q['topic'], 'topic_id': q.get('topic_id'),
            'question': q['question'], 'credit': credit,
            'hints': q['hints'], 'skipped': skipped,
        })
        # Feed into SM-2 scheduler
        if not skipped:
            self.db.record_review(
                q['subject'], q['topic'], q['question'], q['answer'],
                quality_from_credit(credit, q['hints']), source="quiz",
                topic_id=q.get('topic_id'))
        self.current_question += 1
        self._show_question()

    def _show_results(self):
        for w in self.quiz_scroll.winfo_children():
            w.destroy()

        total = len(self.questions)
        pct = round(self.score / total * 100) if total else 0

        card = ctk.CTkFrame(self.quiz_scroll, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', pady=20, padx=10)

        # Score display
        score_label = ctk.CTkLabel(card,
                                    text=f"{self.score:g} / {total} ({pct}%)",
                                    font=ctk.CTkFont(size=36, weight="bold"),
                                    text_color=self.GREEN if pct >= 70 else self.YELLOW if pct >= 40 else self.RED)
        score_label.pack(pady=10)

        # Grade
        if pct >= 90:
            grade = "Excellent! \U0001f31f"
        elif pct >= 70:
            grade = "Good job! \U0001f44d"
        elif pct >= 50:
            grade = "Keep practicing! \U0001f4da"
        else:
            grade = "Let's review this topic again \U0001f504"

        ctk.CTkLabel(card, text=grade,
                     font=ctk.CTkFont(size=18),
                     text_color=self.TEXT_PRIMARY).pack(pady=5)

        # Stats
        stats = f"Hints used: {self.hints_used} | Questions: {total}"
        ctk.CTkLabel(card, text=stats,
                     font=ctk.CTkFont(size=12),
                     text_color=self.TEXT_SECONDARY).pack(pady=5)

        # Save once (this function re-renders, so guard it)
        if not self._saved and self.questions:
            self._saved = True
            # Label the session from the questions actually asked, not the dropdown text
            subjects = {r['subject'] for r in self.results}
            subject = (normalize_subject(subjects.pop()) if len(subjects) == 1
                       else ALL_SUBJECTS)
            topic_keys = {(r['topic'], r.get('topic_id')) for r in self.results}
            topic, topic_id = (topic_keys.pop() if len(topic_keys) == 1
                               else (MIXED_TOPIC, None))

            self.db.save_quiz_session(topic, subject, pct, len(self.questions),
                                      round(self.score), self.hints_used, self.results,
                                      topic_id=topic_id)
            # Refresh mastery scores (in-place on TopicMastery objects)
            try:
                refresh_all_mastery(
                    self.vault_data.subjects,
                    lambda subj, topic: self.db.get_review_events(subj, topic))
            except Exception:
                pass

        # Buttons
        btn_frame = ctk.CTkFrame(card, fg_color="transparent")
        btn_frame.pack(pady=15)

        ctk.CTkButton(btn_frame, text="\U0001f504 Retry Quiz", fg_color=self.ACCENT,
                      hover_color="#6D28D9", command=self._start_quiz,
                      height=35, width=140).pack(side='left', padx=5)

        ctk.CTkButton(btn_frame, text="\U0001f4ca View Progress", fg_color=self.BG_DARK,
                      hover_color=self.BG_HOVER,
                      command=lambda: None, height=35, width=140).pack(side='left', padx=5)
