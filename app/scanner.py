"""Scan a folder for Syncthing conflict files.

Syncthing creates conflict files with the pattern:
  filename.sync-conflict-YYYYMMDD-HHMMSS-XXXXXXX.ext
"""

import hashlib
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

CONFLICT_PATTERN = re.compile(
    r"^(.+)\.sync-conflict-(\d{8})-(\d{6})-([A-Z0-9]{7})(\.[^.]+)?$"
)


def parse_conflict_filename(filename: str) -> Optional[dict]:
    """Parse a Syncthing conflict filename and extract components.

    Returns a dict with keys: original_name, conflict_date, device_id
    or None if the filename doesn't match the conflict pattern.
    """
    match = CONFLICT_PATTERN.match(filename)
    if not match:
        return None

    base, date_str, time_str, device_id, ext = match.groups()
    original_name = base + (ext or "")

    try:
        conflict_date = datetime.strptime(
            f"{date_str}-{time_str}", "%Y%m%d-%H%M%S"
        )
    except ValueError:
        conflict_date = None

    return {
        "original_name": original_name,
        "conflict_date": conflict_date,
        "device_id": device_id,
    }


def is_text_file(filepath: str, max_check_bytes: int = 8192) -> bool:
    """Heuristic check: read first N bytes and look for null bytes."""
    try:
        with open(filepath, "rb") as f:
            chunk = f.read(max_check_bytes)
        if not chunk:
            return True
        if b"\x00" in chunk:
            return False
        try:
            chunk.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    except OSError:
        return False


@dataclass
class ConflictInfo:
    """Represents a Syncthing conflict file and its original counterpart."""

    conflict_path: str
    original_path: str
    relative_conflict: str
    relative_original: str
    conflict_date: Optional[datetime]
    device_id: str
    is_text: bool
    original_exists: bool
    file_size: int

    @property
    def id(self) -> str:
        """Stable identifier for this conflict, based on its relative path."""
        return hashlib.sha256(self.relative_conflict.encode()).hexdigest()[:16]

    @property
    def display_name(self) -> str:
        return os.path.basename(self.relative_original)

    @property
    def display_dir(self) -> str:
        d = os.path.dirname(self.relative_original)
        return d if d else "."

    @property
    def is_kdbx(self) -> bool:
        return self.relative_original.lower().endswith(".kdbx")


def scan_folder(root_folder: str) -> list[ConflictInfo]:
    """Recursively scan root_folder for Syncthing conflict files.

    Returns a list of ConflictInfo, sorted by conflict date (newest first).
    """
    root = os.path.realpath(root_folder)
    conflicts = []

    for dirpath, _dirnames, filenames in os.walk(root):
        for filename in filenames:
            parsed = parse_conflict_filename(filename)
            if parsed is None:
                continue

            conflict_abs = os.path.join(dirpath, filename)
            original_abs = os.path.join(dirpath, parsed["original_name"])

            conflict_rel = os.path.relpath(conflict_abs, root)
            original_rel = os.path.relpath(original_abs, root)

            try:
                file_size = os.path.getsize(conflict_abs)
            except OSError:
                file_size = 0

            info = ConflictInfo(
                conflict_path=conflict_abs,
                original_path=original_abs,
                relative_conflict=conflict_rel,
                relative_original=original_rel,
                conflict_date=parsed["conflict_date"],
                device_id=parsed["device_id"],
                is_text=is_text_file(conflict_abs),
                original_exists=os.path.isfile(original_abs),
                file_size=file_size,
            )
            conflicts.append(info)

    conflicts.sort(
        key=lambda c: c.conflict_date or datetime.min, reverse=True
    )
    return conflicts


def find_conflict_by_id(
    root_folder: str, conflict_id: str
) -> Optional[ConflictInfo]:
    """Find a specific conflict by its ID."""
    for conflict in scan_folder(root_folder):
        if conflict.id == conflict_id:
            return conflict
    return None


def count_siblings(
    conflicts: list[ConflictInfo], conflict: ConflictInfo
) -> int:
    """Count how many conflicts exist for the same original file."""
    return sum(
        1
        for c in conflicts
        if c.relative_original == conflict.relative_original
    )


@dataclass
class ConflictGroup:
    """A group of conflicts that all share the same original file."""

    relative_original: str
    display_name: str
    display_dir: str
    is_kdbx: bool
    is_text: bool
    original_exists: bool
    conflicts: list[ConflictInfo]


def group_conflicts(conflicts: list[ConflictInfo]) -> list[ConflictGroup]:
    """Group conflicts by their original file.

    Returns a list of ConflictGroup, each containing all conflicts for
    one original file.  Groups are sorted by the newest conflict date
    (descending).  Conflicts within each group are also newest-first
    (preserving the order from scan_folder).
    """
    buckets: dict[str, list[ConflictInfo]] = {}
    for c in conflicts:
        buckets.setdefault(c.relative_original, []).append(c)

    groups = []
    for rel_orig, members in buckets.items():
        first = members[0]
        groups.append(ConflictGroup(
            relative_original=rel_orig,
            display_name=first.display_name,
            display_dir=first.display_dir,
            is_kdbx=first.is_kdbx,
            is_text=first.is_text,
            original_exists=first.original_exists,
            conflicts=members,
        ))

    groups.sort(
        key=lambda g: g.conflicts[0].conflict_date or datetime.min,
        reverse=True,
    )
    return groups


def find_next_sibling(
    root_folder: str, resolved_conflict: ConflictInfo
) -> Optional[ConflictInfo]:
    """After resolving a conflict, find the next sibling for the same file.

    Re-scans the folder and returns the newest remaining conflict that
    shares the same original file (excluding the one just resolved),
    or None if no siblings remain.
    """
    remaining = scan_folder(root_folder)
    siblings = [
        c for c in remaining
        if c.relative_original == resolved_conflict.relative_original
        and c.relative_conflict != resolved_conflict.relative_conflict
    ]
    return siblings[0] if siblings else None
