"""Resolves the Obsidian vault path from (in order): explicit value, saved setting,
environment variable, then common default locations.

Usage:
    from data.config import resolve_vault_path, resolve_physics_dir, TEACHER_FILES_SUBFOLDER, PHYSICS_SUBFOLDER
    vault = resolve_vault_path(db)
    physics = resolve_physics_dir(vault, db)
"""
import os
from pathlib import Path
from typing import Optional

VAULT_SETTING_KEY = "vault_path"
PHYSICS_SETTING_KEY = "physics_subfolder"

# Subfolder paths relative to the vault root
TEACHER_FILES_SUBFOLDER = os.path.join("RW", "Teacher Files")
PHYSICS_SUBFOLDER = os.path.join("RW", "Physics", "Calc")

ENV_VAR = "NEXUSLEARN_VAULT"


def _is_valid_dir(path: Optional[str]) -> bool:
    return bool(path) and os.path.isdir(path)


def _guess_vault() -> Optional[str]:
    """Look for an Obsidian vault in common spots (a vault has a .obsidian folder)."""
    home = Path.home()
    candidates = [
        home / "Documents" / "Obsidian Vault",
        home / "Obsidian Vault",
        home / "Documents" / "Obsidian",
        home / "Obsidian",
        home / "Hermes_Work" / "Obsidian Vault",
        home / "Hermes_Work" / "Obsidian",
    ]
    for c in candidates:
        if (c / ".obsidian").is_dir():
            return str(c)
    return None


def resolve_vault_path(db=None, explicit: Optional[str] = None) -> Optional[str]:
    """Return a valid vault path, or None if the user must pick one."""
    # 1. Explicit argument
    if _is_valid_dir(explicit):
        return explicit

    # 2. Saved setting
    if db is not None:
        try:
            saved = db.get_setting(VAULT_SETTING_KEY)
            if _is_valid_dir(saved):
                return saved
        except Exception:
            pass

    # 3. Environment variable
    env = os.environ.get(ENV_VAR)
    if _is_valid_dir(env):
        return env

    # 4. Auto-detect
    guessed = _guess_vault()
    if _is_valid_dir(guessed):
        if db is not None:
            try:
                db.set_setting(VAULT_SETTING_KEY, guessed)
            except Exception:
                pass
        return guessed

    return None  # caller should prompt the user


def resolve_teacher_files_path(db=None, explicit: Optional[str] = None) -> Optional[str]:
    """Return the full path to the Teacher Files subfolder, or None."""
    root = resolve_vault_path(db, explicit)
    if root is None:
        return None
    return os.path.join(root, TEACHER_FILES_SUBFOLDER)


def resolve_physics_dir(db=None, explicit: Optional[str] = None) -> Optional[str]:
    """Return the full path to the Physics/Calc subfolder, or None."""
    root = resolve_vault_path(db, explicit)
    if root is None:
        return None
    return os.path.join(root, PHYSICS_SUBFOLDER)
