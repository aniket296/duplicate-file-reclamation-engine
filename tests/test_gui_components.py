"""Automated Tkinter/TTK frontend component, canvas chart, and zero-lock preview tests."""

from __future__ import annotations

import os
from pathlib import Path
import tkinter as tk
from PIL import Image
import pytest

from src.core.selection_rules import SAFEGUARD_BLOCKED_MSG, SelectionRulesEngine
from src.gui.components.duplicate_tree import DuplicateTreePanel
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.preview_panel import PreviewPanel
from src.gui.components.toolbar import StudioToolbar
from src.gui.components.waste_charts import WasteChartsPanel
from src.gui.styles import apply_studio_theme
from src.models.scanner_models import (
    DuplicateGroup,
    FileCategory,
    FileRecord,
    HashAlgorithm,
    SelectionPolicy,
)


@pytest.fixture()
def tk_root():
    """Provide a hidden Tk root window and guarantee clean destruction."""
    root = tk.Tk()
    root.withdraw()
    apply_studio_theme(root)
    try:
        yield root
    finally:
        root.update_idletasks()
        root.destroy()


# =============================================================================
# 2.1 Toolbar & Reclamation KPI Strip
# =============================================================================


def test_toolbar_callbacks_controls_and_scanning_state(tk_root: tk.Tk) -> None:
    """All toolbar buttons, dropdowns, min-size input, and scanning lock states work cleanly."""
    events: list[str] = []
    applied_policies: list[SelectionPolicy] = []

    toolbar = StudioToolbar(
        tk_root,
        on_add_folder=lambda: events.append("add_folder"),
        on_clear_folders=lambda: events.append("clear_folders"),
        on_seed_demo=lambda: events.append("seed_demo"),
        on_toggle_scan=lambda: events.append("toggle_scan"),
        on_apply_policy=lambda p: applied_policies.append(p),
        on_reclaim=lambda: events.append("reclaim"),
        on_export_csv=lambda: events.append("export_csv"),
        on_export_json=lambda: events.append("export_json"),
    )
    toolbar.pack(fill=tk.X)
    tk_root.update_idletasks()

    # Invoke every button callback
    toolbar.btn_add_folder.invoke()
    toolbar.btn_clear_folders.invoke()
    toolbar.btn_seed_demo.invoke()
    toolbar.btn_scan.invoke()
    toolbar.btn_reclaim.invoke()
    toolbar.btn_export_csv.invoke()
    toolbar.btn_export_json.invoke()

    assert events == [
        "add_folder",
        "clear_folders",
        "seed_demo",
        "toggle_scan",
        "reclaim",
        "export_csv",
        "export_json",
    ]

    # Verify Hash Algorithm selection
    toolbar.algo_var.set("MD5")
    assert toolbar.get_selected_algorithm() == HashAlgorithm.MD5
    toolbar.algo_var.set("BLAKE2b")
    assert toolbar.get_selected_algorithm() == HashAlgorithm.BLAKE2B
    toolbar.algo_var.set("SHA-256")
    assert toolbar.get_selected_algorithm() == HashAlgorithm.SHA256

    # Verify Min Size KB parsing (positive, zero, and malformed)
    toolbar.min_kb_var.set("10")
    assert toolbar.get_min_size_bytes() == 10240
    toolbar.min_kb_var.set("0")
    assert toolbar.get_min_size_bytes() == 1
    toolbar.min_kb_var.set("not-a-number")
    assert toolbar.get_min_size_bytes() == 1

    # Verify Auto-Select Policy apply
    toolbar.policy_var.set(SelectionPolicy.KEEP_NEWEST.value)
    toolbar.btn_apply_rule.invoke()
    assert applied_policies == [SelectionPolicy.KEEP_NEWEST]

    # Verify scanning lock/unlock state transitions
    toolbar.set_scanning_state(True)
    tk_root.update_idletasks()
    assert "Cancel" in str(toolbar.btn_scan.cget("text"))
    assert str(toolbar.btn_reclaim.cget("state")) == "disabled"

    toolbar.set_scanning_state(False)
    tk_root.update_idletasks()
    assert "Start Scan" in str(toolbar.btn_scan.cget("text"))
    assert str(toolbar.btn_reclaim.cget("state")) == "normal"


def test_kpi_strip_updates_across_byte_scales(tk_root: tk.Tk) -> None:
    """KpiStrip renders idle, active, MB, and GB telemetry cleanly with zero Tcl errors."""
    kpi = KpiStrip(tk_root)
    kpi.pack(fill=tk.X)
    tk_root.update_idletasks()

    # Idle
    kpi.update_metrics(
        files_scanned=0,
        duration_seconds=0.0,
        duplicate_groups=0,
        duplicate_files=0,
        reclaimable_bytes=0,
        selected_count=0,
        selected_bytes=0,
        session_reclaimed_bytes=0,
        session_reclaimed_files=0,
    )
    tk_root.update_idletasks()
    assert kpi.card_scanned.value_lbl.cget("text") == "0"
    assert kpi.card_reclaimable.value_lbl.cget("text") == "0 B"

    # Large MB / GB values
    kpi.update_metrics(
        files_scanned=42_500,
        duration_seconds=1.85,
        duplicate_groups=312,
        duplicate_files=980,
        reclaimable_bytes=3 * 1024 * 1024 * 1024,  # 3.00 GB
        selected_count=668,
        selected_bytes=512 * 1024 * 1024,          # 512.00 MB
        session_reclaimed_bytes=2 * 1024 * 1024 * 1024,
        session_reclaimed_files=410,
    )
    tk_root.update_idletasks()
    assert kpi.card_scanned.value_lbl.cget("text") == "42,500"
    assert "3.00 GB" in kpi.card_reclaimable.value_lbl.cget("text")
    assert "512.00 MB" in kpi.card_selected.value_lbl.cget("text")
    assert "2.00 GB" in kpi.card_reclaimed.value_lbl.cget("text")


# =============================================================================
# 2.2 Category Waste Bar Chart & Inline Preview Panel
# =============================================================================


def test_waste_charts_canvas_resilience_and_extreme_resizes(tk_root: tk.Tk) -> None:
    """WasteChartsPanel handles empty, zero-byte, and 7-category maps across extreme resizes."""
    chart = WasteChartsPanel(tk_root)
    chart.pack(fill=tk.BOTH, expand=True)
    tk_root.update_idletasks()

    # Empty map
    chart.update_data({})
    tk_root.update_idletasks()
    assert "0 B" in chart.total_lbl.cget("text")

    # Zero-byte categories only
    chart.update_data({"Images": 0, "Documents": 0, "Code": 0})
    tk_root.update_idletasks()
    assert "0 B" in chart.total_lbl.cget("text")

    # All 7 categories populated
    all_cats = {
        FileCategory.IMAGE.value: 15_000_000,
        FileCategory.VIDEO.value: 85_000_000,
        FileCategory.AUDIO.value: 4_500_000,
        FileCategory.DOCUMENT.value: 2_200_000,
        FileCategory.ARCHIVE.value: 32_000_000,
        FileCategory.CODE.value: 650_000,
        FileCategory.OTHER.value: 120_000,
    }
    chart.update_data(all_cats)
    tk_root.update_idletasks()
    assert len(chart.canvas.find_all()) > 0

    # Extreme resize events (width=1, height=1 and width=800, height=220)
    for w, h in ((1, 1), (40, 20), (800, 220)):
        chart.canvas.configure(width=w, height=h)
        chart.canvas.event_generate("<Configure>", width=w, height=h)
        tk_root.update_idletasks()
        assert len(chart.canvas.find_all()) > 0


def test_preview_panel_zero_file_lock_and_all_file_types(
    tk_root: tk.Tk, tmp_path: Path
) -> None:
    """PreviewPanel must never lock previewed PNGs and must handle text, binary, and missing files."""
    panel = PreviewPanel(tk_root)
    panel.pack(fill=tk.BOTH, expand=True)
    tk_root.update_idletasks()

    # 1. Real Pillow PNG image -> verify os.remove() succeeds while thumbnail is displayed
    png_path = tmp_path / "preview_target.png"
    Image.new("RGB", (240, 160), (139, 92, 246)).save(png_path, format="PNG")
    img_rec = FileRecord(
        path=str(png_path),
        filename=png_path.name,
        extension=".png",
        category=FileCategory.IMAGE,
        size_bytes=png_path.stat().st_size,
        mtime=1700000000.0,
        ctime=1700000000.0,
        full_hash="a" * 64,
    )
    panel.show_file(img_rec)
    tk_root.update_idletasks()
    assert panel._photo_ref is not None

    # Critical Windows file-lock assertion: delete immediately while thumbnail is still shown
    os.remove(png_path)
    assert not png_path.exists()

    # 2. UTF-8 Python/Markdown text snippet preview
    py_path = tmp_path / "sample.py"
    py_path.write_text("def hello() -> str:\n    return 'basalt-violet'\n", encoding="utf-8")
    py_rec = FileRecord(
        path=str(py_path),
        filename=py_path.name,
        extension=".py",
        category=FileCategory.CODE,
        size_bytes=py_path.stat().st_size,
        mtime=1700000000.0,
        ctime=1700000000.0,
        full_hash="b" * 64,
    )
    panel.show_file(py_rec)
    tk_root.update_idletasks()
    snippet = panel.text_widget.get("1.0", tk.END)
    assert "basalt-violet" in snippet

    # 3. Binary file summary preview
    bin_path = tmp_path / "archive.bin"
    bin_path.write_bytes(b"\x00\x01\x02\x03" * 256)
    bin_rec = FileRecord(
        path=str(bin_path),
        filename=bin_path.name,
        extension=".bin",
        category=FileCategory.OTHER,
        size_bytes=bin_path.stat().st_size,
        mtime=1700000000.0,
        ctime=1700000000.0,
        full_hash="c" * 64,
    )
    panel.show_file(bin_rec)
    tk_root.update_idletasks()
    assert "Binary" in str(panel.image_label.cget("text"))

    # 4. Deleted / missing path graceful fallback
    missing_rec = FileRecord(
        path=str(tmp_path / "does_not_exist.png"),
        filename="does_not_exist.png",
        extension=".png",
        category=FileCategory.IMAGE,
        size_bytes=1234,
        mtime=1700000000.0,
        ctime=1700000000.0,
        full_hash="d" * 64,
    )
    panel.show_file(missing_rec)
    tk_root.update_idletasks()
    assert "no longer exists" in str(panel.image_label.cget("text")).lower()

    panel.clear_preview()
    tk_root.update_idletasks()
    assert panel._photo_ref is None


# =============================================================================
# 2.3 Grouped Duplicate Explorer Tree
# =============================================================================


def test_duplicate_tree_filters_selection_and_keep_one_guard(tk_root: tk.Tk) -> None:
    """DuplicateTreePanel filters by search/category and enforces Keep-At-Least-One on toggle."""
    selected_records: list[FileRecord | None] = []
    status_messages: list[str] = []
    selection_changes: list[int] = []

    tree_panel = DuplicateTreePanel(
        tk_root,
        on_select_file=lambda rec: selected_records.append(rec),
        on_selection_changed=lambda: selection_changes.append(1),
        on_status_message=lambda msg: status_messages.append(msg),
    )
    tree_panel.pack(fill=tk.BOTH, expand=True)

    g_img = DuplicateGroup(
        group_id="GRP-0001",
        full_hash="aa11223344556677",
        algorithm=HashAlgorithm.SHA256,
        file_size=4096,
        category=FileCategory.IMAGE,
        files=[
            FileRecord("C:/photos/alpha.png", "alpha.png", ".png", FileCategory.IMAGE, 4096, 100.0, 100.0),
            FileRecord("C:/backup/alpha_copy.png", "alpha_copy.png", ".png", FileCategory.IMAGE, 4096, 200.0, 200.0),
        ],
    )
    g_doc = DuplicateGroup(
        group_id="GRP-0002",
        full_hash="bb99887766554433",
        algorithm=HashAlgorithm.SHA256,
        file_size=2048,
        category=FileCategory.DOCUMENT,
        files=[
            FileRecord("C:/docs/spec.md", "spec.md", ".md", FileCategory.DOCUMENT, 2048, 100.0, 100.0),
            FileRecord("C:/archive/spec.md", "spec.md", ".md", FileCategory.DOCUMENT, 2048, 200.0, 200.0),
        ],
    )
    g_code = DuplicateGroup(
        group_id="GRP-0003",
        full_hash="cc55667788990011",
        algorithm=HashAlgorithm.SHA256,
        file_size=1024,
        category=FileCategory.CODE,
        files=[
            FileRecord("C:/src/utils.py", "utils.py", ".py", FileCategory.CODE, 1024, 100.0, 100.0),
            FileRecord("C:/old_src/utils.py", "utils.py", ".py", FileCategory.CODE, 1024, 200.0, 200.0),
        ],
    )
    groups = [g_img, g_doc, g_code]
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)

    tree_panel.set_groups(groups)
    tk_root.update_idletasks()
    assert len(tree_panel.tree.get_children()) == 3

    # Search by filename
    tree_panel.search_var.set("utils.py")
    tk_root.update_idletasks()
    assert len(tree_panel.tree.get_children()) == 1

    # Search by hash prefix
    tree_panel.search_var.set("bb998877")
    tk_root.update_idletasks()
    assert len(tree_panel.tree.get_children()) == 1

    # Search by path segment
    tree_panel.search_var.set("backup")
    tk_root.update_idletasks()
    assert len(tree_panel.tree.get_children()) == 1

    # Category filter
    tree_panel.search_var.set("")
    tree_panel.category_var.set(FileCategory.IMAGE.value)
    tree_panel.refresh_view()
    tk_root.update_idletasks()
    assert len(tree_panel.tree.get_children()) == 1

    # Reset category to All
    tree_panel.category_var.set("All")
    tree_panel.refresh_view()
    tk_root.update_idletasks()
    parents = tree_panel.tree.get_children()
    assert len(parents) == 3

    # Attempt to mark the ONLY kept copy in GRP-0001 -> must be blocked by Keep-At-Least-One guard
    children_grp1 = tree_panel.tree.get_children(parents[0])
    assert len(children_grp1) == 2
    tree_panel.tree.selection_set(children_grp1[0])  # alpha.png (KEEP)
    tk_root.update_idletasks()
    ok_blocked = tree_panel.toggle_selected_row()
    assert ok_blocked is False
    assert status_messages[-1] == SAFEGUARD_BLOCKED_MSG
    assert g_img.files[0].marked_for_removal is False

    # Unmarking the marked copy (alpha_copy.png) succeeds
    tree_panel.tree.selection_set(children_grp1[1])
    ok_unmark = tree_panel.toggle_selected_row()
    assert ok_unmark is True
    assert g_img.files[1].marked_for_removal is False

    # Clear Selections unmarks everything across all groups
    tree_panel.btn_clear.invoke()
    tk_root.update_idletasks()
    assert all(g.selected_count == 0 for g in groups)
