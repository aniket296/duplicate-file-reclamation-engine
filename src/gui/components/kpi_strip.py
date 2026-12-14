"""5-card elevated storage KPI strip for live scan and reclamation telemetry."""

from __future__ import annotations

import tkinter as tk

from src.gui.styles import FONTS, PALETTE
from src.utils.file_classifier import format_bytes


class _KpiCard(tk.Frame):
    """Single elevated metric card with title, bold value, and subtitle."""

    def __init__(
        self,
        parent: tk.Widget,
        title: str,
        value_color: str,
        initial_value: str = "0",
        initial_sub: str = "—",
    ) -> None:
        super().__init__(
            parent,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=12,
            pady=9,
        )

        self.title_lbl = tk.Label(
            self,
            text=title.upper(),
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["kpi_label"],
            anchor="w",
        )
        self.title_lbl.pack(fill=tk.X)

        self.value_lbl = tk.Label(
            self,
            text=initial_value,
            bg=PALETTE["bg_surface"],
            fg=value_color,
            font=FONTS["kpi_value"],
            anchor="w",
        )
        self.value_lbl.pack(fill=tk.X, pady=(2, 1))

        self.sub_lbl = tk.Label(
            self,
            text=initial_sub,
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["small"],
            anchor="w",
        )
        self.sub_lbl.pack(fill=tk.X)

    def update_metric(self, value: str, subtitle: str) -> None:
        self.value_lbl.configure(text=value)
        self.sub_lbl.configure(text=subtitle)


class KpiStrip(tk.Frame):
    """Horizontal 5-card storage KPI strip."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent, bg=PALETTE["bg_canvas"])

        self.card_scanned = _KpiCard(
            self,
            title="Files Scanned",
            value_color=PALETTE["text_primary"],
            initial_value="0",
            initial_sub="Ready to scan",
        )
        self.card_groups = _KpiCard(
            self,
            title="Duplicate Groups",
            value_color=PALETTE["text_primary"],
            initial_value="0",
            initial_sub="0 duplicate copies",
        )
        self.card_reclaimable = _KpiCard(
            self,
            title="Reclaimable Space",
            value_color=PALETTE["coral"],
            initial_value="0 B",
            initial_sub="Wasted disk bytes",
        )
        self.card_selected = _KpiCard(
            self,
            title="Selected for Cleanup",
            value_color=PALETTE["violet"],
            initial_value="0 B",
            initial_sub="0 files marked",
        )
        self.card_reclaimed = _KpiCard(
            self,
            title="Space Reclaimed",
            value_color=PALETTE["emerald"],
            initial_value="0 B",
            initial_sub="Session total (0 files)",
        )

        cards = (
            self.card_scanned,
            self.card_groups,
            self.card_reclaimable,
            self.card_selected,
            self.card_reclaimed,
        )
        for idx, card in enumerate(cards):
            self.columnconfigure(idx, weight=1, uniform="kpi")
            pad_right = 0 if idx == len(cards) - 1 else 8
            card.grid(row=0, column=idx, sticky="nsew", padx=(0, pad_right))

    def update_metrics(
        self,
        *,
        files_scanned: int,
        duration_seconds: float,
        duplicate_groups: int,
        duplicate_files: int,
        reclaimable_bytes: int,
        selected_count: int,
        selected_bytes: int,
        session_reclaimed_bytes: int,
        session_reclaimed_files: int,
    ) -> None:
        """Refresh all 5 KPI cards in a single pass."""
        self.card_scanned.update_metric(
            f"{files_scanned:,}",
            f"Completed in {duration_seconds:.2f}s" if duration_seconds > 0 else "Ready to scan",
        )
        self.card_groups.update_metric(
            f"{duplicate_groups:,}",
            f"{duplicate_files:,} duplicate copies",
        )
        self.card_reclaimable.update_metric(
            format_bytes(reclaimable_bytes),
            "Wasted across all groups",
        )
        self.card_selected.update_metric(
            format_bytes(selected_bytes),
            f"{selected_count:,} files marked",
        )
        self.card_reclaimed.update_metric(
            format_bytes(session_reclaimed_bytes),
            f"Session total ({session_reclaimed_files:,} files)",
        )
