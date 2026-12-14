"""
Subject detail view — shows a course's units, status, and dependency chain.
Like Ohmie: ordered list of topics with mastery indicators and prerequisites.
"""
import customtkinter as ctk
from datetime import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.vault_reader import VaultReader
from data.db import ProgressDB


class SubjectDetailView(ctk.CTkFrame):
    """Detailed course view with ordered topic list and dependency chain."""

    ACCENT = "#7C3AED"
    ACCENT_HOVER = "#6D28D9"
    BG_DARK = "#0F172A"
    BG_CARD = "#1E293B"
    BG_HOVER = "#334155"
    TEXT_PRIMARY = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED = "#64748B"
    BORDER = "#1E293B"
    GREEN = "#22C55E"
    YELLOW = "#EAB308"
    RED = "#EF4444"
    WHITE = "#94A3B8"

    MASTER_COLORS = {
        'green': GREEN,
        'yellow': YELLOW,
        'red': RED,
        'white': WHITE,
    }
    MASTER_ICONS = {
        'green': '✅',
        'yellow': '📚',
        'red': '🔴',
        'white': '⚪',
    }

    def __init__(self, parent, db: ProgressDB, vault_data, subject_name: str):
        super().__init__(parent, fg_color=self.BG_DARK)
        self.db = db
        self.vault_data = vault_data
        self.subject_name = subject_name
        self.subject = vault_data.subjects.get(subject_name)
        self._destroyed = False
        self._is_subject_detail = True  # marker for safe cleanup in main.py

        self._build_layout()

    def destroy(self):
        """Override destroy to clean up references and prevent accumulation."""
        self._destroyed = True
        # Clear scroll frame children to release widget references
        if hasattr(self, 'scroll'):
            for w in self.scroll.winfo_children():
                w.destroy()
            self.scroll.destroy()
        # Clear references to parent and data
        self.db = None
        self.vault_data = None
        self.subject = None
        # Call parent destroy
        try:
            super().destroy()
        except Exception:
            pass  # widget may already be destroyed

    def _build_layout(self):
        # Scrollable main area — NO expand, NO extra pady (avoid top gap)
        self.scroll = ctk.CTkScrollableFrame(self, fg_color=self.BG_DARK)
        self.scroll.pack(fill='both', expand=True, padx=20, pady=10)

        # ── Back button ──
        back_frame = ctk.CTkFrame(self.scroll, fg_color="transparent")
        back_frame.pack(fill='x', pady=(0, 10))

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
            command=self._go_back
        )
        back_btn.pack(anchor='w')

        # ── Course header ──
        self._build_course_header()

        # ── Progress overview ──
        self._build_progress_overview()

        # ── Topic list ──
        self._build_topic_list()

        # ── Dependency chain ──
        self._build_dependency_chain()

    def _build_course_header(self):
        """Show course name, description, and key stats."""
        header = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=12)
        header.pack(fill='x', pady=(0, 15))

        # Subject name
        name = ctk.CTkLabel(
            header,
            text=self.subject_name,
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=self.TEXT_PRIMARY,
            anchor='w'
        )
        name.pack(fill='x', padx=15, pady=(12, 5))

        # Description from vault
        if self.subject and self.subject.description:
            desc = ctk.CTkLabel(
                header,
                text=self.subject.description,
                font=ctk.CTkFont(size=12),
                text_color=self.TEXT_SECONDARY,
                anchor='w',
                wraplength=700
            )
            desc.pack(fill='x', padx=15, pady=(0, 10))

        # Quick stats row
        if self.subject:
            total = len(self.subject.topics)
            green = sum(1 for t in self.subject.topics if t.mastery == 'green')
            yellow = sum(1 for t in self.subject.topics if t.mastery == 'yellow')
            red = sum(1 for t in self.subject.topics if t.mastery == 'red')
            white = sum(1 for t in self.subject.topics if t.mastery not in ('green', 'yellow', 'red'))

            stats_frame = ctk.CTkFrame(header, fg_color="transparent")
            stats_frame.pack(fill='x', padx=15, pady=(5, 12))

            self._create_mini_stat(stats_frame, f"{green}", "Mastered", self.GREEN, "✅")
            self._create_mini_stat(stats_frame, f"{yellow}", "Developing", self.YELLOW, "📚")
            self._create_mini_stat(stats_frame, f"{red}", "Struggling", self.RED, "🔴")
            self._create_mini_stat(stats_frame, f"{white}", "Not Started", self.WHITE, "⚪")
            self._create_mini_stat(stats_frame, f"{total}", "Total", self.TEXT_MUTED, "📊")

    def _create_mini_stat(self, parent, value, label, color, icon=""):
        """Create a small stat indicator."""
        frame = ctk.CTkFrame(parent, fg_color=self.BG_DARK, corner_radius=8)
        frame.pack(side='left', padx=3, pady=5)

        icon_label = ctk.CTkLabel(frame, text=icon, font=ctk.CTkFont(size=14), fg_color="transparent")
        icon_label.pack()

        val_label = ctk.CTkLabel(
            frame, text=value,
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=color
        )
        val_label.pack(pady=(0, 2))

        lbl_label = ctk.CTkLabel(
            frame, text=label,
            font=ctk.CTkFont(size=9),
            text_color=self.TEXT_MUTED
        )
        lbl_label.pack()

    def _build_progress_overview(self):
        """Show a progress bar for the overall course."""
        if not self.subject:
            return

        total = len(self.subject.topics)
        green = sum(1 for t in self.subject.topics if t.mastery == 'green')
        pct = round(green / total * 100) if total > 0 else 0

        frame = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=12)
        frame.pack(fill='x', pady=(0, 15))

        # Header
        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill='x', padx=15, pady=(12, 5))

        ctk.CTkLabel(
            header, text="Course Progress",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=self.TEXT_PRIMARY,
            anchor='w'
        ).pack(anchor='w')

        # Percentage
        ctk.CTkLabel(
            header, text=f"{pct}%",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=self.GREEN
        ).pack(side='right')

        # Progress bar background — fixed width avoids blocking winfo_width()
        bar_bg = ctk.CTkFrame(frame, fg_color=self.BG_DARK, height=16, corner_radius=8)
        bar_bg.pack(fill='x', padx=15, pady=(5, 12))
        bar_bg.pack_propagate(False)
        bar_bg.place(relx=0, rely=0, relwidth=1, y=0)  # fill frame width
        fill_width = max(10, int(600 * pct / 100))  # ~600px default bar width
        self.progress_fill = ctk.CTkFrame(bar_bg, fg_color=self.GREEN, height=16, width=fill_width, corner_radius=8)
        self.progress_fill.place(x=0, y=0)

        # Next topic hint
        next_topic = self._get_next_topic()
        if next_topic:
            hint = ctk.CTkLabel(
                frame,
                text=f"Next up: {next_topic}",
                font=ctk.CTkFont(size=11, slant="italic"),
                text_color=self.ACCENT
            )
            hint.pack(pady=(0, 10))

    def _get_next_topic(self) -> str:
        """Find the first non-mastered topic in dependency order."""
        if not self.subject:
            return ""
        for t in self.subject.topics:
            if t.mastery != 'green':
                return t.name
        return ""

    def _build_topic_list(self):
        """Show ordered list of topics with mastery status and prerequisites."""
        frame = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=12)
        frame.pack(fill='both', pady=(0, 15))  # removed expand=True — prevents layout thrash

        header = ctk.CTkLabel(
            frame,
            text=f"📖 Topics ({len(self.subject.topics) if self.subject else 0})",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=self.TEXT_PRIMARY,
            anchor='w'
        )
        header.pack(fill='x', padx=15, pady=(12, 8))

        if not self.subject:
            return

        # Build dependency chain for quick lookup
        prereq_map = self._get_prerequisites()

        for idx, topic in enumerate(self.subject.topics, 1):
            self._build_topic_item(frame, idx, topic, prereq_map)

    def _build_topic_item(self, parent, index, topic, prereq_map):
        """Build a single topic row — minimal widgets for performance."""
        color = self.MASTER_COLORS.get(topic.mastery, self.WHITE)
        icon = self.MASTER_ICONS.get(topic.mastery, "⚪")

        # Single frame per topic (replaces nested frames)
        topic_frame = ctk.CTkFrame(parent, fg_color=self.BG_DARK, corner_radius=8)
        topic_frame.pack(fill='x', padx=15, pady=(2, 2))
        # Give it a fixed height hint to reduce layout calculations
        topic_frame.pack_propagate(False)
        topic_frame.configure(height=36)
        # Allow auto-height based on content
        topic_frame.pack_propagate(True)

        # Status indicator — label with colored background (no extra frame)
        dot = ctk.CTkLabel(
            topic_frame, text="●", font=ctk.CTkFont(size=14),
            text_color=color, fg_color="transparent"
        )
        dot.pack(side='left', padx=(8, 8), pady=6)

        # Topic number
        num = ctk.CTkLabel(
            topic_frame, text=f"{index}.",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.TEXT_MUTED
        )
        num.pack(side='left', padx=(0, 6))

        # Topic name
        name = ctk.CTkLabel(
            topic_frame,
            text=topic.name,
            font=ctk.CTkFont(size=13, weight=("bold" if topic.mastery == 'green' else "normal")),
            text_color=self.TEXT_PRIMARY,
            anchor='w',
            wraplength=400
        )
        name.pack(side='left', fill='x', expand=True, padx=(0, 8))

        # Mastery icon
        ctk.CTkLabel(
            topic_frame, text=icon, font=ctk.CTkFont(size=12),
            fg_color="transparent"
        ).pack(side='left')

        # Action buttons (only show for non-mastered topics)
        if topic.mastery != 'green':
            # Buttons frame
            btn_frame = ctk.CTkFrame(topic_frame, fg_color="transparent")
            btn_frame.pack(side='right', padx=(5, 5))

            quiz_btn = ctk.CTkButton(
                btn_frame,
                text="Quiz",
                font=ctk.CTkFont(size=9),
                fg_color=self.ACCENT,
                hover_color=self.ACCENT_HOVER,
                text_color="white",
                height=22,
                width=45,
                corner_radius=6,
                command=lambda t=topic: self._start_quiz(t.name, t.subject if hasattr(t, 'subject') else self.subject_name if self.subject else "")
            )
            quiz_btn.pack(side='left', padx=(0, 3))

            fc_btn = ctk.CTkButton(
                btn_frame,
                text="Cards",
                font=ctk.CTkFont(size=9),
                fg_color=self.BG_CARD,
                hover_color=self.BG_HOVER,
                text_color=self.TEXT_SECONDARY,
                height=22,
                width=45,
                corner_radius=6,
                command=lambda t=topic: self._start_flashcards(t.name, self.subject_name if self.subject else "")
            )
            fc_btn.pack(side='left')

    def _get_prerequisites(self) -> dict:
        """Build a topic -> prerequisites map from the concept dependency graph."""
        # Physics (PHY-2048) prerequisites from vault
        physics_prereq_map = {
            "Units & Measurement": [],
            "Vectors (components, dot product, cross product)": ["Units & Measurement"],
            "1D Kinematics (constant acceleration, velocity)": ["Vectors (components, dot product, cross product)"],
            "2D Kinematics (projectile motion, relative velocity)": ["1D Kinematics (constant acceleration, velocity)"],
            "Forces (free-body diagrams, types of forces)": ["Vectors (components, dot product, cross product)"],
            "Newton's Laws (applications, friction, tension)": ["Vectors (components, dot product, cross product)", "Forces (free-body diagrams, types of forces)"],
            "Circular motion (centripetal force, banked curves)": ["Newton's Laws (applications, friction, tension)"],
            "Gravitation (Newton's law, orbits)": ["Circular motion (centripetal force, banked curves)"],
            "Work & Kinetic Energy (work-energy theorem)": ["Newton's Laws (applications, friction, tension)"],
            "Conservation of Energy (PE, springs, mechanical)": ["Work & Kinetic Energy (work-energy theorem)"],
            "Linear Momentum & Collisions": ["Conservation of Energy (PE, springs, mechanical)"],
            "Torque & Rotational Motion": ["Linear Momentum & Collisions"],
            "Angular Momentum": ["Torque & Rotational Motion"],
            "Simple Harmonic Motion": ["Conservation of Energy (PE, springs, mechanical)"],
        }
        # C Programming prerequisites from vault
        c_prog_prereq_map = {
            "What is Programming & Why C?": [],
            "Data Types & Variables": ["What is Programming & Why C?"],
            "Input & Output": ["Data Types & Variables"],
            "Operators": ["Data Types & Variables", "Input & Output"],
            "Decision Making": ["Operators"],
            "Loops": ["Decision Making"],
            "Arrays": ["Loops"],
            "Strings": ["Arrays"],
            "Functions": ["Loops", "Arrays"],
            "Pointers": ["Functions"],
            "Structures & Unions": ["Pointers"],
            "File Handling": ["Structures & Unions"],
        }
        if self.subject and hasattr(self.subject, 'course_id') and self.subject.course_id == 'PHY-2048':
            return physics_prereq_map
        if self.subject and hasattr(self.subject, 'course_id') and 'C Programming' in self.subject.course_id:
            return c_prog_prereq_map
        return {}

    def _build_dependency_chain(self):
        """Show the visual dependency chain."""
        frame = ctk.CTkFrame(self.scroll, fg_color=self.BG_CARD, corner_radius=12)
        frame.pack(fill='x', pady=(0, 15))

        header = ctk.CTkLabel(
            frame,
            text="🔗 Dependency Chain",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=self.TEXT_PRIMARY,
            anchor='w'
        )
        header.pack(fill='x', padx=15, pady=(12, 8))

        # Physics-only hardcoded chain
        physics_chain = [
            "Units & Measurement",
            "Vectors (components, dot product, cross product)",
            "1D Kinematics (constant acceleration, velocity)",
            "2D Kinematics (projectile motion, relative velocity)",
            "Forces (free-body diagrams, types of forces)",
            "Newton's Laws (applications, friction, tension)",
            "Circular motion (centripetal force, banked curves)",
            "Gravitation (Newton's law, orbits)",
            "Work & Kinetic Energy (work-energy theorem)",
            "Conservation of Energy (PE, springs, mechanical)",
            "Linear Momentum & Collisions",
            "Torque & Rotational Motion",
            "Angular Momentum",
            "Simple Harmonic Motion",
        ]

        c_prog_chain = [
            "What is Programming & Why C?",
            "Data Types & Variables",
            "Input & Output",
            "Operators",
            "Decision Making",
            "Loops",
            "Arrays",
            "Strings",
            "Functions",
            "Pointers",
            "Structures & Unions",
            "File Handling",
        ]

        if self.subject and hasattr(self.subject, 'course_id') and self.subject.course_id == 'PHY-2048':
            chain = physics_chain
        elif self.subject and hasattr(self.subject, 'course_id') and 'C Programming' in self.subject.course_id:
            chain = c_prog_chain
        elif self.subject and self.subject.topics:
            chain = [t.name for t in self.subject.topics]
        else:
            chain = []

        if not chain:
            ctk.CTkLabel(
                frame,
                text="No dependency data available yet.",
                font=ctk.CTkFont(size=11, slant="italic"),
                text_color=self.TEXT_MUTED,
                anchor='w'
            ).pack(pady=15, anchor='w', padx=15)
            return

        # Compact chain — single row of pills with text arrows (no arrow frames)
        chain_frame = ctk.CTkFrame(frame, fg_color="transparent")
        chain_frame.pack(fill='x', padx=15, pady=(0, 12))

        for i, topic in enumerate(chain):
            mastery = self._get_topic_mastery(topic)
            color = self.MASTER_COLORS.get(mastery, self.WHITE)

            # Topic pill
            pill = ctk.CTkFrame(chain_frame, fg_color=color, corner_radius=12)
            pill.pack(side='left', padx=1, pady=4)

            ctk.CTkLabel(
                pill,
                text=topic,
                font=ctk.CTkFont(size=9, weight="bold"),
                text_color="white" if mastery in ('green', 'red') else color,
                wraplength=100
            ).pack(padx=6, pady=3)

            # Text arrow separator (no frame)
            if i < len(chain) - 1:
                ctk.CTkLabel(
                    chain_frame, text=" → ",
                    font=ctk.CTkFont(size=10, weight="bold"),
                    text_color=self.TEXT_MUTED
                ).pack(side='left', padx=0)

    def _get_topic_mastery(self, topic_name: str) -> str:
        """Get mastery level for a topic name."""
        if not self.subject:
            return 'white'
        for t in self.subject.topics:
            if t.name == topic_name:
                return t.mastery
        return 'white'

    def _start_quiz(self, topic: str, subject: str):
        """Navigate to quiz for specific topic."""
        self._go_back_to_view("quiz", topic, subject)

    def _start_flashcards(self, topic: str, subject: str):
        """Navigate to flashcards for specific topic."""
        self._go_back_to_view("flashcards", topic, subject)

    def _go_back(self):
        """Return to dashboard."""
        self._go_back_to_view("dashboard")

    def _go_back_to_view(self, view_name, topic=None, subject=None):
        """Navigate back to a parent view."""
        # Call parent's _show_view method — traverse up the widget tree
        parent = self.master
        while parent and not hasattr(parent, '_show_view'):
            if hasattr(parent, 'master'):
                parent = parent.master
            else:
                break

        if parent and hasattr(parent, '_show_view'):
            if topic:
                parent._show_view(view_name, topic, subject)
            else:
                parent._show_view(view_name)

    def update_subject(self, subject_name: str):
        """Switch to a different subject and rebuild the layout."""
        self.subject_name = subject_name
        self.subject = self.vault_data.subjects.get(subject_name)
        # Clear and rebuild — destroy ALL children of the root frame
        for w in self.winfo_children():
            w.destroy()
        self._build_layout()
