"""
Dashboard view - Clean, minimal educational dashboard with soft cards and muted colors.

Performance notes
-----------------
* The page skeleton (header, stat tiles, course cards) is built once; ``refresh()``
  updates those widgets in place instead of destroying and rebuilding them.
  Course cards are only rebuilt when the set of subjects changes.
* Card hover/click handling uses three bindings on the toplevel window (every
  widget's bindtags include its toplevel) instead of binding each child widget.
  The handler walks up from the widget under the pointer to find its card.
"""
import tkinter as tk
import customtkinter as ctk
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.vault_reader import VaultReader
from data.db import ProgressDB


class DashboardView(ctk.CTkFrame):
    """Clean, minimal dashboard with soft cards, muted colors, generous spacing."""

    BG = "#0E1117"
    SURFACE = "#161B27"
    SURFACE_HOVER = "#1C2333"
    BORDERS = "#1F2937"
    TEXT = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED = "#64748B"
    ACCENT = "#6366F1"
    ACCENT_LIGHT = "#818CF8"
    ACCENT_HOVER = "#4F46E5"
    GREEN = "#22C55E"
    YELLOW = "#EAB308"
    RED = "#EF4444"

    def __init__(self, parent, db, vault_data):
        super().__init__(parent, fg_color=self.BG)
        self.db = db
        self.vault_data = vault_data

        self._cards: dict = {}            # subject name -> widget refs for its card
        self._card_order: list = []       # subject names in the order the cards were built
        self._card_subject: dict = {}     # card frame -> subject name (event hit-testing)
        self._hovered = None              # card frame currently highlighted
        self._mastery_sig = None          # review-table fingerprint of the last mastery refresh
        self._stat_labels: dict = {}

        self._build_layout()
        self._bind_card_events()

    # ── Layout (built once) ──────────────────────────────────────────

    def _build_layout(self):
        self.main_canvas = ctk.CTkScrollableFrame(self, fg_color=self.BG)
        self.main_canvas.pack(fill='both', expand=True, padx=28, pady=28)

        self._build_dashboard_header()
        self._build_stats_row()

        ctk.CTkLabel(self.main_canvas, text="Courses",
                     font=ctk.CTkFont(size=15, weight="bold", family="Segoe UI"),
                     text_color=self.TEXT, anchor='w').pack(fill='x', pady=(18, 8))
        # height=1: an empty CTkFrame would otherwise reserve its 200px default
        self.cards_frame = ctk.CTkFrame(self.main_canvas, fg_color="transparent", height=1)
        self.cards_frame.pack(fill='x')

        self.continue_body = self._section("Continue")
        self.knowledge_body = self._section("Knowledge Overview")
        self.activity_body = self._section("Recent Activity")

        self.refresh()

    def _section(self, title):
        """A titled surface card; returns the body frame whose contents refresh() rebuilds."""
        frame = ctk.CTkFrame(self.main_canvas, fg_color=self.SURFACE, corner_radius=14)
        frame.pack(fill='x', pady=(0, 10))
        ctk.CTkLabel(frame, text=title,
                     font=ctk.CTkFont(size=15, weight="bold", family="Segoe UI"),
                     text_color=self.TEXT, anchor='w').pack(fill='x', padx=16, pady=(14, 6))
        body = ctk.CTkFrame(frame, fg_color="transparent", height=1)
        body.pack(fill='x')
        return body

    @staticmethod
    def _clear(frame):
        for w in frame.winfo_children():
            w.destroy()

    def _build_dashboard_header(self):
        ctk.CTkLabel(self.main_canvas, text="NexusLearn",
                     font=ctk.CTkFont(size=30, weight="bold", family="Segoe UI"),
                     text_color=self.TEXT).pack(pady=(0, 4))
        ctk.CTkLabel(self.main_canvas, text="Your learning dashboard",
                     font=ctk.CTkFont(size=13, family="Segoe UI"),
                     text_color=self.TEXT_SECONDARY).pack(pady=(0, 24))

    def _build_stats_row(self):
        frame = ctk.CTkFrame(self.main_canvas, fg_color=self.SURFACE, corner_radius=14)
        frame.pack(fill='x', pady=(0, 10))
        for key, title, color in (("mastery", "Mastery", None),
                                  ("mastered", "Mastered", self.GREEN),
                                  ("in_progress", "In Progress", self.YELLOW),
                                  ("due", "Flashcards Due", self.ACCENT_LIGHT)):
            tile = ctk.CTkFrame(frame, fg_color=self.BG, corner_radius=12)
            tile.pack(side='left', fill='both', expand=True, padx=4, pady=8)
            value = ctk.CTkLabel(tile, text="–",
                                 font=ctk.CTkFont(size=22, weight="bold"),
                                 text_color=color)
            value.pack(pady=(2, 0))
            ctk.CTkLabel(tile, text=title,
                         font=ctk.CTkFont(size=11, family="Segoe UI"),
                         text_color=self.TEXT_SECONDARY).pack(pady=(2, 6))
            self._stat_labels[key] = value

    # ── Refresh (cheap; called each time the view is shown) ──────────

    def refresh(self):
        """Bring the dashboard up to date without rebuilding its widgets."""
        self._refresh_mastery()          # first, so every section below sees current mastery
        self._update_stats()
        self._update_subject_cards()
        self._build_continue_learning()
        self._build_knowledge_overview()
        self._build_recent_activity()

    def _refresh_mastery(self):
        """Recompute topic mastery from review history — only when reviews changed.

        Quiz/exam/flashcard/lesson views already refresh mastery after saving, so
        recomputing on every dashboard visit would repeat the same work.
        """
        try:
            sig = self.db.get_review_signature()
        except Exception:
            sig = None
        if sig is not None and sig == self._mastery_sig:
            return
        try:
            from data.mastery import refresh_all_mastery
            refresh_all_mastery(
                self.vault_data.subjects,
                lambda subj, topic: self.db.get_review_events(subj, topic))
            self._mastery_sig = sig
        except Exception:
            pass

    def _set_text(self, label, text):
        if label.cget("text") != text:
            label.configure(text=text)

    def _update_stats(self):
        green = yellow = other = 0
        for subject in self.vault_data.subjects.values():
            for t in subject.topics:
                if t.mastery == 'green':
                    green += 1
                elif t.mastery == 'yellow':
                    yellow += 1
                else:
                    other += 1
        total = green + yellow + other or 1
        stats = self.db.get_overview_stats()
        self._set_text(self._stat_labels["mastery"], f"{round(green / total * 100)}%")
        self._set_text(self._stat_labels["mastered"], str(green))
        self._set_text(self._stat_labels["in_progress"], str(yellow))
        self._set_text(self._stat_labels["due"], str(stats.get('flashcard_due', 0)))

    # ── Course cards (cached) ────────────────────────────────────────

    def _update_subject_cards(self):
        names = list(self.vault_data.subjects.keys())
        if names != self._card_order:
            self._rebuild_card_grid(names)
        for name in names:
            self._fill_card(self._cards[name], name, self.vault_data.subjects[name])

    def _rebuild_card_grid(self, names):
        """(Re)create the card widgets. Only needed when the subject list changes."""
        self._clear(self.cards_frame)
        self._cards.clear()
        self._card_subject.clear()
        self._hovered = None
        self._card_order = list(names)

        cols = 2
        for i in range(0, len(names), cols):
            row = ctk.CTkFrame(self.cards_frame, fg_color="transparent")
            row.pack(fill='x', pady=(0, 10), padx=1)
            for j, name in enumerate(names[i:i + cols]):
                refs = self._make_course_card(row, name)
                refs["card"].pack(side='left', fill='both', expand=True,
                                  padx=(j * 8, 0) if j else (0, 0))
                self._cards[name] = refs
                self._card_subject[refs["card"]] = name

    def _make_course_card(self, parent, subj_name):
        """Build one card's widgets. Static text is set here; _fill_card sets the rest."""
        card = ctk.CTkFrame(parent, fg_color=self.SURFACE, corner_radius=14,
                            border_width=1, border_color=self.BORDERS)

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill='x', padx=14, pady=(12, 0))

        pct_lbl = ctk.CTkLabel(top, text="",
                               font=ctk.CTkFont(size=12, weight="bold", family="Segoe UI"),
                               corner_radius=10)
        pct_lbl.pack(side='left', padx=(0, 12))

        info = ctk.CTkFrame(top, fg_color="transparent")
        info.pack(side='left', fill='both', expand=True, pady=2)

        code = self._extract_code(subj_name)
        short = code if len(code) <= 10 else code[:8] + "..."
        ctk.CTkLabel(info, text=short,
                     font=ctk.CTkFont(size=13, weight="bold", family="Segoe UI"),
                     text_color=self.TEXT).pack(anchor='w')

        clean = subj_name.replace("\u2014", " ").replace("|", " ")
        parts = clean.split()
        display = " ".join(parts[:6]) + ("..." if len(parts) > 6 else "")
        ctk.CTkLabel(info, text=display,
                     font=ctk.CTkFont(size=11, family="Segoe UI"),
                     text_color=self.TEXT_SECONDARY).pack(anchor='w', pady=(0, 2))

        count_lbl = ctk.CTkLabel(info, text="",
                                 font=ctk.CTkFont(size=10, family="Segoe UI"),
                                 text_color=self.TEXT_MUTED)
        count_lbl.pack(anchor='w', pady=(0, 2))

        # Prober floor: packed/unpacked by _fill_card depending on whether a result exists
        floor_lbl = ctk.CTkLabel(card, text="",
                                 font=ctk.CTkFont(size=10, family="Segoe UI"),
                                 text_color=self.ACCENT_LIGHT, anchor='w')

        probe_btn = ctk.CTkButton(
            card, text="\U0001f4ca Run Prober", height=24,
            font=ctk.CTkFont(size=10, family="Segoe UI"),
            fg_color=self.BG, hover_color=self.ACCENT,
            text_color=self.TEXT, corner_radius=8,
            command=lambda s=subj_name: self._open_probe(s),
        )
        probe_btn.pack(anchor='w', padx=14, pady=(4, 8))

        return {"card": card, "pct": pct_lbl, "count": count_lbl,
                "floor": floor_lbl, "probe": probe_btn, "state": None}

    def _fill_card(self, refs, subj_name, subj):
        """Update a cached card with current mastery and prober data."""
        total = len(subj.topics)
        green = sum(1 for t in subj.topics if t.mastery == 'green')
        pct = round(green / total * 100) if total else 0
        prober = self.db.get_prober_result(subj_name)
        floor = prober.get("floor_topic") if prober else None

        state = (pct, green, total, floor)
        if state == refs["state"]:
            return                       # nothing changed: skip the redraws
        refs["state"] = state

        pct_color = self.GREEN if pct >= 70 else (self.YELLOW if pct >= 35 else self.ACCENT)
        pct_bg = "#1C2333" if pct >= 70 else ("#2A2200" if pct >= 35 else "#1C1B4E")
        refs["pct"].configure(text=f"{pct}%", text_color=pct_color, fg_color=pct_bg)
        refs["count"].configure(text=f"{green}/{total} topics")

        floor_lbl = refs["floor"]
        if floor:
            floor_lbl.configure(text=f"\u2b06 Floor: {floor}")
            if not floor_lbl.winfo_manager():
                floor_lbl.pack(anchor='w', padx=14, pady=(2, 0), before=refs["probe"])
        elif floor_lbl.winfo_manager():
            floor_lbl.pack_forget()

    # ── Card hover / click: three bindings for the whole window ──────

    def _bind_card_events(self):
        top = self.winfo_toplevel()
        top.bind("<Enter>", self._on_pointer_enter, add="+")
        top.bind("<Leave>", self._on_pointer_leave, add="+")
        top.bind("<Button-1>", self._on_pointer_click, add="+")

    def _card_at(self, widget):
        """Map the widget under the pointer to (subject, card, inside_a_button).

        Walks up ``master`` links (CTk widgets are made of inner tk widgets,
        so the event widget is usually a canvas or label inside a CTk widget).
        """
        inside_button = False
        w = widget
        while isinstance(w, tk.Misc) and w is not self:
            if isinstance(w, ctk.CTkButton):
                inside_button = True
            name = self._card_subject.get(w)
            if name is not None:
                return name, w, inside_button
            w = w.master
        return None, None, inside_button

    def _set_hovered(self, card):
        if card is self._hovered:
            return
        try:
            if self._hovered is not None and self._hovered.winfo_exists():
                self._hovered.configure(fg_color=self.SURFACE)
            if card is not None:
                card.configure(fg_color=self.SURFACE_HOVER)
        except tk.TclError:
            card = None
        self._hovered = card

    def _on_pointer_enter(self, event):
        _, card, _ = self._card_at(event.widget)
        self._set_hovered(card)

    def _on_pointer_leave(self, event):
        if event.widget is self.winfo_toplevel():    # pointer left the window
            self._set_hovered(None)

    def _on_pointer_click(self, event):
        name, _, inside_button = self._card_at(event.widget)
        if name is not None and not inside_button:   # buttons keep their own action
            self._set_hovered(None)
            self._open_subject(name)

    def _extract_code(self, subject_name):
        if "\u2014" in subject_name:
            return subject_name.split("\u2014")[0].strip()
        if "|" in subject_name:
            return subject_name.split("|")[0].strip()
        for p in subject_name.split():
            if any(c.isalpha() for c in p) and any(c.isdigit() for c in p):
                return p
        return subject_name[:15]

    # ── Small dynamic sections (rebuilt on refresh; a handful of widgets) ──

    def _build_continue_learning(self):
        body = self.continue_body
        self._clear(body)

        due_cards = self.db.get_due_cards()
        if due_cards:
            due_row = ctk.CTkFrame(body, fg_color="transparent")
            due_row.pack(fill='x', padx=16, pady=(0, 4))

            ctk.CTkLabel(due_row, text="Due",
                         font=ctk.CTkFont(size=10, weight="bold", family="Segoe UI"),
                         text_color=self.RED).pack(side='left', padx=(0, 6))
            for card in due_cards[:4]:
                ctk.CTkButton(
                    due_row,
                    text=card['topic'][:30],
                    font=ctk.CTkFont(size=11, family="Segoe UI"),
                    fg_color=self.BG, hover_color=self.ACCENT,
                    text_color=self.TEXT,
                    height=28, width=150, corner_radius=12,
                    command=lambda c=card: self._open_flashcards(c['subject']),
                ).pack(side='left', padx=2, pady=2)
            if len(due_cards) > 4:
                ctk.CTkLabel(due_row, text=f"+{len(due_cards) - 4} more",
                             font=ctk.CTkFont(size=10, family="Segoe UI"),
                             text_color=self.TEXT_MUTED).pack(side='left', padx=5)
        else:
            ctk.CTkLabel(body, text="  All reviewed - well done!",
                         font=ctk.CTkFont(size=12, family="Segoe UI"),
                         text_color=self.GREEN, anchor='w').pack(
                fill='x', padx=16, pady=(2, 2))

        recs = self._get_recommendations()
        if recs:
            rec_row = ctk.CTkFrame(body, fg_color="transparent")
            rec_row.pack(fill='x', padx=16, pady=(4, 10))
            ctk.CTkLabel(rec_row, text="Suggested",
                         font=ctk.CTkFont(size=10, weight="bold", family="Segoe UI"),
                         text_color=self.ACCENT_LIGHT).pack(side='left', padx=(0, 6))
            for label, cmd in recs[:3]:
                ctk.CTkButton(
                    rec_row, text=label,
                    font=ctk.CTkFont(size=11, family="Segoe UI"),
                    fg_color=self.BG, hover_color=self.ACCENT,
                    text_color=self.TEXT,
                    height=28, width=140, corner_radius=12,
                    command=cmd,
                ).pack(side='left', padx=2, pady=2)

    def _get_recommendations(self):
        recs = []

        def _prereqs_met(topic, subj):
            """Check if all of topic's prerequisites have green mastery."""
            if not topic.prerequisites:
                return True
            subj_topics = {t.name: t for t in subj.topics}
            for prereq_name in topic.prerequisites:
                prereq = subj_topics.get(prereq_name)
                if not prereq or prereq.mastery != 'green':
                    return False
            return True

        # 1. Find subject with most red/yellow topics where at least some have prereqs met
        worst_subj, worst_score = None, -1
        for name, subj in self.vault_data.subjects.items():
            reds = sum(1 for t in subj.topics if t.mastery == 'red' and _prereqs_met(t, subj))
            yellows = sum(1 for t in subj.topics if t.mastery == 'yellow' and _prereqs_met(t, subj))
            total = len(subj.topics)
            if total > 0:
                score = (reds * 3 + yellows * 2) / total
                if score > worst_score:
                    worst_score = score
                    worst_subj = name
        if worst_subj and worst_score > 0.3:
            recs.append(("Quiz \u00b7 " + worst_subj[:18],
                         lambda s=worst_subj: self._open_quiz(s)))

        # 2. Find subject with lowest green mastery (considering prereqs)
        lowest_subj, lowest_pct = None, 101
        for name, subj in self.vault_data.subjects.items():
            met_topics = [t for t in subj.topics if _prereqs_met(t, subj)]
            if met_topics:
                pct = sum(1 for t in met_topics if t.mastery == 'green') / len(met_topics) * 100
                if pct < lowest_pct:
                    lowest_pct = pct
                    lowest_subj = name
        if lowest_subj and lowest_pct < 50:
            recs.append(("Review \u00b7 " + lowest_subj[:18],
                         lambda s=lowest_subj: self._open_flashcards(s)))

        if not recs:
            subj_names = list(self.vault_data.subjects.keys())
            if subj_names:
                recs.append(("Quiz \u00b7 " + subj_names[0][:18],
                             lambda s=subj_names[0]: self._open_quiz(s)))
        return recs

    def _build_knowledge_overview(self):
        body = self.knowledge_body
        self._clear(body)

        summary_lines = []
        for name, subj in list(self.vault_data.subjects.items())[:4]:
            short = name.split("\u2014")[0].strip() if "\u2014" in name else name[:12]
            g = sum(1 for t in subj.topics if t.mastery == 'green')
            total = len(subj.topics) or 1
            summary_lines.append(f"{short}: {g}/{total} mastered")

        # CTkImage is broken in this env — show text summary instead
        ctk.CTkLabel(body, text="  ".join(summary_lines) or "No subjects loaded.",
                     font=ctk.CTkFont(size=11, family="Segoe UI"),
                     text_color=self.TEXT_SECONDARY).pack(fill='x', padx=16, pady=(4, 8))

    def _build_recent_activity(self):
        body = self.activity_body
        self._clear(body)

        quiz_history = self.db.get_quiz_history(limit=5)
        exam_history = self.db.get_exam_history(limit=5)

        if quiz_history or exam_history:
            for q in quiz_history:
                txt = ("Quiz: " + q['topic'] + " - " +
                       str(q['correct']) + "/" + str(q['total']) +
                       " (" + str(q['score']) + "%) - " + q['date'][:10])
                ctk.CTkLabel(body, text="  " + txt,
                             font=ctk.CTkFont(size=12, family="Segoe UI"),
                             text_color=self.TEXT_SECONDARY,
                             anchor='w').pack(fill='x', padx=16, pady=1)
            for e in exam_history:
                txt = ("Exam: " + e['topic'] + " - " +
                       str(e['correct']) + "/" + str(e['total']) +
                       " (" + str(e['score']) + "%) - " + e['date'][:10])
                ctk.CTkLabel(body, text="  " + txt,
                             font=ctk.CTkFont(size=12, family="Segoe UI"),
                             text_color=self.ACCENT_LIGHT,
                             anchor='w').pack(fill='x', padx=16, pady=1)
        else:
            ctk.CTkLabel(body,
                         text="  No activity yet. Start a quiz to see results here!",
                         font=ctk.CTkFont(size=12, family="Segoe UI"),
                         text_color=self.TEXT_MUTED,
                         anchor='w').pack(fill='x', padx=16, pady=12)

    # ── Navigation ───────────────────────────────────────────────────

    def _navigate(self, view_name, *args, **kwargs):
        """Find the main window (the ancestor with _show_view) and switch views."""
        p = self.winfo_toplevel()
        while p is not None and not hasattr(p, '_show_view'):
            p = getattr(p, 'master', None)
        if p is not None:
            p._show_view(view_name, *args, **kwargs)

    def _open_quiz(self, subject_name):
        self._navigate("quiz", subject_name)

    def _open_flashcards(self, subject_name):
        self._navigate("flashcards", subject_name)

    def _open_subject(self, subject_name):
        self._navigate("subject_detail", subject=subject_name)

    def _open_probe(self, subject_name):
        """Open the diagnostic placement probe for a subject."""
        self._navigate("probe", subject_name)
