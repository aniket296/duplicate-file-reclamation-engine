"""Grouped duplicate explorer tree with live search, category filter, and Keep-One guard."""

from __future__ import annotations

from datetime import datetime
import os
import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from src.core.selection_rules import SelectionRulesEngine
from src.gui.styles import FONTS, PALETTE
from src.models.scanner_models import DuplicateGroup, FileCategory, FileRecord
from src.utils.file_classifier import format_bytes


class DuplicateTreePanel(tk.Frame):
    """Hierarchical Treeview showing duplicate groups and individual copies."""

    def __init__(
        self,
        parent: tk.Widget,
        on_select_file: Callable[[Optional[FileRecord]], None],
        on_selection_changed: Callable[[], None],
        on_status_message: Callable[[str], None],
    ) -> None:
        super().__init__(
            parent,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=10,
            pady=10,
        )
        self._on_select_file = on_select_file
        self._on_selection_changed = on_selection_changed
        self._on_status_message = on_status_message

        self._groups: list[DuplicateGroup] = []
        self._item_to_group: dict[str, DuplicateGroup] = {}
        self._item_to_file: dict[str, tuple[DuplicateGroup, FileRecord]] = {}

        self._build_filter_strip()
        self._build_tree()

    def _build_filter_strip(self) -> None:
        strip = tk.Frame(self, bg=PALETTE["bg_surface"])
        strip.pack(fill=tk.X, pady=(0, 8))

        tk.Label(
            strip,
            text="DUPLICATE GROUPS EXPLORER",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_primary"],
            font=FONTS["section"],
        ).pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(
            strip,
            text="Search:",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["small"],
        ).pack(side=tk.LEFT, padx=(0, 4))

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_view())
        self.search_entry = ttk.Entry(
            strip,
            textvariable=self.search_var,
            width=24,
            style="Studio.TEntry",
            font=FONTS["body"],
        )
        self.search_entry.pack(side=tk.LEFT, padx=(0, 8))

        tk.Label(
            strip,
            text="Category:",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_muted"],
            font=FONTS["small"],
        ).pack(side=tk.LEFT, padx=(0, 4))

        categories = ["All"] + [c.value for c in FileCategory]
        self.category_var = tk.StringVar(value="All")
        self.category_combo = ttk.Combobox(
            strip,
            textvariable=self.category_var,
            values=categories,
            state="readonly",
            width=12,
            style="Studio.TCombobox",
        )
        self.category_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_view())
        self.category_combo.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_toggle = ttk.Button(
            strip,
            text="Toggle Keep/Mark",
            style="Secondary.TButton",
            command=self.toggle_selected_row,
        )
        self.btn_toggle.pack(side=tk.RIGHT, padx=(4, 0))

        self.btn_clear = ttk.Button(
            strip,
            text="Clear Selections",
            style="Secondary.TButton",
            command=self._handle_clear_selections,
        )
        self.btn_clear.pack(side=tk.RIGHT)

    def _build_tree(self) -> None:
        tree_frame = tk.Frame(self, bg=PALETTE["bg_surface"])
        tree_frame.pack(fill=tk.BOTH, expand=True)

        columns = ("col1", "col2", "col3", "col4", "col5")
        self.tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="tree headings",
            selectmode="browse",
            style="Studio.Treeview",
        )

        self.tree.heading("#0", text="Group / Status", anchor="w")
        self.tree.heading("col1", text="Category / Filename", anchor="w")
        self.tree.heading("col2", text="Copies / Directory Path", anchor="w")
        self.tree.heading("col3", text="File Size / Modified", anchor="e")
        self.tree.heading("col4", text="Wasted / Size", anchor="e")
        self.tree.heading("col5", text="Marked", anchor="center")

        self.tree.column("#0", width=165, minwidth=130, stretch=False)
        self.tree.column("col1", width=175, minwidth=120, stretch=True)
        self.tree.column("col2", width=260, minwidth=150, stretch=True)
        self.tree.column("col3", width=135, minwidth=110, stretch=False, anchor="e")
        self.tree.column("col4", width=100, minwidth=85, stretch=False, anchor="e")
        self.tree.column("col5", width=78, minwidth=65, stretch=False, anchor="center")

        # Visual row tags
        self.tree.tag_configure(
            "group_row",
            background=PALETTE["bg_surface_alt"],
            foreground=PALETTE["text_primary"],
            font=FONTS["body_bold"],
        )
        self.tree.tag_configure(
            "keep_row",
            background=PALETTE["bg_surface"],
            foreground=PALETTE["emerald"],
            font=FONTS["body"],
        )
        self.tree.tag_configure(
            "marked_row",
            background=PALETTE["bg_surface"],
            foreground=PALETTE["coral"],
            font=FONTS["body"],
        )

        vsb = ttk.Scrollbar(
            tree_frame,
            orient="vertical",
            command=self.tree.yview,
            style="Studio.Vertical.TScrollbar",
        )
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<space>", self._on_space_key)

    def set_groups(self, groups: list[DuplicateGroup]) -> None:
        """Bind a new list of DuplicateGroup objects and populate the tree."""
        self._groups = groups
        self.refresh_view()

    def refresh_view(self) -> None:
        """Rebuild visible tree rows honoring current search query and category filter."""
        # Preserve currently selected file path if possible
        selected_path: Optional[str] = None
        sel = self.tree.selection()
        if sel and sel[0] in self._item_to_file:
            selected_path = self._item_to_file[sel[0]][1].path

        self.tree.delete(*self.tree.get_children())
        self._item_to_group.clear()
        self._item_to_file.clear()

        query = self.search_var.get().strip().lower()
        cat_filter = self.category_var.get()

        reselect_iid: Optional[str] = None

        for group in self._groups:
            if cat_filter != "All" and group.category.value != cat_filter:
                continue

            if query:
                hash_match = (
                    query in group.full_hash.lower()
                    or query in group.group_id.lower()
                )
                file_match = any(
                    query in f.filename.lower() or query in f.path.lower()
                    for f in group.files
                )
                if not (hash_match or file_match):
                    continue

            short_hash = f"{group.group_id} [{group.full_hash[:10]}]"
            parent_iid = self.tree.insert(
                "",
                tk.END,
                text=short_hash,
                values=(
                    group.category.value,
                    f"{group.copy_count} copies",
                    format_bytes(group.file_size),
                    format_bytes(group.wasted_bytes),
                    f"{group.selected_count}/{group.copy_count}",
                ),
                open=True,
                tags=("group_row",),
            )
            self._item_to_group[parent_iid] = group

            for rec in group.files:
                status_text = "🔴 MARKED" if rec.marked_for_removal else "🟢 KEEP"
                row_tag = "marked_row" if rec.marked_for_removal else "keep_row"
                dir_path = os.path.dirname(rec.path)
                mtime_str = datetime.fromtimestamp(rec.mtime).strftime("%Y-%m-%d %H:%M")

                child_iid = self.tree.insert(
                    parent_iid,
                    tk.END,
                    text=status_text,
                    values=(
                        rec.filename,
                        dir_path,
                        mtime_str,
                        format_bytes(rec.size_bytes),
                        "Remove" if rec.marked_for_removal else "Keep",
                    ),
                    tags=(row_tag,),
                )
                self._item_to_file[child_iid] = (group, rec)
                if selected_path and rec.path == selected_path:
                    reselect_iid = child_iid

        if reselect_iid is not None:
            self.tree.selection_set(reselect_iid)
            self.tree.focus(reselect_iid)

    def _on_tree_select(self, _event: tk.Event) -> None:
        sel = self.tree.selection()
        if not sel:
            self._on_select_file(None)
            return
        iid = sel[0]
        if iid in self._item_to_file:
            _, rec = self._item_to_file[iid]
            self._on_select_file(rec)
        else:
            self._on_select_file(None)

    def _on_double_click(self, _event: tk.Event) -> None:
        self.toggle_selected_row()

    def _on_space_key(self, _event: tk.Event) -> str:
        self.toggle_selected_row()
        return "break"

    def toggle_selected_row(self) -> bool:
        """Toggle Keep/Marked state for the currently selected child file row."""
        sel = self.tree.selection()
        if not sel:
            return False
        iid = sel[0]
        if iid not in self._item_to_file:
            return False

        group, rec = self._item_to_file[iid]
        ok, msg = SelectionRulesEngine.toggle_file_mark(group, rec.path)
        if not ok:
            self._on_status_message(msg)
            return False

        # Update child row & parent summary in place without losing focus
        status_text = "🔴 MARKED" if rec.marked_for_removal else "🟢 KEEP"
        row_tag = "marked_row" if rec.marked_for_removal else "keep_row"
        dir_path = os.path.dirname(rec.path)
        mtime_str = datetime.fromtimestamp(rec.mtime).strftime("%Y-%m-%d %H:%M")

        self.tree.item(
            iid,
            text=status_text,
            values=(
                rec.filename,
                dir_path,
                mtime_str,
                format_bytes(rec.size_bytes),
                "Remove" if rec.marked_for_removal else "Keep",
            ),
            tags=(row_tag,),
        )

        parent_iid = self.tree.parent(iid)
        if parent_iid in self._item_to_group:
            self.tree.item(
                parent_iid,
                values=(
                    group.category.value,
                    f"{group.copy_count} copies",
                    format_bytes(group.file_size),
                    format_bytes(group.wasted_bytes),
                    f"{group.selected_count}/{group.copy_count}",
                ),
            )

        action_label = "Marked for removal" if rec.marked_for_removal else "Protected (KEEP)"
        self._on_status_message(f"{action_label}: {rec.filename}")
        self._on_selection_changed()
        return True

    def _handle_clear_selections(self) -> None:
        SelectionRulesEngine.clear_all_selections(self._groups)
        self.refresh_view()
        self._on_selection_changed()
        self._on_status_message("Cleared all file removal selections.")
