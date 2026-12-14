"""Deep Basalt-Slate & Electric Violet-Coral TTK styling system."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

# Studio Color Palette (Deep Basalt-Slate & Electric Violet-Coral)
PALETTE = {
    "bg_canvas": "#12131A",       # Deep Basalt-Slate Canvas
    "bg_surface": "#1B1D29",      # Elevated Panel / Card Surface
    "bg_surface_alt": "#222536",  # Subtle hover / alternate row surface
    "border": "#2C3044",          # Structural Border / Divider
    "violet": "#8B5CF6",          # Primary Brand Accent / Scan & Selection
    "violet_hover": "#7C3AED",
    "coral": "#FB7185",           # Secondary Accent / Wasted Space & Marked
    "coral_hover": "#F43F5E",
    "emerald": "#34D399",         # Keep / Verified / Reclaimed Badge
    "amber": "#F59E0B",           # Quarantine / Hardlink / Warning Badge
    "text_primary": "#F8FAFC",    # Primary Text
    "text_muted": "#94A3B8",      # Muted Text
    "select_bg": "#312E59",       # Treeview active row highlight
}

FONTS = {
    "title": ("Segoe UI", 13, "bold"),
    "section": ("Segoe UI", 10, "bold"),
    "body": ("Segoe UI", 9),
    "body_bold": ("Segoe UI", 9, "bold"),
    "small": ("Segoe UI", 8),
    "kpi_value": ("Segoe UI", 16, "bold"),
    "kpi_label": ("Segoe UI", 8, "bold"),
    "mono": ("Consolas", 9),
    "mono_small": ("Consolas", 8),
    "mono_bold": ("Consolas", 9, "bold"),
}


def apply_studio_theme(root: tk.Tk | tk.Toplevel) -> ttk.Style:
    """Configure the clam TTK theme with the Basalt-Violet-Coral studio palette."""
    style = ttk.Style(root)
    style.theme_use("clam")

    root.configure(bg=PALETTE["bg_canvas"])

    # Base Frames & Labels
    style.configure(
        "Studio.TFrame",
        background=PALETTE["bg_canvas"],
    )
    style.configure(
        "Card.TFrame",
        background=PALETTE["bg_surface"],
        bordercolor=PALETTE["border"],
        relief="flat",
    )
    style.configure(
        "Studio.TLabel",
        background=PALETTE["bg_canvas"],
        foreground=PALETTE["text_primary"],
        font=FONTS["body"],
    )
    style.configure(
        "Muted.TLabel",
        background=PALETTE["bg_canvas"],
        foreground=PALETTE["text_muted"],
        font=FONTS["small"],
    )
    style.configure(
        "Card.TLabel",
        background=PALETTE["bg_surface"],
        foreground=PALETTE["text_primary"],
        font=FONTS["body"],
    )
    style.configure(
        "CardTitle.TLabel",
        background=PALETTE["bg_surface"],
        foreground=PALETTE["text_primary"],
        font=FONTS["section"],
    )
    style.configure(
        "CardMuted.TLabel",
        background=PALETTE["bg_surface"],
        foreground=PALETTE["text_muted"],
        font=FONTS["small"],
    )
    style.configure(
        "Mono.TLabel",
        background=PALETTE["bg_surface"],
        foreground=PALETTE["text_primary"],
        font=FONTS["mono"],
    )

    # Buttons
    style.configure(
        "Primary.TButton",
        background=PALETTE["violet"],
        foreground=PALETTE["text_primary"],
        bordercolor=PALETTE["violet"],
        font=FONTS["body_bold"],
        padding=(10, 6),
        relief="flat",
    )
    style.map(
        "Primary.TButton",
        background=[("active", PALETTE["violet_hover"]), ("disabled", PALETTE["border"])],
        foreground=[("disabled", PALETTE["text_muted"])],
    )

    style.configure(
        "Danger.TButton",
        background=PALETTE["coral"],
        foreground="#0F172A",
        bordercolor=PALETTE["coral"],
        font=FONTS["body_bold"],
        padding=(10, 6),
        relief="flat",
    )
    style.map(
        "Danger.TButton",
        background=[("active", PALETTE["coral_hover"]), ("disabled", PALETTE["border"])],
        foreground=[("disabled", PALETTE["text_muted"])],
    )

    style.configure(
        "Secondary.TButton",
        background=PALETTE["bg_surface_alt"],
        foreground=PALETTE["text_primary"],
        bordercolor=PALETTE["border"],
        font=FONTS["body"],
        padding=(9, 6),
        relief="flat",
    )
    style.map(
        "Secondary.TButton",
        background=[("active", PALETTE["border"]), ("disabled", PALETTE["bg_surface"])],
        foreground=[("disabled", PALETTE["text_muted"])],
    )

    # Entries & Comboboxes
    style.configure(
        "Studio.TEntry",
        fieldbackground=PALETTE["bg_canvas"],
        foreground=PALETTE["text_primary"],
        insertcolor=PALETTE["text_primary"],
        bordercolor=PALETTE["border"],
        lightcolor=PALETTE["border"],
        darkcolor=PALETTE["border"],
        padding=(6, 4),
    )
    style.configure(
        "Studio.TCombobox",
        fieldbackground=PALETTE["bg_canvas"],
        background=PALETTE["bg_surface_alt"],
        foreground=PALETTE["text_primary"],
        arrowcolor=PALETTE["text_primary"],
        bordercolor=PALETTE["border"],
        padding=(6, 4),
    )
    style.map(
        "Studio.TCombobox",
        fieldbackground=[("readonly", PALETTE["bg_canvas"])],
        foreground=[("readonly", PALETTE["text_primary"])],
        selectbackground=[("readonly", PALETTE["select_bg"])],
        selectforeground=[("readonly", PALETTE["text_primary"])],
    )

    # Progressbar
    style.configure(
        "Violet.Horizontal.TProgressbar",
        troughcolor=PALETTE["bg_surface"],
        background=PALETTE["violet"],
        bordercolor=PALETTE["border"],
        lightcolor=PALETTE["violet"],
        darkcolor=PALETTE["violet"],
        thickness=10,
    )

    # Treeview
    style.configure(
        "Studio.Treeview",
        background=PALETTE["bg_surface"],
        fieldbackground=PALETTE["bg_surface"],
        foreground=PALETTE["text_primary"],
        bordercolor=PALETTE["border"],
        rowheight=26,
        font=FONTS["body"],
    )
    style.configure(
        "Studio.Treeview.Heading",
        background=PALETTE["bg_canvas"],
        foreground=PALETTE["text_muted"],
        bordercolor=PALETTE["border"],
        font=FONTS["body_bold"],
        relief="flat",
        padding=(6, 6),
    )
    style.map(
        "Studio.Treeview",
        background=[("selected", PALETTE["select_bg"])],
        foreground=[("selected", PALETTE["text_primary"])],
    )
    style.map(
        "Studio.Treeview.Heading",
        background=[("active", PALETTE["bg_surface_alt"])],
        foreground=[("active", PALETTE["text_primary"])],
    )

    # Scrollbar & Panedwindow
    style.configure(
        "Studio.Vertical.TScrollbar",
        background=PALETTE["bg_surface_alt"],
        troughcolor=PALETTE["bg_canvas"],
        bordercolor=PALETTE["bg_canvas"],
        arrowcolor=PALETTE["text_muted"],
    )
    style.configure(
        "Studio.TPanedwindow",
        background=PALETTE["bg_canvas"],
    )

    return style
