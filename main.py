"""
NexusLearn — Personalized Teaching Desktop App
Main entry point with sidebar navigation.
"""
import tkinter.messagebox
import customtkinter as ctk
import os
import sys
from typing import Any
from datetime import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.vault_reader import VaultReader
from data.db import ProgressDB
from data.config import resolve_teacher_files_path
from ui.dashboard import DashboardView
from ui.quiz import QuizView
from ui.exam import ExamView
from ui.flashcards import FlashcardView
from ui.progress import ProgressView
from ui.lesson_view import LessonView


class NexusLearn(ctk.CTk):
    """Main application window."""

    ACCENT = "#7C3AED"
    ACCENT_HOVER = "#6D28D9"
    BG_DARK = "#0F172A"
    BG_DARKER = "#0A0F1D"
    BG_CARD = "#1E293B"
    BG_SIDEBAR = "#0F172A"
    TEXT_PRIMARY = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED = "#64748B"
    BORDER = "#1E293B"

    def __init__(self):
        super().__init__()
        self.current_view = "dashboard"
        self.db: Any = None
        self.vault_data: Any = None
        self._views: dict[str, Any] = {}

        self._setup_window()
        self._setup_styles()
        self._load_data()
        self._build_layout()

    def _setup_window(self):
        """Configure main window."""
        self.title("NexusLearn — Personalized Teaching")
        self.geometry("1400x900")
        self.minsize(1000, 700)
        self.configure(fg_color=self.BG_DARK)

        # Center window
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = (screen_w - 1400) // 2
        y = (screen_h - 900) // 2
        self.geometry(f"1400x900+{x}+{y}")

    def _setup_styles(self):
        """Configure CustomTkinter styles."""
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

    def _load_data(self):
        """Load vault data and initialize database."""
        vault_path = resolve_teacher_files_path()
        if vault_path is None:
            vault_path = r"C:\Users\sprje\Hermes_Work\Obsidian Vault\RW\Teacher Files"
            print(f"  Warning: Could not resolve vault path, falling back to default")
        db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nexus_learn.db")

        print("Loading vault data...")
        self.vault_data = VaultReader(vault_path).parse_all()
        print(f"  Loaded {len(self.vault_data.subjects)} subjects")

        print("Initializing database...")
        self.db = ProgressDB(db_path)
        self.db.init_db()
        print("  Database ready")

        # Load project subjects into vault data (injects active projects as subjects)
        print("Loading project subjects...")
        try:
            from data.vault_reader import load_projects_into_vault_data
            load_projects_into_vault_data(self.db, self.vault_data)
            print(f"  Active project subjects: {len(getattr(self.vault_data, '_project_subjects', {}))}")
        except Exception as e:
            print(f"  Warning: Could not load projects: {e}")

        # Seed the projects database with any missing topics from vault
        try:
            from data.projects import seed_missing_projects
            seed_missing_projects(self.db, self.vault_data)
        except Exception:
            pass

    def _build_layout(self):
        """Build the main app layout with sidebar and content area."""
        # Main container
        self.container = ctk.CTkFrame(self, fg_color=self.BG_DARK)
        self.container.pack(fill='both', expand=True)

        # Sidebar
        self._build_sidebar()

        # Content area
        self.content_frame = ctk.CTkFrame(self.container, fg_color=self.BG_DARK)
        self.content_frame.pack(fill='both', expand=True, side='right')

        # Persistent views are built lazily: only the dashboard exists at startup,
        # every other view is constructed the first time it is navigated to and
        # then kept for instant switching.
        args = (self.content_frame, self.db, self.vault_data)
        self._view_factories = {
            "quiz": lambda: QuizView(*args),
            "exam": lambda: ExamView(*args),
            "flashcards": lambda: FlashcardView(*args),
            "progress": lambda: ProgressView(*args),
            "lessons": lambda: LessonView(*args),
            "teach": self._make_teach_frame,
            "videos": self._make_videos_frame,
            "projects": self._make_projects_frame,
            "settings": self._make_settings_frame,
            "physics_weeks": self._make_physics_weeks_frame,
        }

        self._views["dashboard"] = DashboardView(*args)
        self._views["dashboard"].pack(fill='both', expand=True)
        self.nav_buttons["dashboard"].configure(fg_color=self.ACCENT,
                                                text_color=self.TEXT_PRIMARY)

    def _get_view(self, view_name):
        """Return (view, just_built) for a persistent view, building it on first use."""
        view = self._views.get(view_name)
        if view is not None:
            return view, False
        factory = self._view_factories.get(view_name)
        if factory is None:
            return None, False
        view = factory()
        self._views[view_name] = view
        return view, True

    def _build_sidebar(self):
        """Build sidebar navigation."""
        sidebar = ctk.CTkFrame(self.container, fg_color=self.BG_SIDEBAR, width=220)
        sidebar.pack(fill='y', side='left', padx=0)
        sidebar.pack_propagate(False)

        # Logo
        logo_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        logo_frame.pack(fill='x', pady=(15, 20), padx=10)

        ctk.CTkLabel(logo_frame, text="🎓 NexusLearn",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(anchor='w', padx=5)

        ctk.CTkLabel(logo_frame, text="Your Personal Teacher",
                     font=ctk.CTkFont(size=10),
                     text_color=self.TEXT_MUTED).pack(anchor='w', padx=5)

        # Navigation
        nav_items = [
            ("Dashboard", "\U0001f3e0", "dashboard"),
            ("Projects", "\U0001f4c1", "projects"),
            ("Teach", "\U0001f4d6", "teach"),
            ("Lessons", "\U0001f9e9", "lessons"),
            ("Videos", "\U0001f3ac", "videos"),
            ("Quiz", "\U0001f4dd", "quiz"),
            ("Exam", "\U0001f4cb", "exam"),
            ("Flashcards", "\U0001f0cf", "flashcards"),
            ("Progress", "\U0001f4ca", "progress"),
            ("Settings", "\u2699\uFE0F", "settings"),
        ]

        self.nav_buttons = {}
        for label, icon, view_name in nav_items:
            btn = ctk.CTkFrame(sidebar, fg_color="transparent")
            btn.pack(fill='x', padx=8, pady=2)

            btn_inner = ctk.CTkButton(
                btn,
                text=f"{icon}  {label}",
                font=ctk.CTkFont(size=13),
                fg_color="transparent",
                hover_color=self.BG_CARD,
                text_color=self.TEXT_SECONDARY,
                anchor='w',
                height=36,
                corner_radius=8,
                command=lambda v=view_name: self._show_view(v)
            )
            btn_inner.pack(fill='x', padx=2, pady=1)
            self.nav_buttons[view_name] = btn_inner

        # Bottom section
        ctk.CTkFrame(sidebar, fg_color=self.BORDER, height=1).pack(fill='x', padx=10, pady=10)

        # Student profile
        profile = ctk.CTkFrame(sidebar, fg_color="transparent")
        profile.pack(fill='x', padx=10, pady=5)

        ctk.CTkLabel(profile, text="👤 Sepehr Jelvegar",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(anchor='w', padx=5)
        ctk.CTkLabel(profile, text="UCF — Electrical Engineering",
                     font=ctk.CTkFont(size=10),
                     text_color=self.TEXT_MUTED).pack(anchor='w', padx=5)

    def _make_teach_frame(self):
        """Build and return the teach view frame (pre-built)."""
        teach_frame = ctk.CTkFrame(self.content_frame, fg_color=self.BG_DARK)

        # Header
        header = ctk.CTkFrame(teach_frame, fg_color=self.BG_CARD, corner_radius=0)
        header.pack(fill='x')

        ctk.CTkLabel(header, text="📖 Teach Mode",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=self.TEXT_PRIMARY, anchor='w').pack(
                         side='left', padx=15, pady=12)

        # Subject selector
        ctk.CTkLabel(header, text="Subject:", text_color=self.TEXT_SECONDARY).pack(
            side='right', padx=15)
        subject_var = ctk.StringVar(value="All Topics")
        subjects = ["All Topics"] + list(self.vault_data.subjects.keys())
        ctk.CTkComboBox(header, values=subjects, variable=subject_var,
                        width=200, fg_color=self.BG_DARK,
                        button_color=self.ACCENT, text_color=self.TEXT_PRIMARY,
                        dropdown_fg_color=self.BG_DARK).pack(side='right', padx=5)

        # Chat area
        chat_frame = ctk.CTkFrame(teach_frame, fg_color=self.BG_DARK)
        chat_frame.pack(fill='both', expand=True, padx=15, pady=10)

        # Welcome message
        welcome = ctk.CTkFrame(chat_frame, fg_color=self.BG_CARD, corner_radius=12)
        welcome.pack(fill='x', pady=10)

        ctk.CTkLabel(welcome, text="👋 Hello! I'm your personal teacher.",
                     font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=self.TEXT_PRIMARY).pack(pady=(10, 5))

        ctk.CTkLabel(welcome, text="What would you like to learn today?\n"
                                   "Select a subject above or type your question below.",
                     font=ctk.CTkFont(size=12),
                     text_color=self.TEXT_SECONDARY).pack(pady=5)

        # Quick topics
        topic_btn_frame = ctk.CTkFrame(welcome, fg_color="transparent")
        topic_btn_frame.pack(pady=10)

        topic_count = 0
        for subj_name, subj in self.vault_data.subjects.items():
            if topic_count >= 6:
                break
            for topic in subj.topics[:2]:
                ctk.CTkButton(
                    topic_btn_frame,
                    text=f"{topic.name}",
                    font=ctk.CTkFont(size=11),
                    fg_color=self.BG_DARK,
                    hover_color=self.ACCENT,
                    text_color=self.TEXT_SECONDARY,
                    corner_radius=8,
                    height=30,
                    width=120
                ).grid(row=topic_count // 2, column=topic_count % 2, padx=3, pady=2)
                topic_count += 1

        # Input area
        input_frame = ctk.CTkFrame(teach_frame, fg_color=self.BG_CARD, corner_radius=0)
        input_frame.pack(fill='x', side='bottom', padx=15, pady=10)

        ctk.CTkLabel(input_frame, text="Your question:",
                      font=ctk.CTkFont(size=12, weight="bold"),
                      text_color=self.TEXT_PRIMARY, anchor='w').pack(anchor='w', padx=5, pady=(5, 2))

        question_entry = ctk.CTkEntry(input_frame, height=50, font=ctk.CTkFont(size=13),
                                       placeholder_text="Type your question here...")
        question_entry.pack(fill='x', padx=5, pady=(0, 5))

        submit_btn = ctk.CTkButton(input_frame, text="🚀 Ask Teacher",
                      font=ctk.CTkFont(size=13, weight="bold"),
                      fg_color=self.ACCENT, hover_color=self.ACCENT_HOVER,
                      command=lambda: self._handle_teach(question_entry, subject_var))
        submit_btn.pack(padx=5, pady=2)

        return teach_frame

    def _make_videos_frame(self):
        """Build and return the videos view (built on first visit)."""
        from ui.videos import VideosView
        return VideosView(self.content_frame, self.db, self.vault_data)

    def _make_projects_frame(self):
        """Build and return the projects list view (built on first visit)."""
        from ui.projects import ProjectListView
        # Set up callbacks for project detail navigation
        projects_view = ProjectListView(self.content_frame, self.db, self.vault_data)
        projects_view._on_project_click = self._show_project_detail
        return projects_view

    def _make_settings_frame(self):
        from ui.settings import SettingsView
        return SettingsView(self.content_frame, self.db, self.vault_data)

    def _make_physics_weeks_frame(self):
        from ui.physics_weeks import PhysicsWeeksView
        return PhysicsWeeksView(self.content_frame, self.db, self.vault_data)

    def _show_project_detail(self, project):
        """Handle clicking on a project card — show its detail view."""
        self._show_view("project_detail", topic=project.id)

    def _show_view(self, view_name, topic=None, subject=None):
        """Switch views: build the target on first use, hide the rest, show it."""
        target, needs_refresh = self._resolve_view(view_name, topic, subject)
        if target is None:
            return          # unknown view: leave the current one on screen

        # Update sidebar highlight
        for name, btn in self.nav_buttons.items():
            btn.configure(fg_color=self.ACCENT if name == view_name else "transparent",
                          text_color=self.TEXT_PRIMARY if name == view_name else self.TEXT_SECONDARY)

        # Hide every other view; destroy transient detail views so they don't accumulate
        for widget in self.content_frame.winfo_children():
            if widget is target:
                continue
            if getattr(widget, '_is_subject_detail', False):
                try:
                    widget.destroy()
                except Exception:
                    pass
            else:
                widget.pack_forget()

        # A persistent view being revisited is refreshed so it shows current data.
        # Views that were just constructed already rendered current data, so
        # refreshing them again would only repeat the work.
        if needs_refresh and hasattr(target, "refresh"):
            target.refresh()

        if not target.winfo_manager():
            target.pack(fill='both', expand=True)
        self.current_view = view_name

        # Views can defer expensive first-time work until they are on screen
        if hasattr(target, "on_show"):
            target.on_show()

    def _resolve_view(self, view_name, topic=None, subject=None):
        """Return (target_view, needs_refresh) for a navigation request."""
        if view_name == "subject_detail":
            from ui.subject_detail import SubjectDetailView
            # Always a fresh instance — the previous one is destroyed by _show_view
            subj = str(subject or topic or "Unknown")
            return SubjectDetailView(self.content_frame, self.db, self.vault_data, subj), False

        if view_name == "probe":
            from ui.probe_view import ProbeView
            subj = str(subject or topic) if subject or topic else None
            probe = self._views.get("probe")
            if probe is None or getattr(probe, "_nexus_subject", None) != subj:
                if probe is not None:
                    probe.destroy()
                probe = ProbeView(self.content_frame, self.db, subject=subj)
                probe._nexus_subject = subj
                probe._start_probe()
                self._views["probe"] = probe
                return probe, False
            return probe, True

        if view_name == "project_detail":
            from data.projects import get_project_by_id, get_project_topics_by_id
            from ui.projects import ProjectDetail
            # Look up project by ID passed as topic parameter
            project = get_project_by_id(self.db, str(topic or ""))
            if project is None:
                view, built = self._get_view("projects")   # fall back to the list
                return view, not built
            topics = get_project_topics_by_id(self.db, project.id)

            def _open_study(mode, subj_name, topic_name):
                if mode in ("flashcards", "quiz", "exam"):
                    self._show_view(mode, topic=topic_name, subject=subj_name)

            return ProjectDetail(self.content_frame, self.db, self.vault_data,
                                 project, topics[0] if topics else None,
                                 on_back=lambda: self._show_view("projects"),
                                 on_open_study=_open_study), False

        target, built = self._get_view(view_name)
        if target is None:
            return None, False

        # Point subject-specific views at the requested topic
        if topic and subject:
            loader = {"quiz": "load_quiz_for", "flashcards": "load_flashcards_for",
                      "exam": "load_exam_for", "lessons": "load_lesson_for"}.get(view_name)
            if loader and hasattr(target, loader):
                getattr(target, loader)(topic, subject)
        return target, not built

    def _handle_teach(self, question, subject):
        """Handle teaching interaction."""
        if not question.strip():
            return

        # In production, this would connect to the AI teaching engine
        # For now, show a placeholder response
        tkinter.messagebox.showinfo(
            f"Teaching mode for:\nSubject: {subject}\n\nQuestion: {question}\n\n"
            "This will connect to the AI teacher engine.\n"
            "For now, try Quiz, Exam, or Flashcard mode!",
            "Teach Mode"
        )

    def on_close(self):
        """Clean shutdown."""
        if self.db:
            self.db.close()
        self.destroy()


def main():
    """Main entry point."""
    app = NexusLearn()

    # Configure close handler
    app.protocol("WM_DELETE_WINDOW", app.on_close)

    print("NexusLearn starting...")
    print("  Loading Obsidian vault...")
    print("  Starting UI...")

    app.mainloop()


if __name__ == "__main__":
    main()
