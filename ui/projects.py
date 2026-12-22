"""
Projects feature — UI views.

Views:
  - ProjectListView: sidebar "Projects" card list (name, topics learned x/y, status)
  - NewProjectForm: dialog for creating a new project
  - ResearchProgress: threaded progress screen during research
  - ReviewScreen: review/edit topics before activation
  - ProjectDetail: lesson page for a single project topic
"""
from __future__ import annotations

import json
import threading
import tkinter as tk
import tkinter.messagebox
import logging

import customtkinter as ctk
from typing import Any, Callable, Optional

from data.projects import (
    Project, ProjectStatus, ProjectTopic, ProjectTopicKind,
    topological_sort, dedupe_topics,
)
from data.research import (
    validate_research_json, ProjectRequest, ManualProvider, FakeProvider,
)


# ── Shared styles ──────────────────────────────────────────────────────

# Colors are taken from the app's theme (NexusLearn.BG_DARK, etc.)
STATUS_COLORS = {
    "draft": "#94A3B8",
    "researching": "#F59E0B",
    "review": "#8B5CF6",
    "active": "#10B981",
    "archived": "#64748B",
}

KIND_ICONS = {
    "component": "🔩",
    "concept": "💡",
    "circuit_block": "⚡",
    "skill": "🛠️",
    "math": "🔢",
    "safety": "⚠️",
    "build": "🔨",
    "user": "📝",
}

MASTERY_COLORS = {
    "green": "#10B981",
    "yellow": "#F59E0B",
    "red": "#EF4444",
    "white": "#64748B",
}


# ── Project List View (for sidebar / main) ─────────────────────────────


class ProjectCard(ctk.CTkFrame):
    """A project card shown in the Projects list."""

    def __init__(self, parent, project: Project, total_topics: int,
                 accepted_topics: int, on_click=None, on_research=None,
                 on_activate=None, on_archive=None, **kwargs):
        super().__init__(parent, fg_color="#1E293B", corner_radius=12, **kwargs)
        self.project = project
        self.on_click = on_click

        # Header row
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill='x', padx=12, pady=(12, 4))

        # Name + status badge
        self.name_label = ctk.CTkLabel(
            header, text=project.name,
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#F1F5F9", anchor='w')
        self.name_label.pack(side='left', fill='x', expand=True, padx=(0, 8))

        status_color = STATUS_COLORS.get(project.status, "#64748B")
        self.badge = ctk.CTkLabel(
            header, text=f"  {project.status.upper()}",
            font=ctk.CTkFont(size=9, weight="bold"),
            text_color=status_color, anchor='e')
        self.badge.pack(side='right')

        # Description
        if project.description:
            desc = project.description[:100] + "..." if len(project.description) > 100 else project.description
            ctk.CTkLabel(header, text=desc, font=ctk.CTkFont(size=11),
                         text_color="#94A3B8", anchor='w').pack(anchor='w', padx=(0, 0))

        # Topics progress
        prog_frame = ctk.CTkFrame(self, fg_color="transparent")
        prog_frame.pack(fill='x', padx=12, pady=(4, 8))

        ctk.CTkLabel(prog_frame, text=f"{accepted_topics} of {total_topics} topics learned",
                      font=ctk.CTkFont(size=11), text_color="#94A3B8").pack(anchor='w')

        # Progress bar
        pct = (accepted_topics / total_topics * 100) if total_topics > 0 else 0
        self.prog_bar = ctk.CTkProgressBar(
            prog_frame, width=300, height=6, corner_radius=3,
            progress_color="#7C3AED", fg_color="#334155")
        self.prog_bar.set(pct / 100)
        self.prog_bar.pack(fill='x', pady=4)

        # Buttons row
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill='x', padx=12, pady=(0, 12))

        if project.status == "draft" or project.status == "review":
            btn = ctk.CTkButton(btn_frame, text="🔬 Research",
                                font=ctk.CTkFont(size=11), fg_color="#7C3AED",
                                hover_color="#6D28D9", text_color="white",
                                height=28, corner_radius=6,
                                command=on_research)
            btn.pack(side='left', padx=2)

        if project.status == "review":
            btn = ctk.CTkButton(btn_frame, text="✅ Activate",
                                font=ctk.CTkFont(size=11), fg_color="#10B981",
                                hover_color="#059669", text_color="white",
                                height=28, corner_radius=6,
                                command=on_activate)
            btn.pack(side='left', padx=2)

        btn = ctk.CTkButton(btn_frame, text="👁️ View",
                            font=ctk.CTkFont(size=11), fg_color="transparent",
                            hover_color="#334155", text_color="#94A3B8",
                            height=28, corner_radius=6,
                            command=on_click)
        btn.pack(side='left', padx=2)

        btn = ctk.CTkButton(btn_frame, text="📦 Archive",
                            font=ctk.CTkFont(size=11), fg_color="transparent",
                            hover_color="#334155", text_color="#64748B",
                            height=28, corner_radius=6,
                            command=on_archive)
        btn.pack(side='left', padx=2)


class ProjectListView(ctk.CTkFrame):
    """Projects list — used in sidebar or as main content."""

    def __init__(self, parent, db: Any, vault_data: Any, **kwargs):
        super().__init__(parent, fg_color="#0F172A", **kwargs)
        self.db = db
        self._projects_frame = None

        self._render()

    def _render(self):
        if self._projects_frame:
            self._projects_frame.destroy()

        self._projects_frame = ctk.CTkScrollableFrame(self, fg_color="#0F172A", label_text="Projects")
        self._projects_frame.pack(fill='both', expand=True, padx=15, pady=10)

        # New Project button
        new_btn = ctk.CTkButton(self._projects_frame, text="+ New Project",
                                font=ctk.CTkFont(size=13, weight="bold"),
                                fg_color="#7C3AED", hover_color="#6D28D9",
                                text_color="white", height=36, corner_radius=8,
                                command=self._show_new_project)
        new_btn.pack(fill='x', pady=(0, 10))

        projects = self.db.list_projects()

        if not projects:
            ctk.CTkLabel(self._projects_frame,
                         text="No projects yet. Create your first one above!",
                         font=ctk.CTkFont(size=12), text_color="#64748B").pack(pady=20)
            return

        for proj in projects:
            total, accepted = self.db.get_active_project_topic_count(proj.id)
            card = ProjectCard(
                self._projects_frame, proj, total, accepted,
                on_click=lambda p=proj: self._open_project(p),
                on_research=lambda p=proj: self._start_research(p),
                on_activate=lambda p=proj: self._activate_project(p),
                on_archive=lambda p=proj: self._archive_project(p),
            )
            card.pack(fill='x', pady=4)

    def refresh(self):
        """Refresh the list."""
        self._render()

    def _show_new_project(self):
        dialog = NewProjectForm(self, self.db, on_created=self._render)
        dialog.lift()
        dialog.focus_force()

    def _open_project(self, project: Project):
        """Open project detail view — callback to parent."""
        if hasattr(self, '_on_project_click'):
            self._on_project_click(project)

    def _start_research(self, project: Project):
        """Start the research process for a project."""
        if hasattr(self, '_on_start_research'):
            self._on_start_research(project)

    def _activate_project(self, project: Project):
        """Activate a project (move from review to active)."""
        project.status = ProjectStatus.ACTIVE.value
        self.db.update_project(project)
        self._render()
        tkinter.messagebox.showinfo("Project Activated",
                                    f"\"{project.name}\" is now active on the Dashboard!")

    def _archive_project(self, project: Project):
        reply = tkinter.messagebox.askyesno("Archive Project",
                                            f"Archive \"{project.name}\"? History will be preserved.")
        if reply:
            self.db.archive_project(project.id)
            self._render()


# ── New Project Form Dialog ────────────────────────────────────────────


class NewProjectForm(ctk.CTkToplevel):
    """Dialog for creating a new project."""

    def __init__(self, parent, db: Any, on_created: Callable, **kwargs):
        super().__init__(parent)
        self.db = db
        self.on_created = on_created
        self.project = None

        self.title("New Project")
        self.geometry("500x520")
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()

        # Center on parent
        try:
            px = parent.winfo_rootx() + (parent.winfo_width() - 500) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - 520) // 2
            self.geometry(f"+{px}+{py}")
        except Exception:
            logging.exception("Failed to center NewProjectForm")

        self._build()

    def _build(self):
        # Title
        ctk.CTkLabel(self, text="Create New Project",
                      font=ctk.CTkFont(size=18, weight="bold"),
                      text_color="#F1F5F9").pack(pady=(15, 5))

        ctk.CTkLabel(self, text="Enter a project name and description. "
                                "The app will research what you need to learn.",
                      font=ctk.CTkFont(size=11), text_color="#94A3B8").pack(pady=(0, 15))

        # Form
        form = ctk.CTkFrame(self, fg_color="transparent")
        form.pack(fill='x', padx=20)

        # Name
        ctk.CTkLabel(form, text="Project Name *", font=ctk.CTkFont(size=12, weight="bold"),
                      text_color="#F1F5F9").pack(anchor='w', pady=(5, 2))
        self.name_entry = ctk.CTkEntry(form, height=36, placeholder_text="e.g. AM Radio Receiver on a Breadboard")
        self.name_entry.pack(fill='x', pady=(0, 5))

        # Description
        ctk.CTkLabel(form, text="Description", font=ctk.CTkFont(size=12, weight="bold"),
                      text_color="#F1F5F9").pack(anchor='w', pady=(5, 2))
        self.desc_entry = ctk.CTkEntry(form, height=36, placeholder_text="Brief description of the project")
        self.desc_entry.pack(fill='x', pady=(0, 5))

        # Skill level
        ctk.CTkLabel(form, text="Skill Level", font=ctk.CTkFont(size=12, weight="bold"),
                      text_color="#F1F5F9").pack(anchor='w', pady=(5, 2))
        self.level_var = ctk.StringVar(value="Beginner")
        ctk.CTkComboBox(form, values=["Beginner", "Intermediate", "Advanced"],
                        variable=self.level_var, width=200).pack(fill='x', pady=(0, 5))

        # Notes
        ctk.CTkLabel(form, text="Notes / Constraints", font=ctk.CTkFont(size=12, weight="bold"),
                      text_color="#F1F5F9").pack(anchor='w', pady=(5, 2))
        self.notes_entry = ctk.CTkTextbox(form, height=60, corner_radius=6)
        self.notes_entry.pack(fill='x', pady=(0, 5))

        # Must teach
        ctk.CTkLabel(form, text="Must Teach (one per line)",
                      font=ctk.CTkFont(size=12, weight="bold"), text_color="#F1F5F9").pack(anchor='w', pady=(5, 2))
        self.must_entry = ctk.CTkTextbox(form, height=50, corner_radius=6,
                                          placeholder_text="e.g. Op-amps, Capacitors, Resistors")
        self.must_entry.pack(fill='x', pady=(0, 5))

        # Research these
        ctk.CTkLabel(form, text="Research These (one per line)",
                      font=ctk.CTkFont(size=12, weight="bold"), text_color="#F1F5F9").pack(anchor='w', pady=(5, 2))
        self.research_entry = ctk.CTkTextbox(form, height=40, corner_radius=6,
                                              placeholder_text="e.g. AM modulation, Crystal detectors")
        self.research_entry.pack(fill='x', pady=(0, 5))

        # Provider note
        ctk.CTkLabel(form, text="🔑 Provider: Manual (free) — paste JSON from any AI chat",
                      font=ctk.CTkFont(size=10), text_color="#64748B").pack(pady=5)

        # Buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill='x', padx=20, pady=15)

        ctk.CTkButton(btn_frame, text="Create Draft",
                       font=ctk.CTkFont(size=13, weight="bold"),
                       fg_color="#7C3AED", hover_color="#6D28D9",
                       text_color="white", height=36, corner_radius=8,
                       command=self._create).pack(side='left', fill='x', expand=True, padx=(0, 5))

        ctk.CTkButton(btn_frame, text="Cancel",
                       font=ctk.CTkFont(size=13),
                       fg_color="transparent", hover_color="#334155",
                       text_color="#94A3B8", height=36, corner_radius=8,
                       command=self.destroy).pack(side='left', fill='x', expand=True)

    def _create(self):
        name = self.name_entry.get().strip()
        if not name:
            tkinter.messagebox.showwarning("Missing Name", "Please enter a project name.")
            return

        # Check for duplicate
        existing = self.db.get_project_by_name(name)
        if existing:
            tkinter.messagebox.showwarning("Duplicate", f"Project \"{name}\" already exists.")
            return

        # Parse multi-line fields
        teach_list = [l.strip() for l in self.must_entry.get("1.0", "end-1c").strip().split('\n') if l.strip()]
        research_list = [l.strip() for l in self.research_entry.get("1.0", "end-1c").strip().split('\n') if l.strip()]

        # created_at / updated_at are set by ProgressDB.create_project
        project = Project(
            name=name,
            description=self.desc_entry.get().strip(),
            level=self.level_var.get(),
            status=ProjectStatus.DRAFT.value,
            teach_list=teach_list,
            research_list=research_list,
            notes=self.notes_entry.get("1.0", "end-1c").strip(),
            provider="manual",
        )

        try:
            project_id = self.db.create_project(project)
            project.id = project_id
            self.project = project
            self.destroy()
            self.on_created()
        except Exception as e:
            tkinter.messagebox.showerror("Error", f"Failed to create project:\n{e}")


# ── Research Progress Dialog ───────────────────────────────────────────


class ResearchProgress(ctk.CTkToplevel):
    """Modal showing research progress in a background thread."""

    def __init__(self, parent, project: Project, db: Any, on_complete: Callable,
                 on_failure: Callable, provider_name: str = "manual", **kwargs):
        super().__init__(parent)
        self.project = project
        self.db = db
        self.on_complete = on_complete
        self.on_failure = on_failure
        self.provider_name = provider_name
        self.cancel_event = threading.Event()
        self._topics = None
        self._raw_json = None
        self._errors = []
        self._finished = False

        self.title(f"Researching: {project.name}")
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        try:
            px = parent.winfo_rootx() + (parent.winfo_width() - 450) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - 200) // 2
            self.geometry(f"+{px}+{py}")
        except Exception:
            logging.exception("Failed to center ResearchProgress dialog")

        self._build()
        self._start_research()

    def _build(self):
        ctk.CTkLabel(self, text="🔬 Researching Your Project...",
                      font=ctk.CTkFont(size=16, weight="bold"),
                      text_color="#F1F5F9").pack(pady=(20, 5))

        ctk.CTkLabel(self, text=f"Working on: {self.project.name}",
                      font=ctk.CTkFont(size=12), text_color="#94A3B8").pack()

        # Progress
        self.progress_label = ctk.CTkLabel(self, text="Starting...",
                                            font=ctk.CTkFont(size=11), text_color="#7C3AED")
        self.progress_label.pack(pady=(15, 5))

        self.bar = ctk.CTkProgressBar(self, width=380, height=8, corner_radius=4,
                                       progress_color="#7C3AED", fg_color="#334155")
        self.bar.pack(pady=5)
        self.bar.set(0)

        # Cancel button
        ctk.CTkButton(self, text="Cancel",
                       font=ctk.CTkFont(size=12),
                       fg_color="#EF4444", hover_color="#DC2626",
                       text_color="white", height=32, corner_radius=6,
                       command=self._on_close).pack(pady=10)

    def _start_research(self):
        """Start research in a background thread."""
        from datetime import datetime

        # Update project status
        self.project.status = ProjectStatus.RESEARCHING.value
        self.project.provider = self.provider_name
        self.db.update_project(self.project)

        # Select provider
        if self.provider_name == "fake":
            provider = FakeProvider()
        elif self.provider_name == "api":
            from data.research import ApiProvider
            provider = ApiProvider(db=self.db)
        else:
            provider = ManualProvider()

            self._post(lambda: self._update_progress(msg, pct))

        def on_cancelled():
            self.after(0, lambda: self._on_research_done(None, True))

        # Cancellation is cooperative: Cancel / window-close sets self.cancel_event
        # (passed to provider.research) and finishes the dialog immediately via
        # _on_close(). The old check_cancel thread busy-looped.


        threading.Thread(target=check_cancel, daemon=True).start()


        # Snapshot everything the worker needs on the main thread. The worker
        # must not read self.project or mutate dialog state.
        request = ProjectRequest(
            name=self.project.name,
            description=self.project.description,
            level=self.project.level,
            teach_list=list(self.project.teach_list or []),
            research_list=list(self.project.research_list or []),
            notes=self.project.notes,
        )
        cancel_event = self.cancel_event

        def research_thread():
            try:
                result = provider.research(request, on_progress, cancel_event)

                if cancel_event.is_set():
                    self._post(lambda: self._on_research_done(None, True))
                    return

                self._post(lambda: self._on_research_done(result, False))
            except Exception as e:
                # `e` is unbound once the except block exits, so a bare
                # `lambda: ...str(e)...` raised NameError when Tk ran it.
                err = str(e)
                tb = __import('traceback').format_exc()
                self._post(lambda err=err, tb=tb: self._on_research_error(err, tb))

    def _post(self, callback):
        """Schedule callback on the Tk main loop. No-op once finished/destroyed."""
        if self._finished:
            return
        try:
            self.after(0, callback)
        except Exception:
            logging.debug("ResearchProgress: dropped callback after destroy", exc_info=True)

    def _update_progress(self, msg: str, pct: float):
        if self._finished:
            return
        try:
            if not self.winfo_exists():
                return
            self.progress_label.configure(text=msg)
            self.bar.set(pct)
        except Exception:
            logging.debug("ResearchProgress: progress update after destroy", exc_info=True)

    def _close(self):
        """Release the modal grab and destroy the dialog (idempotent)."""
        try:
            self.grab_release()
        except Exception:
            logging.debug("ResearchProgress: grab_release failed", exc_info=True)
        try:
            self.destroy()
        except Exception:
            logging.debug("ResearchProgress: destroy failed", exc_info=True)

    def _on_close(self):
        """Cancel button / window close: signal the worker and finish now."""
        self.cancel_event.set()
        self._on_research_done(None, True)

    def _on_research_done(self, result, cancelled: bool):
        """Runs on the Tk main thread. Finish exactly once."""
        if self._finished:
            return
        self._finished = True

        # Capture everything before the dialog is destroyed.
        project = self.project
        db = self.db
        on_complete = self.on_complete
        on_failure = self.on_failure

        if cancelled or result is None:
            try:
                project.status = ProjectStatus.DRAFT.value
                db.update_project(project)
            except Exception:
                logging.exception("Failed to reset project status after cancel")
            self._close()
            on_failure("Research cancelled.")
            return

        topics = result.topics or []
        errors = result.validation_errors or []
        raw = result.raw_json or json.dumps({
            "project_summary": result.summary,
            "assumptions": result.assumptions,
            "topics": self._to_json(topics),
        })
        self._topics = topics
        self._raw_json = raw
        self._errors = errors

        try:
            project.raw_research = raw
            project.status = ProjectStatus.REVIEW.value
            project.researched_at = __import('datetime').datetime.now().strftime('%Y-%m-%d %H:%M')
            db.update_project(project)
        except Exception as e:
            logging.exception("Failed to save research result")
            self._close()
            on_failure(f"Research finished but saving failed:\n{e}")
            return

        self._close()
        on_complete(topics, raw, errors)

    def _on_research_error(self, error: str, tb: str):
        """Runs on the Tk main thread. Ignore if already cancelled/closed."""
        if self._finished:
            return
        self._finished = True

        project = self.project
        db = self.db
        on_failure = self.on_failure
        try:
            project.status = ProjectStatus.DRAFT.value
            db.update_project(project)
        except Exception:
            logging.exception("Failed to reset project status after research error")
        self._close()
        on_failure(f"Research failed:\n{error}\n\n{tb}")
    def _to_json(topics: list) -> list:
        result = []
        for t in topics:
            result.append({
                "name": t.name,
                "kind": t.kind,
                "order": t.order_index,
                "prerequisites": t.prerequisites,
                "summary": t.summary,
                "role_in_project": t.role_in_project,
                "key_points": t.key_points,
                "glossary": t.glossary,
                "flashcards": t.flashcards,
                "mcq": t.mcqs,
                "short_answer": t.short_answers,
                "sources": t.sources,
                "confidence": t.confidence,
            })
        return result


# ── Review Screen ──────────────────────────────────────────────────────


class ReviewScreen(ctk.CTkToplevel):
    """Review and edit topics before activating a project."""

    def __init__(self, parent, project: Project, db: Any, on_confirmed: Callable, **kwargs):
        super().__init__(parent)
        self.project = project
        self.db = db
        self.on_confirmed = on_confirmed
        self.topics: list[ProjectTopic] = []

        self.title(f"Review: {project.name}")
        self.geometry("800x600")
        self.resizable(True, True)
        self.transient(parent)
        self.grab_set()

        try:
            px = parent.winfo_rootx() + (parent.winfo_width() - 800) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - 600) // 2
            self.geometry(f"+{px}+{py}")
        except Exception:
            logging.exception("Failed to center ReviewScreen")

        # Parse the research JSON
        raw = project.raw_research or "{}"
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {"topics": []}

        topics_data = data.get("topics", [])
        for idx, td in enumerate(topics_data):
            td['_idx'] = idx
            topic, errs = __import__('data.projects', fromlist=['validate_topic']).validate_topic(td)
            self.topics.append(topic)

        # Sort by prerequisites
        self.topics = topological_sort(dedupe_topics(self.topics))

        self._build()

    def _build(self):
        # Header
        header = ctk.CTkFrame(self, fg_color="#1E293B", corner_radius=0)
        header.pack(fill='x')

        ctk.CTkLabel(header, text="📋 Review Topics",
                      font=ctk.CTkFont(size=16, weight="bold"),
                      text_color="#F1F5F9", anchor='w').pack(side='left', padx=15, pady=12)

        ctk.CTkLabel(header, text=f"{len(self.topics)} topics found",
                      font=ctk.CTkFont(size=11), text_color="#94A3B8").pack(side='right', padx=15)

        # Scrollable list of topics
        list_frame = ctk.CTkScrollableFrame(self, fg_color="#0F172A")
        list_frame.pack(fill='both', expand=True, padx=15, pady=10)

        self.topic_cards = []
        for i, topic in enumerate(self.topics):
            card = ReviewTopicCard(list_frame, topic, index=i, total=len(self.topics))
            card.pack(fill='x', pady=4)
            self.topic_cards.append(card)

        # Action buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill='x', padx=15, pady=10)

        ctk.CTkButton(btn_frame, text="✅ Confirm & Save",
                       font=ctk.CTkFont(size=13, weight="bold"),
                       fg_color="#7C3AED", hover_color="#6D28D9",
                       text_color="white", height=36, corner_radius=8,
                       command=self._confirm).pack(side='right', padx=2)

        ctk.CTkButton(btn_frame, text="Back",
                       font=ctk.CTkFont(size=12),
                       fg_color="transparent", hover_color="#334155",
                       text_color="#94A3B8", height=36, corner_radius=8,
                       command=self.destroy).pack(side='right', padx=2)

    def _confirm(self):
        """Save the reviewed topics and items to the database."""
        import threading

        # Gather edited data from cards
        topics = []
        for card in self.topic_cards:
            t = card.get_edited_topic()
            topics.append(t)

        # Sort by prerequisites
        topics = topological_sort(dedupe_topics(topics))


        # Capture everything the worker needs: this dialog is destroyed before
        # the worker runs, so it must not touch self afterwards.
        project = self.project
        db = self.db
        on_confirmed = self.on_confirmed
        root = self.master if self.master is not None else self._root()

        def save_thread():
            try:
                project_id = project.id
                with db._db() as conn:
                    conn.execute("DELETE FROM project_topics WHERE project_id = ?", (project_id,))
                    conn.execute("DELETE FROM project_items WHERE project_id = ?", (project_id,))
                for t in topics:
                    tid = db.add_project_topic(project_id, t)
                    db.add_project_items(project_id, tid, t.flashcards, "flashcard")
                    db.add_project_items(project_id, tid, t.mcqs, "mcq")
                    db.add_project_items(project_id, tid, t.short_answers, "short_answer")
                project.status = ProjectStatus.ACTIVE.value
                db.update_project(project)
            except Exception as e:
                logging.exception("Failed to save reviewed project topics")
                err = str(e)
                try:
                    root.after(0, lambda err=err: tkinter.messagebox.showerror("Error", f"Failed to save:\n{err}"))
                except Exception:
                    logging.exception("Could not report save failure to UI")
                return

            if on_confirmed is not None:
                try:
                    root.after(0, lambda: on_confirmed(topics))
                except Exception:
                    logging.exception("Could not schedule on_confirmed callback")

        try:
            self.grab_release()
        except Exception:
            logging.debug("ReviewScreen: grab_release failed", exc_info=True)
        self.destroy()
        threading.Thread(target=save_thread, daemon=True).start()


class ReviewTopicCard(ctk.CTkFrame):
    """One topic card in the review screen."""

    def __init__(self, parent, topic: ProjectTopic, index: int, total: int, **kwargs):
        super().__init__(parent, fg_color="#1E293B", corner_radius=8, **kwargs)
        self.topic = topic
        self.name_var = ctk.StringVar(value=topic.name)
        self.summary_var = ctk.StringVar(value=topic.summary)

        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill='x', padx=10, pady=(8, 2))

        # Number + kind icon
        icon = KIND_ICONS.get(topic.kind, "📝")
        ctk.CTkLabel(hdr, text=f"{icon} {index + 1}.",
                      font=ctk.CTkFont(size=12, weight="bold"),
                      text_color="#7C3AED").pack(side='left')

        # Editable name
        self.name_entry = ctk.CTkEntry(hdr, height=24, textvariable=self.name_var, width=200)
        self.name_entry.pack(side='left', padx=4)

        # Confidence badge
        conf_color = {"high": "#10B981", "medium": "#F59E0B", "low": "#EF4444"}.get(topic.confidence, "#64748B")
        ctk.CTkLabel(hdr, text=f"  {topic.confidence}",
                      font=ctk.CTkFont(size=9, weight="bold"),
                      text_color=conf_color).pack(side='right')

        # State toggle (checkbox)
        self.accepted_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(hdr, text="Accept", variable=self.accepted_var,
                         font=ctk.CTkFont(size=10)).pack(side='right', padx=4)

        # Summary
        summary_frame = ctk.CTkFrame(self, fg_color="transparent")
        summary_frame.pack(fill='x', padx=10, pady=2)
        self.summary_text = ctk.CTkTextbox(summary_frame, height=50, font=ctk.CTkFont(size=11),
                                            text_color="#F1F5F9", fg_color="#0F172A",
                                            corner_radius=4)
        self.summary_text.pack(fill='x')
        self.summary_text.insert("1.0", topic.summary)

        # Key points
        if topic.key_points:
            points_str = "\n".join(f"  • {p}" for p in topic.key_points[:3])
            ctk.CTkLabel(self, text=points_str[:200], font=ctk.CTkFont(size=10),
                         text_color="#94A3B8").pack(padx=10, pady=2)

    def get_edited_topic(self) -> ProjectTopic:
        """Return the topic with any user edits applied."""
        t = ProjectTopic(
            name=self.name_var.get() or self.topic.name,
            kind=self.topic.kind,
            order_index=self.topic.order_index,
            summary=self.summary_var.get() or self.summary_text.get("1.0", "end-1c").strip(),
            role_in_project=self.topic.role_in_project,
            key_points=self.topic.key_points,
            glossary=self.topic.glossary,
            prerequisites=self.topic.prerequisites,
            sources=self.topic.sources,
            confidence=self.topic.confidence,
            origin=self.topic.origin,
            state="pending",  # All topics start pending (not yet studied)
            user_edited=True,
            flashcards=self.topic.flashcards,
            mcqs=self.topic.mcqs,
            short_answers=self.topic.short_answers,
        )
        return t


# ── Project Detail (Lesson Page) ──────────────────────────────────────


class ProjectDetail(ctk.CTkFrame):
    """Detail view for a single project topic. Shows lesson + practice buttons."""

    def __init__(self, parent, db: Any, vault_data: Any, project: Project,
                 topic: ProjectTopic | None, on_back: Callable, on_open_study: Callable | None = None,
                 **kwargs):
        super().__init__(parent, fg_color="#0F172A", **kwargs)
        self._is_subject_detail = True
        self.db = db
        self.vault_data = vault_data
        self.project = project
        self.on_back = on_back
        self._on_open_study = on_open_study

        # Guard: if no topic, create a minimal one so _build doesn't crash
        if topic is None:
            self.topic = ProjectTopic(
                name="No topic selected",
                kind="concept",
                order_index=0,
                summary="Select a topic from the project list to view details.",
                key_points="",
                glossary="",
                sources=[],
                confidence="low",
                origin="manual",
                flashcards=[],
                mcqs=[],
                short_answers=[],
            )
        else:
            self.topic = topic

        self._build()

    def _build(self):
        # Top bar
        top = ctk.CTkFrame(self, fg_color="#1E293B", corner_radius=0)
        top.pack(fill='x')

        ctk.CTkButton(top, text="← Back", font=ctk.CTkFont(size=12),
                       fg_color="transparent", hover_color="#334155",
                       text_color="#94A3B8", height=32, corner_radius=6,
                       command=self.on_back).pack(side='left', padx=10, pady=8)

        icon = KIND_ICONS.get(self.topic.kind, "📝")
        ctk.CTkLabel(top, text=f"{icon}  {self.topic.name}",
                      font=ctk.CTkFont(size=16, weight="bold"),
                      text_color="#F1F5F9").pack(side='left', padx=10)

        # Badge row
        badge_frame = ctk.CTkFrame(self, fg_color="transparent")
        badge_frame.pack(fill='x', padx=20, pady=(5, 10))

        status_color = STATUS_COLORS.get(self.project.status, "#64748B")
        ctk.CTkLabel(badge_frame, text=f"📦 {self.project.name}",
                      font=ctk.CTkFont(size=11), text_color=status_color).pack(side='left', padx=3)

        ctk.CTkLabel(badge_frame, text=f"  {self.topic.kind.upper()}",
                      font=ctk.CTkFont(size=10, weight="bold"), text_color="#7C3AED").pack(side='left', padx=3)

        ctk.CTkLabel(badge_frame, text=f"  Confidence: {self.topic.confidence}",
                      font=ctk.CTkFont(size=10), text_color="#94A3B8").pack(side='left', padx=3)

        # Content scrollable
        scroll = ctk.CTkScrollableFrame(self, fg_color="#0F172A")
        scroll.pack(fill='both', expand=True, padx=20, pady=5)

        # Summary
        if self.topic.summary:
            self._add_section(scroll, "📖 Summary", self.topic.summary)

        # Role in project
        if self.topic.role_in_project:
            self._add_section(scroll, "🎯 Role in This Project", self.topic.role_in_project)

        # Key points
        if self.topic.key_points:
            points = "\n".join(f"  • {p}" for p in self.topic.key_points)
            self._add_section(scroll, "🔑 Key Points", points)

        # Glossary
        if self.topic.glossary:
            glos_lines = "\n".join(f"  • **{g['term']}**: {g['definition']}" for g in self.topic.glossary[:5])
            self._add_section(scroll, "📚 Glossary", glos_lines)

        # Sources
        if self.topic.sources:
            src_lines = "\n".join(f"  • {s['title']}: {s['url']}" for s in self.topic.sources[:3])
            self._add_section(scroll, "🔗 Sources", src_lines)

        # AI disclaimer
        ctk.CTkLabel(scroll, text="⚠️ AI-generated from research. Verify before relying on it.",
                      font=ctk.CTkFont(size=10, slant="italic"), text_color="#EF4444").pack(pady=10)

        # Practice buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill='x', padx=20, pady=10)

        flashcard_count = len(self.topic.flashcards)
        mcq_count = len(self.topic.mcqs)
        sa_count = len(self.topic.short_answers)

        ctk.CTkButton(btn_frame, text=f"🃏 Flashcards ({flashcard_count})",
                       font=ctk.CTkFont(size=12), fg_color="#7C3AED",
                       hover_color="#6D28D9", text_color="white", height=32,
                       corner_radius=8,
                       command=lambda: self._open_study("flashcards")).pack(side='left', padx=3)

        ctk.CTkButton(btn_frame, text=f"📝 Quiz ({mcq_count})",
                       font=ctk.CTkFont(size=12), fg_color="#7C3AED",
                       hover_color="#6D28D9", text_color="white", height=32,
                       corner_radius=8,
                       command=lambda: self._open_study("quiz")).pack(side='left', padx=3)

        ctk.CTkButton(btn_frame, text="📋 Exam",
                       font=ctk.CTkFont(size=12), fg_color="#7C3AED",
                       hover_color="#6D28D9", text_color="white", height=32,
                       corner_radius=8,
                       command=lambda: self._open_study("exam")).pack(side='left', padx=3)

    def _add_section(self, parent, title: str, content: str):
        frame = ctk.CTkFrame(parent, fg_color="#1E293B", corner_radius=8)
        frame.pack(fill='x', pady=4)

        ctk.CTkLabel(frame, text=title, font=ctk.CTkFont(size=13, weight="bold"),
                      text_color="#F1F5F9", anchor='w').pack(fill='x', padx=12, pady=(10, 2))

        ctk.CTkLabel(frame, text=content, font=ctk.CTkFont(size=11),
                      text_color="#94A3B8", anchor='w', wraplength=700).pack(fill='x', padx=12, pady=(0, 10))

    def _open_study(self, mode: str):
        """Open a study view for this project topic."""
        # Create a virtual subject for this project
        from data.vault_reader import SubjectInfo, TopicInfo, MasteryData, MasteryLevel

        subj_name = self.project.name
        if self._on_open_study is not None:
            self._on_open_study(mode, subj_name, self.topic.name)
