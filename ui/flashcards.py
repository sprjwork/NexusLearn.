"""
Flashcard view — spaced repetition flashcards with Sm2 algorithm.
Pulls real questions/answers from physics lecture slides in Obsidian vault.
"""
import customtkinter as ctk
import os
import sys
import hashlib
import random
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.db import ProgressDB
from data.srs import quality_from_credit, make_card_key
from data.physics_content import PhysicsContentGenerator, make_generator
from data.mastery import refresh_all_mastery
from data.keys import normalize_subject
from data.prerequisite_queue import (
    get_prerequisite_ordered_queue, count_locked_due, is_topic_unlocked,
    is_lapse, propagate_lapse,
)
from data.flashcard_logic import (
    resolve_card_subject, interval_previews, suggest_rating,
    RATING_QUALITY, RATING_TEXT, base_topic_name,
)


class FlashcardView(ctk.CTkFrame):
    """Spaced repetition flashcard system."""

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
    ORANGE = "#F97316"

    def __init__(self, parent, db: ProgressDB, vault_data):
        super().__init__(parent, fg_color=self.BG_DARK)
        self.db = db
        self.vault_data = vault_data
        self.subject_name = "All"
        # The content generator and the due-card queue are expensive; both are
        # created on first show (see on_show), not at construction.
        self.current_gen = None
        self._loaded = False
        self.current_card = None
        self.cards_reviewed = 0
        self.session_streak = 0
        self._revealed = False  # G7: track if answer has been revealed
        self._build_layout()

    def _build_layout(self):
        # Top bar with stats
        top = ctk.CTkFrame(self, fg_color=self.BG_CARD, corner_radius=0)
        top.pack(fill='x')

        ctk.CTkLabel(top, text="🃏 Flashcards",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=self.TEXT_PRIMARY, anchor='w').pack(
                         side='left', padx=15, pady=10)

        self.today_var = ctk.StringVar(value=datetime.now().strftime("%A, %B %d"))
        ctk.CTkLabel(top, text="📅", text_color=self.TEXT_SECONDARY).pack(
            side='right', padx=15)
        ctk.CTkLabel(top, textvariable=self.today_var,
                     text_color=self.TEXT_PRIMARY).pack(side='right')

        # Subject selector row
        sub_row = ctk.CTkFrame(self, fg_color=self.BG_DARK, corner_radius=0)
        sub_row.pack(fill='x', padx=15, pady=5)

        ctk.CTkLabel(sub_row, text="Subject:", text_color=self.TEXT_SECONDARY,
                     font=ctk.CTkFont(size=12)).pack(side='left', padx=5)
        self.subject_var = ctk.StringVar(value="All")
        subjects = ["All"] + list(self.vault_data.subjects.keys())
        ctk.CTkComboBox(sub_row, values=subjects, variable=self.subject_var,
                        width=220, fg_color=self.BG_CARD, text_color=self.TEXT_PRIMARY,
                        dropdown_fg_color=self.BG_DARK, button_color=self.ACCENT,
                        command=self._on_subject_change).pack(side='left', padx=5)

        # Session stats bar
        stats_bar = ctk.CTkFrame(self, fg_color=self.BG_DARK, corner_radius=0)
        stats_bar.pack(fill='x', padx=15, pady=(0, 5))

        self.streak_label = ctk.CTkLabel(stats_bar, text="🔥 0 day streak",
                                         text_color=self.ORANGE, font=ctk.CTkFont(size=12))
        self.streak_label.pack(side='left', padx=5)

        self.due_label = ctk.CTkLabel(stats_bar, text="0 due",
                                      text_color=self.RED, font=ctk.CTkFont(size=12, weight="bold"))
        self.due_label.pack(side='left', padx=15)

        self.learned_label = ctk.CTkLabel(stats_bar, text="0 learned",
                                          text_color=self.GREEN, font=ctk.CTkFont(size=12))
        self.learned_label.pack(side='left', padx=15)

        # Main card area
        self.card_frame = ctk.CTkFrame(self, fg_color=self.BG_DARK, corner_radius=0)
        self.card_frame.pack(fill='both', expand=True, padx=15, pady=10)

        # Rating buttons (always at bottom)
        self.rating_frame = ctk.CTkFrame(self, fg_color=self.BG_CARD, corner_radius=0)
        self.rating_frame.pack(fill='x', padx=15, pady=10)

        # Placeholder until on_show() loads the cards
        ctk.CTkLabel(self.card_frame, text="Loading flashcards…",
                     font=ctk.CTkFont(size=14),
                     text_color=self.TEXT_SECONDARY).pack(pady=40)

    def on_show(self):
        """Called by the main window after the view is packed.

        The first time, load cards *after* the view is drawn so the switch is
        instant and the placeholder is visible while cards are generated.
        """
        if not self._loaded:
            self._loaded = True
            self.after(10, self._refresh_due_cards)

    def _on_subject_change(self, selected):
        """Switch to a new subject and reload flashcards."""
        self.subject_name = selected
        self.current_gen = self._make_generator(selected)
        self._loaded = True
        self._refresh_due_cards()

    def _make_generator(self, subject_name: str):
        """Create a content generator filtered to the given subject."""
        return make_generator(self.vault_data, subject_name)

    def _ensure_generator(self):
        """Build the initial all-subjects generator on first use."""
        if self.current_gen is None:
            all_topics = []
            for subj in self.vault_data.subjects.values():
                all_topics.extend(subj.topics)
            self.current_gen = PhysicsContentGenerator(topics=all_topics,
                                                       subject_name="All Subjects")
        return self.current_gen

    def _refresh_due_cards(self):
        """Load due cards (G11: prerequisite-gated, foundations first) and show the first."""
        self._ensure_generator()
        due = get_prerequisite_ordered_queue(self.subject_name, self.db, self.vault_data,
                                             limit=None)
        locked = count_locked_due(self.subject_name, self.db, self.vault_data)

        if not due:
            new = self._next_new_cards(limit=1)
            if not new:
                self._show_no_due()
                return
            data = new[0]  # G3: dict with real subject, topic, topic_id
        else:
            c = due[0]
            data = {'topic': c['topic'], 'subject': c['subject'],
                    'question': c['question'], 'answer': c['answer'],
                    'interval': c['interval'], 'ease': c['ease_factor'],
                    'repetitions': c['repetitions'], 'lapses': c['lapses']}

        self.due_label.configure(
            text=f"{len(due)} due" + (f" · {locked} locked" if locked else ""))
        self.current_card = data
        self.cards_reviewed = 0
        self._revealed = False  # G7: reset reveal state
        self._show_card()

    def _next_new_cards(self, limit):
        """Generate new cards that don't have a known_card_key yet.

        G3: Each card is resolved to a real subject/topic (never "All").
        """
        known = self.db.known_card_keys()
        fresh = []
        for c in self._ensure_generator().generate_flashcards(500):
            # G3: resolve real subject from card data + selected_subject
            subject, topic, topic_id = resolve_card_subject(
                c, self.subject_name, self.vault_data)
            if subject is None:
                continue  # skip unresolvable cards in "All" mode
            card_key = make_card_key(subject, c.question)
            if card_key not in known and is_topic_unlocked(
                    subject, base_topic_name(c.topic), self.vault_data):
                fresh.append({
                    'subject': subject, 'topic': topic, 'topic_id': topic_id,
                    'question': c.question, 'answer': c.answer,
                    'interval': 0, 'ease': 2.5,
                    'repetitions': 0, 'lapses': 0,
                })
                if len(fresh) >= limit:
                    break
        return fresh[:limit]

    def _generate_flashcard(self, topic, subject):
        """Generate a question/answer pair from real physics content (deterministic per topic)."""
        seed = int(hashlib.md5(f"{subject}:{topic}".encode()).hexdigest(), 16)
        rng = random.Random(seed)
        cards = self._ensure_generator().generate_flashcards(50)
        if cards:
            card = rng.choice(cards)
            return card.question, card.answer
        question = f"Explain the concept of {topic}."
        answer = f"{topic}\n\nA fundamental concept in this subject.\nKey Points:\n  • Core principle: Understand the underlying mechanism\n  • Applications: Used in practical problem-solving\n  • Connections: Links to multiple related topics"
        return question, answer

    def _show_card(self):
        """Display the current flashcard."""
        for w in self.card_frame.winfo_children():
            w.destroy()
        # Clear previous card's rating buttons / confirmation; rebuilt on reveal
        for w in self.rating_frame.winfo_children():
            w.destroy()

        card = ctk.CTkFrame(self.card_frame, fg_color=self.BG_CARD, corner_radius=16)
        card.pack(fill='both', expand=True, padx=10, pady=10)

        # Topic and subject badges
        badge_frame = ctk.CTkFrame(card, fg_color="transparent")
        badge_frame.pack(fill='x', padx=20, pady=(15, 10))

        subject_badge = ctk.CTkLabel(badge_frame, text=self.current_card['subject'][:20],
                                     font=ctk.CTkFont(size=11, weight="bold"),
                                     text_color=self.ACCENT, fg_color=self.BG_DARK,
                                     corner_radius=8, padx=8, pady=3)
        subject_badge.pack(side='left', padx=2)

        interval_label = ctk.CTkLabel(badge_frame,
                                      text=f"Interval: {self._format_interval(self.current_card['interval'])}",
                                      font=ctk.CTkFont(size=10),
                                      text_color=self.TEXT_MUTED, fg_color=self.BG_DARK,
                                      corner_radius=8, padx=8, pady=3)
        interval_label.pack(side='right', padx=2)

        # Question
        q_frame = ctk.CTkFrame(card, fg_color=self.BG_DARK, corner_radius=12)
        q_frame.pack(fill='x', padx=20, pady=10)

        ctk.CTkLabel(q_frame, text="Question:",
                     font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=self.ACCENT).pack(anchor='w', padx=10, pady=(8, 2))

        q_text = ctk.CTkLabel(q_frame, text=self.current_card['question'],
                              font=ctk.CTkFont(size=15, weight="bold"),
                              text_color=self.TEXT_PRIMARY, anchor='w')
        q_text.pack(fill='x', padx=15, pady=(0, 8))

        # G7: Optional typed recall box before reveal
        self.recall_label = ctk.CTkLabel(q_frame, text="Type your recall (optional):",
                                         font=ctk.CTkFont(size=10),
                                         text_color=self.TEXT_MUTED)
        self.recall_label.pack(anchor='w', padx=15, pady=(5, 2))

        self.recall_var = ctk.StringVar()
        self.recall_entry = ctk.CTkEntry(q_frame, textvariable=self.recall_var,
                                      font=ctk.CTkFont(size=12))
        self.recall_entry.pack(fill='x', padx=15, pady=(0, 5))

        # Flip button
        self.flip_btn = ctk.CTkButton(q_frame, text="👁 Show Answer",
                                       font=ctk.CTkFont(size=13),
                                       fg_color=self.ACCENT,
                                       hover_color="#6D28D9",
                                       command=self._show_answer,
                                       height=35, width=180)
        self.flip_btn.pack(pady=10)

        # Answer (hidden initially)
        self.answer_frame = ctk.CTkFrame(card, fg_color=self.BG_DARK, corner_radius=12)
        self.answer_frame.pack_forget()

        ctk.CTkLabel(self.answer_frame, text="Answer:",
                     font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=self.GREEN).pack(anchor='w', padx=10, pady=(8, 2))

        answer_label = ctk.CTkLabel(self.answer_frame, text=self.current_card['answer'],
                                     font=ctk.CTkFont(size=13),
                                     text_color=self.TEXT_PRIMARY, anchor='w')
        answer_label.pack(fill='x', padx=15, pady=(0, 8))

        # G7: Suggested rating label (hidden until answer revealed)
        self.suggested_label = ctk.CTkLabel(
            self.answer_frame, text="",
            font=ctk.CTkFont(size=10, slant="italic"),
            text_color=self.YELLOW)
        self.suggested_label.pack(anchor='w', padx=15, pady=(0, 8))

    def _show_answer(self):
        """Reveal the answer and show rating buttons."""
        self.answer_frame.pack(fill='x', padx=20, pady=(5, 10))
        self.flip_btn.configure(text="✕ Hide Answer", command=self._hide_answer)

        # G7: Auto-grade typed recall if provided
        typed = self.recall_var.get().strip()
        self.recall_entry.configure(state="disabled")
        suggested_idx = None
        if typed:
            idx, result = suggest_rating(
                typed, self.current_card['answer'],
                self.current_card.get('subject', ''),
                self.current_card.get('topic', ''))
            if result and result.verdict in ("correct", "partial"):
                suggested_idx = result.suggested_quality - 2
                suggestion_text = (f"Auto-check: {result.verdict} ({int(result.coverage * 100)}% "
                                   f"of key ideas) — suggested: {RATING_TEXT[suggested_idx]}")
                self.suggested_label.configure(text=suggestion_text)
            else:
                self.suggested_label.configure(text="")
        else:
            self.suggested_label.configure(text="")

        # G7: Build rating buttons only after answer is revealed
        self._build_rating_buttons(suggested=suggested_idx)
        self._revealed = True  # G7: mark as revealed

    def _hide_answer(self):
        """Hide the answer."""
        self.answer_frame.pack_forget()
        self.flip_btn.configure(text="👁 Show Answer", command=self._show_answer)

    def _build_rating_buttons(self, suggested=None):
        """Build the difficulty rating buttons.

        G7: Accepts `suggested` index for auto-suggested button highlight.
        Uses real SM-2 interval previews instead of hardcoded [1, 4, 7, 14].
        """
        for w in self.rating_frame.winfo_children():
            w.destroy()

        c = self.current_card
        previews = interval_previews(c['interval'], c['ease'],
                                     c['repetitions'], c['lapses'])

        labels = ["Again", "Hard", "Good", "Easy"]
        colors = [self.RED, self.ORANGE, self.GREEN, self.BLUE]
        short_labels = ["Again", "Hard", "Good", "Easy"]

        for i, (label, color, short_label, preview) in enumerate(
                zip(labels, colors, short_labels, previews)):
            btn = ctk.CTkButton(
                self.rating_frame,
                text=label,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color=color,
                hover_color=self._darker(color),
                border_width=2 if suggested == i else 0,
                border_color=self.YELLOW if suggested == i else "transparent",
                width=80,
                height=40,
                command=lambda idx=i: self._rate_card(idx)
            )
            btn.pack(side='left', padx=4, pady=5)

            # Show real interval preview
            hint = ctk.CTkLabel(self.rating_frame, text=f"[{preview}]",
                                font=ctk.CTkFont(size=9),
                                text_color=self.TEXT_MUTED)
            hint.pack(side='left', padx=1)

    RATING_QUALITY = [2, 3, 4, 5]  # Again, Hard, Good, Easy

    def _rate_card(self, rating):
        """Rate the card (self-grade) and move to next."""
        c = self.current_card
        quality = self.RATING_QUALITY[rating]
        new_state, _ = self.db.record_review(
            c['subject'], c['topic'], c['question'], c['answer'],
            quality, source="flashcard", topic_id=c.get('topic_id'))

        # G7: Clear all buttons, then show next-card confirmation
        for w in self.rating_frame.winfo_children():
            w.destroy()

        # G11: a lapse pulls a spot-check of its prerequisites into the queue
        propagated = []
        if is_lapse(quality, prev_reps=c.get('repetitions') or 0, lapses=new_state.lapses):
            try:
                propagated = [p['topic'] for p in propagate_lapse(
                    c['subject'], c['topic'], self.db, self.vault_data) if p['card_ids']]
            except Exception:
                pass  # non-critical

        self.cards_reviewed += 1
        self.session_streak += 1

        # Refresh mastery scores (in-place on TopicMastery objects)
        try:
            refresh_all_mastery(
                self.vault_data.subjects,
                lambda subj, topic: self.db.get_review_events(subj, topic))
        except Exception:
            pass  # non-critical

        # Show confirmation
        ratings_text = ["Needs review", "Hard", "Good", "Easy"]
        if propagated:
            ctk.CTkLabel(self.rating_frame,
                         text="Also reviewing: " + ", ".join(propagated[:3]),
                         font=ctk.CTkFont(size=10),
                         text_color=self.YELLOW).pack(side='left', padx=5)
        ctk.CTkButton(
            self.rating_frame,
            text=f"✓ {ratings_text[rating]}",
            font=ctk.CTkFont(size=11),
            fg_color=self.BG_HOVER,
            hover_color=self.BG_CARD,
            width=180,
            height=35,
            command=lambda: self._refresh_due_cards()
        ).pack(side='left', padx=5)

    def _show_no_due(self):
        """Show when no cards are due."""
        for w in self.card_frame.winfo_children():
            w.destroy()

        card = ctk.CTkFrame(self.card_frame, fg_color=self.BG_CARD, corner_radius=16)
        card.pack(fill='both', expand=True, padx=10, pady=10)

        ctk.CTkLabel(card, text="🎉 All caught up!",
                     font=ctk.CTkFont(size=24, weight="bold"),
                     text_color=self.GREEN).pack(pady=(20, 10))

        subj_text = f"subject: {self.subject_name}" if self.subject_name != "All" else "all subjects"
        ctk.CTkLabel(card, text=f"No flashcards are due for review right now.\n"
                                f"Review cards when you're ready to continue.",
                     font=ctk.CTkFont(size=13),
                     text_color=self.TEXT_SECONDARY).pack(pady=10)

        # Show all cards option
        ctk.CTkButton(card, text="📚 Practice All Cards",
                      font=ctk.CTkFont(size=13),
                      fg_color=self.ACCENT,
                      hover_color="#6D28D9",
                      command=self._show_all_cards,
                      height=35, width=200).pack(pady=10)

    def _show_all_cards(self):
        """Show all cards regardless of due status."""
        self._init_default_flashcards()

    def _init_default_flashcards(self):
        """Create default flashcards from vault topics if none exist."""
        topics_to_use = []
        if self.subject_name == "All":
            for subj_name, subj in self.vault_data.subjects.items():
                for t in subj.topics:
                    topics_to_use.append((subj_name, t.name))
        else:
            subj = self.vault_data.subjects.get(self.subject_name)
            if subj:
                for t in subj.topics:
                    topics_to_use.append((self.subject_name, t.name))
            else:
                self._refresh_due_cards()
                return

        for subject, topic in topics_to_use[:20]:
            self.db.add_flashcard(topic, subject)

        self._refresh_due_cards()

    def _format_interval(self, interval_days):
        """Format interval in days or weeks."""
        if interval_days < 7:
            return f"{interval_days}d"
        elif interval_days < 30:
            w = interval_days // 7
            return f"{w}w"
        else:
            m = interval_days // 30
            return f"{m}mo"

    def _darker(self, hex_color):
        """Make a color darker for hover effect."""
        if hex_color.startswith('#'):
            hex_color = hex_color[1:]
            r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
            r, g, b = int(r * 0.7), int(g * 0.7), int(b * 0.7)
            return f"#{r:02x}{g:02x}{b:02x}"
        return hex_color
