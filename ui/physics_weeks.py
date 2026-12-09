"""
Physics weeks view — shows chapters (weeks) with learning objectives and key concepts.
Like a course syllabus with expandable week cards.
"""
import customtkinter as ctk
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.vault_reader import VaultReader, TeachingData


class PhysicsWeeksView(ctk.CTkFrame):
    """View showing physics chapters/weeks with learning objectives and concepts."""

    ACCENT = "#7C3AED"
    ACCENT_HOVER = "#6D28D9"
    BG_DARK = "#0F172A"
    BG_CARD = "#1E293B"
    BG_HOVER = "#334155"
    BG_CARD_EXPANDED = "#1a2540"
    TEXT_PRIMARY = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED = "#64748B"
    GREEN = "#22C55E"
    YELLOW = "#EAB308"
    RED = "#EF4444"
    BLUE = "#3B82F6"
    BORDER = "#334155"

    def __init__(self, parent, db, vault_data: TeachingData):
        super().__init__(parent, fg_color=self.BG_DARK)
        self.db = db
        self.vault_data = vault_data
        self.physics_subject = None
        for name, subj in vault_data.subjects.items():
            if subj.course_id == 'PHY-2048':
                self.physics_subject = subj
                break

        self._expanded_week = None
        self._build_layout()

    def _build_layout(self):
        # Scrollable main area
        self.scroll = ctk.CTkScrollableFrame(self, fg_color=self.BG_DARK)
        self.scroll.pack(fill='both', expand=True, padx=20, pady=20)

        # Back button
        back_frame = ctk.CTkFrame(self.scroll, fg_color="transparent")
        back_frame.pack(fill='x', pady=(0, 15))

        back_btn = ctk.CTkButton(
            back_frame,
            text="← Back to Dashboard",
            font=ctk.CTkFont(size=12),
            fg_color="transparent",
            hover_color=self.BG_HOVER,
            text_color=self.TEXT_SECONDARY,
            anchor='w',
            height=32,
            corner_radius=8,
            command=self._go_back,
        )
        back_btn.pack(anchor='w')

        # Header
        header_frame = ctk.CTkFrame(self.scroll, fg_color=self.ACCENT, corner_radius=12)
        header_frame.pack(fill='x', pady=(0, 15))

        course_name = "Physics I"
        if self.physics_subject:
            name = self.physics_subject.name if hasattr(self.physics_subject, 'name') else "Physics"
            parts = name.split('—')
            if len(parts) > 1:
                course_name = parts[1].strip().split('(')[0].strip()

        ctk.CTkLabel(
            header_frame,
            text=f"📐 {course_name} — Chapter & Week Overview",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color="white",
            anchor='w',
        ).pack(fill='x', padx=15, pady=(15, 5))

        # Show weeks
        if self.physics_subject and self.physics_subject.physics_weeks:
            self._build_weeks_list()
        else:
            ctk.CTkLabel(
                self.scroll,
                text="No week data available yet.",
                font=ctk.CTkFont(size=14),
                text_color=self.TEXT_MUTED,
            ).pack(pady=40)

    def _build_weeks_list(self):
        weeks = self.physics_subject.physics_weeks

        # Group by chapter if possible
        chapter_groups = {}
        for w in weeks:
            ch = w.chapter or "General"
            if ch not in chapter_groups:
                chapter_groups[ch] = []
            chapter_groups[ch].append(w)

        for ch_num, ch_weeks in chapter_groups.items():
            # Chapter header
            ch_header = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=10)
            ch_header.pack(fill='x', pady=(12, 4))

            ctk.CTkLabel(
                ch_header,
                text=ch_num,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=self.ACCENT,
                anchor='w',
            ).pack(fill='x', padx=15, pady=(10, 5))

            for w in ch_weeks:
                self._build_week_card(ch_header, w)

    def _build_week_card(self, parent, week):
        """Build a single expandable week card."""
        card = ctk.CTkFrame(parent, fg_color=self.BG_DARK, corner_radius=8)
        card.pack(fill='x', padx=15, pady=(3, 3))

        # Week header (always visible)
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.pack(fill='x', pady=(8, 0))

        week_num = ctk.CTkLabel(
            header,
            text=week.week_num,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=self.BLUE,
        )
        week_num.pack(side='left')

        week_title = ctk.CTkLabel(
            header,
            text=f" — {week.title}",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=self.TEXT_PRIMARY,
        )
        week_title.pack(side='left', padx=(5, 0))

        # Expand/collapse indicator
        is_expanded = self._expanded_week is week
        indicator_text = "▼" if is_expanded else "▶"
        self._week_indicator = ctk.CTkLabel(
            header,
            text=indicator_text,
            font=ctk.CTkFont(size=10),
            text_color=self.TEXT_MUTED,
        )
        self._week_indicator.pack(side='right', padx=(10, 0))

        # Click to expand
        header.bind("<Button-1>", lambda e, w=week: self._toggle_week(w))

        # Expandable content
        if is_expanded:
            content = ctk.CTkFrame(card, fg_color="transparent")
            content.pack(fill='x', padx=(10, 0), pady=(8, 8))

            # Learning objectives
            obj_count = len(week.learning_objectives)
            obj_header = ctk.CTkLabel(
                content,
                text=f"🎯 Learning Objectives ({obj_count})",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=self.GREEN,
                anchor='w',
            )
            obj_header.pack(fill='x', pady=(5, 5))

            if week.learning_objectives:
                obj_text = "\n".join(
                    f"  • {obj}" for obj in week.learning_objectives
                )
            else:
                obj_text = "  No objectives listed."

            obj_label = ctk.CTkLabel(
                content,
                text=obj_text,
                font=ctk.CTkFont(size=12, family="Consolas" if sys.platform == 'win32' else "monospace"),
                text_color=self.TEXT_SECONDARY,
                anchor='w',
                wraplength=700,
            )
            obj_label.pack(fill='x', pady=(0, 10))

            # Key concepts
            concept_count = len(week.key_concepts)
            concept_header = ctk.CTkLabel(
                content,
                text=f"💡 Key Concepts ({concept_count})",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=self.YELLOW,
                anchor='w',
            )
            concept_header.pack(fill='x', pady=(5, 5))

            if week.key_concepts:
                # Show first 15 concepts, rest hidden
                display_count = min(15, concept_count)
                concepts_text = "\n".join(
                    f"  • {c}" for c in week.key_concepts[:display_count]
                )
                if concept_count > 15:
                    concepts_text += f"\n  ... and {concept_count - 15} more"
            else:
                concepts_text = "  No concepts listed."

            concept_label = ctk.CTkLabel(
                content,
                text=concepts_text,
                font=ctk.CTkFont(size=12, family="Consolas" if sys.platform == 'win32' else "monospace"),
                text_color=self.TEXT_SECONDARY,
                anchor='w',
                wraplength=700,
            )
            concept_label.pack(fill='x', pady=(0, 5))

            # Navigation buttons
            btn_frame = ctk.CTkFrame(content, fg_color="transparent")
            btn_frame.pack(fill='x', pady=(10, 5))

            # Find prev/next week
            all_weeks = self.physics_subject.physics_weeks
            idx = all_weeks.index(week)
            prev_week = all_weeks[idx - 1] if idx > 0 else None
            next_week = all_weeks[idx + 1] if idx < len(all_weeks) - 1 else None

            if prev_week:
                ctk.CTkButton(
                    btn_frame,
                    text=f"← {prev_week.week_num}: {prev_week.title}",
                    font=ctk.CTkFont(size=10),
                    fg_color=self.BG_CARD,
                    hover_color=self.BG_HOVER,
                    text_color=self.TEXT_SECONDARY,
                    height=28,
                    corner_radius=6,
                    command=lambda w=prev_week: self._toggle_week(w),
                ).pack(side='left')

            if next_week:
                ctk.CTkButton(
                    btn_frame,
                    text=f"{next_week.week_num}: {next_week.title} →",
                    font=ctk.CTkFont(size=10),
                    fg_color=self.BG_CARD,
                    hover_color=self.BG_HOVER,
                    text_color=self.TEXT_SECONDARY,
                    height=28,
                    corner_radius=6,
                    command=lambda w=next_week: self._toggle_week(w),
                ).pack(side='right')

    def _toggle_week(self, week):
        """Expand or collapse a week card."""
        if self._expanded_week == week:
            self._expanded_week = None
        else:
            self._expanded_week = week

        # Rebuild the weeks view
        for child in self.scroll.winfo_children():
            child.pack_forget()

        # Re-add back button
        back_frame = self.scroll.winfo_children()[0]
        back_frame.pack(fill='x', pady=(0, 15))

        # Re-add header
        header_frame = self.scroll.winfo_children()[1]
        header_frame.pack(fill='x', pady=(0, 15))

        # Re-add weeks
        self._build_weeks_list()

    def _go_back(self):
        """Navigate back to dashboard."""
        toplevel = self.winfo_toplevel()
        parent = toplevel
        while parent and not hasattr(parent, '_show_view'):
            if hasattr(parent, 'master') and parent.master is not None:
                parent = parent.master
            else:
                break
        if parent and hasattr(parent, '_show_view'):
            parent._show_view("dashboard")
