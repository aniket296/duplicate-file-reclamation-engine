"""Unit tests for the 3-stage multi-threaded cryptographic funnel scanner."""

from __future__ import annotations

from pathlib import Path
import threading
import pytest

from src.core.funnel_scanner import (
    FunnelDuplicateScanner,
    compute_full_hash,
    compute_partial_hash,
)
from src.models.scanner_models import HashAlgorithm, ScanConfig, ScanProgress


@pytest.mark.parametrize(
    "algorithm",
    [HashAlgorithm.SHA256, HashAlgorithm.MD5, HashAlgorithm.BLAKE2B],
)
def test_funnel_scanner_algorithms_and_decoy_elimination(
    sample_workspace: Path, algorithm: HashAlgorithm
) -> None:
    """Scanner finds exact duplicate groups and eliminates Stage 2/3 decoys."""
    scanner = FunnelDuplicateScanner()
    config = ScanConfig(
        target_dirs=[str(sample_workspace)],
        algorithm=algorithm,
        max_workers=4,
    )
    progress_events: list[ScanProgress] = []

    groups, stats = scanner.scan(config, progress_cb=progress_events.append)

    assert not stats.cancelled
    assert stats.duplicate_groups == 2
    assert len(groups) == 2
    # Group A (3 copies) + Group B (2 copies) = 5 duplicate files
    assert stats.duplicate_files == 5
    # Verify decoys were eliminated and excluded dirs / zero-byte files ignored
    assert stats.files_scanned == 11
    assert stats.size_candidates == 9  # 3 + 2 + 2 (stage3 decoys) + 2 (stage2 decoys)
    assert stats.partial_candidates == 7  # 3 + 2 + 2 (stage3 decoys pass stage 2)

    # Verify groups are sorted descending by wasted_bytes
    assert groups[0].wasted_bytes >= groups[1].wasted_bytes
    assert all(g.algorithm == algorithm for g in groups)
    assert any(ev.stage == "COMPLETE" for ev in progress_events)


def test_funnel_scanner_extension_filter(sample_workspace: Path) -> None:
    """Extension filter restricts discovery strictly to matching extensions."""
    scanner = FunnelDuplicateScanner()
    config = ScanConfig(
        target_dirs=[str(sample_workspace)],
        include_extensions=[".txt"],
    )
    groups, stats = scanner.scan(config)

    assert len(groups) == 1
    assert groups[0].copy_count == 3
    assert all(f.extension == ".txt" for f in groups[0].files)
    assert stats.duplicate_groups == 1


def test_funnel_scanner_overlapping_target_dirs_no_self_duplicates(
    sample_workspace: Path,
) -> None:
    """Overlapping target directories must never double-count the same physical file."""
    scanner = FunnelDuplicateScanner()
    config = ScanConfig(
        target_dirs=[
            str(sample_workspace),
            str(sample_workspace / "short"),
            str(sample_workspace / "unique"),
        ],
    )
    groups, stats = scanner.scan(config)

    assert len(groups) == 2
    assert stats.files_scanned == 11
    # Unique files must still not appear in any duplicate group
    all_dup_paths = {f.filename for g in groups for f in g.files}
    assert "solo.py" not in all_dup_paths
    assert "config.json" not in all_dup_paths


def test_funnel_scanner_cancellation(sample_workspace: Path) -> None:
    """Setting cancel_event aborts scan cleanly and marks stats.cancelled=True."""
    scanner = FunnelDuplicateScanner()
    cancel_event = threading.Event()
    cancel_event.set()

    groups, stats = scanner.scan(
        ScanConfig(target_dirs=[str(sample_workspace)]),
        cancel_event=cancel_event,
    )

    assert stats.cancelled is True
    assert groups == []


def test_partial_and_full_hash_helpers(tmp_path: Path) -> None:
    """Verify compute_partial_hash and compute_full_hash determinism and cancellation."""
    f1 = tmp_path / "one.bin"
    f2 = tmp_path / "two.bin"
    payload = b"XYZ123" * 5000
    f1.write_bytes(payload)
    f2.write_bytes(payload)

    assert compute_partial_hash(str(f1)) == compute_partial_hash(str(f2))
    assert compute_full_hash(str(f1), HashAlgorithm.SHA256) == compute_full_hash(
        str(f2), HashAlgorithm.SHA256
    )

    ev = threading.Event()
    ev.set()
    assert compute_full_hash(str(f1), HashAlgorithm.SHA256, cancel_event=ev) is None
