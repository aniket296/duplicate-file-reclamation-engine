"""Unit tests for the offline demo dataset seeder and CSV/JSON audit exporters."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from src.core.demo_seeder import seed_demo_duplicates
from src.core.funnel_scanner import FunnelDuplicateScanner
from src.core.reclamation_engine import SpaceReclamationEngine
from src.core.report_exporter import export_duplicates_csv, export_reclamation_json
from src.core.selection_rules import SelectionRulesEngine
from src.models.scanner_models import ReclamationMode, ScanConfig, SelectionPolicy


def test_seed_demo_duplicates_and_scan(tmp_path: Path) -> None:
    """Demo seeder creates 13 files yielding exactly 3 verified duplicate groups."""
    summary = seed_demo_duplicates(str(tmp_path / "demo_ws"))

    assert summary["total_files"] == 13
    assert summary["expected_groups"] == 3

    groups, stats = FunnelDuplicateScanner().scan(
        ScanConfig(target_dirs=[summary["workspace_dir"]])
    )

    assert stats.files_scanned == 13
    assert stats.duplicate_groups == 3
    assert stats.duplicate_files == 8  # 3 PNG + 2 ZIP + 3 MD
    assert stats.reclaimable_bytes > 0
    assert len(stats.category_waste_bytes) == 3


def test_export_duplicates_csv_and_reclamation_json(tmp_path: Path) -> None:
    """CSV and JSON exporters produce complete, valid, UTF-8 audit artifacts."""
    summary = seed_demo_duplicates(str(tmp_path / "demo_ws"))
    groups, stats = FunnelDuplicateScanner().scan(
        ScanConfig(target_dirs=[summary["workspace_dir"]])
    )
    SelectionRulesEngine.apply_policy(groups, SelectionPolicy.KEEP_OLDEST)

    csv_path = tmp_path / "exports" / "duplicates_audit.csv"
    export_duplicates_csv(groups, str(csv_path))

    assert csv_path.is_file()
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 8
    assert set(rows[0].keys()) == {
        "Group_ID",
        "Algorithm",
        "Full_Hash",
        "Category",
        "Size_Bytes",
        "Path",
        "Modified_Time",
        "Status",
    }
    statuses = [r["Status"] for r in rows]
    assert statuses.count("KEEP") == 3
    assert statuses.count("MARKED_FOR_REMOVAL") == 5

    # Run quarantine reclamation and export JSON audit
    reclaim_res = SpaceReclamationEngine().reclaim(
        groups,
        mode=ReclamationMode.QUARANTINE,
        quarantine_dir=str(tmp_path / "q"),
    )

    json_path = tmp_path / "exports" / "reclamation_audit.json"
    export_reclamation_json(stats, groups, reclaim_res, str(json_path))

    assert json_path.is_file()
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["scan_stats"]["files_scanned"] == 13
    assert data["remaining_group_count"] == 0
    assert data["reclamation_summary"]["succeeded_count"] == 5
    assert data["reclamation_summary"]["mode"] == ReclamationMode.QUARANTINE.value
