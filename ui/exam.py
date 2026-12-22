"""
Exam view — timed exams with auto-grading, MCQ and FRQ, from physics lecture slides.
"""
import customtkinter as ctk
import os
import sys
import time
import random
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.db import ProgressDB
from data.physics_content import PhysicsContentGenerator, make_generator
from data.srs import quality_from_credit
from data.mastery import refresh_all_mastery
from data.keys import normalize_subject, MIXED_TOPIC


class ExamView(ctk.CTkFrame):
    """Timed exam system with grading and review."""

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
        self.subject_name = "All"
        self.current_gen = PhysicsContentGenerator(topics=[], subject_name="All Topics")
        self.exam_questions = []
        self.exam_answers = {}
        self.timer_seconds = 0
        self.timer_running = False
        self.timer_id = None
        self.exam_started = False
        self.exam_ended = False
        self._build_layout()

    def _extract_keywords(self, text):
        """Extract meaningful keywords from text."""
        stop_words = {'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been',
                      'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will',
                      'would', 'could', 'should', 'may', 'might', 'shall', 'can',
                      'to', 'of', 'in', 'for', 'on', 'with', 'at', 'by', 'from',
                      'as', 'into', 'through', 'during', 'before', 'after',
                      'and', 'but', 'or', 'nor', 'so', 'yet', 'both', 'either',
                      'neither', 'not', 'no', 'this', 'that', 'these', 'those',
                      'it', 'its', 'what', 'which', 'who', 'whom', 'when',
                      'where', 'why', 'how', 'all', 'each', 'every', 'most',
                      'some', 'any', 'between', 'under', 'over', 'above', 'below',
                      'then', 'than', 'if', 'while', 'about', 'very', 'just',
                      'also', 'such', 'only', 'own', 'same', 'other'}
        words = set()
        for word in text.lower().replace('-', ' ').split():
            clean = word.strip('.,;:!?\'"()[]{}')
            if len(clean) > 3 and clean not in stop_words:
                words.add(clean)
        return list(words)

    def _build_layout(self):
        # Top bar
        top = ctk.CTkFrame(self, fg_color=self.BG_CARD, corner_radius=0)
        top.pack(fill='x')

        ctk.CTkLabel(top, text="📋 Exam Mode",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=self.TEXT_PRIMARY, anchor='w').pack(
                         side='left', padx=15, pady=12)

        # Settings row
        settings = ctk.CTkFrame(self, fg_color=self.BG_DARK, corner_radius=0)
        settings.pack(fill='x', padx=15, pady=5)

        ctk.CTkLabel(settings, text="Time Limit:", text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).pack(side='left', padx=5)
        self.time_var = ctk.StringVar(value="30")
        ctk.CTkEntry(settings, textvariable=self.time_var, width=60,
                     fg_color=self.BG_CARD, text_color=self.TEXT_PRIMARY).pack(
                         side='left', padx=2)
        ctk.CTkLabel(settings, text="min", text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).pack(side='left')

        ctk.CTkLabel(settings, text="Subject:", text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).pack(side='left', padx=(20, 5))
        self.exam_subject_var = ctk.StringVar(value="All")
        exam_subjects = ["All"] + list(self.vault_data.subjects.keys())
        ctk.CTkComboBox(settings, values=exam_subjects, variable=self.exam_subject_var,
                        width=180, fg_color=self.BG_CARD, text_color=self.TEXT_PRIMARY,
                        dropdown_fg_color=self.BG_DARK, button_color=self.ACCENT).pack(
                            side='left', padx=2)

        ctk.CTkLabel(settings, text="Questions:", text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).pack(side='left', padx=(20, 5))
        self.num_var = ctk.StringVar(value="10")
        ctk.CTkEntry(settings, textvariable=self.num_var, width=60,
                     fg_color=self.BG_CARD, text_color=self.TEXT_PRIMARY).pack(
                         side='left', padx=2)

        ctk.CTkLabel(settings, text="Type:", text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).pack(side='left', padx=(20, 5))
        self.qtype_var = ctk.StringVar(value="Both (MCQ + FRQ)")
        ctk.CTkComboBox(settings, values=["MCQ Only", "FRQ Only", "Both (MCQ + FRQ)"],
                        variable=self.qtype_var, width=180, fg_color=self.BG_CARD,
                        button_color=self.ACCENT, text_color=self.TEXT_PRIMARY,
                        dropdown_fg_color=self.BG_DARK).pack(side='right', padx=5)

        # Main area
        self.main_frame = ctk.CTkScrollableFrame(self, fg_color=self.BG_DARK)
        self.main_frame.pack(fill='both', expand=True, padx=15, pady=10)

        # Timer display
        self.timer_label = ctk.CTkLabel(self, text="⏱ 30:00",
                                        font=ctk.CTkFont(size=20, weight="bold"),
                                        text_color=self.TEXT_PRIMARY,
                                        fg_color=self.BG_CARD)
        self.timer_label.pack(fill='x', padx=15, pady=(0, 5))

        # Welcome screen
        self._show_exam_setup()

    def _show_exam_setup(self):
        for w in self.main_frame.winfo_children():
            w.destroy()

        card = ctk.CTkFrame(self.main_frame, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', pady=20)

        ctk.CTkLabel(card, text="📋 Exam Mode",
                     font=ctk.CTkFont(size=24, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(pady=(15, 5))

        ctk.CTkLabel(card, text="Timed exam powered by your real physics lecture slides.",
                     font=ctk.CTkFont(size=13),
                     text_color=self.TEXT_SECONDARY).pack(pady=5)

        ctk.CTkLabel(card, text="Questions are pulled from your 8 chapters of PHY 2048 lecture slides.",
                     font=ctk.CTkFont(size=12),
                     text_color=self.TEXT_MUTED).pack(pady=5)

        # Topic breakdown
        topics = self.current_gen.get_all_topics()
        topic_frame = ctk.CTkFrame(card, fg_color=self.BG_DARK, corner_radius=8)
        topic_frame.pack(fill='x', padx=20, pady=10)

        ctk.CTkLabel(topic_frame, text=f"📚 Chapters covered ({self.subject_name}):",
                     font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=self.ACCENT).pack(anchor='w', padx=10, pady=(8, 4))

        for t in topics:
            ctk.CTkLabel(topic_frame, text=f"  • {t['chapter'] or t['title']}",
                         font=ctk.CTkFont(size=11),
                         text_color=self.TEXT_SECONDARY, anchor='w').pack(
                             fill='x', padx=10, pady=1)

        # Rules
        rules = ctk.CTkFrame(card, fg_color=self.BG_DARK, corner_radius=8)
        rules.pack(fill='x', padx=20, pady=10)

        rules_text = [
            "• MCQ: Select the correct answer from 4 options",
            "• FRQ: Type your answer in the text box",
            "• Timer counts down — manage your time wisely",
            "• You can submit early or let time run out",
            "• Results show correct answers with explanations for review",
        ]
        for rule in rules_text:
            ctk.CTkLabel(rules, text=f"  {rule}", font=ctk.CTkFont(size=12),
                         text_color=self.TEXT_SECONDARY, anchor='w').pack(
                             fill='x', padx=10, pady=1)

        ctk.CTkButton(card, text="🚀 Start Exam",
                      font=ctk.CTkFont(size=14, weight="bold"),
                      fg_color=self.ACCENT, hover_color="#6D28D9",
                      command=self._start_exam, height=40, width=200).pack(pady=15)

    def _start_exam(self):
        """Start the exam."""
        self.subject_name = self.exam_subject_var.get()
        self.exam_started = True
        self.exam_ended = False
        self.timer_seconds = int(self.time_var.get()) * 60
        self.timer_running = True
        self.exam_answers = {}
        self.current_gen = self._make_generator(self.subject_name)
        self._generate_questions()
        self._show_timer()
        self._show_exam_questions()
        self._start_timer()

    def _make_generator(self, subject_name: str):
        """Create a content generator filtered to the given subject."""
        return make_generator(self.vault_data, subject_name)

    def _generate_questions(self):
        """Generate exam questions from physics lecture slides."""
        self.exam_questions = []
        qtype = self.qtype_var.get()
        num = min(int(self.num_var.get()), 20)

        if qtype in ("MCQ Only", "Both (MCQ + FRQ)"):
            mcqs = self.current_gen.generate_mcqs(num // 2 + 1)
            for mcq in mcqs:
                self.exam_questions.append({
                    'type': 'MCQ',
                    'subject': mcq.chapter if hasattr(mcq, 'chapter') and mcq.chapter else self.subject_name,
                    'topic': mcq.topic,
                    'question': mcq.question,
                    'options': mcq.options[:4],
                    'correct': mcq.correct,
                    'explanation': mcq.explanation,
                    'chapter': mcq.chapter,
                    'answer': mcq.explanation or mcq.correct,
                })

        if qtype in ("FRQ Only", "Both (MCQ + FRQ)"):
            frqs = self.current_gen.generate_frqs(num // 2 + 1)
            for frq in frqs:
                self.exam_questions.append({
                    'type': 'FRQ',
                    'subject': frq.chapter if hasattr(frq, 'chapter') and frq.chapter else self.subject_name,
                    'topic': frq.topic,
                    'question': frq.question,
                    'model_answer': frq.model_answer,
                    'rubric': frq.rubric,
                    'chapter': frq.chapter,
                    'points': frq.points,
                })

        random.shuffle(self.exam_questions)
        self.exam_questions = self.exam_questions[:num]

    def _show_timer(self):
        self._update_timer_display()

    def _update_timer_display(self):
        if self.timer_seconds <= 0:
            self.timer_running = False
            self.timer_label.configure(text="⏱ TIME'S UP!", text_color=self.RED)
            self._submit_exam()
            return

        mins = self.timer_seconds // 60
        secs = self.timer_seconds % 60
        color = self.TEXT_PRIMARY if mins > 5 else self.YELLOW if mins > 2 else self.RED
        self.timer_label.configure(
            text=f"⏱ {mins:02d}:{secs:02d}",
            text_color=color
        )

    def _start_timer(self):
        if self.timer_seconds > 0 and self.timer_running:
            self.timer_seconds -= 1
            self._update_timer_display()
            self.timer_id = self.after(1000, self._start_timer)

    def _show_exam_questions(self):
        # Reset question tracking
        for q in self.exam_questions:
            q['_selected'] = [-1, -1]
            q['_answered'] = False
        self._current_q = 0
        self._show_question_page()

    def _show_question_page(self):
        for w in self.main_frame.winfo_children():
            w.destroy()

        total = len(self.exam_questions)
        q = self.exam_questions[self._current_q]

        # Progress bar
        progress_card = ctk.CTkFrame(self.main_frame, fg_color=self.BG_DARK, corner_radius=8)
        progress_card.pack(fill='x', padx=20, pady=(5, 10))

        ctk.CTkLabel(progress_card, text=f"Question {self._current_q + 1} of {total}",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=self.ACCENT).pack(anchor='w', padx=10, pady=5)

        # Progress bar
        progress_frame = ctk.CTkFrame(progress_card, fg_color="#1a2332", corner_radius=4)
        progress_frame.pack(fill='x', padx=10, pady=(0, 5))

        progress = (self._current_q + 1) / total
        progress_width = int(progress * 400)
        ctk.CTkLabel(progress_frame, text="",
                      fg_color=self.ACCENT, height=8, width=progress_width).place(x=0, y=2)

        # Question card
        card = ctk.CTkFrame(self.main_frame, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', padx=20, pady=5)

        # Question header
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.pack(fill='x', pady=(10, 0))

        qtype_color = self.BLUE if q['type'] == 'MCQ' else self.GREEN
        qtype_label = ctk.CTkLabel(
            header, text=q['type'],
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=qtype_color, fg_color=self.BG_DARK,
            corner_radius=6, padx=6, pady=2)
        qtype_label.pack(side='left', padx=(10, 5))

        ctk.CTkLabel(header, text=q['topic'],
                     font=ctk.CTkFont(size=11),
                     text_color=self.TEXT_SECONDARY).pack(
                         side='left', padx=5)

        # Question text
        q_label = ctk.CTkLabel(card, text=q['question'],
                                 font=ctk.CTkFont(size=14),
                                 text_color=self.TEXT_PRIMARY,
                                 anchor='w', wraplength=500)
        q_label.pack(fill='x', padx=15, pady=10)

        if q['type'] == 'MCQ':
            # MCQ options
            for j, opt in enumerate(q['options']):
                btn = ctk.CTkButton(
                    card,
                    text=f"  {chr(65+j)}) {opt}",
                    font=ctk.CTkFont(size=12),
                    fg_color=self.BG_DARK,
                    hover_color=self.BG_HOVER,
                    border_width=1,
                    border_color="#444",
                    height=40,
                    anchor='w',
                    command=lambda idx=self._current_q, opt_idx=j: self._select_mcq(idx, opt_idx)
                )
                btn.pack(fill='x', padx=15, pady=2)
                q[f'opt_{chr(65+j)}_btn'] = btn
        else:
            # FRQ answer area
            answer_box = ctk.CTkTextbox(card, height=150,
                                        font=ctk.CTkFont(size=12),
                                        fg_color=self.BG_DARK,
                                        text_color=self.TEXT_PRIMARY,
                                        border_color="#334155",
                                        border_width=1)
            answer_box.pack(fill='x', padx=15, pady=10)
            q['_text_widget'] = answer_box

        # Navigation buttons
        btn_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        btn_frame.pack(pady=15)

        # Prev button
        if self._current_q > 0:
            ctk.CTkButton(btn_frame, text="⬅ Prev",
                          fg_color=self.BG_CARD, hover_color=self.BG_HOVER,
                          command=self._prev_question, height=35, width=100).pack(side='left', padx=5)

        # Next or Submit
        if self._current_q < total - 1:
            ctk.CTkButton(btn_frame, text="Next ➡",
                          fg_color=self.ACCENT, hover_color="#6D28D9",
                          command=self._next_question, height=35, width=100).pack(side='right', padx=5)
        else:
            ctk.CTkButton(btn_frame, text="✅ Submit Exam",
                          fg_color=self.ACCENT, hover_color="#6D28D9",
                          command=self._submit_exam, height=35, width=130).pack(side='right', padx=5)

    def _prev_question(self):
        if self._current_q > 0:
            self._current_q -= 1
            self._show_question_page()

    def _next_question(self):
        if self._current_q < len(self.exam_questions) - 1:
            # Auto-save current answer before moving on
            self._save_current_answer()
            self._current_q += 1
            self._show_question_page()

    def _save_current_answer(self):
        """Save the answer for the current question."""
        q = self.exam_questions[self._current_q]
        if q['type'] == 'MCQ':
            sel = q.get('_selected', [-1, -1])
            if sel[0] == self._current_q and sel[1] >= 0:
                q['_saved_answer'] = chr(65 + sel[1])
        else:
            if '_text_widget' in q:
                q['_saved_answer'] = q['_text_widget'].get("1.0", "end-1c").strip()

    def _select_mcq(self, q_index, opt_index):
        """Handle MCQ option selection."""
        q = self.exam_questions[q_index]
        if q_index != self._current_q:
            return

        # Clear previous selection for this question
        for letter in 'ABCD':
            btn = q.get(f'opt_{letter}_btn')
            if btn:
                btn.configure(fg_color=self.BG_DARK, border_color="#444")

        # Highlight selected
        selected_letter = chr(65 + opt_index)
        btn = q.get(f'opt_{selected_letter}_btn')
        if btn:
            btn.configure(fg_color=self.ACCENT, border_color=self.ACCENT)

        q['_selected'] = [q_index, opt_index]
        q['_saved_answer'] = selected_letter

    def _submit_exam(self):
        if self.exam_ended:
            return

        self.exam_ended = True
        self.timer_running = False
        if self.timer_id:
            self.after_cancel(self.timer_id)

        # Save the current question's answer
        self._save_current_answer()

        # Show self-grade screen for FRQs, then grade
        has_frqs = any(q['type'] == 'FRQ' for q in self.exam_questions)
        if has_frqs:
            self._show_self_grade()
        else:
            self._grade_exam()

    def _show_self_grade(self):
        """Self-grade FRQ answers after submitting exam."""
        for w in self.main_frame.winfo_children():
            w.destroy()

        scroll = ctk.CTkScrollableFrame(self.main_frame, fg_color=self.BG_DARK)
        scroll.pack(fill='both', expand=True, padx=15, pady=10)

        ctk.CTkLabel(scroll, text="Self-grade your written answers",
                     font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(pady=10)

        self._rubric_vars = {}
        for i, q in enumerate(self.exam_questions):
            if q['type'] != 'FRQ':
                continue
            card = ctk.CTkFrame(scroll, fg_color=self.BG_CARD, corner_radius=10)
            card.pack(fill='x', pady=6, padx=4)

            ctk.CTkLabel(card, text=f"Q{i+1}: {q['question']}", wraplength=700, justify='left',
                         font=ctk.CTkFont(size=13), text_color=self.TEXT_PRIMARY).pack(
                             anchor='w', padx=12, pady=(10, 4))
            ctk.CTkLabel(card, text="Your answer:", font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=self.TEXT_MUTED).pack(anchor='w', padx=12)
            ctk.CTkLabel(card, text=(q.get('_saved_answer') or "(blank)"),
                         wraplength=700, justify='left',
                         text_color=self.TEXT_PRIMARY).pack(anchor='w', padx=12, pady=(0, 8))
            ctk.CTkLabel(card, text="Model answer:", font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=self.GREEN).pack(anchor='w', padx=12)
            model = q.get('model_answer', '')
            if model:
                ctk.CTkLabel(card, text=model, wraplength=700, justify='left',
                             text_color=self.TEXT_SECONDARY).pack(anchor='w', padx=12, pady=(0, 8))

            vars_ = []
            rubric_items = q.get('rubric', [])
            if rubric_items:
                ctk.CTkLabel(card, text="Check each key point you covered:",
                             font=ctk.CTkFont(size=10, weight="bold"),
                             text_color=self.YELLOW).pack(anchor='w', padx=12, pady=(0, 2))
                for item in rubric_items:
                    v = ctk.BooleanVar(value=False)
                    ctk.CTkCheckBox(card, text=item, variable=v,
                                    fg_color=self.BG_DARK, text_color=self.TEXT_PRIMARY,
                                    button_color=self.GREEN).pack(anchor='w', padx=18, pady=1)
                    vars_.append(v)
            self._rubric_vars[i] = vars_

        ctk.CTkButton(scroll, text="Finish and see results", height=40,
                      font=ctk.CTkFont(size=13, weight="bold"),
                      fg_color=self.GREEN, hover_color="#16a34a",
                      command=self._grade_exam).pack(pady=15)

    def _grade_exam(self):
        time_taken = int(self.time_var.get()) * 60 - self.timer_seconds
        score = 0
        total = len(self.exam_questions)

        with self.db.transaction():
            for i, q in enumerate(self.exam_questions):
                if q['type'] == 'MCQ':
                    saved = q.get('_saved_answer', '')
                    q['user_answer'] = saved if saved else "No answer"
                    q['graded'] = (saved == q['correct'])
                    # scored once below with the shared points logic
                    # Feed SM-2 only on wrong answers (wrong = strong signal of weakness)
                    if not q['graded']:
                        self.db.record_review(
                            q.get('subject', self.subject_name), q.get('topic', ''),
                            q['question'], q.get('answer', ''),
                            quality=2, source="exam")  # AGAIN
                else:
                    # FRQ — self-grade from rubric
                    vars_ = self._rubric_vars.get(i, [])
                    ticked = sum(v.get() for v in vars_)
                    rubric_len = len(vars_) if vars_ else 1
                    credit = ticked / rubric_len
                    q['user_answer'] = q.get('_saved_answer') or ''
                    q['graded'] = bool(vars_) and ticked / len(vars_) >= 0.6
                    q['credit'] = credit
                    if q['user_answer']:
                        # Feed SM-2 scheduler
                        self.db.record_review(
                            q.get('subject', self.subject_name), q.get('topic', ''),
                            q['question'], q.get('model_answer', ''),
                            quality_from_credit(credit), source="exam")
                    else:
                        q['graded'] = False
                        q['credit'] = 0.0

                if q['graded']:
                    pts = q.get('points')
                    score += pts if isinstance(pts, int) else 1

        pct = round(score / total * 100) if total else 0

        # Save to database
        subject = normalize_subject(self.subject_name)
        topics = {q['topic'] for q in self.exam_questions}
        topic = topics.pop() if len(topics) == 1 else MIXED_TOPIC
        qtype = self.qtype_var.get()
        self.db.save_exam_session(
            topic, subject, pct,
            total, score, time_taken,
            answers=[{'question': q['question'], 'type': q['type'],
                      'user_answer': q['user_answer'],
                      'is_correct': q['graded']} for q in self.exam_questions],
            qtype=qtype,
            results=[
                {'subject': q['subject'], 'topic': q['topic'], 'question': q['question'],
                 'credit': q.get('credit', 1.0 if q['graded'] else 0.0),
                 'skipped': q['user_answer'] in ('', 'No answer')}
                for q in self.exam_questions])

        # Refresh mastery scores (in-place on TopicMastery objects)
        try:
            refresh_all_mastery(
                self.vault_data.subjects,
                lambda subj, topic: self.db.get_review_events(subj, topic))
        except Exception:
            pass

        # Show results
        for w in self.main_frame.winfo_children():
            w.destroy()

        card = ctk.CTkFrame(self.main_frame, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', pady=20, padx=5)

        ctk.CTkLabel(card, text="📋 Exam Results",
                     font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(pady=(10, 5))

        score_color = self.GREEN if pct >= 70 else self.YELLOW if pct >= 40 else self.RED
        ctk.CTkLabel(card, text=f"{score} / {total} ({pct}%)",
                     font=ctk.CTkFont(size=36, weight="bold"),
                     text_color=score_color).pack(pady=5)

        time_info = f"Time taken: {time_taken // 60}m {time_taken % 60}s"
        ctk.CTkLabel(card, text=time_info,
                     font=ctk.CTkFont(size=12),
                     text_color=self.TEXT_SECONDARY).pack(pady=5)

        # Grade breakdown
        ctk.CTkLabel(card, text="Question Review:",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(anchor='w', padx=15, pady=(15, 5))

        for i, q in enumerate(self.exam_questions):
            status = "✓" if q['graded'] else "✗"
            status_color = self.GREEN if q['graded'] else self.RED

            q_card = ctk.CTkFrame(card, fg_color=self.BG_DARK, corner_radius=8)
            q_card.pack(fill='x', padx=15, pady=3)

            ctk.CTkLabel(q_card, text=f"  {status} Q{i+1}: {q['type']} — {q['topic']}",
                         font=ctk.CTkFont(size=11),
                         text_color=status_color).pack(anchor='w', padx=5, pady=3)

            if q['type'] == 'MCQ':
                correct_idx = ord(q['correct']) - ord('A')
                correct_text = q['options'][correct_idx]
                ctk.CTkLabel(q_card, text=f"  Your answer: {q['user_answer']}",
                             font=ctk.CTkFont(size=10),
                             text_color=self.RED if not q['graded'] else self.GREEN).pack(
                                 anchor='w', padx=5, pady=1)
                ctk.CTkLabel(q_card, text=f"  Correct: {q['correct']}) {correct_text}",
                             font=ctk.CTkFont(size=10),
                             text_color=self.GREEN).pack(anchor='w', padx=5, pady=1)
                if 'explanation' in q:
                    ctk.CTkLabel(q_card, text=f"  💡 {q['explanation'][:100]}...",
                                 font=ctk.CTkFont(size=9),
                                 text_color=self.TEXT_MUTED).pack(anchor='w', padx=5, pady=1)
            else:
                ctk.CTkLabel(q_card, text=f"  Your answer: {q['user_answer'][:100] + '...' if q['user_answer'] else '(no answer)'}",
                             font=ctk.CTkFont(size=10),
                             text_color=self.TEXT_SECONDARY).pack(anchor='w', padx=5, pady=1)
                if q.get('model_answer'):
                    ctk.CTkLabel(q_card, text=f"  Model: {q['model_answer'][:100]}...",
                                 font=ctk.CTkFont(size=10),
                                 text_color=self.TEXT_MUTED).pack(anchor='w', padx=5, pady=1)

        # Buttons
        btn_frame = ctk.CTkFrame(card, fg_color="transparent")
        btn_frame.pack(pady=15)

        ctk.CTkButton(btn_frame, text="🔄 New Exam", fg_color=self.ACCENT,
                      hover_color="#6D28D9", command=self._show_exam_setup,
                      height=35, width=140).pack(side='left', padx=5)

        ctk.CTkButton(btn_frame, text="📊 View Progress", fg_color=self.BG_DARK,
                      hover_color=self.BG_HOVER,
                      command=lambda: None, height=35, width=140).pack(side='left', padx=5)
