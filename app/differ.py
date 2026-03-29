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
        hunk = {
            "index": idx,
            "type": tag,
            "original_lines": original_lines[i1:i2],
            "conflict_lines": conflict_lines[j1:j2],
        }

        # For replace hunks with matching line counts, compute
        # character-level inline diffs for each line pair.
        if tag == "replace" and (i2 - i1) == (j2 - j1):
            hunk["inline_diff"] = [
                compute_inline_diff(orig_line, conf_line)
                for orig_line, conf_line in zip(
                    original_lines[i1:i2], conflict_lines[j1:j2]
                )
            ]

        hunks.append(hunk)

    return hunks


def compute_inline_diff(
    original_line: str, conflict_line: str
) -> tuple[list[tuple[str, bool]], list[tuple[str, bool]]]:
    """Compute character-level diff between two lines.

    Returns two lists of (text, changed) tuples — one for the original
    line, one for the conflict line. Each segment is a substring with a
    boolean indicating whether that segment differs between the two lines.
    """
    if not original_line and not conflict_line:
        return [], []

    matcher = difflib.SequenceMatcher(None, original_line, conflict_line)

    orig_segments: list[tuple[str, bool]] = []
    conf_segments: list[tuple[str, bool]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            orig_segments.append((original_line[i1:i2], False))
            conf_segments.append((conflict_line[j1:j2], False))
        elif tag == "replace":
            orig_segments.append((original_line[i1:i2], True))
            conf_segments.append((conflict_line[j1:j2], True))
        elif tag == "delete":
            orig_segments.append((original_line[i1:i2], True))
        elif tag == "insert":
            conf_segments.append((conflict_line[j1:j2], True))

    return orig_segments, conf_segments
