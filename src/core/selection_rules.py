"""Smart duplicate auto-selection policies and Keep-At-Least-One safety guard."""

from __future__ import annotations

import os
from typing import Callable

from src.models.scanner_models import DuplicateGroup, FileRecord, SelectionPolicy

SAFEGUARD_BLOCKED_MSG = (
    "Safeguard blocked: at least one copy in each duplicate group must be kept."
)


def _policy_sort_key(policy: SelectionPolicy) -> Callable[[FileRecord], tuple]:
    """Return a deterministic sort key whose minimum element is the kept master."""
    if policy == SelectionPolicy.KEEP_OLDEST:
        return lambda f: (f.mtime, len(f.path), f.path.lower())
    if policy == SelectionPolicy.KEEP_NEWEST:
        return lambda f: (-f.mtime, len(f.path), f.path.lower())
    if policy == SelectionPolicy.KEEP_SHORTEST_PATH:
        return lambda f: (len(f.path), f.mtime, f.path.lower())
    if policy == SelectionPolicy.KEEP_DEEPEST_PATH:
        return lambda f: (-len(f.path), f.mtime, f.path.lower())
    raise ValueError(f"Unsupported selection policy: {policy}")


class SelectionRulesEngine:
    """Applies retention policies and enforces the unbreakable Keep-At-Least-One guard."""

    @staticmethod
    def apply_policy(groups: list[DuplicateGroup], policy: SelectionPolicy) -> int:
        """Keep one winning file per group under `policy` and mark all other copies.

        Returns the total number of files marked for removal across all groups.
        """
        key_fn = _policy_sort_key(policy)
        total_marked = 0

        for group in groups:
            if not group.files:
                continue
            winner = min(group.files, key=key_fn)
            for rec in group.files:
                if rec is winner:
                    rec.marked_for_removal = False
                else:
                    rec.marked_for_removal = True
                    total_marked += 1

        return total_marked

    @staticmethod
    def toggle_file_mark(group: DuplicateGroup, file_path: str) -> tuple[bool, str]:
        """Toggle removal mark for `file_path` while enforcing Keep-At-Least-One."""
        target_norm = os.path.normcase(os.path.abspath(file_path))
        target_rec: FileRecord | None = None
        for rec in group.files:
            if os.path.normcase(os.path.abspath(rec.path)) == target_norm:
                target_rec = rec
                break

        if target_rec is None:
            return False, f"File not found in group {group.group_id}: {file_path}"

        if target_rec.marked_for_removal:
            target_rec.marked_for_removal = False
            return True, "Updated"

        # Attempting to mark this file for removal: ensure >= 1 other file stays kept
        remaining_kept = sum(
            1 for rec in group.files if rec is not target_rec and not rec.marked_for_removal
        )
        if remaining_kept < 1:
            return False, SAFEGUARD_BLOCKED_MSG

        target_rec.marked_for_removal = True
        return True, "Updated"

    @staticmethod
    def validate_keep_one_invariant(groups: list[DuplicateGroup]) -> list[str]:
        """Return group_ids of any non-empty group with 0 kept (unmarked) files."""
        violating: list[str] = []
        for group in groups:
            if not group.files:
                continue
            if len(group.kept_files) < 1:
                violating.append(group.group_id)
        return violating

    @staticmethod
    def clear_all_selections(groups: list[DuplicateGroup]) -> None:
        """Unmark all files across all duplicate groups."""
        for group in groups:
            for rec in group.files:
                rec.marked_for_removal = False
