"""Diagnostic placement probe view (G14).

Presents one simple question per topic, collects answers,
and computes floor/ceiling placement for the student.
"""
import sys
import os
import customtkinter as ctk
from tkinter import messagebox

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from data.grading import grade_answer


class ProbeView(ctk.CTkFrame):
    """Simple probe UI: pick subject, answer questions one at a time, see floor/ceiling."""

    def __init__(self, parent, db, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db
        self.subject_kwarg = kwargs.get("subject")
        self.result = None
        self._build_ui()
        # Pre-select subject if passed as kwarg
        if self.subject_kwarg:
            self.subject_var.set(self.subject_kwarg)

    # ── layout ───────────────────────────────────────────────────────────

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        header = ctk.CTkLabel(
            self, text="Diagnostic Placement Probe",
            font=ctk.CTkFont(size=18, weight="bold"),
        )
        header.grid(row=0, column=0, padx=16, pady=(16, 4), sticky="w")

        subj_frame = ctk.CTkFrame(self)
        subj_frame.grid(row=1, column=0, padx=16, pady=4, sticky="ew")
        subj_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(subj_frame, text="Subject:").grid(row=0, column=0, padx=(0, 8))

        from data.vault_reader import VaultReader
        self.vr = VaultReader()
        data = self.vr.parse_all()
        subjects = list(data.subjects.keys())
        self.subject_var = ctk.StringVar(value=subjects[0] if subjects else "")
        self.subject_combo = ctk.CTkComboBox(
            subj_frame, values=subjects, variable=self.subject_var,
        )
        self.subject_combo.grid(row=0, column=1, padx=8, sticky="ew")

        self.start_btn = ctk.CTkButton(
            self, text="Start Probe", command=self._start_probe,
        )
        self.start_btn.grid(row=2, column=0, padx=16, pady=8)

        self.q_frame = ctk.CTkScrollableFrame(self)
        self.q_frame.grid(
            row=3, column=0, padx=16, pady=8, sticky="nsew",
            grid_rowconfigure=0, weight=1,
        )
        self.q_frame.grid_remove()

        self.result_frame = ctk.CTkFrame(self)
        self.result_frame.grid(row=4, column=0, padx=16, pady=8, sticky="ew")
        self.result_frame.grid_remove()

    # ── starting the probe ───────────────────────────────────────────────

    def _start_probe(self):
        subject = self.subject_var.get()
        data = self.vr.parse_all()

        area = data.subjects.get(subject)
        if not area or not hasattr(area, "topics") or not area.topics:
            messagebox.showwarning("No Topics", f"No topics for '{subject}'.")
            return

        # Build prerequisite map for topological sort
        prerequisites = {}
        for tm in area.topics:
            prerequisites[tm.name] = [p.name for p in tm.prerequisites]

        from data.toposort import topological_sort
        self.ordered = topological_sort(prerequisites)
        if not self.ordered:
            messagebox.showwarning("No Topics", "No topics to probe.")
            return

        self.probe_index = 0
        self.probe_history = []
        self.subject = subject
        self._show_next_question()

    # ── question flow ─────────────────────────────────────────────────────

    def _make_question(self, topic_name, idx):
        """Generate a simple content question for a topic."""
        from data.vault_reader import VaultReader
        vr = VaultReader()
        data = vr.parse_all()

        # Try to find the topic in the vault
        for area in data.subjects.values():
            for tm in getattr(area, "topics", []):
                if tm.name == topic_name:
                    content = tm.content or ""
                    # Use the first chunk of content as the question,
                    # and the next chunk as the reference answer
                    sentences = [s.strip() for s in content.split('.') if s.strip()]
                    if len(sentences) >= 4:
                        q_text = " ".join(sentences[:3]) + "?"
                        answer = sentences[3]
                        return {"question": q_text, "reference": answer}
                    elif sentences:
                        return {
                            "question": f"Explain the concept of {topic_name}.",
                            "reference": content[:200],
                        }
                    else:
                        return {
                            "question": f"What is {topic_name}?",
                            "reference": topic_name,
                        }

        # Fallback: generic question
        return {
            "question": f"What is {topic_name}?",
            "reference": topic_name,
        }

    def _show_next_question(self):
        max_questions = min(20, len(self.ordered))
        if self.probe_index >= max_questions:
            self._show_results()
            return

        topic = self.ordered[self.probe_index]
        q = self._make_question(topic, self.probe_index)

        self.q_frame.grid()
        self.start_btn.grid_remove()

        # Clear old widgets
        for w in self.q_frame.winfo_children():
            w.destroy()

        ctk.CTkLabel(
            self.q_frame,
            text=f"Question {self.probe_index + 1} of {max_questions}",
        ).pack(pady=(4, 2))
        ctk.CTkLabel(self.q_frame, text=f"Probing: {topic}").pack(pady=2)
        ctk.CTkLabel(
            self.q_frame, text=q["question"], wraplength=600, justify="left",
        ).pack(pady=4, fill="x")

        self.answer_var = ctk.StringVar()
        entry = ctk.CTkEntry(self.q_frame, textvariable=self.answer_var, width=400)
        entry.pack(pady=4)
        entry.focus_set()
        entry.bind("<Return>", lambda e: self._submit_answer(q))

        ctk.CTkButton(
            self.q_frame, text="Submit", command=lambda: self._submit_answer(q),
        ).pack(pady=4)

        progress = min(1.0, self.probe_index / max_questions)
        self.progress = ctk.CTkProgressBar(
            self.q_frame, variable=ctk.DoubleVar(value=progress),
        )
        self.progress.pack(fill="x", pady=4)
        self.progress.set(progress)

    def _submit_answer(self, q):
        answer = self.answer_var.get().strip()
        if not answer:
            messagebox.showinfo("Skip", "Skipping this question — moving on.")
            self.probe_history.append({
                "topic": self.ordered[self.probe_index],
                "correct": False,
                "score": 0.0,
            })
            self.probe_index += 1
            self.q_frame.after(500, self._show_next_question)
            return

        result = grade_answer(answer, q["reference"])
        correct = result.verdict in ("correct", "partial")

        self.probe_history.append({
            "topic": self.ordered[self.probe_index],
            "correct": correct,
            "score": result.coverage,
        })

        fb_text = "\u2713 Correct" if correct else "\u2717 Incorrect"
        fb_color = "#22C55E" if correct else "#EF4444"

        self.feedback_label = ctk.CTkLabel(
            self.q_frame, text=fb_text, fg_color=(fb_color, fb_color),
            corner_radius=8,
        )
        self.feedback_label.pack(pady=8)

        self.probe_index += 1
        self.q_frame.after(1200, self._show_next_question)

    # ── results ───────────────────────────────────────────────────────────

    def _show_results(self):
        self.q_frame.grid_remove()
        self.result_frame.grid()

        for w in self.result_frame.winfo_children():
            w.destroy()

        # Compute floor/ceiling from probe_history
        floor = None
        ceiling = None
        for entry in self.probe_history:
            if entry["correct"]:
                floor = entry["topic"]
            else:
                if ceiling is None:
                    ceiling = entry["topic"]

        floor_text = floor or "None"
        ceiling_text = ceiling or "None"

        ctk.CTkLabel(
            self.result_frame, text="Probe Results",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(pady=(8, 4))
        ctk.CTkLabel(
            self.result_frame,
            text=f"Floor (deepest held): {floor_text}",
        ).pack(pady=2)
        ctk.CTkLabel(
            self.result_frame,
            text=f"Ceiling (first not held): {ceiling_text}",
        ).pack(pady=2)
        ctk.CTkLabel(
            self.result_frame,
            text=f"Topics probed: {len(self.probe_history)}",
        ).pack(pady=2)

        ctk.CTkButton(
            self.result_frame, text="Go to Dashboard",
            command=self._go_dashboard,
        ).pack(pady=(8, 4))
        ctk.CTkButton(
            self.result_frame, text="Retry", command=self._retry,
            fg_color=("gray", "gray40"),
        ).pack()

        # Save to DB via probe module
        from data.probe import probe_floor_ceiling
        floor_topic, ceiling_topic = probe_floor_ceiling(
            self.ordered,
            {h["topic"]: h["correct"] for h in self.probe_history},
        )
        self.db.insert_prober_result(
            self.subject,
            floor_topic,
            ceiling_topic,
            self.ordered,
            len(self.probe_history),
        )

    def _go_dashboard(self):
        self.master.focus_set()

    def _retry(self):
        self.result_frame.grid_remove()
        self.probe_index = 0
        self.probe_history = []
        self.start_btn.grid()
        self.q_frame.grid_remove()
        self.result_frame.grid_remove()
