"""Deep-coverage backend edge-case tests for scanner, selection, and reclamation."""

from __future__ import annotations

import os
from pathlib import Path
import threading
import time
from unittest.mock import patch
import pytest

from src.core.funnel_scanner import FunnelDuplicateScanner
from src.core.reclamation_engine import SpaceReclamationEngine
from src.core.selection_rules import SAFEGUARD_BLOCKED_MSG, SelectionRulesEngine
from src.models.scanner_models import (
    HashAlgorithm,
    ReclamationMode,
    ScanConfig,
    ScanProgress,
    SelectionPolicy,
)


# =============================================================================
# 1.1 3-Stage Funnel Scanner Edge Cases
# =============================================================================


@pytest.mark.parametrize(
    "algorithm",
    [HashAlgorithm.SHA256, HashAlgorithm.MD5, HashAlgorithm.BLAKE2B],
)
def test_stage2_vs_stage3_single_middle_byte_collision(
    tmp_path: Path, algorithm: HashAlgorithm
) -> None:
    """Two 32 KB files with identical 8 KB head & tail but 1 middle byte differing
    must pass Stage 1 & Stage 2 and be eliminated by Stage 3 full cryptographic hash.
    """
    head = b"A" * 8192
    tail = b"Z" * 8192
    mid_len = 32768 - 16384
    mid_1 = (b"M" * (mid_len // 2)) + b"\x01" + (b"M" * (mid_len - mid_len // 2 - 1))
    mid_2 = (b"M" * (mid_len // 2)) + b"\x02" + (b"M" * (mid_len - mid_len // 2 - 1))

    f1 = tmp_path / "collision_1.bin"
    f2 = tmp_path / "collision_2.bin"
    f1.write_bytes(head + mid_1 + tail)
    f2.write_bytes(head + mid_2 + tail)
    assert f1.stat().st_size == 32768
    assert f2.stat().st_size == 32768

    groups, stats = FunnelDuplicateScanner().scan(
        ScanConfig(target_dirs=[str(tmp_path)], algorithm=algorithm)
    )

    assert stats.files_scanned == 2
    assert stats.size_candidates == 2
    assert stats.partial_candidates == 2  # Passed Stage 2 head+tail hash
    assert len(groups) == 0               # Eliminated by Stage 3 full hash
    assert stats.duplicate_groups == 0


def test_overlapping_and_nested_target_directories(tmp_path: Path) -> None:
    """Passing parent and nested child dirs must never double-count or self-duplicate."""
    sub = tmp_path / "subdir" / "nested"
    sub.mkdir(parents=True)
    (tmp_path / "root_unique.txt").write_bytes(b"ROOT_ONLY_CONTENT")
    (sub / "child_unique.txt").write_bytes(b"CHILD_ONLY_CONTENT")
    (tmp_path / "dup_a.txt").write_bytes(b"SHARED_BYTES_12345")
    (sub / "dup_b.txt").write_bytes(b"SHARED_BYTES_12345")

    groups, stats = FunnelDuplicateScanner().scan(
        ScanConfig(target_dirs=[str(tmp_path), str(tmp_path / "subdir"), str(sub)])
    )

    assert stats.files_scanned == 4
    assert len(groups) == 1
    assert groups[0].copy_count == 2
    names = {f.filename for f in groups[0].files}
    assert names == {"dup_a.txt", "dup_b.txt"}


def test_zero_byte_boundary_filter(tmp_path: Path) -> None:
    """ignore_zero_byte=True skips 0-byte duplicates; False + min_size=0 includes them."""
    (tmp_path / "z1.txt").write_bytes(b"")
    (tmp_path / "z2.txt").write_bytes(b"")

    g_skip, s_skip = FunnelDuplicateScanner().scan(
        ScanConfig(target_dirs=[str(tmp_path)], ignore_zero_byte=True, min_size_bytes=0)
    )
    assert len(g_skip) == 0
    assert s_skip.files_scanned == 0

    g_inc, s_inc = FunnelDuplicateScanner().scan(
        ScanConfig(target_dirs=[str(tmp_path)], ignore_zero_byte=False, min_size_bytes=0)
    )
    assert len(g_inc) == 1
    assert g_inc[0].copy_count == 2
    assert g_inc[0].file_size == 0
    assert s_inc.files_scanned == 2


def test_case_insensitive_extensions_and_exclusions(tmp_path: Path) -> None:
    """Extension filter and excluded directories match case-insensitively on Windows."""
    payload = b"IMG_BYTES_999" * 20
    (tmp_path / "photo_a.JPG").write_bytes(payload)
    (tmp_path / "photo_b.jpg").write_bytes(payload)
    (tmp_path / "icon_a.PNG").write_bytes(b"PNG_DATA" * 30)
    (tmp_path / "icon_b.png").write_bytes(b"PNG_DATA" * 30)
    (tmp_path / "note_a.txt").write_bytes(payload)
    (tmp_path / "note_b.txt").write_bytes(payload)

    # Mixed-case excluded dirs containing duplicates that must be ignored
    for ex_dir in (".GIT", ".Venv", "Node_Modules", "__PYCACHE__"):
        d = tmp_path / ex_dir
        d.mkdir()
        (d / "ignored.jpg").write_bytes(payload)

    groups, stats = FunnelDuplicateScanner().scan(
        ScanConfig(
            target_dirs=[str(tmp_path)],
            include_extensions=[".jpg", ".png"],
        )
    )

    assert stats.files_scanned == 4
    assert len(groups) == 2
    all_exts = {f.extension for g in groups for f in g.files}
    assert all_exts == {".jpg", ".png"}


def test_permission_error_recorded_and_scan_continues(tmp_path: Path) -> None:
    """PermissionError on one candidate increments skipped_errors without aborting scan."""
    payload_good = b"GOOD_DUP" * 100
    payload_bad = b"BAD_DUP_" * 100
    (tmp_path / "good_1.txt").write_bytes(payload_good)
    (tmp_path / "good_2.txt").write_bytes(payload_good)
    bad_1 = tmp_path / "locked_1.txt"
    bad_2 = tmp_path / "locked_2.txt"
    bad_1.write_bytes(payload_bad)
    bad_2.write_bytes(payload_bad)

    from src.core import funnel_scanner as fs_mod

    orig_partial = fs_mod.compute_partial_hash

    def _flaky_partial(path: str, chunk_size: int = 8192) -> str:
        if os.path.basename(path) == "locked_1.txt":
            raise PermissionError("Simulated OS file lock")
        return orig_partial(path, chunk_size=chunk_size)

    with patch.object(fs_mod, "compute_partial_hash", side_effect=_flaky_partial):
        groups, stats = FunnelDuplicateScanner().scan(
            ScanConfig(target_dirs=[str(tmp_path)], max_workers=2)
        )

    assert stats.skipped_errors >= 1
    assert len(groups) == 1
    assert {f.filename for f in groups[0].files} == {"good_1.txt", "good_2.txt"}


def test_cooperative_cancellation_via_progress_callback(tmp_path: Path) -> None:
    """Setting cancel_event from progress_cb aborts the scan cleanly."""
    payload = b"CANCEL_ME" * 200
    for i in range(60):
        (tmp_path / f"f_{i:03d}.bin").write_bytes(payload)

    cancel_event = threading.Event()
    seen_stages: list[str] = []

    def _on_progress(prog: ScanProgress) -> None:
        seen_stages.append(prog.stage)
        if prog.stage in ("DISCOVERY", "PARTIAL_HASH") and prog.processed > 0:
            cancel_event.set()

    groups, stats = FunnelDuplicateScanner().scan(
        ScanConfig(target_dirs=[str(tmp_path)], max_workers=2),
        progress_cb=_on_progress,
        cancel_event=cancel_event,
    )

    assert stats.cancelled is True
    assert groups == []
    assert "CANCELLED" in seen_stages


# =============================================================================
# 1.2 Selection Rules & Space Reclamation Edge Cases
# =============================================================================


def test_selection_policies_and_tie_breaking(tmp_path: Path) -> None:
    """Verify all 4 policies and deterministic tie-breaking across 4 copies."""
    now = time.time()
    payload = b"POLICY_TEST_BYTES" * 50

    files_spec = [
        ("a/old_short.txt", now - 5000),
        ("aa/bb/old_deep.txt", now - 5000),   # Tie on oldest mtime -> shorter path wins
        ("m/mid.txt", now - 2500),
        ("deep/very/nested/folder/newest.txt", now - 100),
    ]
    for rel, ts in files_spec:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(payload)
        os.utime(p, (ts, ts))

    groups, _ = FunnelDuplicateScanner().scan(ScanConfig(target_dirs=[str(tmp_path)]))
    assert len(groups) == 1

    # KEEP_OLDEST tie-break -> shortest path among oldest -> old_short.txt
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)
    assert groups[0].kept_files[0].filename == "old_short.txt"

    # KEEP_NEWEST -> newest.txt
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_NEWEST)
    assert groups[0].kept_files[0].filename == "newest.txt"

    # KEEP_SHORTEST_PATH -> m/mid.txt (shortest relative path)
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_SHORTEST_PATH)
    assert groups[0].kept_files[0].filename == "mid.txt"

    # KEEP_DEEPEST_PATH -> deep/very/nested/folder/newest.txt
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_DEEPEST_PATH)
    assert groups[0].kept_files[0].filename == "newest.txt"


def test_keep_at_least_one_guard_protects_disk_files(tmp_path: Path) -> None:
    """Both toggle_file_mark and reclaim refuse to touch files if 0 copies remain kept."""
    f1 = tmp_path / "copy1.txt"
    f2 = tmp_path / "copy2.txt"
    f1.write_bytes(b"PROTECT_ME" * 20)
    f2.write_bytes(b"PROTECT_ME" * 20)

    groups, _ = FunnelDuplicateScanner().scan(ScanConfig(target_dirs=[str(tmp_path)]))
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)

    kept = groups[0].kept_files[0]
    ok, msg = SelectionRulesEngine.toggle_file_mark(groups[0], kept.path)
    assert ok is False
    assert msg == SAFEGUARD_BLOCKED_MSG
    assert kept.marked_for_removal is False

    # Force violation and verify zero disk mutations
    for rec in groups[0].files:
        rec.marked_for_removal = True

    with pytest.raises(ValueError, match="Keep-At-Least-One"):
        SpaceReclamationEngine().reclaim(groups, ReclamationMode.PERMANENT_DELETE)

    assert f1.is_file()
    assert f2.is_file()


def test_quarantine_same_basename_collision_resolution(tmp_path: Path) -> None:
    """Quarantining files with identical parent+basename resolves collisions without overwrite."""
    payload = b"PHOTO_COLLISION_BYTES" * 40
    # Two different subdirectories sharing the exact same leaf dir name & filename!
    p_keep = tmp_path / "master" / "photo.png"
    p_dup1 = tmp_path / "branch_1" / "shared" / "photo.png"
    p_dup2 = tmp_path / "branch_2" / "shared" / "photo.png"

    for idx, p in enumerate((p_keep, p_dup1, p_dup2)):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(payload)
        os.utime(p, (1000 + idx * 100, 1000 + idx * 100))

    groups, _ = FunnelDuplicateScanner().scan(ScanConfig(target_dirs=[str(tmp_path)]))
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)

    q_dir = tmp_path / "quarantine"
    res = SpaceReclamationEngine().reclaim(
        groups, mode=ReclamationMode.QUARANTINE, quarantine_dir=str(q_dir)
    )

    assert res.succeeded_count == 2
    assert res.failed_count == 0
    assert p_keep.is_file()
    assert not p_dup1.exists()
    assert not p_dup2.exists()

    dest_paths = [Path(item.target_path) for item in res.items if item.target_path]
    assert len(dest_paths) == 2
    assert len(set(dest_paths)) == 2  # Distinct non-overwritten quarantine paths
    assert all(dp.is_file() and dp.read_bytes() == payload for dp in dest_paths)


def test_ntfs_hardlink_dedup_idempotency_and_rollback(tmp_path: Path) -> None:
    """NTFS Hardlink matches st_ino, skips already-hardlinked files, and rolls back on OSError."""
    payload = b"HARDLINK_CONTENT_DATA" * 100
    f_master = tmp_path / "master.bin"
    f_dup = tmp_path / "dup.bin"
    f_master.write_bytes(payload)
    f_dup.write_bytes(payload)
    os.utime(f_master, (1000, 1000))
    os.utime(f_dup, (2000, 2000))

    # 1. Cross-volume OSError rollback test first (before linking)
    groups_err, _ = FunnelDuplicateScanner().scan(ScanConfig(target_dirs=[str(tmp_path)]))
    SelectionRulesEngine.apply_policy(groups_err, SelectionPolicy.KEEP_OLDEST)

    with patch("src.core.reclamation_engine.os.link", side_effect=OSError("Cross-device link")):
        err_res = SpaceReclamationEngine().reclaim(groups_err, ReclamationMode.NTFS_HARDLINK)

    assert err_res.succeeded_count == 0
    assert err_res.failed_count == 1
    assert err_res.items[0].success is False
    # Backup must have been restored cleanly with no leftover .hardlink_tmp
    assert f_dup.is_file() and f_dup.read_bytes() == payload
    assert not list(tmp_path.glob("*.hardlink_tmp"))

    # 2. Real NTFS hardlink deduplication
    groups_ok, _ = FunnelDuplicateScanner().scan(ScanConfig(target_dirs=[str(tmp_path)]))
    SelectionRulesEngine.apply_policy(groups_ok, SelectionPolicy.KEEP_OLDEST)
    ok_res = SpaceReclamationEngine().reclaim(groups_ok, ReclamationMode.NTFS_HARDLINK)

    assert ok_res.succeeded_count == 1
    assert ok_res.reclaimed_bytes == len(payload)
    assert f_master.is_file() and f_dup.is_file()
    assert os.stat(f_dup).st_ino == os.stat(f_master).st_ino
    assert f_dup.read_bytes() == payload

    # 3. Re-running hardlink on already-hardlinked files skips cleanly without deleting data
    groups_again, _ = FunnelDuplicateScanner().scan(ScanConfig(target_dirs=[str(tmp_path)]))
    SelectionRulesEngine.apply_policy(groups_again, SelectionPolicy.KEEP_OLDEST)
    again_res = SpaceReclamationEngine().reclaim(groups_again, ReclamationMode.NTFS_HARDLINK)

    assert again_res.succeeded_count == 1
    assert again_res.reclaimed_bytes == 0  # Already hardlinked -> 0 new bytes
    assert f_master.is_file() and f_dup.is_file()
    assert f_dup.read_bytes() == payload


def test_recycle_bin_partial_failure_isolation(tmp_path: Path) -> None:
    """When send2trash fails on 1 of 2 marked files, succeeded/failed counts & bytes isolate cleanly."""
    payload = b"RECYCLE_ISOLATION" * 50
    for idx, name in enumerate(("keep.txt", "del_ok.txt", "del_fail.txt")):
        p = tmp_path / name
        p.write_bytes(payload)
        os.utime(p, (1000 + idx * 100, 1000 + idx * 100))

    groups, _ = FunnelDuplicateScanner().scan(ScanConfig(target_dirs=[str(tmp_path)]))
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)

    def _partial_trash(path: str) -> None:
        if os.path.basename(path) == "del_fail.txt":
            raise OSError("Simulated Recycle Bin lock")

    with patch("src.core.reclamation_engine.send2trash.send2trash", side_effect=_partial_trash):
        res = SpaceReclamationEngine().reclaim(groups, ReclamationMode.RECYCLE_BIN)

    assert res.processed_count == 2
    assert res.succeeded_count == 1
    assert res.failed_count == 1
    assert res.reclaimed_bytes == len(payload)
    # Group still has 2 files (keep.txt + del_fail.txt) so it survives pruning
    assert len(groups) == 1
    assert groups[0].copy_count == 2
