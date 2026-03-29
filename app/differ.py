"""Compute hunk-based diffs between original and conflict file content.

Uses Python's difflib to produce a list of hunks suitable for
side-by-side display and per-hunk resolution.
"""

import difflib


def compute_diff(original: str, conflict: str) -> list[dict]:
    """Compute a hunk-based diff between two strings.

    Returns a list of hunk dicts, each with:
      - index: int (0-based hunk number)
      - type: "equal" | "replace" | "insert" | "delete"
      - original_lines: list[str]
      - conflict_lines: list[str]
    """
    original_lines = original.split("\n")
    conflict_lines = conflict.split("\n")

    matcher = difflib.SequenceMatcher(
        None, original_lines, conflict_lines
    )

    hunks = []
    for idx, (tag, i1, i2, j1, j2) in enumerate(matcher.get_opcodes()):
        hunks.append({
            "index": idx,
            "type": tag,
            "original_lines": original_lines[i1:i2],
            "conflict_lines": conflict_lines[j1:j2],
        })

    return hunks
