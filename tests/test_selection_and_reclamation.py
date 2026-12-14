"""Unit tests for auto-selection policies, Keep-At-Least-One guard, and reclamation modes."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch
import pytest

from src.core.funnel_scanner import FunnelDuplicateScanner
from src.core.reclamation_engine import SpaceReclamationEngine
from src.core.selection_rules import SAFEGUARD_BLOCKED_MSG, SelectionRulesEngine
from src.models.scanner_models import (
    ReclamationMode,
    ScanConfig,
    SelectionPolicy,
)


def _scan_txt_group(workspace: Path):
    groups, _ = FunnelDuplicateScanner().scan(
        ScanConfig(target_dirs=[str(workspace)], include_extensions=[".txt"])
    )
    assert len(groups) == 1
    return groups


def test_all_four_selection_policies(sample_workspace: Path) -> None:
    """All 4 SelectionPolicy rules pick the expected single winner to keep."""
    groups = _scan_txt_group(sample_workspace)

    # KEEP_OLDEST -> doc_oldest.txt (age 30d)
    marked = SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)
    assert marked == 2
    assert len(groups[0].kept_files) == 1
    assert groups[0].kept_files[0].filename == "doc_oldest.txt"

    # KEEP_NEWEST -> doc_newest.txt (age 1d)
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_NEWEST)
    assert groups[0].kept_files[0].filename == "doc_newest.txt"

    # KEEP_SHORTEST_PATH -> short/doc_oldest.txt
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_SHORTEST_PATH)
    assert groups[0].kept_files[0].filename == "doc_oldest.txt"

    # KEEP_DEEPEST_PATH -> deep/nested/folder/path/doc_newest.txt
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_DEEPEST_PATH)
    assert groups[0].kept_files[0].filename == "doc_newest.txt"

    # Clear all selections
    SelectionRulesEngine.clear_all_selections(groups)
    assert groups[0].selected_count == 0


def test_keep_at_least_one_toggle_and_reclaim_guard(sample_workspace: Path) -> None:
    """Keep-At-Least-One guard blocks marking the final kept copy and blocks unsafe reclaim."""
    groups = _scan_txt_group(sample_workspace)
    group = groups[0]
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)

    kept_file = group.kept_files[0]
    ok, msg = SelectionRulesEngine.toggle_file_mark(group, kept_file.path)
    assert ok is False
    assert msg == SAFEGUARD_BLOCKED_MSG
    assert kept_file.marked_for_removal is False

    # Manually violate invariant and verify reclamation engine refuses to proceed
    for rec in group.files:
        rec.marked_for_removal = True

    assert SelectionRulesEngine.validate_keep_one_invariant(groups) == [group.group_id]
    with pytest.raises(ValueError, match="Keep-At-Least-One"):
        SpaceReclamationEngine().reclaim(groups, ReclamationMode.PERMANENT_DELETE)


def test_reclamation_quarantine_mode(sample_workspace: Path, tmp_path: Path) -> None:
    """Quarantine mode moves marked duplicates into a timestamped folder without overwriting."""
    groups = _scan_txt_group(sample_workspace)
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)
    expected_reclaimed = groups[0].selected_bytes
    kept_path = groups[0].kept_files[0].path

    quarantine_root = tmp_path / "quarantine_test"
    res = SpaceReclamationEngine().reclaim(
        groups,
        mode=ReclamationMode.QUARANTINE,
        quarantine_dir=str(quarantine_root),
    )

    assert res.succeeded_count == 2
    assert res.failed_count == 0
    assert res.reclaimed_bytes == expected_reclaimed
    assert Path(kept_path).is_file()
    assert len(groups) == 0  # Group pruned since only 1 copy remains
    for item in res.items:
        assert item.success is True
        assert item.target_path is not None
        assert Path(item.target_path).is_file()
        assert not Path(item.path).exists()


def test_reclamation_ntfs_hardlink_mode(sample_workspace: Path) -> None:
    """NTFS Hardlink mode links duplicates to the master inode while preserving all paths."""
    groups = _scan_txt_group(sample_workspace)
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)
    kept_path = groups[0].kept_files[0].path
    marked_paths = [f.path for f in groups[0].files if f.marked_for_removal]
    expected_reclaimed = groups[0].selected_bytes

    res = SpaceReclamationEngine().reclaim(groups, mode=ReclamationMode.NTFS_HARDLINK)

    assert res.succeeded_count == 2
    assert res.failed_count == 0
    assert res.reclaimed_bytes == expected_reclaimed

    master_ino = os.stat(kept_path).st_ino
    master_content = Path(kept_path).read_bytes()
    for dup_path in marked_paths:
        assert Path(dup_path).is_file()
        assert os.stat(dup_path).st_ino == master_ino
        assert Path(dup_path).read_bytes() == master_content


def test_reclamation_permanent_delete_mode(sample_workspace: Path) -> None:
    """Permanent Delete removes marked copies and keeps the master intact."""
    groups = _scan_txt_group(sample_workspace)
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_NEWEST)
    kept_path = groups[0].kept_files[0].path
    marked_paths = [f.path for f in groups[0].files if f.marked_for_removal]

    res = SpaceReclamationEngine().reclaim(groups, mode=ReclamationMode.PERMANENT_DELETE)

    assert res.succeeded_count == 2
    assert res.failed_count == 0
    assert Path(kept_path).is_file()
    for p in marked_paths:
        assert not Path(p).exists()


def test_reclamation_recycle_bin_mode_mocked(sample_workspace: Path) -> None:
    """Recycle Bin mode delegates cleanly to send2trash for every marked file."""
    groups = _scan_txt_group(sample_workspace)
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)
    marked_paths = [f.path for f in groups[0].files if f.marked_for_removal]

    with patch("src.core.reclamation_engine.send2trash.send2trash") as mock_trash:
        res = SpaceReclamationEngine().reclaim(groups, mode=ReclamationMode.RECYCLE_BIN)

    assert res.succeeded_count == 2
    assert res.failed_count == 0
    assert mock_trash.call_count == 2
    called_paths = {call.args[0] for call in mock_trash.call_args_list}
    assert called_paths == set(marked_paths)
