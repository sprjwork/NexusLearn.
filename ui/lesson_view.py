"""
Lesson view (G6) - static Predict -> Teach -> Check lessons.

Lessons come from the author-written proposition graph (data/lessons/*.json)
via ``lesson_planner.build_lesson``. Nothing is AI-generated.

Flow for each proposition:
  1. Predict - the student commits to an answer *before* seeing the material
  2. Teach   - the proposition, an explanation and a worked example
  3. Check   - a quick question, graded with the same graders as Quiz

All grading/persistence lives in ``LessonSession`` so this file only renders.
Results are saved when the lesson finishes, or (partially) when the student
switches to another lesson mid-way.
"""
import customtkinter as ctk
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.db import ProgressDB
from data.lesson_planner import LessonSession, build_lesson
from data.mastery import refresh_all_mastery
from data.misconceptions import default_catalog
from data.propositions import PropositionGraph, default_graph, get_unlocked_topics


class LessonView(ctk.CTkFrame):
    """Three-phase Predict -> Teach -> Check lesson player."""

    ACCENT = "#7C3AED"
    ACCENT_HOVER = "#6D28D9"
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

    PHASES = [("predict", "1  Predict", "#3B82F6"),
              ("teach", "2  Teach", "#7C3AED"),
              ("check", "3  Check", "#22C55E")]
    LOCK = "\U0001f512 "

    def __init__(self, parent, db: ProgressDB, vault_data, graph: PropositionGraph = None):
        super().__init__(parent, fg_color=self.BG_DARK)
        self.db = db
        self.vault_data = vault_data
        self._load_error = None
        if graph is None:
            try:
                graph = default_graph()
            except (ValueError, OSError) as e:    # bad lesson file must not crash the app
                self._load_error = str(e)
                graph = PropositionGraph()
        self.graph = graph
        self.session = None
        self._topic_map = {}          # combobox label -> topic name
        self._answer_var = None       # IntVar (MCQ) or CTkTextbox (FRQ) of the current step
        self._build_layout()
        self._refresh_subjects()

    # ── layout ───────────────────────────────────────────────────────────
    def _build_layout(self):
        top = ctk.CTkFrame(self, fg_color=self.BG_CARD, corner_radius=0)
        top.pack(fill='x')
        ctk.CTkLabel(top, text="\U0001f9e9 Lessons", font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(side='left', padx=15, pady=12)

        ctk.CTkButton(top, text="\u25b6 Recommended", width=130, fg_color=self.BG_HOVER,
                      hover_color=self.ACCENT, command=self._start_recommended
                      ).pack(side='right', padx=(5, 15))
        ctk.CTkButton(top, text="Start lesson", width=110, fg_color=self.ACCENT,
                      hover_color=self.ACCENT_HOVER, command=self._start_selected
                      ).pack(side='right', padx=5)
        self.topic_var = ctk.StringVar(value="")
        self.topic_box = ctk.CTkComboBox(top, values=[], variable=self.topic_var, width=230,
                                         fg_color=self.BG_DARK, button_color=self.ACCENT,
                                         dropdown_fg_color=self.BG_DARK)
        self.topic_box.pack(side='right', padx=5)
        ctk.CTkLabel(top, text="Topic:", text_color=self.TEXT_SECONDARY).pack(side='right', padx=5)
        self.subject_var = ctk.StringVar(value="")
        self.subject_box = ctk.CTkComboBox(top, values=[], variable=self.subject_var, width=220,
                                           fg_color=self.BG_DARK, button_color=self.ACCENT,
                                           dropdown_fg_color=self.BG_DARK,
                                           command=lambda _v: self._refresh_topics())
        self.subject_box.pack(side='right', padx=5)
        ctk.CTkLabel(top, text="Subject:", text_color=self.TEXT_SECONDARY).pack(side='right', padx=5)

        # Phase strip + progress
        strip = ctk.CTkFrame(self, fg_color=self.BG_DARK)
        strip.pack(fill='x', padx=20, pady=(12, 0))
        self.phase_labels = {}
        for i, (key, label, _color) in enumerate(self.PHASES):
            if i:
                ctk.CTkLabel(strip, text="\u2192", text_color=self.TEXT_MUTED,
                             font=ctk.CTkFont(size=16)).pack(side='left', padx=6)
            lbl = ctk.CTkLabel(strip, text=label, corner_radius=8, width=110, height=30,
                               fg_color=self.BG_CARD, text_color=self.TEXT_MUTED,
                               font=ctk.CTkFont(size=13, weight="bold"))
            lbl.pack(side='left')
            self.phase_labels[key] = lbl
        self.step_label = ctk.CTkLabel(strip, text="", text_color=self.TEXT_SECONDARY)
        self.step_label.pack(side='right')
        self.progress = ctk.CTkProgressBar(self, progress_color=self.ACCENT, height=8)
        self.progress.pack(fill='x', padx=20, pady=(8, 0))
        self.progress.set(0)

        self.body = ctk.CTkScrollableFrame(self, fg_color=self.BG_DARK)
        self.body.pack(fill='both', expand=True, padx=10, pady=10)
        if self._load_error:
            self._show_message(f"Could not load lesson content (data/lessons):\n{self._load_error}")
        else:
            self._show_message("Pick a subject and topic, then press Start lesson.\n"
                               "Or press \u25b6 Recommended for the next topic you're ready for.")

    # ── subject / topic selection ────────────────────────────────────────
    def _vault_subjects(self) -> dict:
        return getattr(self.vault_data, "subjects", None) or {}

    def _lesson_subjects(self) -> list[str]:
        """Vault subjects with at least one authored lesson; else the graph's subject codes."""
        names = [s for s in self._vault_subjects() if self.graph.topics(s)]
        if names:
            return names
        codes = []
        for p in self.graph:
            if p.subject not in codes:
                codes.append(p.subject)
        return codes

    def _lesson_topics(self, subject: str) -> list[str]:
        """Topic names that have a lesson: vault names first (so evidence lands on
        the vault topic), then graph-only topics."""
        out = []
        area = self._vault_subjects().get(subject)
        for t in getattr(area, "topics", []):
            if self.graph.has_topic(subject, t.name):
                out.append(t.name)
        covered = {self.graph.resolve_topic_id(subject, t) for t in out}
        for name in self.graph.topics(subject):
            if self.graph.resolve_topic_id(subject, name) not in covered:
                out.append(name)
        return out

    def _topic_locked(self, subject, topic) -> list[str]:
        """Missing prerequisite topics (empty = unlocked or unknown to the vault)."""
        try:
            from data.prerequisite_gating import gate_status, _find_topic
            subjects = self._vault_subjects()
            _, t = _find_topic(topic, subjects, subject)
            if t is None:
                return []
            st = gate_status(t, subjects, subject=subject)
            return [] if st.unlocked else list(st.missing)
        except Exception:
            return []

    def _refresh_subjects(self):
        subjects = self._lesson_subjects()
        self.subject_box.configure(values=subjects)
        if subjects and self.subject_var.get() not in subjects:
            self.subject_var.set(subjects[0])
        self._refresh_topics()

    def _refresh_topics(self):
        subject = self.subject_var.get()
        self._topic_map = {}
        for name in self._lesson_topics(subject):
            label = (self.LOCK if self._topic_locked(subject, name) else "") + name
            self._topic_map[label] = name
        labels = list(self._topic_map)
        self.topic_box.configure(values=labels)
        if labels and self.topic_var.get() not in labels:
            self.topic_var.set(labels[0])
        elif not labels:
            self.topic_var.set("")

    def refresh(self):
        """Called by the main window each time the view is shown."""
        if self.session is None or self.session.finished:
            self._refresh_subjects()

    # ── starting lessons ─────────────────────────────────────────────────
    def _start_selected(self):
        topic = self._topic_map.get(self.topic_var.get())
        if topic:
            self.load_lesson_for(topic, self.subject_var.get())

    def _start_recommended(self):
        from data.prerequisite_queue import next_lesson_topic
        subject = self.subject_var.get()
        try:
            t = next_lesson_topic(subject, self.vault_data)
        except Exception:
            t = None
        if t is None:
            self._show_message("Nothing to recommend: every unlocked topic in this subject "
                               "is already mastered (or the vault has no topics for it).")
            return
        if not self.graph.has_topic(subject, t.name):
            self._show_message(f"Your next recommended topic is \u201c{t.name}\u201d, but it "
                               "has no authored lesson yet.\nPick a topic from the list instead.")
            return
        self.load_lesson_for(t.name, subject)

    def load_lesson_for(self, topic, subject):
        """Public: start the lesson for ``topic`` (also used by main window navigation)."""
        self._save_session()                      # keep partial progress of the old lesson
        try:
            plan = build_lesson(subject, topic, self.graph)
        except ValueError as e:                   # malformed authored question
            self._show_message(f"This lesson's content has an authoring error:\n{e}")
            return
        if plan.is_empty:
            self.session = None
            self._show_message(f"No authored lesson for \u201c{topic}\u201d yet.")
            return
        self.session = LessonSession(plan)
        missing = self._topic_locked(subject, topic)
        self._render(warning=(f"Heads up: you haven't mastered {', '.join(missing)} yet. "
                              "You can still take this lesson.") if missing else None)

    # ── rendering ────────────────────────────────────────────────────────
    def _clear(self):
        for w in self.body.winfo_children():
            w.destroy()
        self._answer_var = None

    def _show_message(self, text):
        self._clear()
        self._set_phase(None)
        card = ctk.CTkFrame(self.body, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', padx=10, pady=20)
        ctk.CTkLabel(card, text=text, wraplength=760, justify='left',
                     text_color=self.TEXT_SECONDARY, font=ctk.CTkFont(size=14)
                     ).pack(padx=20, pady=20, anchor='w')

    def _set_phase(self, phase):
        for key, _label, color in self.PHASES:
            on = key == phase
            self.phase_labels[key].configure(fg_color=color if on else self.BG_CARD,
                                             text_color=self.TEXT_PRIMARY if on else self.TEXT_MUTED)
        s = self.session
        if s and not s.finished:
            self.step_label.configure(text=f"{s.plan.topic} \u2022 step {s.index + 1} / {len(s.plan)}")
            self.progress.set(s.progress)
        elif s:
            self.step_label.configure(text=f"{s.plan.topic} \u2022 complete")
            self.progress.set(1)
        else:
            self.step_label.configure(text="")
            self.progress.set(0)

    def _card(self):
        card = ctk.CTkFrame(self.body, fg_color=self.BG_CARD, corner_radius=12)
        card.pack(fill='x', padx=10, pady=10)
        return card

    def _text(self, parent, text, size=14, color=None, bold=False, pady=(0, 10)):
        lbl = ctk.CTkLabel(parent, text=text, wraplength=780, justify='left', anchor='w',
                           font=ctk.CTkFont(size=size, weight="bold" if bold else "normal"),
                           text_color=color or self.TEXT_PRIMARY)
        lbl.pack(fill='x', padx=20, pady=pady)
        return lbl

    def _button_row(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(anchor='w', padx=20, pady=(5, 15))
        return row

    def _render(self, warning=None):
        self._clear()
        s = self.session
        if s is None:
            return
        if s.finished:
            self._render_summary()
            return
        step = s.current
        self._set_phase(step.type)
        if warning:
            self._text(self.body, "\u26a0 " + warning, size=12, color=self.YELLOW, pady=(5, 0))
        {"predict": self._render_predict, "teach": self._render_teach,
         "check": self._render_check}[step.type](step)

    def _render_teach(self, step):
        card = self._card()
        self._text(card, step.title.upper(), size=11, color=self.TEXT_MUTED, bold=True, pady=(15, 5))
        self._text(card, step.content, size=16, bold=True)
        if step.explanation:
            self._text(card, step.explanation, color=self.TEXT_SECONDARY)
        if step.example:
            ex = ctk.CTkFrame(card, fg_color=self.BG_DARK, corner_radius=8)
            ex.pack(fill='x', padx=20, pady=(0, 10))
            self._text(ex, "Example", size=11, color=self.BLUE, bold=True, pady=(10, 2))
            self._text(ex, step.example, size=13)
        row = self._button_row(card)
        ctk.CTkButton(row, text="Got it \u2014 continue \u2192", fg_color=self.ACCENT,
                      hover_color=self.ACCENT_HOVER, command=self._next).pack(side='left')

    def _render_question_input(self, card, q):
        if q["kind"] == "mcq":
            self._answer_var = ctk.IntVar(value=-1)
            for i, opt in enumerate(q["options"]):
                ctk.CTkRadioButton(card, text=f"{chr(65 + i)}.  {opt}", value=i,
                                   variable=self._answer_var, text_color=self.TEXT_PRIMARY,
                                   fg_color=self.ACCENT).pack(anchor='w', padx=30, pady=4)
        else:
            box = ctk.CTkTextbox(card, height=110, fg_color=self.BG_DARK,
                                 text_color=self.TEXT_PRIMARY, wrap='word')
            box.pack(fill='x', padx=20, pady=5)
            box.focus_set()
            self._answer_var = box

    def _read_answer(self, q):
        if self._answer_var is None:
            return None
        if q["kind"] == "mcq":
            v = self._answer_var.get()
            return None if v < 0 else v
        return self._answer_var.get("1.0", "end").strip() or None

    def _render_predict(self, step):
        card = self._card()
        self._text(card, "PREDICT \u2014 before we teach it, what do you think?",
                   size=11, color=self.BLUE, bold=True, pady=(15, 5))
        self._text(card, step.content, size=16, bold=True)
        self._text(card, "There's no penalty for a wrong guess \u2014 committing to an answer "
                         "first helps you notice what surprises you.",
                   size=12, color=self.TEXT_MUTED)
        self._render_question_input(card, step.check_question)
        row = self._button_row(card)
        ctk.CTkButton(row, text="Lock in prediction", fg_color=self.BLUE,
                      command=lambda: self._submit(step, card)).pack(side='left', padx=(0, 8))
        ctk.CTkButton(row, text="I have no idea \u2014 skip", fg_color=self.BG_HOVER,
                      command=self._next).pack(side='left')

    def _render_check(self, step):
        card = self._card()
        self._text(card, "CHECK \u2014 " + step.title, size=11, color=self.GREEN, bold=True,
                   pady=(15, 5))
        self._text(card, step.content, size=16, bold=True)
        self._render_question_input(card, step.check_question)
        row = self._button_row(card)
        ctk.CTkButton(row, text="Check answer", fg_color=self.GREEN,
                      command=lambda: self._submit(step, card)).pack(side='left', padx=(0, 8))
        ctk.CTkButton(row, text="Skip", fg_color=self.BG_HOVER,
                      command=self._next).pack(side='left')

    # ── answering ────────────────────────────────────────────────────────
    def _submit(self, step, card):
        q = step.check_question
        answer = self._read_answer(q)
        if answer is None:
            return                                # nothing selected / typed yet
        outcome = self.session.answer(answer)
        # Freeze inputs and replace the action buttons with feedback
        for w in card.winfo_children():
            if isinstance(w, ctk.CTkFrame) and w.cget("fg_color") == "transparent":
                w.destroy()
            elif isinstance(w, (ctk.CTkRadioButton, ctk.CTkTextbox)):
                w.configure(state='disabled')
        self._render_feedback(card, step, outcome)

    def _render_feedback(self, card, step, outcome):
        q = step.check_question
        fb = ctk.CTkFrame(card, fg_color=self.BG_DARK, corner_radius=8)
        fb.pack(fill='x', padx=20, pady=(5, 10))
        color = {"correct": self.GREEN, "partial": self.YELLOW}.get(outcome.verdict, self.RED)
        if step.type == "predict":
            head = ("\u2713 Good prediction!" if outcome.correct
                    else "Not quite \u2014 that's fine, let's see why.")
        else:
            head = {"correct": "\u2713 Correct", "partial": "~ Partly right"}.get(
                outcome.verdict, "\u2717 Not quite")
        self._text(fb, head, size=15, color=color, bold=True, pady=(10, 4))
        if not outcome.correct or q["kind"] == "frq":
            label = "Answer" if q["kind"] == "mcq" else "Reference answer"
            self._text(fb, f"{label}: {q['answer']}", size=13)
        if q.get("explanation"):
            self._text(fb, q["explanation"], size=13, color=self.TEXT_SECONDARY)
        catalog = default_catalog()
        for mid in outcome.misconceptions:
            m = catalog.get(mid)
            self._text(fb, f"\u26a0 Common misconception: {m.description if m else mid}",
                       size=12, color=self.YELLOW)

        if step.type == "check" and q["kind"] == "frq":
            # Same self-assessment as Quiz: auto-grade is a suggestion
            self._text(card, "How did you do? (auto-grade highlighted)", size=12,
                       color=self.TEXT_MUTED, pady=(0, 0))
            row = self._button_row(card)
            for text, credit, c in [("\u2713 Got it", 1.0, self.GREEN),
                                    ("~ Partly", 0.5, self.YELLOW),
                                    ("\u2717 Missed", 0.0, self.RED)]:
                ctk.CTkButton(row, text=text, width=110, fg_color=c,
                              border_width=3 if credit == outcome.credit else 0,
                              border_color=self.TEXT_PRIMARY,
                              command=lambda cr=credit: self._override_and_next(cr)
                              ).pack(side='left', padx=(0, 8))
        else:
            nxt = "Continue to the lesson \u2192" if step.type == "predict" else "Continue \u2192"
            row = self._button_row(card)
            ctk.CTkButton(row, text=nxt, fg_color=self.ACCENT, hover_color=self.ACCENT_HOVER,
                          command=self._next).pack(side='left')

    def _override_and_next(self, credit):
        self.session.override_credit(credit)
        self._next()

    def _next(self):
        self.session.advance()
        if self.session.finished:
            self._save_session()
        self._render()

    # ── finishing ────────────────────────────────────────────────────────
    def _save_session(self):
        s = self.session
        if s is None or s.saved_session_id is not None or not s.results:
            return
        try:
            s.save(self.db)
            refresh_all_mastery(self.vault_data.subjects,
                                lambda subj, topic: self.db.get_review_events(subj, topic))
        except Exception as e:                    # never lose the UI over a save error
            print(f"  Warning: could not save lesson results: {e}")

    def _render_summary(self):
        s = self.session
        self._set_phase(None)
        got, n = s.score("check")
        pred_right, pred_n = s.score("predict")
        pct = round(100 * got / n) if n else 100
        card = self._card()
        self._text(card, f"Lesson complete: {s.plan.topic}", size=20, bold=True, pady=(20, 5))
        color = self.GREEN if pct >= 70 else self.YELLOW if pct >= 40 else self.RED
        self._text(card, f"Checks: {got:g} / {n}  ({pct}%)", size=28, color=color, bold=True)
        if pred_n:
            self._text(card, f"Predictions correct before teaching: {pred_right:g} / {pred_n}",
                       size=13, color=self.TEXT_SECONDARY)
        for i, r in sorted(s.results.items()):
            step = s.plan.steps[i]
            if step.type != "check":
                continue
            mark = {"correct": "\u2713", "partial": "~", "skipped": "\u2013"}.get(
                r.outcome.verdict, "\u2717")
            self._text(card, f"{mark}  {step.title}", size=13, pady=(0, 2))
        unlocked = []
        for pid in s.plan.proposition_ids:
            for t in get_unlocked_topics(pid, self.graph):
                if t not in unlocked:
                    unlocked.append(t)
        if unlocked:
            self._text(card, "This builds toward: " + ", ".join(unlocked), size=13,
                       color=self.BLUE, pady=(10, 0))
        if s.saved_session_id is None:
            self._text(card, "Results could not be saved (see console).", size=12, color=self.RED)
        row = self._button_row(card)
        ctk.CTkButton(row, text="\u21bb Restart lesson", fg_color=self.BG_HOVER,
                      command=lambda: self.load_lesson_for(s.plan.topic, s.plan.subject)
                      ).pack(side='left', padx=(0, 8))
        ctk.CTkButton(row, text="\u25b6 Next recommended", fg_color=self.ACCENT,
                      hover_color=self.ACCENT_HOVER, command=self._start_recommended
                      ).pack(side='left')
        self._refresh_topics()
