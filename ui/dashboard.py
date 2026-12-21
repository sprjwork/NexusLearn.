"""
Dashboard view - Clean, minimal educational dashboard with soft cards and muted colors.
"""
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
        self._build_layout()

    def _bind_click_to_children(self, widget, subject_name):
        widget.bind("<Button-1>", lambda e, sn=subject_name: self._open_subject(sn))
        for child in widget.winfo_children():
            self._bind_click_to_children(child, subject_name)

    def _bind_hover_to_children(self, widget, card, hover_bg, card_bg):
        """Bind Enter/Leave to every child so hover highlight stays active
        when the cursor moves over labels/inner frames inside the card."""
        def _on_enter(e):
            card.configure(fg_color=hover_bg)
        def _on_leave(e):
            card.configure(fg_color=card_bg)

        if widget is not card:
            widget.bind("<Enter>", _on_enter)
            widget.bind("<Leave>", _on_leave)
        for child in widget.winfo_children():
            self._bind_hover_to_children(child, card, hover_bg, card_bg)

    def _build_layout(self):
        self.main_canvas = ctk.CTkScrollableFrame(self, fg_color=self.BG)
        self.main_canvas.pack(fill='both', expand=True, padx=28, pady=28)
        self.refresh()

    def refresh(self):
        """Rebuild dashboard from current data; called each time the view is shown."""
        for w in self.main_canvas.winfo_children():
            w.destroy()
        self._build_dashboard_header()
        self._stats_row()
        self._build_subject_cards()
        self._build_continue_learning()
        self._build_knowledge_overview()
        self._build_recent_activity()

    def _build_dashboard_header(self):
        ctk.CTkLabel(self.main_canvas, text="NexusLearn",
                      font=ctk.CTkFont(size=30, weight="bold", family="Segoe UI"),
                      text_color=self.TEXT).pack(pady=(0, 4))
        ctk.CTkLabel(self.main_canvas, text="Your learning dashboard",
                      font=ctk.CTkFont(size=13, family="Segoe UI"),
                      text_color=self.TEXT_SECONDARY).pack(pady=(0, 24))

        self._stats_row()
        self._build_subject_cards()
        self._build_continue_learning()
        self._build_knowledge_overview()
        self._build_recent_activity()

    def _stats_row(self):
        frame = ctk.CTkFrame(self.main_canvas, fg_color=self.SURFACE, corner_radius=14)
        frame.pack(fill='x', pady=(0, 10))

        green_count = yellow_count = red_count = white_count = 0
        for subject in self.vault_data.subjects.values():
            for t in subject.topics:
                if t.mastery == 'green': green_count += 1
                elif t.mastery == 'yellow': yellow_count += 1
                elif t.mastery == 'red': red_count += 1
                else: white_count += 1

        total = green_count + yellow_count + red_count + white_count or 1
        mastery_pct = round(green_count / total * 100)

        self._stat_tile(frame, "Mastery", f"{mastery_pct}%")
        self._stat_tile(frame, "Mastered", str(green_count), self.GREEN)
        self._stat_tile(frame, "In Progress", str(yellow_count), self.YELLOW)
        stats = self.db.get_overview_stats()
        self._stat_tile(frame, "Flashcards Due", str(stats.get('flashcard_due', 0)), self.ACCENT_LIGHT)

    def _stat_tile(self, parent, title, value, color=None):
        tile = ctk.CTkFrame(parent, fg_color=self.BG, corner_radius=12)
        tile.pack(side='left', fill='both', expand=True, padx=4, pady=8)
        ctk.CTkLabel(tile, text=value,
                      font=ctk.CTkFont(size=22, weight="bold"),
                      text_color=color).pack(pady=(2, 0))
        ctk.CTkLabel(tile, text=title,
                      font=ctk.CTkFont(size=11, family="Segoe UI"),
                      text_color=self.TEXT_SECONDARY).pack(pady=(2, 6))

    def _build_subject_cards(self):
        # Refresh mastery scores from review history
        try:
            from data.mastery import refresh_all_mastery
            refresh_all_mastery(
                self.vault_data.subjects,
                lambda subj, topic: self.db.get_review_events(subj, topic))
        except Exception:
            pass

        header = ctk.CTkLabel(self.main_canvas, text="Courses",
                               font=ctk.CTkFont(size=15, weight="bold", family="Segoe UI"),
                               text_color=self.TEXT, anchor='w')
        header.pack(fill='x', pady=(18, 8))

        subjects = list(self.vault_data.subjects.items())
        cols = 2
        for i in range(0, max(len(subjects), 1), cols):
            row = ctk.CTkFrame(self.main_canvas, fg_color="transparent")
            row.pack(fill='x', pady=(0, 10), padx=1)
            for j in range(cols):
                idx = i + j
                if idx >= len(subjects):
                    break
                subj_name, subj = subjects[idx]
                card = self._make_course_card(row, subj_name, subj)
                card.pack(side='left', fill='both', expand=True,
                          padx=(j * 8, 0) if j else (0, 0))

    def _make_course_card(self, parent, subj_name, subj):
        card = ctk.CTkFrame(parent, fg_color=self.SURFACE, corner_radius=14,
                             border_width=1, border_color=self.BORDERS)
        card.pack(fill='x', padx=4, pady=4)

        # --- Content area ---
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill='x', padx=14, pady=(12, 0))
        total = len(subj.topics)
        green = sum(1 for t in subj.topics if t.mastery == 'green')
        pct = round(green / total * 100) if total else 0

        pct_color = self.GREEN if pct >= 70 else (self.YELLOW if pct >= 35 else self.ACCENT)
        pct_bg = "#1C2333" if pct >= 70 else ("#2A2200" if pct >= 35 else "#1C1B4E")
        pct_lbl = ctk.CTkLabel(top, text=f"{pct}%",
                                font=ctk.CTkFont(size=12, weight="bold", family="Segoe UI"),
                                text_color=pct_color, fg_color=pct_bg, corner_radius=10)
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

        ctk.CTkLabel(info, text=f"{green}/{total} topics",
                      font=ctk.CTkFont(size=10, family="Segoe UI"),
                      text_color=self.TEXT_MUTED).pack(anchor='w', pady=(0, 2))

        # Prober result display
        prober = self.db.get_prober_result(subj_name)
        if prober and prober.get("floor_topic"):
            ctk.CTkLabel(card,
                          text=f"\u2b06 Floor: {prober['floor_topic']}",
                          font=ctk.CTkFont(size=10, family="Segoe UI"),
                          text_color=self.ACCENT_LIGHT,
                          anchor='w').pack(anchor='w', padx=14, pady=(2, 0))

        # "Run Prober" button
        probe_btn = ctk.CTkButton(
            card, text="\U0001f4ca Run Prober", height=24,
            font=ctk.CTkFont(size=10, family="Segoe UI"),
            fg_color=self.BG, hover_color=self.ACCENT,
            text_color=self.TEXT, corner_radius=8,
            command=lambda s=subj_name: self._open_probe(s),
        )
        probe_btn.pack(anchor='w', padx=14, pady=(4, 8))

        # Hover: highlight card on mouse enter/leave, propagate to all children
        card_bg = self.SURFACE
        hover_bg = self.SURFACE_HOVER
        self._bind_hover_to_children(card, card, hover_bg, card_bg)

        card.bind("<Button-1>", lambda e, sn=subj_name: self._open_subject(sn))
        self._bind_click_to_children(card, subj_name)
        return card

    def _extract_code(self, subject_name):
        if "\u2014" in subject_name:
            return subject_name.split("\u2014")[0].strip()
        if "|" in subject_name:
            return subject_name.split("|")[0].strip()
        for p in subject_name.split():
            if any(c.isalpha() for c in p) and any(c.isdigit() for c in p):
                return p
        return subject_name[:15]

    def _build_continue_learning(self):
        frame = ctk.CTkFrame(self.main_canvas, fg_color=self.SURFACE, corner_radius=14)
        frame.pack(fill='x', pady=(0, 10))

        ctk.CTkLabel(frame, text="Continue",
                      font=ctk.CTkFont(size=15, weight="bold", family="Segoe UI"),
                      text_color=self.TEXT, anchor='w').pack(fill='x', padx=16, pady=(14, 6))

        due_cards = self.db.get_due_cards()
        if due_cards:
            due_row = ctk.CTkFrame(frame, fg_color="transparent")
            due_row.pack(fill='x', padx=16, pady=(0, 4))

            ctk.CTkLabel(due_row, text="Due",
                          font=ctk.CTkFont(size=10, weight="bold", family="Segoe UI"),
                          text_color=self.RED).pack(side='left', padx=(0, 6))
            for card in due_cards[:4]:
                pill = ctk.CTkButton(
                    due_row,
                    text=card['topic'][:30],
                    font=ctk.CTkFont(size=11, family="Segoe UI"),
                    fg_color=self.BG, hover_color=self.ACCENT,
                    text_color=self.TEXT,
                    height=28, width=150, corner_radius=12,
                    command=lambda c=card: self._open_flashcards(c['subject']),
                )
                pill.pack(side='left', padx=2, pady=2)
            if len(due_cards) > 4:
                ctk.CTkLabel(due_row, text=f"+{len(due_cards) - 4} more",
                              font=ctk.CTkFont(size=10, family="Segoe UI"),
                              text_color=self.TEXT_MUTED).pack(side='left', padx=5)
        else:
            ctk.CTkLabel(frame, text="  All reviewed - well done!",
                          font=ctk.CTkFont(size=12, family="Segoe UI"),
                          text_color=self.GREEN, anchor='w').pack(
                fill='x', padx=16, pady=(2, 2))

        recs = self._get_recommendations()
        if recs:
            rec_row = ctk.CTkFrame(frame, fg_color="transparent")
            rec_row.pack(fill='x', padx=16, pady=(4, 10))
            ctk.CTkLabel(rec_row, text="Suggested",
                          font=ctk.CTkFont(size=10, weight="bold", family="Segoe UI"),
                          text_color=self.ACCENT_LIGHT).pack(side='left', padx=(0, 6))
            for label, cmd in recs[:3]:
                pill = ctk.CTkButton(
                    rec_row, text=label,
                    font=ctk.CTkFont(size=11, family="Segoe UI"),
                    fg_color=self.BG, hover_color=self.ACCENT,
                    text_color=self.TEXT,
                    height=28, width=140, corner_radius=12,
                    command=cmd,
                )
                pill.pack(side='left', padx=2, pady=2)

    def _get_recommendations(self):
        recs = []

        def _prereqs_met(topic):
            """Check if all of topic's prerequisites have green mastery."""
            if not topic.prerequisites:
                return True
            subj_topics = {t.name: t for t in topic._subject.topics}
            for prereq_name in topic.prerequisites:
                prereq = subj_topics.get(prereq_name)
                if not prereq or prereq.mastery != 'green':
                    return False
            return True

        # 1. Find subject with most red/yellow topics where at least some have prereqs met
        worst_subj, worst_score = None, -1
        for name, subj in self.vault_data.subjects.items():
            reds = sum(1 for t in subj.topics if t.mastery == 'red' and _prereqs_met(t))
            yellows = sum(1 for t in subj.topics if t.mastery == 'yellow' and _prereqs_met(t))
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
            met_topics = [t for t in subj.topics if _prereqs_met(t)]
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
        frame = ctk.CTkFrame(self.main_canvas, fg_color=self.SURFACE, corner_radius=14)
        frame.pack(fill='x', pady=(0, 10))

        ctk.CTkLabel(frame, text="Knowledge Overview",
                      font=ctk.CTkFont(size=15, weight="bold", family="Segoe UI"),
                      text_color=self.TEXT, anchor='w').pack(fill='x', padx=16, pady=(14, 6))

        subjects_data = []
        green, yellow, red, white = [], [], [], []
        for name, subj in list(self.vault_data.subjects.items())[:4]:
            short = name.split("\u2014")[0].strip() if "\u2014" in name else name[:12]
            subjects_data.append(short)
            g = sum(1 for t in subj.topics if t.mastery == 'green')
            y = sum(1 for t in subj.topics if t.mastery == 'yellow')
            r = sum(1 for t in subj.topics if t.mastery == 'red')
            w = sum(1 for t in subj.topics
                      if t.mastery not in ('green', 'yellow', 'red'))
            green.append(g)
            yellow.append(y)
            red.append(r)
            white.append(w)

        if subjects_data:
            # CTkImage is broken in this env — show text summary instead
            summary_lines = []
            for k, s_data in enumerate(subjects_data):
                g = green[k]; y = yellow[k]; r = red[k]; w = white[k]
                total = g + y + r + w or 1
                summary_lines.append(f"{s_data}: {g}/{total} mastered")
            summary_text = "  ".join(summary_lines)
            ctk.CTkLabel(frame, text=summary_text,
                          font=ctk.CTkFont(size=11, family="Segoe UI"),
                          text_color=self.TEXT_SECONDARY).pack(fill='x', padx=16, pady=(4, 8))

    def _build_recent_activity(self):
        frame = ctk.CTkFrame(self.main_canvas, fg_color=self.SURFACE, corner_radius=14)
        frame.pack(fill='x', pady=(0, 10))

        ctk.CTkLabel(frame, text="Recent Activity",
                      font=ctk.CTkFont(size=15, weight="bold", family="Segoe UI"),
                      text_color=self.TEXT, anchor='w').pack(fill='x', padx=16, pady=(14, 6))

        quiz_history = self.db.get_quiz_history(limit=5)
        exam_history = self.db.get_exam_history(limit=5)

        if quiz_history or exam_history:
            for q in quiz_history:
                txt = ("Quiz: " + q['topic'] + " - " +
                       str(q['correct']) + "/" + str(q['total']) +
                       " (" + str(q['score']) + "%) - " + q['date'][:10])
                ctk.CTkLabel(frame, text="  " + txt,
                              font=ctk.CTkFont(size=12, family="Segoe UI"),
                              text_color=self.TEXT_SECONDARY,
                              anchor='w').pack(fill='x', padx=16, pady=1)
            for e in exam_history:
                txt = ("Exam: " + e['topic'] + " - " +
                       str(e['correct']) + "/" + str(e['total']) +
                       " (" + str(e['score']) + "%) - " + e['date'][:10])
                ctk.CTkLabel(frame, text="  " + txt,
                              font=ctk.CTkFont(size=12, family="Segoe UI"),
                              text_color=self.ACCENT_LIGHT,
                              anchor='w').pack(fill='x', padx=16, pady=1)
        else:
            ctk.CTkLabel(frame,
                          text="  No activity yet. Start a quiz to see results here!",
                          font=ctk.CTkFont(size=12, family="Segoe UI"),
                          text_color=self.TEXT_MUTED,
                          anchor='w').pack(fill='x', padx=16, pady=12)

    def _open_quiz(self, subject_name):
        toplevel = self.winfo_toplevel()
        p = toplevel
        while p and not hasattr(p, '_show_view'):
            if hasattr(p, 'master') and p.master is not None:
                p = p.master
            else:
                break
        if p and hasattr(p, '_show_view'):
            p._show_view("quiz", subject_name)

    def _open_flashcards(self, subject_name):
        toplevel = self.winfo_toplevel()
        p = toplevel
        while p and not hasattr(p, '_show_view'):
            if hasattr(p, 'master') and p.master is not None:
                p = p.master
            else:
                break
        if p and hasattr(p, '_show_view'):
            p._show_view("flashcards", subject_name)

    def _open_subject(self, subject_name):
        toplevel = self.winfo_toplevel()
        p = toplevel
        while p and not hasattr(p, '_show_view'):
            if hasattr(p, 'master') and p.master is not None:
                p = p.master
            else:
                break
        if p and hasattr(p, '_show_view'):
            p._show_view("subject_detail", subject=subject_name)

    def _open_probe(self, subject_name):
        """Open the diagnostic placement probe for a subject."""
        from ui.probe_view import ProbeView
        toplevel = self.winfo_toplevel()
        p = toplevel
        while p and not hasattr(p, '_show_view'):
            if hasattr(p, 'master') and p.master is not None:
                p = p.master
            else:
                break
        if p and hasattr(p, '_show_view'):
            p._show_view("probe", subject_name)
