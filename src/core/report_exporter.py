"""CSV and JSON audit report exporters for duplicate scans and reclamation runs."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Optional

from src.models.scanner_models import (
    DuplicateGroup,
    ReclamationResult,
    ScanStats,
)


def _format_mtime(mtime: float) -> str:
    """Format a POSIX timestamp into an ISO-8601 local timestamp string."""
    return datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")


def export_duplicates_csv(groups: list[DuplicateGroup], csv_path: str) -> None:
    """Export all duplicate groups and files to a UTF-8-SIG CSV audit file."""
    target = Path(csv_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    headers = [
        "Group_ID",
        "Algorithm",
        "Full_Hash",
        "Category",
        "Size_Bytes",
        "Path",
        "Modified_Time",
        "Status",
    ]

    with open(target, mode="w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for group in groups:
            for rec in group.files:
                status = "MARKED_FOR_REMOVAL" if rec.marked_for_removal else "KEEP"
                writer.writerow([
                    group.group_id,
                    group.algorithm.value,
                    group.full_hash,
                    group.category.value,
                    rec.size_bytes,
                    rec.path,
                    _format_mtime(rec.mtime),
                    status,
                ])


def export_reclamation_json(
    stats: ScanStats,
    groups: list[DuplicateGroup],
    reclamation: Optional[ReclamationResult],
    json_path: str,
) -> None:
    """Export a structured JSON audit report with scan stats, groups, and reclamation summary."""
    target = Path(json_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scan_stats": stats.to_dict(),
        "category_waste_bytes": dict(stats.category_waste_bytes),
        "remaining_group_count": len(groups),
        "remaining_groups": [g.to_dict() for g in groups],
        "reclamation_summary": reclamation.to_dict() if reclamation is not None else None,
    }

    with open(target, mode="w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
