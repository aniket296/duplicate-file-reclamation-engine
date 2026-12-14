"""High-volume 1,000-file multi-threaded stress benchmark for scanner, reclamation & exports."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import time

from src.core.funnel_scanner import FunnelDuplicateScanner
from src.core.reclamation_engine import SpaceReclamationEngine
from src.core.report_exporter import export_duplicates_csv, export_reclamation_json
from src.core.selection_rules import SelectionRulesEngine
from src.models.scanner_models import (
    HashAlgorithm,
    ReclamationMode,
    ScanConfig,
    SelectionPolicy,
)


def test_1000_file_multithreaded_stress_benchmark(tmp_path: Path) -> None:
    """Generate 1,000 files across 20 nested directories:
      - 600 unique files
      - 100 same-size non-duplicate decoys (50 pairs of same-size distinct content)
      - 300 identical duplicates forming exactly 100 duplicate groups (3 copies each)
        across Images, Documents, Code, and Archives.

    Verify full scan -> KEEP_OLDEST -> QUARANTINE -> CSV + JSON export completes < 3.5s
    with 100 groups, 0 false positives, 200 quarantined duplicates, and 800 intact files.
    """
    workspace = tmp_path / "stress_ws"
    quarantine_dir = tmp_path / "stress_quarantine"
    export_dir = tmp_path / "stress_exports"

    # Prepare 20 nested directories
    dirs: list[Path] = []
    for i in range(20):
        d = workspace / f"tier_{i // 5}" / f"bucket_{i:02d}"
        d.mkdir(parents=True, exist_ok=True)
        dirs.append(d)

    now = time.time()
    extensions = [".png", ".md", ".py", ".zip"]

    # 1. 600 unique files (distinct sizes & contents)
    unique_paths: list[Path] = []
    for i in range(600):
        ext = extensions[i % len(extensions)]
        p = dirs[i % 20] / f"unique_{i:04d}{ext}"
        p.write_bytes(f"UNIQUE_FILE_PAYLOAD_{i:04d}_".encode() + b"U" * (120 + (i % 97)))
        unique_paths.append(p)

    # 2. 100 same-size non-duplicate decoys (50 pairs of 4 KB files differing in middle)
    decoy_paths: list[Path] = []
    for pair_idx in range(50):
        common_head = f"DECOY_HEAD_{pair_idx:03d}_".encode().ljust(1024, b"H")
        common_tail = f"DECOY_TAIL_{pair_idx:03d}_".encode().ljust(1024, b"T")
        p_a = dirs[(pair_idx * 2) % 20] / f"decoy_{pair_idx:03d}_a.bin"
        p_b = dirs[(pair_idx * 2 + 1) % 20] / f"decoy_{pair_idx:03d}_b.bin"
        p_a.write_bytes(common_head + f"MID_A_{pair_idx:03d}".encode().ljust(2048, b"X") + common_tail)
        p_b.write_bytes(common_head + f"MID_B_{pair_idx:03d}".encode().ljust(2048, b"X") + common_tail)
        decoy_paths.extend([p_a, p_b])

    # 3. 300 identical duplicates forming exactly 100 duplicate groups (3 copies each)
    master_paths: list[Path] = []
    for grp_idx in range(100):
        ext = extensions[grp_idx % len(extensions)]
        payload = f"DUP_GROUP_{grp_idx:03d}_".encode() + bytes(
            ((grp_idx * 31 + b) % 256) for b in range(2048 + grp_idx * 7)
        )
        for copy_idx in range(3):
            target_dir = dirs[(grp_idx + copy_idx * 3) % 20]
            p = target_dir / f"grp_{grp_idx:03d}_copy_{copy_idx}{ext}"
            p.write_bytes(payload)
            ts = now - (30 - copy_idx * 10) * 86400  # copy_0 is oldest master
            os.utime(p, (ts, ts))
            if copy_idx == 0:
                master_paths.append(p)

    # Benchmark full pipeline: scan -> policy -> quarantine -> CSV + JSON export
    t0 = time.perf_counter()

    scanner = FunnelDuplicateScanner()
    groups, stats = scanner.scan(
        ScanConfig(
            target_dirs=[str(workspace)],
            algorithm=HashAlgorithm.SHA256,
            max_workers=4,
        )
    )

    assert stats.files_scanned == 1000
    assert stats.duplicate_groups == 100
    assert len(groups) == 100
    assert stats.duplicate_files == 300
    assert set(stats.category_waste_bytes.keys()) == {"Images", "Documents", "Code", "Archives"}

    marked_count = SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)
    assert marked_count == 200

    csv_path = export_dir / "stress_audit.csv"
    export_duplicates_csv(groups, str(csv_path))

    reclaim_res = SpaceReclamationEngine().reclaim(
        groups,
        mode=ReclamationMode.QUARANTINE,
        quarantine_dir=str(quarantine_dir),
    )

    json_path = export_dir / "stress_reclamation.json"
    export_reclamation_json(stats, groups, reclaim_res, str(json_path))

    elapsed = time.perf_counter() - t0

    assert reclaim_res.succeeded_count == 200
    assert reclaim_res.failed_count == 0
    assert len(groups) == 0  # All 100 groups resolved down to 1 master each

    # Verify all 100 masters + 600 unique + 100 decoys = 800 files remain intact
    assert all(p.is_file() for p in master_paths)
    assert all(p.is_file() for p in unique_paths)
    assert all(p.is_file() for p in decoy_paths)

    # Verify exports are well-formed
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 300

    report = json.loads(json_path.read_text(encoding="utf-8"))
    assert report["scan_stats"]["files_scanned"] == 1000
    assert report["reclamation_summary"]["succeeded_count"] == 200

    assert elapsed < 3.5, f"1,000-file stress pipeline took {elapsed:.2f}s (limit: 3.5s)"
