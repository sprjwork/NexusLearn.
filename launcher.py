"""Launcher for NexusLearn - opens the app in a new window."""
import sys
import os

# Ensure we can import from the project root
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tkinter as tk
import customtkinter as ctk
from main import NexusLearn
from datetime import datetime

# Set appearance mode
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class SplashScreen(ctk.CTkToplevel):
    """Simple splash screen shown before the main app loads."""
    
    BG_DARK = "#0F172A"
    ACCENT = "#7C3AED"
    TEXT_PRIMARY = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    
    def __init__(self, parent):
        super().__init__(parent)
        self.title("NexusLearn")
        self.attributes("-topmost", True)
        
        # Center the splash screen
        self.geometry("400x250")
        self.update_idletasks()
        x = (parent.winfo_screenwidth() - 400) // 2
        y = (parent.winfo_screenheight() - 250) // 2
        self.geometry(f"+{x}+{y}")
        
        # No resize
        self.resizable(False, False)
        
        self._draw_splash()
        
        # Close splash and open main app after 1.5s
        self.after(1500, self._close_splash)
    
    def _draw_splash(self):
        # Background
        bg = ctk.CTkFrame(self, fg_color=self.BG_DARK)
        bg.pack(fill='both', expand=True)
        
        # Icon area
        icon = ctk.CTkLabel(
            bg,
            text="🎓",
            font=ctk.CTkFont(size=48),
            fg_color="transparent"
        )
        icon.pack(pady=(30, 10))
        
        # Title
        title = ctk.CTkLabel(
            bg,
            text="NexusLearn",
            font=ctk.CTkFont(size=28, weight="bold"),
            text_color=self.ACCENT
        )
        title.pack()
        
        # Subtitle
        subtitle = ctk.CTkLabel(
            bg,
            text="Loading your learning environment...",
            font=ctk.CTkFont(size=12),
            text_color=self.TEXT_SECONDARY
        )
        subtitle.pack(pady=(5, 20))
        
        # Progress bar
        self.progress = ctk.CTkProgressBar(
            bg,
            width=300,
            height=4,
            progress_color=self.ACCENT,
            corner_radius=2
        )
        self.progress.pack(pady=10)
        self.progress.set(0)
        
        # Animate progress
        self._animate_progress()
    
    def _animate_progress(self):
        """Animate the progress bar."""
        value = self.progress.get() + 0.25
        if value > 1:
            value = 1
        self.progress.set(value)
        if value < 1:
            self.after(200, self._animate_progress)
    
    def _close_splash(self):
        """Close splash and open main app."""
        self.destroy()
        self.master.destroy()
        app = NexusLearn()
        app.mainloop()


def main():
    root = ctk.CTk()
    root.withdraw()
    splash = SplashScreen(root)
    root.mainloop()


if __name__ == "__main__":
    main()
