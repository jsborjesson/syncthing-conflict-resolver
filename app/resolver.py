"""Resolve Syncthing conflicts by applying user choices.

All file operations validate paths stay within the allowed root folder.
"""

import os
import tempfile


def _validate_path(filepath: str, root_folder: str) -> str:
    """Ensure a path is within the allowed root folder. Returns canonical path."""
    canonical = os.path.realpath(filepath)
    root = os.path.realpath(root_folder)
    if not canonical.startswith(root + os.sep) and canonical != root:
        raise ValueError(
            f"Path traversal detected: {filepath} is outside {root_folder}"
        )
    return canonical


def keep_original(
    original_path: str, conflict_path: str, root_folder: str
) -> None:
    """Keep the original file and delete the conflict file."""
    _validate_path(original_path, root_folder)
    conflict = _validate_path(conflict_path, root_folder)
    os.remove(conflict)


def keep_conflict(
    original_path: str, conflict_path: str, root_folder: str
) -> None:
    """Replace the original with the conflict file, then delete the conflict."""
    orig = _validate_path(original_path, root_folder)
    conflict = _validate_path(conflict_path, root_folder)

    # Write to a temp file in the same directory, then atomic rename
    dir_name = os.path.dirname(orig)
    with open(conflict, "r") as src:
        content = src.read()
    fd, tmp_path = tempfile.mkstemp(dir=dir_name)
    try:
        with os.fdopen(fd, "w") as tmp:
            tmp.write(content)
        os.replace(tmp_path, orig)
    except Exception:
        os.unlink(tmp_path)
        raise
    os.remove(conflict)


def resolve_hunks(
    original_path: str,
    conflict_path: str,
    root_folder: str,
    hunks: list[dict],
    choices: dict[int, str],
) -> None:
    """Resolve a conflict by applying per-hunk choices.

    Args:
        original_path: Path to the original file.
        conflict_path: Path to the conflict file.
        root_folder: Root folder for path validation.
        hunks: List of hunk dicts from compute_diff().
        choices: Map of hunk index -> "original" | "conflict" | "both".
    """
    orig = _validate_path(original_path, root_folder)
    conflict = _validate_path(conflict_path, root_folder)

    merged_lines = []
    for hunk in hunks:
        idx = hunk["index"]
        hunk_type = hunk["type"]

        if hunk_type == "equal":
            merged_lines.extend(hunk["original_lines"])
            continue

        choice = choices.get(idx, "original")

        if choice == "original":
            merged_lines.extend(hunk["original_lines"])
        elif choice == "conflict":
            merged_lines.extend(hunk["conflict_lines"])
        elif choice == "both":
            merged_lines.extend(hunk["original_lines"])
            merged_lines.extend(hunk["conflict_lines"])
        else:
            merged_lines.extend(hunk["original_lines"])

    result = "\n".join(merged_lines)

    dir_name = os.path.dirname(orig)
    fd, tmp_path = tempfile.mkstemp(dir=dir_name)
    try:
        with os.fdopen(fd, "w") as tmp:
            tmp.write(result)
        os.replace(tmp_path, orig)
    except Exception:
        os.unlink(tmp_path)
        raise
    os.remove(conflict)
