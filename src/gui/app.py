"""Main Tkinter Space Reclamation Studio application window and threaded coordinator."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Optional

from src.core.demo_seeder import seed_demo_duplicates
from src.core.funnel_scanner import FunnelDuplicateScanner
from src.core.reclamation_engine import SpaceReclamationEngine
from src.core.report_exporter import export_duplicates_csv, export_reclamation_json
from src.core.selection_rules import SelectionRulesEngine
from src.gui.components.duplicate_tree import DuplicateTreePanel
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.preview_panel import PreviewPanel
from src.gui.components.toolbar import StudioToolbar
from src.gui.components.waste_charts import WasteChartsPanel
from src.gui.styles import FONTS, PALETTE, apply_studio_theme
from src.models.scanner_models import (
    DuplicateGroup,
    FileRecord,
    ReclamationMode,
    ReclamationResult,
    ScanConfig,
    ScanProgress,
    ScanStats,
    SelectionPolicy,
)
from src.utils.config import load_app_config
from src.utils.file_classifier import format_bytes
from src.utils.logger import get_logger, get_status_queue


def resolve_asset_path(relative_path: str) -> Path:
    """Resolve an asset path cleanly in both source and PyInstaller frozen modes."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / relative_path
    return Path(__file__).resolve().parent.parent.parent / relative_path


class ReclamationConfirmDialog(tk.Toplevel):
    """Modal confirmation dialog allowing users to choose a reclamation mode."""

    def __init__(
        self,
        parent: tk.Tk,
        selected_count: int,
        selected_bytes: int,
        quarantine_dir: str,
    ) -> None:
        super().__init__(parent)
        self.title("Confirm Space Reclamation")
        self.configure(bg=PALETTE["bg_canvas"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.chosen_mode: Optional[ReclamationMode] = None
        self.mode_var = tk.StringVar(value=ReclamationMode.RECYCLE_BIN.value)

        body = tk.Frame(self, bg=PALETTE["bg_canvas"], padx=18, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            body,
            text="Space Reclamation Plan",
            bg=PALETTE["bg_canvas"],
            fg=PALETTE["text_primary"],
            font=FONTS["title"],
            anchor="w",
        ).pack(fill=tk.X)

        tk.Label(
            body,
            text=(
                f"{selected_count:,} duplicate file(s) marked for reclamation  •  "
                f"{format_bytes(selected_bytes)} will be recovered.\n"
                "Keep-At-Least-One Guard is verified: at least 1 master copy per group remains untouched."
            ),
            bg=PALETTE["bg_canvas"],
            fg=PALETTE["text_muted"],
            font=FONTS["body"],
            justify="left",
            anchor="w",
        ).pack(fill=tk.X, pady=(6, 12))

        options_card = tk.Frame(
            body,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=12,
            pady=10,
        )
        options_card.pack(fill=tk.X, pady=(0, 14))

        mode_specs = [
            (
                ReclamationMode.RECYCLE_BIN,
                "Recycle Bin [Recommended]",
                "Reversible deletion via the native Windows Recycle Bin.",
                PALETTE["emerald"],
            ),
            (
                ReclamationMode.QUARANTINE,
                "Quarantine Folder",
                f"Move duplicates safely into {quarantine_dir}",
                PALETTE["amber"],
            ),
            (
                ReclamationMode.NTFS_HARDLINK,
                "NTFS Hardlink Deduplication",
                "Keep all file paths intact on the same volume while reclaiming 100% of duplicate bytes.",
                PALETTE["violet"],
            ),
            (
                ReclamationMode.PERMANENT_DELETE,
                "Permanent Delete (Irreversible)",
                "Immediately unlink marked duplicates from disk without Recycle Bin recovery.",
                PALETTE["coral"],
            ),
        ]

        for mode, label, desc, accent in mode_specs:
            row = tk.Frame(options_card, bg=PALETTE["bg_surface"], pady=4)
            row.pack(fill=tk.X)

            rb = tk.Radiobutton(
                row,
                text=label,
                variable=self.mode_var,
                value=mode.value,
                bg=PALETTE["bg_surface"],
                fg=accent,
                selectcolor=PALETTE["bg_canvas"],
                activebackground=PALETTE["bg_surface"],
                activeforeground=accent,
                font=FONTS["body_bold"],
                anchor="w",
            )
            rb.pack(fill=tk.X)

            tk.Label(
                row,
                text=desc,
                bg=PALETTE["bg_surface"],
                fg=PALETTE["text_muted"],
                font=FONTS["small"],
                anchor="w",
                padx=22,
            ).pack(fill=tk.X)

        btn_row = tk.Frame(body, bg=PALETTE["bg_canvas"])
        btn_row.pack(fill=tk.X)

        ttk.Button(
            btn_row,
            text="Cancel",
            style="Secondary.TButton",
            command=self._cancel,
        ).pack(side=tk.RIGHT, padx=(8, 0))

        ttk.Button(
            btn_row,
            text="Execute Reclamation",
            style="Danger.TButton",
            command=self._confirm,
        ).pack(side=tk.RIGHT)

        self.bind("<Escape>", lambda _e: self._cancel())
        self.update_idletasks()
        # Center over parent window
        px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(40, px)}+{max(40, py)}")

    def _confirm(self) -> None:
        selected_val = self.mode_var.get()
        for mode in ReclamationMode:
            if mode.value == selected_val:
                self.chosen_mode = mode
                break
        self.destroy()

    def _cancel(self) -> None:
        self.chosen_mode = None
        self.destroy()


class DuplicateReclaimerApp:
    """Native Windows Duplicate File Finder & Space Reclamation Studio."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.config = load_app_config()
        self.logger = get_logger()
        self._log_queue = get_status_queue()

        self.scanner = FunnelDuplicateScanner()
        self.reclamation_engine = SpaceReclamationEngine()

        self.target_dirs: list[str] = []
        self.groups: list[DuplicateGroup] = []
        self.last_stats: ScanStats = ScanStats()
        self.last_reclamation: Optional[ReclamationResult] = None
        self.session_reclaimed_bytes: int = 0
        self.session_reclaimed_files: int = 0

        # Background scan coordination
        self._scan_thread: Optional[threading.Thread] = None
        self._cancel_event: Optional[threading.Event] = None
        self._scan_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._is_scanning: bool = False
        self._poll_after_id: Optional[str] = None

        self._configure_window()
        self._build_layout()
        self._poll_queues()

    def _configure_window(self) -> None:
        self.root.title("Duplicate File Finder & Space Reclamation Engine")
        self.root.geometry("1400x880")
        self.root.minsize(1140, 720)
        apply_studio_theme(self.root)

        icon_path = resolve_asset_path("assets/app_icon.ico")
        if icon_path.is_file():
            try:
                self.root.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_layout(self) -> None:
        self.container = tk.Frame(self.root, bg=PALETTE["bg_canvas"], padx=12, pady=10)
        self.container.pack(fill=tk.BOTH, expand=True)

        # 1. Top Toolbar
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

        # 2. Target Folders Pill Strip & Live Progress Bar
        target_progress_bar = tk.Frame(
            self.container,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=10,
            pady=6,
        )
        target_progress_bar.pack(fill=tk.X, pady=(0, 8))

        pills_row = tk.Frame(target_progress_bar, bg=PALETTE["bg_surface"])
        pills_row.pack(fill=tk.X, pady=(0, 5))

        tk.Label(
            pills_row,
            text="TARGETS:",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["kpi_label"],
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.pills_container = tk.Frame(pills_row, bg=PALETTE["bg_surface"])
        self.pills_container.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._render_folder_pills()

        prog_row = tk.Frame(target_progress_bar, bg=PALETTE["bg_surface"])
        prog_row.pack(fill=tk.X)

        self.progress_stage_var = tk.StringVar(value="IDLE — Add folders or seed demo data to start.")
        tk.Label(
            prog_row,
            textvariable=self.progress_stage_var,
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["mono_small"],
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_bar = ttk.Progressbar(
            prog_row,
            orient="horizontal",
            mode="determinate",
            maximum=100.0,
            variable=self.progress_var,
            length=280,
            style="Violet.Horizontal.TProgressbar",
        )
        self.progress_bar.pack(side=tk.RIGHT)

        # 3. Upper 5-Card KPI Strip
        self.kpi_strip = KpiStrip(self.container)
        self.kpi_strip.pack(fill=tk.X, pady=(0, 8))

        # 4. Center Paned Workspace (Left: DuplicateTree, Right: WasteCharts + PreviewPanel)
        self.paned = ttk.PanedWindow(
            self.container, orient=tk.HORIZONTAL, style="Studio.TPanedwindow"
        )
        self.paned.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        self.duplicate_tree = DuplicateTreePanel(
            self.paned,
            on_select_file=self._on_tree_file_selected,
            on_selection_changed=self._refresh_kpis,
            on_status_message=self._set_status,
        )
        self.paned.add(self.duplicate_tree, weight=3)

        right_pane = tk.Frame(self.paned, bg=PALETTE["bg_canvas"])
        self.paned.add(right_pane, weight=2)

        self.waste_charts = WasteChartsPanel(right_pane)
        self.waste_charts.pack(fill=tk.X, pady=(0, 8))

        self.preview_panel = PreviewPanel(right_pane)
        self.preview_panel.pack(fill=tk.BOTH, expand=True)

        # 5. Bottom Status Bar
        self.status_var = tk.StringVar(
            value="Ready — 100% Offline Cryptographic Duplicate Scanner & Space Reclamation Engine."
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

        tk.Label(
            status_bar,
            text="Keep-At-Least-One Guard: ACTIVE",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["emerald"],
            font=FONTS["mono_small"],
            anchor="e",
        ).pack(side=tk.RIGHT)

    def _set_status(self, message: str) -> None:
        self.status_var.set(message)

    def _render_folder_pills(self) -> None:
        for child in self.pills_container.winfo_children():
            child.destroy()

        if not self.target_dirs:
            tk.Label(
                self.pills_container,
                text="No target folders selected yet.",
                bg=PALETTE["bg_surface"],
                fg=PALETTE["text_muted"],
                font=FONTS["small"],
            ).pack(side=tk.LEFT)
            return

        for folder in self.target_dirs:
            pill = tk.Frame(
                self.pills_container,
                bg=PALETTE["bg_canvas"],
                highlightthickness=1,
                highlightbackground=PALETTE["violet"],
                padx=7,
                pady=2,
            )
            pill.pack(side=tk.LEFT, padx=(0, 6))

            short_label = folder if len(folder) <= 46 else f"...{folder[-43:]}"
            tk.Label(
                pill,
                text=short_label,
                bg=PALETTE["bg_canvas"],
                fg=PALETTE["text_primary"],
                font=FONTS["mono_small"],
            ).pack(side=tk.LEFT, padx=(0, 4))

            rm_btn = tk.Label(
                pill,
                text="×",
                bg=PALETTE["bg_canvas"],
                fg=PALETTE["coral"],
                font=FONTS["body_bold"],
                cursor="hand2",
            )
            rm_btn.pack(side=tk.LEFT)
            rm_btn.bind("<Button-1>", lambda _e, path=folder: self._remove_target_folder(path))

    def _remove_target_folder(self, folder: str) -> None:
        if self._is_scanning:
            return
        if folder in self.target_dirs:
            self.target_dirs.remove(folder)
            self._render_folder_pills()
            self._set_status(f"Removed target folder: {folder}")

    def _on_add_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Select Folder to Scan for Duplicates")
        if chosen:
            norm = str(Path(chosen).resolve())
            if norm not in self.target_dirs:
                self.target_dirs.append(norm)
                self._render_folder_pills()
                self._set_status(f"Added target folder: {norm}")

    def _on_clear_folders(self) -> None:
        self.target_dirs.clear()
        self._render_folder_pills()
        self._set_status("Cleared all target folders.")

    def _on_seed_demo(self) -> None:
        if self._is_scanning:
            return
        demo_dir = str(self.config.demo_workspace_dir)
        summary = seed_demo_duplicates(demo_dir)
        ws = summary["workspace_dir"]
        if ws not in self.target_dirs:
            self.target_dirs.append(ws)
            self._render_folder_pills()
        self.logger.info("Seeded demo duplicate workspace at %s (%d files)", ws, summary["total_files"])
        self._set_status(
            f"Seeded {summary['total_files']} demo files ({summary['expected_groups']} duplicate groups) — starting scan..."
        )
        self._start_scan()

    def _on_toggle_scan(self) -> None:
        if self._is_scanning:
            if self._cancel_event is not None:
                self._cancel_event.set()
            self.progress_stage_var.set("CANCELLING — Waiting for worker threads to stop...")
            self._set_status("Cancellation requested...")
            return

        if not self.target_dirs:
            messagebox.showinfo(
                "No Target Folders",
                "Please add at least one folder or click 'Seed Demo Duplicates'.",
            )
            return
        self._start_scan()

    def _start_scan(self) -> None:
        self.preview_panel.clear_preview()
        self._is_scanning = True
        self.toolbar.set_scanning_state(True)
        self.progress_var.set(0.0)
        self.progress_stage_var.set("DISCOVERY — Walking target directories...")

        scan_cfg = ScanConfig(
            target_dirs=list(self.target_dirs),
            algorithm=self.toolbar.get_selected_algorithm(),
            min_size_bytes=self.toolbar.get_min_size_bytes(),
            max_workers=self.config.scanner_max_workers,
            exclude_dirs=list(self.config.default_exclusions),
        )
        self._cancel_event = threading.Event()

        def _worker() -> None:
            try:
                groups, stats = self.scanner.scan(
                    scan_cfg,
                    progress_cb=lambda prog: self._scan_queue.put(("progress", prog)),
                    cancel_event=self._cancel_event,
                )
                self._scan_queue.put(("done", (groups, stats)))
            except Exception as exc:
                self._scan_queue.put(("error", str(exc)))

        self._scan_thread = threading.Thread(target=_worker, daemon=True, name="FunnelScannerThread")
        self._scan_thread.start()
        self.logger.info("Started %s scan across %d folder(s)", scan_cfg.algorithm.value, len(scan_cfg.target_dirs))

    def _poll_queues(self) -> None:
        """Marshal scanner progress, completion events, and log messages on the Tk main thread."""
        try:
            while True:
                kind, payload = self._scan_queue.get_nowait()
                if kind == "progress":
                    self._handle_scan_progress(payload)
                elif kind == "done":
                    groups, stats = payload
                    self._handle_scan_complete(groups, stats)
                elif kind == "error":
                    self._is_scanning = False
                    self.toolbar.set_scanning_state(False)
                    self.progress_stage_var.set("ERROR — Scan failed.")
                    messagebox.showerror("Scan Error", f"Scan failed:\n{payload}")
        except queue.Empty:
            pass

        try:
            while True:
                _ = self._log_queue.get_nowait()
        except queue.Empty:
            pass

        self._poll_after_id = self.root.after(100, self._poll_queues)

    def _handle_scan_progress(self, prog: ScanProgress) -> None:
        self.progress_var.set(prog.percent)
        if prog.stage == "DISCOVERY":
            self.progress_stage_var.set(f"STAGE 1/3 DISCOVERY — {prog.processed:,} files indexed")
        elif prog.stage == "PARTIAL_HASH":
            self.progress_stage_var.set(
                f"STAGE 2/3 PARTIAL HASH — {prog.processed:,}/{prog.total:,} same-size candidates"
            )
        elif prog.stage == "FULL_HASH":
            self.progress_stage_var.set(
                f"STAGE 3/3 FULL CRYPTO HASH — {prog.processed:,}/{prog.total:,} files verified"
            )
        elif prog.stage == "CANCELLED":
            self.progress_stage_var.set("CANCELLED — Scan aborted cleanly.")

    def _handle_scan_complete(self, groups: list[DuplicateGroup], stats: ScanStats) -> None:
        self._is_scanning = False
        self.toolbar.set_scanning_state(False)
        self.groups = groups
        self.last_stats = stats

        if stats.cancelled:
            self.progress_var.set(0.0)
            self.progress_stage_var.set("CANCELLED — Scan cancelled by user.")
            self._set_status("Scan cancelled.")
            return

        self.progress_var.set(100.0)
        self.progress_stage_var.set(
            f"COMPLETE — {stats.files_scanned:,} files scanned in {stats.duration_seconds:.2f}s | "
            f"{stats.duplicate_groups:,} duplicate groups ({format_bytes(stats.reclaimable_bytes)} reclaimable)"
        )
        self.duplicate_tree.set_groups(self.groups)
        self.waste_charts.update_data(stats.category_waste_bytes)
        self._refresh_kpis()
        self._set_status(
            f"Scan complete: {stats.duplicate_groups:,} duplicate groups found "
            f"({format_bytes(stats.reclaimable_bytes)} wasted)."
        )

    def _on_tree_file_selected(self, record: Optional[FileRecord]) -> None:
        self.preview_panel.show_file(record)

    def _on_apply_policy(self, policy: SelectionPolicy) -> None:
        if not self.groups:
            self._set_status("No duplicate groups loaded to apply a selection rule.")
            return
        marked = SelectionRulesEngine.apply_policy(self.groups, policy)
        self.duplicate_tree.refresh_view()
        self._refresh_kpis()
        self._set_status(f"Applied '{policy.value}' — marked {marked:,} duplicate file(s) for removal.")

    def _on_reclaim(self) -> None:
        selected_count = sum(g.selected_count for g in self.groups)
        selected_bytes = sum(g.selected_bytes for g in self.groups)
        if selected_count == 0:
            messagebox.showinfo(
                "Nothing Selected",
                "Mark duplicates manually (double-click / Space) or apply an Auto-Select policy first.",
            )
            return

        dialog = ReclamationConfirmDialog(
            self.root,
            selected_count=selected_count,
            selected_bytes=selected_bytes,
            quarantine_dir=str(self.config.quarantine_dir),
        )
        self.root.wait_window(dialog)
        if dialog.chosen_mode is None:
            return

        # Release any active preview image reference before touching files
        self.preview_panel.clear_preview()

        try:
            result = self.reclamation_engine.reclaim(
                self.groups,
                mode=dialog.chosen_mode,
                quarantine_dir=str(self.config.quarantine_dir),
            )
        except ValueError as exc:
            messagebox.showerror("Keep-At-Least-One Safeguard", str(exc))
            return

        self.last_reclamation = result
        self.session_reclaimed_bytes += result.reclaimed_bytes
        self.session_reclaimed_files += result.succeeded_count

        # Recompute remaining category waste & stats
        cat_waste: dict[str, int] = defaultdict(int)
        for g in self.groups:
            cat_waste[g.category.value] += g.wasted_bytes
        self.last_stats.duplicate_groups = len(self.groups)
        self.last_stats.duplicate_files = sum(g.copy_count for g in self.groups)
        self.last_stats.reclaimable_bytes = sum(g.wasted_bytes for g in self.groups)
        self.last_stats.category_waste_bytes = dict(cat_waste)

        self.duplicate_tree.set_groups(self.groups)
        self.waste_charts.update_data(self.last_stats.category_waste_bytes)
        self._refresh_kpis()

        summary_msg = (
            f"Reclamation ({result.mode.value}) complete: "
            f"{result.succeeded_count:,} succeeded, {result.failed_count:,} failed, "
            f"{format_bytes(result.reclaimed_bytes)} reclaimed."
        )
        self.logger.info(summary_msg)
        self._set_status(summary_msg)

        if result.failed_count > 0:
            failed_details = "\n".join(
                f"- {item.path}: {item.error}" for item in result.items if not item.success
            )[:800]
            messagebox.showwarning(
                "Reclamation Completed With Warnings",
                f"{summary_msg}\n\nErrors:\n{failed_details}",
            )
        else:
            messagebox.showinfo("Space Reclaimed", summary_msg)

    def _on_export_csv(self) -> None:
        if not self.groups:
            messagebox.showinfo("No Results", "Run a scan with duplicate results before exporting CSV.")
            return
        path = filedialog.asksaveasfilename(
            title="Export Duplicate Audit CSV",
            defaultextension=".csv",
            initialfile="duplicate_audit.csv",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        if not path:
            return
        export_duplicates_csv(self.groups, path)
        self._set_status(f"Exported Duplicate Audit CSV: {path}")

    def _on_export_json(self) -> None:
        if self.last_stats.files_scanned == 0 and not self.groups:
            messagebox.showinfo("No Scan Data", "Run a scan before exporting a JSON audit report.")
            return
        path = filedialog.asksaveasfilename(
            title="Export Space Reclamation JSON Audit",
            defaultextension=".json",
            initialfile="reclamation_audit.json",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if not path:
            return
        export_reclamation_json(self.last_stats, self.groups, self.last_reclamation, path)
        self._set_status(f"Exported Space Reclamation JSON: {path}")

    def _refresh_kpis(self) -> None:
        selected_count = sum(g.selected_count for g in self.groups)
        selected_bytes = sum(g.selected_bytes for g in self.groups)
        reclaimable_bytes = sum(g.wasted_bytes for g in self.groups)
        duplicate_files = sum(g.copy_count for g in self.groups)

        self.kpi_strip.update_metrics(
            files_scanned=self.last_stats.files_scanned,
            duration_seconds=self.last_stats.duration_seconds,
            duplicate_groups=len(self.groups),
            duplicate_files=duplicate_files,
            reclaimable_bytes=reclaimable_bytes,
            selected_count=selected_count,
            selected_bytes=selected_bytes,
            session_reclaimed_bytes=self.session_reclaimed_bytes,
            session_reclaimed_files=self.session_reclaimed_files,
        )

    def _on_close(self) -> None:
        if self._poll_after_id is not None:
            try:
                self.root.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
        if self._cancel_event is not None:
            self._cancel_event.set()
        self.preview_panel.clear_preview()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
