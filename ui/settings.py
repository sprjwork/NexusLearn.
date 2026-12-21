"""Settings view — configurable app preferences persisted in DB."""
import customtkinter as ctk
from tkinter import messagebox


class SettingsView(ctk.CTkFrame):
    """Application settings page with save/restore from database."""

    BG = "#0E1117"
    SURFACE = "#161B27"

    SETTING_GROUPS = [
        ("Vault Path", "vault_path", "str"),
        ("Learning Style", "learning_style", "str"),
        ("Difficulty Level", "difficulty_level", "str"),
        ("AI Provider", "ai_provider", "str"),
        ("AI Model", "ai_model", "str"),
        ("Temperature", "ai_temperature", "float"),
        ("Max Tokens", "ai_max_tokens", "int"),
        ("Tutor Weight", "tutor_weight", "float"),
        ("Evidence Weight", "evidence_weight", "float"),
        ("Enable AI Prober", "enable_prober", "bool"),
    ]

    DEFAULTS = {
        "vault_path": "",
        "learning_style": "mixed",
        "difficulty_level": "intermediate",
        "ai_provider": "claude",
        "ai_model": "claude-sonnet-4-20250514",
        "ai_temperature": 0.7,
        "ai_max_tokens": 2000,
        "tutor_weight": 0.75,
        "evidence_weight": 1.0,
        "enable_prober": True,
    }

    def __init__(self, parent, db, vault_data=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db
        self.vault_data = vault_data
        self._build_ui()
        self.load_settings()

    # -- UI layout -----------------------------------------------------------

    def _build_ui(self):
        self.configure(fg_color=self._get_bg_color())

        # Title
        title = ctk.CTkLabel(
            self, text="Settings", font=("Segoe UI", 20, "bold"))
        title.pack(pady=(16, 8), anchor="w")

        # Scrollable settings area
        scroll_frame = ctk.CTkScrollableFrame(
            self, width=540, height=480)
        scroll_frame.pack(padx=16, pady=(0, 16), fill="x")

        self._fields = {}  # key -> (entry, label)

        for group_name, key, _ in self.SETTING_GROUPS:
            self._add_group(scroll_frame, group_name, key)

        # Save button
        save_btn = ctk.CTkButton(
            self,
            text="Save Settings",
            command=self.save_settings,
            width=200,
            fg_color="#2d6a4f",
            hover_color="#1b4332",
        )
        save_btn.pack(pady=(8, 16))

    def _add_group(self, parent, group_name, key):
        """Add a single setting row inside a group."""
        var_type = next(
            t for g, k, t in self.SETTING_GROUPS if k == key)

        # Group label
        ctk.CTkLabel(
            parent,
            text=group_name,
            font=("Segoe UI", 13, "bold"),
            text_color=self._get_fg_color(),
        ).pack(anchor="w", pady=(12, 4), padx=4)

        default = self.DEFAULTS.get(key, "")

        if var_type == "bool":
            var = ctk.BooleanVar(value=bool(default))
            chk = ctk.CTkCheckBox(parent, text=f"{group_name}", variable=var)
            chk.pack(anchor="w", padx=8)
            self._fields[key] = (chk, None)
        elif var_type == "str":
            cb_values = {
                "learning_style": ["mixed", "visual", "auditory", "reading"],
                "difficulty_level": ["beginner", "intermediate", "advanced"],
                "ai_provider": ["claude", "openai", "ollama"],
            }
            if key in cb_values:
                var = ctk.StringVar(value=str(default))
                cb = ctk.CTkComboBox(
                    parent,
                    values=cb_values[key],
                    variable=var,
                    width=300,
                )
                cb.pack(anchor="w", padx=8, pady=2)
                self._fields[key] = (cb, None)
            else:
                entry = ctk.CTkEntry(
                    parent, placeholder_text=str(default), width=300)
                entry.pack(anchor="w", padx=8, pady=2)
                val = self.db.get_setting(key, str(default))
                entry.insert(0, val)
                self._fields[key] = (entry, None)
        else:
            # float or int
            entry = ctk.CTkEntry(
                parent, placeholder_text=str(default), width=300)
            entry.pack(anchor="w", padx=8, pady=2)
            val = self.db.get_setting(key, str(default))
            entry.insert(0, val)
            self._fields[key] = (entry, None)

    # -- Persistence ---------------------------------------------------------

    def load_settings(self):
        """Load settings from database (called on init)."""
        pass  # _add_group already loads from DB

    def save_settings(self):
        """Persist all setting fields to the database."""
        for key, (widget, _) in self._fields.items():
            if isinstance(widget, ctk.BooleanVar):
                value = widget.get()
            elif hasattr(widget, 'get'):
                value = widget.get()
            elif isinstance(widget, ctk.CTkCheckBox):
                value = widget.get()
            else:
                value = widget.get() if hasattr(widget, 'get') else widget
            self.db.set_setting(key, str(value) if not isinstance(value, bool) else value)

        messagebox.showinfo("Settings", "Settings saved successfully.")

    # -- Theme helpers -------------------------------------------------------

    @staticmethod
    def _get_bg_color():
        return SettingsView.BG

    @staticmethod
    def _get_fg_color():
        return "#ffffff"
