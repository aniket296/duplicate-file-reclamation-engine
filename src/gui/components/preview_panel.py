"""Inline Pillow image thumbnail and UTF-8 text verification preview panel."""

from __future__ import annotations

from datetime import datetime
import io
import os
import subprocess
import sys
import tkinter as tk
from tkinter import ttk
from typing import Optional

from PIL import Image, ImageOps, ImageTk

from src.gui.styles import FONTS, PALETTE
from src.models.scanner_models import FileCategory, FileRecord
from src.utils.file_classifier import format_bytes


TEXT_PREVIEW_EXTENSIONS: frozenset[str] = frozenset({
    ".txt", ".md", ".py", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".cs",
    ".go", ".rs", ".json", ".yaml", ".yml", ".xml", ".html", ".css", ".sql",
    ".csv", ".log", ".ini", ".cfg", ".toml", ".bat", ".ps1", ".sh", ".env",
})


class PreviewPanel(tk.Frame):
    """Right-hand file verification panel with metadata, Pillow preview, and text snippet."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(
            parent,
            bg=PALETTE["bg_surface"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=12,
            pady=10,
        )
        self._current_record: Optional[FileRecord] = None
        self._photo_ref: Optional[ImageTk.PhotoImage] = None

        # Header row
        header = tk.Frame(self, bg=PALETTE["bg_surface"])
        header.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            header,
            text="FILE VERIFICATION & PREVIEW",
            bg=PALETTE["bg_surface"],
            fg=PALETTE["text_primary"],
            font=FONTS["section"],
            anchor="w",
        ).pack(side=tk.LEFT)

        self.btn_open_folder = ttk.Button(
            header,
            text="📂 Open Containing Folder",
            style="Secondary.TButton",
            command=self._open_containing_folder,
            state="disabled",
        )
        self.btn_open_folder.pack(side=tk.RIGHT)

        # Metadata card
        meta_frame = tk.Frame(
            self,
            bg=PALETTE["bg_canvas"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=10,
            pady=8,
        )
        meta_frame.pack(fill=tk.X, pady=(0, 8))

        self._meta_vars: dict[str, tk.StringVar] = {}
        fields = [
            ("filename", "File:"),
            ("category", "Category:"),
            ("size", "Exact Size:"),
            ("mtime", "Modified:"),
            ("path", "Full Path:"),
            ("hash", "Digest:"),
        ]
        for row_idx, (key, label_text) in enumerate(fields):
            tk.Label(
                meta_frame,
                text=label_text,
                bg=PALETTE["bg_canvas"],
                fg=PALETTE["text_muted"],
                font=FONTS["small"],
                width=10,
                anchor="w",
            ).grid(row=row_idx, column=0, sticky="nw", pady=1)

            var = tk.StringVar(value="—")
            self._meta_vars[key] = var
            font_choice = FONTS["mono_small"] if key in ("size", "path", "hash") else FONTS["small"]
            fg_choice = PALETTE["violet"] if key == "category" else PALETTE["text_primary"]
            lbl = tk.Label(
                meta_frame,
                textvariable=var,
                bg=PALETTE["bg_canvas"],
                fg=fg_choice,
                font=font_choice,
                anchor="w",
                justify="left",
                wraplength=360,
            )
            lbl.grid(row=row_idx, column=1, sticky="ew", pady=1)

        meta_frame.columnconfigure(1, weight=1)

        # Visual preview container
        self.preview_box = tk.Frame(
            self,
            bg=PALETTE["bg_canvas"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
        )
        self.preview_box.pack(fill=tk.BOTH, expand=True)

        self.image_label = tk.Label(
            self.preview_box,
            bg=PALETTE["bg_canvas"],
            fg=PALETTE["text_muted"],
            font=FONTS["small"],
            text="Select a duplicate file in the tree to inspect metadata & preview.",
            wraplength=340,
            justify="center",
        )
        self.image_label.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.text_widget = tk.Text(
            self.preview_box,
            bg=PALETTE["bg_canvas"],
            fg=PALETTE["text_primary"],
            insertbackground=PALETTE["text_primary"],
            font=FONTS["mono_small"],
            relief="flat",
            wrap="word",
            padx=8,
            pady=8,
            state="disabled",
        )

    def clear_preview(self) -> None:
        """Release any active image reference and reset metadata fields."""
        self._current_record = None
        self._photo_ref = None
        self.btn_open_folder.configure(state="disabled")
        for var in self._meta_vars.values():
            var.set("—")
        self.text_widget.pack_forget()
        self.image_label.configure(
            image="",
            text="Select a duplicate file in the tree to inspect metadata & preview.",
            fg=PALETTE["text_muted"],
        )
        self.image_label.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

    def show_file(self, record: Optional[FileRecord]) -> None:
        """Render metadata and inline preview for `record` without locking the file handle."""
        if record is None:
            self.clear_preview()
            return

        self._current_record = record
        self._photo_ref = None
        self.btn_open_folder.configure(state="normal")

        mtime_str = datetime.fromtimestamp(record.mtime).strftime("%Y-%m-%d %H:%M:%S")
        self._meta_vars["filename"].set(record.filename)
        self._meta_vars["category"].set(record.category.value)
        self._meta_vars["size"].set(f"{format_bytes(record.size_bytes)} ({record.size_bytes:,} bytes)")
        self._meta_vars["mtime"].set(mtime_str)
        self._meta_vars["path"].set(record.path)
        digest_display = record.full_hash if record.full_hash else "(not computed)"
        self._meta_vars["hash"].set(digest_display)

        if not os.path.isfile(record.path):
            self._show_message_preview("File no longer exists on disk.")
            return

        if record.category == FileCategory.IMAGE:
            self._render_image_preview(record.path)
        elif (
            record.extension in TEXT_PREVIEW_EXTENSIONS
            or record.category in (FileCategory.CODE, FileCategory.DOCUMENT)
            and record.extension in TEXT_PREVIEW_EXTENSIONS
        ):
            self._render_text_preview(record.path)
        else:
            self._show_message_preview(
                f"Binary / {record.category.value} File\n\n"
                f"Extension: {record.extension or '(none)'}\n"
                f"Exact Size: {format_bytes(record.size_bytes)}\n\n"
                "Inline visual preview is available for images and UTF-8 text/code files."
            )

    def _render_image_preview(self, file_path: str) -> None:
        """Load image bytes into memory via BytesIO so OS file handles close immediately."""
        try:
            with open(file_path, "rb") as fh:
                raw_bytes = fh.read()
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img = ImageOps.exif_transpose(img)
                img.thumbnail((380, 220), Image.Resampling.LANCZOS)
                copy_img = img.copy()

            photo = ImageTk.PhotoImage(copy_img)
            self._photo_ref = photo
            self.text_widget.pack_forget()
            self.image_label.configure(image=photo, text="")
            self.image_label.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        except Exception as exc:
            self._show_message_preview(f"Unable to render image thumbnail:\n{exc}")

    def _render_text_preview(self, file_path: str, max_bytes: int = 4096) -> None:
        """Display the first 4 KB of a UTF-8 text/code file in a read-only viewer."""
        try:
            with open(file_path, "rb") as fh:
                chunk = fh.read(max_bytes)
            snippet = chunk.decode("utf-8", errors="replace")
            if len(chunk) >= max_bytes:
                snippet += "\n\n... [truncated to first 4 KB]"

            self.image_label.pack_forget()
            self.text_widget.configure(state="normal")
            self.text_widget.delete("1.0", tk.END)
            self.text_widget.insert("1.0", snippet)
            self.text_widget.configure(state="disabled")
            self.text_widget.pack(fill=tk.BOTH, expand=True)
        except Exception as exc:
            self._show_message_preview(f"Unable to read text preview:\n{exc}")

    def _show_message_preview(self, text: str) -> None:
        self._photo_ref = None
        self.text_widget.pack_forget()
        self.image_label.configure(image="", text=text, fg=PALETTE["text_muted"])
        self.image_label.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

    def _open_containing_folder(self) -> None:
        if self._current_record is None:
            return
        file_path = self._current_record.path
        if sys.platform == "win32":
            if os.path.exists(file_path):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(file_path)])
            else:
                folder = os.path.dirname(file_path)
                if os.path.isdir(folder):
                    os.startfile(folder)
        else:
            folder = os.path.dirname(file_path)
            if os.path.isdir(folder):
                subprocess.Popen(["xdg-open", folder])
