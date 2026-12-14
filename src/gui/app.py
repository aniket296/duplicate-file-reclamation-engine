"""Main Tkinter Space Reclamation Studio application window."""

from __future__ import annotations

from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.toolbar import StudioToolbar
from src.gui.styles import FONTS, PALETTE, apply_studio_theme
from src.models.scanner_models import DuplicateGroup, ScanStats, SelectionPolicy
from src.utils.config import load_app_config
from src.utils.logger import get_logger


def resolve_asset_path(relative_path: str) -> Path:
    """Resolve an asset path cleanly in both source and PyInstaller frozen modes."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / relative_path
    return Path(__file__).resolve().parent.parent.parent / relative_path


class DuplicateReclaimerApp:
    """Native Windows Duplicate File Finder & Space Reclamation Studio."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.config = load_app_config()
        self.logger = get_logger()

        self.target_dirs: list[str] = []
        self.groups: list[DuplicateGroup] = []
        self.last_stats: ScanStats = ScanStats()
        self.session_reclaimed_bytes: int = 0
        self.session_reclaimed_files: int = 0

        self._configure_window()
        self._build_layout()

    def _configure_window(self) -> None:
        self.root.title("Duplicate File Finder & Space Reclamation Engine")
        self.root.geometry("1380x860")
        self.root.minsize(1120, 700)
        apply_studio_theme(self.root)

        icon_path = resolve_asset_path("assets/app_icon.ico")
        if icon_path.is_file():
            try:
                self.root.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass

    def _build_layout(self) -> None:
        self.container = tk.Frame(self.root, bg=PALETTE["bg_canvas"], padx=12, pady=10)
        self.container.pack(fill=tk.BOTH, expand=True)

        self.toolbar = StudioToolbar(
            self.container,
            on_add_folder=self._on_add_folder,
            on_clear_folders=self._on_clear_folders,
            on_seed_demo=self._on_seed_demo,
            on_toggle_scan=self._on_toggle_scan,
            on_apply_policy=self._on_apply_policy,
            on_reclaim=self._on_reclaim,
            on_export_csv=self._on_export_csv,
            on_export_json=self._on_export_json,
            default_algorithm=self.config.default_hash_algorithm,
            default_min_kb=0,
        )
        self.toolbar.pack(fill=tk.X, pady=(0, 8))

        self.kpi_strip = KpiStrip(self.container)
        self.kpi_strip.pack(fill=tk.X, pady=(0, 8))

        self.workspace_frame = tk.Frame(
            self.container,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
        )
        self.workspace_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        # Status bar
        self.status_var = tk.StringVar(
            value="Ready — Add folders or click 'Seed Demo Duplicates' to begin."
        )
        status_bar = tk.Frame(
            self.container,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=10,
            pady=5,
        )
        status_bar.pack(fill=tk.X)
        tk.Label(
            status_bar,
            textvariable=self.status_var,
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["small"],
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

    def _on_add_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Select Folder to Scan for Duplicates")
        if chosen and chosen not in self.target_dirs:
            self.target_dirs.append(chosen)
            self.status_var.set(f"Added target folder: {chosen}")

    def _on_clear_folders(self) -> None:
        self.target_dirs.clear()
        self.status_var.set("Cleared all target folders.")

    def _on_seed_demo(self) -> None:
        self.status_var.set("Demo seeding ready.")

    def _on_toggle_scan(self) -> None:
        if not self.target_dirs:
            messagebox.showinfo(
                "No Target Folders",
                "Please add at least one folder or click 'Seed Demo Duplicates'.",
            )
            return
        self.status_var.set("Scan initiated.")

    def _on_apply_policy(self, policy: SelectionPolicy) -> None:
        self.status_var.set(f"Applied policy: {policy.value}")

    def _on_reclaim(self) -> None:
        self.status_var.set("Reclamation workflow ready.")

    def _on_export_csv(self) -> None:
        self.status_var.set("CSV export ready.")

    def _on_export_json(self) -> None:
        self.status_var.set("JSON export ready.")
