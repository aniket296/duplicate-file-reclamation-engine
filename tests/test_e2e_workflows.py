"""Full-stack End-to-End (E2E) GUI-to-scanner workflow and regression tests."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import time
import tkinter as tk
from unittest.mock import patch
import pytest

from src.gui import app as app_mod
from src.gui.app import DuplicateReclaimerApp
from src.models.scanner_models import ReclamationMode, SelectionPolicy
from src.utils import config as config_mod


def _pump_until_scan_done(root: tk.Tk, app: DuplicateReclaimerApp, timeout: float = 10.0) -> None:
    """Pump the Tkinter event loop cleanly until background scanning completes."""
    deadline = time.time() + timeout
    while app._is_scanning and time.time() < deadline:
        root.update()
        time.sleep(0.03)
    # Process any final queued UI events
    for _ in range(5):
        root.update()
        time.sleep(0.02)
    assert not app._is_scanning, "Background scan thread did not finish within timeout"


@pytest.fixture()
def isolated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Boot full DuplicateReclaimerApp pointed at an isolated temporary studio directory."""
    studio_root = tmp_path / ".dup_reclaimer"
    studio_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config_mod, "get_studio_dir", lambda: studio_root)

    root = tk.Tk()
    root.withdraw()
    app = DuplicateReclaimerApp(root)
    try:
        yield root, app, studio_root
    finally:
        try:
            if root.winfo_exists():
                app._on_close()
        except tk.TclError:
            pass


def test_e2e_app_boot_and_clean_shutdown(isolated_app) -> None:
    """App initializes all studio components and shuts down cleanly with zero dangling threads."""
    root, app, _ = isolated_app
    root.update_idletasks()

    assert app.toolbar is not None
    assert app.kpi_strip is not None
    assert app.duplicate_tree is not None
    assert app.waste_charts is not None
    assert app.preview_panel is not None

    app._on_close()
    assert app._poll_after_id is None
    with pytest.raises(tk.TclError):
        root.winfo_exists()
    if app._scan_thread is not None:
        assert not app._scan_thread.is_alive()


def test_e2e_demo_seeder_threaded_scan_and_live_ui_sync(isolated_app) -> None:
    """One-click Demo Seeder -> background 3-stage scan -> live KPI, WasteCharts & Tree sync."""
    root, app, _ = isolated_app

    app._on_seed_demo()
    _pump_until_scan_done(root, app)

    # KPI strip reflects 3 duplicate groups and non-zero reclaimable space
    assert app.kpi_strip.card_groups.value_lbl.cget("text") == "3"
    assert app.kpi_strip.card_reclaimable.value_lbl.cget("text") != "0 B"

    # WasteCharts renders non-empty category waste bars
    assert len(app.waste_charts.canvas.find_all()) > 0
    assert app.waste_charts.total_lbl.cget("text") != "0 B total"

    # DuplicateTree displays exact 3 demo groups and excludes same-size decoys
    parents = app.duplicate_tree.tree.get_children()
    assert len(parents) == 3
    all_shown_files = {
        rec.filename for _, rec in app.duplicate_tree._item_to_file.values()
    }
    assert "same_size_a.bin" not in all_shown_files
    assert "same_size_b.bin" not in all_shown_files
    assert "vacation_01.png" in all_shown_files


def test_e2e_preview_then_quarantine_zero_lock_reclamation(isolated_app) -> None:
    """Previewing a duplicate PNG then quarantining it succeeds with zero Windows file locks."""
    root, app, studio_root = isolated_app

    app._on_seed_demo()
    _pump_until_scan_done(root, app)

    # Select a PNG child row in DuplicateTree to trigger PreviewPanel thumbnail load
    png_iid = None
    for iid, (_, rec) in app.duplicate_tree._item_to_file.items():
        if rec.extension == ".png":
            png_iid = iid
            break
    assert png_iid is not None

    app.duplicate_tree.tree.selection_set(png_iid)
    app.duplicate_tree._on_tree_select(None)
    root.update_idletasks()
    assert app.preview_panel._photo_ref is not None

    # Apply Keep Oldest (marks 5 duplicate copies across 3 groups)
    app._on_apply_policy(SelectionPolicy.KEEP_OLDEST)
    assert sum(g.selected_count for g in app.groups) == 5

    # Execute QUARANTINE reclamation via app controller with mocked modal & messagebox
    class _FakeQuarantineDialog:
        def __init__(self, *_args, **_kwargs) -> None:
            self.chosen_mode = ReclamationMode.QUARANTINE

    with (
        patch.object(app_mod, "ReclamationConfirmDialog", _FakeQuarantineDialog),
        patch.object(app.root, "wait_window", lambda _dlg: None),
        patch.object(app_mod.messagebox, "showinfo"),
    ):
        app._on_reclaim()

    root.update_idletasks()
    assert app.last_reclamation is not None
    assert app.last_reclamation.succeeded_count == 5
    assert app.last_reclamation.failed_count == 0
    assert app.session_reclaimed_files == 5
    assert app.session_reclaimed_bytes > 0
    assert len(app.groups) == 0
    assert len(app.duplicate_tree.tree.get_children()) == 0
    assert app.kpi_strip.card_reclaimed.value_lbl.cget("text") != "0 B"

    # Confirm quarantined files exist under isolated studio_root/quarantine/
    quarantine_files = list((studio_root / "quarantine").rglob("*.*"))
    assert len(quarantine_files) == 5


def test_e2e_ntfs_hardlink_workflow(isolated_app, tmp_path: Path) -> None:
    """Scan fresh duplicates, apply Keep Shortest Path, and deduplicate via NTFS Hardlink."""
    root, app, _ = isolated_app

    hl_ws = tmp_path / "hardlink_ws"
    (hl_ws / "a").mkdir(parents=True)
    (hl_ws / "deep" / "nested" / "folder").mkdir(parents=True)

    payload = b"NTFS_E2E_HARDLINK_PAYLOAD_" * 300
    f_short = hl_ws / "a" / "doc.txt"
    f_deep = hl_ws / "deep" / "nested" / "folder" / "doc_copy.txt"
    f_short.write_bytes(payload)
    f_deep.write_bytes(payload)

    app.target_dirs = [str(hl_ws)]
    app._render_folder_pills()
    app._start_scan()
    _pump_until_scan_done(root, app)

    assert len(app.groups) == 1
    app._on_apply_policy(SelectionPolicy.KEEP_SHORTEST_PATH)
    assert app.groups[0].kept_files[0].path == str(f_short.resolve())

    class _FakeHardlinkDialog:
        def __init__(self, *_args, **_kwargs) -> None:
            self.chosen_mode = ReclamationMode.NTFS_HARDLINK

    with (
        patch.object(app_mod, "ReclamationConfirmDialog", _FakeHardlinkDialog),
        patch.object(app.root, "wait_window", lambda _dlg: None),
        patch.object(app_mod.messagebox, "showinfo"),
    ):
        app._on_reclaim()

    assert app.last_reclamation is not None
    assert app.last_reclamation.succeeded_count == 1
    assert app.last_reclamation.failed_count == 0
    assert f_short.is_file() and f_deep.is_file()
    assert os.stat(f_deep).st_ino == os.stat(f_short).st_ino
    assert f_deep.read_bytes() == payload


def test_e2e_audit_csv_and_json_export_round_trip(isolated_app, tmp_path: Path) -> None:
    """Export Audit CSV and Audit JSON via app handlers and validate round-trip contents."""
    root, app, _ = isolated_app

    app._on_seed_demo()
    _pump_until_scan_done(root, app)
    app._on_apply_policy(SelectionPolicy.KEEP_OLDEST)

    csv_out = tmp_path / "e2e_audit.csv"
    json_out = tmp_path / "e2e_audit.json"

    with patch.object(app_mod.filedialog, "asksaveasfilename", return_value=str(csv_out)):
        app._on_export_csv()

    with patch.object(app_mod.filedialog, "asksaveasfilename", return_value=str(json_out)):
        app._on_export_json()

    # Validate CSV
    assert csv_out.is_file()
    with open(csv_out, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 8
    assert "Group_ID" in rows[0] and "Full_Hash" in rows[0] and "Status" in rows[0]

    # Validate JSON
    assert json_out.is_file()
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["scan_stats"]["files_scanned"] == 13
    assert payload["scan_stats"]["duplicate_groups"] == 3
    assert len(payload["category_waste_bytes"]) == 3
    assert payload["remaining_group_count"] == 3
