"""
Videos view — YouTube video library for each subject.
Each subject has a collection of educational YouTube videos organized by topic.
Video URLs are stored in data/videos_config.json.
"""
import customtkinter as ctk
import webbrowser
import os
import sys
import json
from typing import Any, Dict, List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from data.vault_reader import VaultReader

# Load video config
_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "videos_config.json"
)

def load_videos_config() -> dict:
    """Load video configuration from JSON file."""
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"subjects": {}}


class VideosView(ctk.CTkFrame):
    """YouTube video library view organized by subject."""

    ACCENT = "#7C3AED"
    ACCENT_HOVER = "#6D28D9"
    BG_DARK = "#0F172A"
    BG_CARD = "#1E293B"
    BG_SIDEBAR = "#0F172A"
    BG_HOVER = "#334155"
    TEXT_PRIMARY = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED = "#64748B"
    BORDER = "#1E293B"
    RED = "#EF4444"
    YOUTUBE_RED = "#FF0000"

    def __init__(self, parent, db: Any, vault_data: Any):
        super().__init__(parent, fg_color=self.BG_DARK)
        self.db = db
        self.vault_data = vault_data
        self.config = load_videos_config()
        self.current_subject = None
        self._build_layout()

    def _build_layout(self):
        """Build the videos view layout."""
        # Main container with two panels
        self.container = ctk.CTkFrame(self, fg_color=self.BG_DARK)
        self.container.pack(fill='both', expand=True)

        # Left panel: subject list
        self._build_subject_list()

        # Right panel: video content
        self._build_video_content()

    def _build_subject_list(self):
        """Build left sidebar with subject list."""
        sidebar = ctk.CTkFrame(
            self.container,
            fg_color=self.BG_SIDEBAR,
            width=240,
            corner_radius=0
        )
        sidebar.pack(fill='y', side='left', padx=0)
        sidebar.pack_propagate(False)

        # Title
        title_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        title_frame.pack(fill='x', pady=(15, 10), padx=10)

        ctk.CTkLabel(
            title_frame,
            text="🎬  Subject Videos",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=self.TEXT_PRIMARY
        ).pack(anchor='w')

        ctk.CTkLabel(
            title_frame,
            text="YouTube video library",
            font=ctk.CTkFont(size=10),
            text_color=self.TEXT_MUTED
        ).pack(anchor='w', padx=(0, 0), pady=(2, 0))

        # Back button
        back_btn = ctk.CTkButton(
            sidebar,
            text="← Back to Dashboard",
            font=ctk.CTkFont(size=11),
            fg_color="transparent",
            hover_color=self.BG_HOVER,
            text_color=self.TEXT_SECONDARY,
            anchor='w',
            height=32,
            corner_radius=8,
            command=self._go_back
        )
        back_btn.pack(fill='x', padx=10, pady=(5, 15))

        # Divider
        ctk.CTkFrame(sidebar, fg_color=self.BORDER, height=1).pack(fill='x', padx=10)

        # Subject list
        self.subject_buttons = {}
        subjects_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        subjects_frame.pack(fill='both', expand=True, padx=10, pady=5)

        subjects_frame_canvas = ctk.CTkScrollableFrame(
            subjects_frame,
            fg_color="transparent",
            height=500
        )
        subjects_frame_canvas.pack(fill='both', expand=True)

        for subject_name, subject in self.vault_data.subjects.items():
            code = subject_name.split('—')[0].strip() if '—' in subject_name else subject_name.split('|')[0].strip() if '|' in subject_name else subject_name[:15]

            btn = ctk.CTkButton(
                subjects_frame_canvas,
                text=code,
                font=ctk.CTkFont(size=12),
                fg_color="transparent",
                hover_color=self.BG_HOVER,
                text_color=self.TEXT_SECONDARY,
                anchor='w',
                height=32,
                corner_radius=8,
                command=lambda sn=subject_name: self._select_subject(sn)
            )
            btn.pack(fill='x', pady=2)
            self.subject_buttons[subject_name] = btn

    def _build_video_content(self):
        """Build right panel showing videos for selected subject."""
        self.video_panel = ctk.CTkFrame(
            self.container,
            fg_color=self.BG_DARK,
            corner_radius=0
        )
        self.video_panel.pack(fill='both', expand=True, side='right')

        # Default state: show all subjects overview
        self._show_subjects_overview()

    def _show_subjects_overview(self):
        """Show overview of all subjects with their video counts."""
        for widget in self.video_panel.winfo_children():
            widget.destroy()

        # Header
        header = ctk.CTkFrame(self.video_panel, fg_color="transparent")
        header.pack(fill='x', pady=(20, 10), padx=30)

        ctk.CTkLabel(
            header,
            text="📚 All Subjects",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color=self.TEXT_PRIMARY
        ).pack(anchor='w')

        ctk.CTkLabel(
            header,
            text="Click a subject to view its video library",
            font=ctk.CTkFont(size=12),
            text_color=self.TEXT_SECONDARY
        ).pack(anchor='w', pady=(2, 0))

        # Subject cards grid
        grid = ctk.CTkFrame(self.video_panel, fg_color="transparent")
        grid.pack(fill='both', expand=True, padx=30, pady=10)

        for idx, (subject_name, subject) in enumerate(self.vault_data.subjects.items()):
            # Calculate video count from config
            code = subject_name.split('—')[0].strip() if '—' in subject_name else subject_name.split('|')[0].strip() if '|' in subject_name else subject_name[:15]
            config_subject = self.config.get("subjects", {}).get(code, self.config.get("subjects", {}).get(subject_name, {}))
            video_count = len(config_subject.get("videos", []))

            card = ctk.CTkFrame(
                grid,
                fg_color=self.BG_CARD,
                corner_radius=12
            )
            card.grid(row=idx // 2, column=idx % 2, sticky='ew', padx=5, pady=5)
            grid.columnconfigure(0, weight=1)
            grid.columnconfigure(1, weight=1)

            # Card click
            card.bind("<Button-1>", lambda e, sn=subject_name: self._select_subject(sn))
            card.bind("<Enter>", lambda e: card.configure(fg_color=self.BG_HOVER))
            card.bind("<Leave>", lambda e: card.configure(fg_color=self.BG_CARD))

            # Code + name
            name = subject_name.replace('—', '').replace('|', '').strip()
            ctk.CTkLabel(
                card,
                text=f"{code}",
                font=ctk.CTkFont(size=16, weight="bold"),
                text_color=self.ACCENT
            ).pack(anchor='w', padx=15, pady=(12, 2))

            ctk.CTkLabel(
                card,
                text=name[:50] + ("..." if len(name) > 50 else ""),
                font=ctk.CTkFont(size=11),
                text_color=self.TEXT_SECONDARY
            ).pack(anchor='w', padx=15, pady=(0, 2))

            # Video count badge
            badge_color = self.ACCENT if video_count > 0 else self.TEXT_MUTED
            ctk.CTkLabel(
                card,
                text=f"🎬 {video_count} video{'s' if video_count != 1 else ''}",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=badge_color
            ).pack(anchor='w', padx=15, pady=(2, 12))

    def _select_subject(self, subject_name: str):
        """Show videos for a specific subject."""
        self.current_subject = subject_name

        # Update sidebar highlight
        for name, btn in self.subject_buttons.items():
            btn.configure(
                fg_color=self.ACCENT if name == subject_name else "transparent",
                text_color=self.TEXT_PRIMARY if name == subject_name else self.TEXT_SECONDARY
            )

        # Build video grid for this subject
        self._show_subject_videos(subject_name)

    def _show_subject_videos(self, subject_name: str):
        """Show videos for the selected subject."""
        for widget in self.video_panel.winfo_children():
            widget.destroy()

        # Header with back button
        header = ctk.CTkFrame(self.video_panel, fg_color="transparent")
        header.pack(fill='x', pady=(15, 10), padx=30)

        code = subject_name.split('—')[0].strip() if '—' in subject_name else subject_name.split('|')[0].strip() if '|' in subject_name else subject_name[:15]

        back_btn = ctk.CTkButton(
            header,
            text="← Back",
            font=ctk.CTkFont(size=11),
            fg_color="transparent",
            hover_color=self.BG_HOVER,
            text_color=self.TEXT_SECONDARY,
            command=lambda: self._show_subjects_overview()
        )
        back_btn.pack(side='left', padx=(0, 10))

        ctk.CTkLabel(
            header,
            text=f"🎬 {code} — Video Library",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=self.TEXT_PRIMARY
        ).pack(side='left')

        # Get videos from config
        config_subject = self.config.get("subjects", {}).get(code, self.config.get("subjects", {}).get(subject_name, {}))
        videos = config_subject.get("videos", [])

        if not videos:
            # No videos yet - show placeholder
            no_videos = ctk.CTkFrame(self.video_panel, fg_color="transparent")
            no_videos.pack(fill='both', expand=True, padx=30, pady=20)

            ctk.CTkLabel(
                no_videos,
                text="📹",
                font=ctk.CTkFont(size=48),
                text_color=self.TEXT_MUTED
            ).pack(pady=(40, 10))

            ctk.CTkLabel(
                no_videos,
                text=f"No videos added yet for {code}",
                font=ctk.CTkFont(size=16),
                text_color=self.TEXT_SECONDARY
            ).pack(pady=(0, 5))

            ctk.CTkLabel(
                no_videos,
                text="Video library will be populated soon",
                font=ctk.CTkFont(size=12),
                text_color=self.TEXT_MUTED
            ).pack()

            return

        # Video grid
        grid_frame = ctk.CTkFrame(self.video_panel, fg_color="transparent")
        grid_frame.pack(fill='both', expand=True, padx=30, pady=10)

        for idx, vid in enumerate(videos):
            col = idx % 3
            row = idx // 3
            grid_frame.columnconfigure(col, weight=1)

            card = ctk.CTkFrame(
                grid_frame,
                fg_color=self.BG_CARD,
                corner_radius=12
            )
            card.grid(row=row, column=col, sticky='nsew', padx=5, pady=5)
            grid_frame.rowconfigure(row, weight=1)

            # YouTube thumbnail
            thumb_url = f"https://img.youtube.com/vi/{vid.get('video_id', '')}/hqdefault.jpg"

            # Topic label
            topic_label = ctk.CTkLabel(
                card,
                text=f"📖 {vid.get('topic', 'General')}",
                font=ctk.CTkFont(size=10, weight="bold"),
                text_color=self.ACCENT
            )
            topic_label.pack(anchor='w', padx=12, pady=(10, 2))

            # Video title
            ctk.CTkLabel(
                card,
                text=vid.get('title', 'Untitled Video'),
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=self.TEXT_PRIMARY
            ).pack(anchor='w', padx=12, pady=(0, 5))

            # YouTube button
            yt_btn = ctk.CTkButton(
                card,
                text=f"▶  Watch on YouTube",
                font=ctk.CTkFont(size=11),
                fg_color=self.YOUTUBE_RED,
                hover_color="#CC0000",
                text_color="white",
                height=32,
                corner_radius=8,
                command=lambda url=f"https://www.youtube.com/watch?v={vid.get('video_id', '')}": webbrowser.open(url)
            )
            yt_btn.pack(anchor='w', padx=12, pady=(5, 10))

    def _go_back(self):
        """Return to dashboard."""
        toplevel = self.winfo_toplevel()
        parent = toplevel
        while parent and not hasattr(parent, '_show_view'):
            if hasattr(parent, 'master') and parent.master is not None:
                parent = parent.master
            else:
                break
        if parent and hasattr(parent, '_show_view'):
            parent._show_view("dashboard")
