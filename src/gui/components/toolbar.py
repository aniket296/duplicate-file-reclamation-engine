"""Top studio action toolbar with folder, scanner, policy, and export controls."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.gui.styles import FONTS, PALETTE
from src.models.scanner_models import HashAlgorithm, SelectionPolicy


ALGORITHM_LABELS: dict[str, HashAlgorithm] = {
    "SHA-256": HashAlgorithm.SHA256,
    "MD5": HashAlgorithm.MD5,
    "BLAKE2b": HashAlgorithm.BLAKE2B,
}

LABEL_BY_ALGORITHM: dict[HashAlgorithm, str] = {
    v: k for k, v in ALGORITHM_LABELS.items()
}


class StudioToolbar(tk.Frame):
    """Grouped top studio action bar for scanning, selection policies, and exports."""

    def __init__(
        self,
        parent: tk.Widget,
        on_add_folder: Callable[[], None],
        on_clear_folders: Callable[[], None],
        on_seed_demo: Callable[[], None],
        on_toggle_scan: Callable[[], None],
        on_apply_policy: Callable[[SelectionPolicy], None],
        on_reclaim: Callable[[], None],
        on_export_csv: Callable[[], None],
        on_export_json: Callable[[], None],
        default_algorithm: HashAlgorithm = HashAlgorithm.SHA256,
        default_min_kb: int = 0,
    ) -> None:
        super().__init__(
            parent,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=10,
            pady=8,
        )
        self._on_apply_policy = on_apply_policy

        # --- Group 1: Target Folders ---
        grp1 = tk.Frame(self, bg=PALETTE["bg_surface"])
        grp1.pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(
            grp1,
            text="TARGET FOLDERS",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["kpi_label"],
        ).pack(anchor="w", pady=(0, 3))

        row1 = tk.Frame(grp1, bg=PALETTE["bg_surface"])
        row1.pack(anchor="w")

        self.btn_add_folder = ttk.Button(
            row1, text="+ Add Folder...", style="Secondary.TButton", command=on_add_folder
        )
        self.btn_add_folder.pack(side=tk.LEFT, padx=(0, 4))

        self.btn_clear_folders = ttk.Button(
            row1, text="🧹 Clear Folders", style="Secondary.TButton", command=on_clear_folders
        )
        self.btn_clear_folders.pack(side=tk.LEFT, padx=(0, 4))

        self.btn_seed_demo = ttk.Button(
            row1, text="✨ Seed Demo Duplicates", style="Secondary.TButton", command=on_seed_demo
        )
        self.btn_seed_demo.pack(side=tk.LEFT)

        self._add_divider()

        # --- Group 2: Scan Controls ---
        grp2 = tk.Frame(self, bg=PALETTE["bg_surface"])
        grp2.pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(
            grp2,
            text="CRYPTOGRAPHIC FUNNEL SCAN",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["kpi_label"],
        ).pack(anchor="w", pady=(0, 3))

        row2 = tk.Frame(grp2, bg=PALETTE["bg_surface"])
        row2.pack(anchor="w")

        self.algo_var = tk.StringVar(value=LABEL_BY_ALGORITHM.get(default_algorithm, "SHA-256"))
        self.algo_combo = ttk.Combobox(
            row2,
            textvariable=self.algo_var,
            values=list(ALGORITHM_LABELS.keys()),
            state="readonly",
            width=9,
            style="Studio.TCombobox",
        )
        self.algo_combo.pack(side=tk.LEFT, padx=(0, 6))

        tk.Label(
            row2,
            text="Min KB:",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["small"],
        ).pack(side=tk.LEFT, padx=(0, 3))

        self.min_kb_var = tk.StringVar(value=str(default_min_kb))
        self.min_kb_entry = ttk.Entry(
            row2,
            textvariable=self.min_kb_var,
            width=6,
            style="Studio.TEntry",
            font=FONTS["mono"],
        )
        self.min_kb_entry.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_scan = ttk.Button(
            row2, text="🔍 Start Scan", style="Primary.TButton", command=on_toggle_scan
        )
        self.btn_scan.pack(side=tk.LEFT)

        self._add_divider()

        # --- Group 3: Actions & Exports ---
        grp3 = tk.Frame(self, bg=PALETTE["bg_surface"])
        grp3.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(
            grp3,
            text="AUTO-SELECT, RECLAIM & AUDIT EXPORTS",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["kpi_label"],
        ).pack(anchor="w", pady=(0, 3))

        row3 = tk.Frame(grp3, bg=PALETTE["bg_surface"])
        row3.pack(anchor="w")

        self.policy_var = tk.StringVar(value=SelectionPolicy.KEEP_OLDEST.value)
        self.policy_combo = ttk.Combobox(
            row3,
            textvariable=self.policy_var,
            values=[p.value for p in SelectionPolicy],
            state="readonly",
            width=18,
            style="Studio.TCombobox",
        )
        self.policy_combo.pack(side=tk.LEFT, padx=(0, 4))

        self.btn_apply_rule = ttk.Button(
            row3, text="Apply Rule", style="Secondary.TButton", command=self._handle_apply_policy
        )
        self.btn_apply_rule.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_reclaim = ttk.Button(
            row3, text="♻️ Reclaim Selected...", style="Danger.TButton", command=on_reclaim
        )
        self.btn_reclaim.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_export_csv = ttk.Button(
            row3, text="📄 Audit CSV", style="Secondary.TButton", command=on_export_csv
        )
        self.btn_export_csv.pack(side=tk.LEFT, padx=(0, 4))

        self.btn_export_json = ttk.Button(
            row3, text="🧾 Audit JSON", style="Secondary.TButton", command=on_export_json
        )
        self.btn_export_json.pack(side=tk.LEFT)

    def _add_divider(self) -> None:
        div = tk.Frame(self, bg=PALETTE["border"], width=1)
        div.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12), pady=2)

    def _handle_apply_policy(self) -> None:
        selected_val = self.policy_var.get()
        for policy in SelectionPolicy:
            if policy.value == selected_val:
                self._on_apply_policy(policy)
                return

    def get_selected_algorithm(self) -> HashAlgorithm:
        """Return the currently selected HashAlgorithm enum."""
        return ALGORITHM_LABELS.get(self.algo_var.get(), HashAlgorithm.SHA256)

    def get_min_size_bytes(self) -> int:
        """Parse Min Size (KB) input into bytes (minimum 1 byte)."""
        raw = self.min_kb_var.get().strip()
        try:
            kb = float(raw) if raw else 0.0
            if kb <= 0:
                return 1
            return max(1, int(kb * 1024))
        except ValueError:
            return 1

    def set_scanning_state(self, is_scanning: bool) -> None:
        """Toggle scan button label/style and lock/unlock controls during active scans."""
        if is_scanning:
            self.btn_scan.configure(text="⏹ Cancel Scan", style="Danger.TButton")
            state = "disabled"
        else:
            self.btn_scan.configure(text="🔍 Start Scan", style="Primary.TButton")
            state = "normal"

        for btn in (
            self.btn_add_folder,
            self.btn_clear_folders,
            self.btn_seed_demo,
            self.btn_apply_rule,
            self.btn_reclaim,
            self.btn_export_csv,
            self.btn_export_json,
        ):
            btn.configure(state=state)
        self.algo_combo.configure(state="disabled" if is_scanning else "readonly")
        self.min_kb_entry.configure(state=state)
