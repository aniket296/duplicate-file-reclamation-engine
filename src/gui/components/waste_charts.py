"""Pure-Tkinter responsive horizontal bar chart for reclaimable space by category."""

from __future__ import annotations

import tkinter as tk

from src.gui.styles import FONTS, PALETTE
from src.models.scanner_models import FileCategory
from src.utils.file_classifier import format_bytes


CATEGORY_BAR_COLORS: dict[str, str] = {
    FileCategory.IMAGE.value: "#8B5CF6",     # Electric Violet
    FileCategory.VIDEO.value: "#FB7185",     # Vivid Coral
    FileCategory.AUDIO.value: "#A78BFA",     # Soft Violet
    FileCategory.DOCUMENT.value: "#34D399",  # Emerald
    FileCategory.ARCHIVE.value: "#F59E0B",   # Amber
    FileCategory.CODE.value: "#38BDF8",      # Sky Cyan
    FileCategory.OTHER.value: "#94A3B8",     # Slate Muted
}


class WasteChartsPanel(tk.Frame):
    """Elevated panel rendering a live pure-Tkinter category waste horizontal bar chart."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(
            parent,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=12,
            pady=10,
        )
        self._category_bytes: dict[str, int] = {}

        header = tk.Frame(self, bg=PALETTE["bg_surface"])
        header.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            header,
            text="RECLAIMABLE SPACE BY FILE CATEGORY",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_primary"],
            font=FONTS["section"],
            anchor="w",
        ).pack(side=tk.LEFT)

        self.total_lbl = tk.Label(
            header,
            text="0 B total",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["coral"],
            font=FONTS["mono_bold"],
            anchor="e",
        )
        self.total_lbl.pack(side=tk.RIGHT)

        self.canvas = tk.Canvas(
            self,
            bg=PALETTE["bg_canvas"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            height=210,
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", self._on_resize)

    def update_data(self, category_waste_bytes: dict[str, int]) -> None:
        """Update chart data and trigger a clean redraw."""
        self._category_bytes = {
            k: v for k, v in category_waste_bytes.items() if v > 0
        }
        total = sum(self._category_bytes.values())
        self.total_lbl.configure(text=f"{format_bytes(total)} total")
        self._redraw()

    def _on_resize(self, _event: tk.Event) -> None:
        self._redraw()

    def _redraw(self) -> None:
        self.canvas.delete("all")
        width = max(self.canvas.winfo_width(), 280)
        height = max(self.canvas.winfo_height(), 160)

        if not self._category_bytes:
            self.canvas.create_text(
                width // 2,
                height // 2 - 10,
                text="No duplicate waste measured yet",
                fill=PALETTE["text_muted"],
                font=FONTS["body_bold"],
            )
            self.canvas.create_text(
                width // 2,
                height // 2 + 12,
                text="Run a scan or click 'Seed Demo Duplicates' to visualize category waste.",
                fill=PALETTE["text_muted"],
                font=FONTS["small"],
            )
            return

        sorted_items = sorted(
            self._category_bytes.items(),
            key=lambda kv: (-kv[1], kv[0]),
        )
        total_waste = sum(v for _, v in sorted_items)
        max_waste = max(v for _, v in sorted_items)

        pad_x = 12
        pad_y = 12
        label_w = 82
        value_w = 115
        bar_area_x1 = pad_x + label_w
        bar_area_x2 = max(bar_area_x1 + 40, width - pad_x - value_w)
        bar_max_w = bar_area_x2 - bar_area_x1

        row_count = len(sorted_items)
        avail_h = max(height - pad_y * 2, row_count * 24)
        row_h = min(32, avail_h / max(1, row_count))
        bar_h = max(10, int(row_h * 0.56))

        for idx, (cat_name, waste_bytes) in enumerate(sorted_items):
            y_center = pad_y + idx * row_h + row_h / 2.0
            y1 = y_center - bar_h / 2.0
            y2 = y_center + bar_h / 2.0

            # Category label
            self.canvas.create_text(
                pad_x,
                y_center,
                text=cat_name,
                fill=PALETTE["text_primary"],
                font=FONTS["small"],
                anchor="w",
            )

            # Bar background track
            self.canvas.create_rectangle(
                bar_area_x1,
                y1,
                bar_area_x2,
                y2,
                fill=PALETTE["bg_surface"],
                outline=PALETTE["border"],
                width=1,
            )

            # Filled bar proportional to max category
            ratio = (waste_bytes / max_waste) if max_waste > 0 else 0.0
            fill_w = max(4, bar_max_w * ratio)
            color = CATEGORY_BAR_COLORS.get(cat_name, PALETTE["violet"])
            self.canvas.create_rectangle(
                bar_area_x1,
                y1,
                bar_area_x1 + fill_w,
                y2,
                fill=color,
                outline="",
            )

            # Right-aligned formatted bytes + percentage share
            pct = (waste_bytes / total_waste * 100.0) if total_waste > 0 else 0.0
            val_text = f"{format_bytes(waste_bytes)} ({pct:.1f}%)"
            self.canvas.create_text(
                width - pad_x,
                y_center,
                text=val_text,
                fill=PALETTE["text_muted"],
                font=FONTS["mono_small"],
                anchor="e",
            )
