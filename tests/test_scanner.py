"""Tests for the conflict file scanner."""

import os
import tempfile

from app.scanner import (
    count_siblings,
    find_conflict_by_id,
    find_next_sibling,
    group_conflicts,
    is_text_file,
    parse_conflict_filename,
    scan_folder,
)


class TestParseConflictFilename:
    def test_standard_conflict_with_extension(self):
        result = parse_conflict_filename(
            "notes.sync-conflict-20231215-140530-ABCDEFG.txt"
        )
        assert result is not None
        assert result["original_name"] == "notes.txt"
        assert result["device_id"] == "ABCDEFG"
        assert result["conflict_date"].year == 2023
        assert result["conflict_date"].month == 12
        assert result["conflict_date"].day == 15

    def test_conflict_without_extension(self):
        result = parse_conflict_filename(
            "Makefile.sync-conflict-20231215-140530-ABCDEFG"
        )
        assert result is not None
        assert result["original_name"] == "Makefile"

    def test_non_conflict_file_returns_none(self):
        assert parse_conflict_filename("notes.txt") is None
        assert parse_conflict_filename("readme.md") is None
        assert parse_conflict_filename("") is None

    def test_conflict_with_dots_in_basename(self):
        result = parse_conflict_filename(
            "my.config.file.sync-conflict-20231215-140530-ABCDEFG.yaml"
        )
        assert result is not None
        assert result["original_name"] == "my.config.file.yaml"


class TestIsTextFile:
    def test_utf8_text_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("Hello, world!\nLine two.\n")
            path = f.name
        try:
            assert is_text_file(path) is True
        finally:
            os.unlink(path)

    def test_binary_file_with_null_bytes(self):
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
            f.write(b"\x00\x01\x02\xff\xfe")
            path = f.name
        try:
            assert is_text_file(path) is False
        finally:
            os.unlink(path)

    def test_empty_file_is_text(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            path = f.name
        try:
            assert is_text_file(path) is True
        finally:
            os.unlink(path)

    def test_nonexistent_file_is_not_text(self):
        assert is_text_file("/tmp/does-not-exist-12345") is False


def _create_test_folder(tmpdir):
    """Helper: create a folder with original files and conflict files."""
    # Original files
    orig = os.path.join(tmpdir, "notes.txt")
    with open(orig, "w") as f:
        f.write("original content\n")

    # Conflict file for notes.txt
    conflict = os.path.join(
        tmpdir, "notes.sync-conflict-20231215-140530-ABCDEFG.txt"
    )
    with open(conflict, "w") as f:
        f.write("conflict content\n")

    # A subdirectory with another conflict
    subdir = os.path.join(tmpdir, "subdir")
    os.makedirs(subdir)
    orig2 = os.path.join(subdir, "data.csv")
    with open(orig2, "w") as f:
        f.write("a,b,c\n")
    conflict2 = os.path.join(
        subdir, "data.sync-conflict-20231210-090000-XYZ1234.csv"
    )
    with open(conflict2, "w") as f:
        f.write("x,y,z\n")

    # A regular file that is NOT a conflict
    regular = os.path.join(tmpdir, "readme.md")
    with open(regular, "w") as f:
        f.write("# Readme\n")

    return tmpdir


class TestScanFolder:
    def test_finds_conflict_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            results = scan_folder(tmpdir)
            assert len(results) == 2

    def test_conflict_has_correct_original_path(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            results = scan_folder(tmpdir)
            originals = {r.relative_original for r in results}
            assert "notes.txt" in originals
            assert os.path.join("subdir", "data.csv") in originals

    def test_sorted_newest_first(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            results = scan_folder(tmpdir)
            # 20231215 is newer than 20231210
            assert results[0].relative_original == "notes.txt"

    def test_original_exists_flag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            results = scan_folder(tmpdir)
            for r in results:
                assert r.original_exists is True

    def test_text_detection(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            results = scan_folder(tmpdir)
            for r in results:
                assert r.is_text is True

    def test_empty_folder_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            results = scan_folder(tmpdir)
            assert results == []

    def test_conflict_has_stable_id(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            results1 = scan_folder(tmpdir)
            results2 = scan_folder(tmpdir)
            assert results1[0].id == results2[0].id
            assert results1[0].id != results1[1].id


class TestFindConflictById:
    def test_finds_existing_conflict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            all_conflicts = scan_folder(tmpdir)
            target = all_conflicts[0]
            found = find_conflict_by_id(tmpdir, target.id)
            assert found is not None
            assert found.id == target.id
            assert found.relative_original == target.relative_original

    def test_returns_none_for_unknown_id(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            found = find_conflict_by_id(tmpdir, "nonexistent1234")
            assert found is None


class TestCountSiblings:
    def test_single_conflict_returns_one(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            # notes.txt has 1 conflict, data.csv has 1 conflict
            for c in conflicts:
                assert count_siblings(conflicts, c) == 1

    def test_multiple_conflicts_same_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Original file
            orig = os.path.join(tmpdir, "notes.txt")
            with open(orig, "w") as f:
                f.write("original\n")
            # Two conflict files for the same original
            c1 = os.path.join(
                tmpdir, "notes.sync-conflict-20231215-140530-ABCDEFG.txt"
            )
            with open(c1, "w") as f:
                f.write("conflict 1\n")
            c2 = os.path.join(
                tmpdir, "notes.sync-conflict-20240101-120000-XYZ7890.txt"
            )
            with open(c2, "w") as f:
                f.write("conflict 2\n")

            conflicts = scan_folder(tmpdir)
            assert len(conflicts) == 2
            for c in conflicts:
                assert count_siblings(conflicts, c) == 2

    def test_different_files_not_counted_as_siblings(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Two different original files, each with one conflict
            for name in ["a.txt", "b.txt"]:
                with open(os.path.join(tmpdir, name), "w") as f:
                    f.write("orig\n")
                conflict_name = name.replace(
                    ".txt", ".sync-conflict-20231215-140530-ABCDEFG.txt"
                )
                with open(os.path.join(tmpdir, conflict_name), "w") as f:
                    f.write("conflict\n")

            conflicts = scan_folder(tmpdir)
            assert len(conflicts) == 2
            for c in conflicts:
                assert count_siblings(conflicts, c) == 1


def _create_multi_conflict_folder(tmpdir):
    """Helper: create a folder where notes.txt has 3 conflicts and data.csv has 1."""
    orig = os.path.join(tmpdir, "notes.txt")
    with open(orig, "w") as f:
        f.write("original\n")
    for date, device in [
        ("20231210-090000", "AAAAAAA"),
        ("20231215-140530", "BBBBBBB"),
        ("20240101-120000", "CCCCCCC"),
    ]:
        name = f"notes.sync-conflict-{date}-{device}.txt"
        with open(os.path.join(tmpdir, name), "w") as f:
            f.write(f"conflict {device}\n")

    orig2 = os.path.join(tmpdir, "data.csv")
    with open(orig2, "w") as f:
        f.write("a,b,c\n")
    with open(
        os.path.join(tmpdir, "data.sync-conflict-20231220-100000-XYZ1234.csv"), "w"
    ) as f:
        f.write("x,y,z\n")


class TestGroupConflicts:
    def test_groups_by_original_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_multi_conflict_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            groups = group_conflicts(conflicts)
            assert len(groups) == 2

    def test_group_contains_all_siblings(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_multi_conflict_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            groups = group_conflicts(conflicts)
            notes_group = next(g for g in groups if g.display_name == "notes.txt")
            assert len(notes_group.conflicts) == 3

    def test_group_conflicts_sorted_newest_first(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_multi_conflict_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            groups = group_conflicts(conflicts)
            notes_group = next(g for g in groups if g.display_name == "notes.txt")
            dates = [c.conflict_date for c in notes_group.conflicts]
            assert dates == sorted(dates, reverse=True)

    def test_groups_sorted_by_newest_conflict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_multi_conflict_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            groups = group_conflicts(conflicts)
            # notes.txt has newest conflict (2024-01-01), data.csv has 2023-12-20
            assert groups[0].display_name == "notes.txt"
            assert groups[1].display_name == "data.csv"

    def test_group_inherits_file_properties(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_multi_conflict_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            groups = group_conflicts(conflicts)
            notes_group = next(g for g in groups if g.display_name == "notes.txt")
            assert notes_group.display_dir == "."
            assert notes_group.is_text is True
            assert notes_group.is_kdbx is False
            assert notes_group.original_exists is True

    def test_single_conflict_per_group(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            groups = group_conflicts(conflicts)
            assert len(groups) == 2
            for g in groups:
                assert len(g.conflicts) == 1

    def test_empty_list_returns_empty(self):
        groups = group_conflicts([])
        assert groups == []


class TestFindNextSibling:
    def test_returns_next_newest_sibling(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_multi_conflict_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            # Resolve the newest conflict (2024-01-01)
            newest = next(c for c in conflicts if c.device_id == "CCCCCCC")
            nxt = find_next_sibling(tmpdir, newest)
            assert nxt is not None
            # Next should be the second-newest (2023-12-15)
            assert nxt.device_id == "BBBBBBB"

    def test_returns_none_when_no_siblings_left(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_test_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            # notes.txt has only 1 conflict
            notes_conflict = next(
                c for c in conflicts if c.relative_original == "notes.txt"
            )
            nxt = find_next_sibling(tmpdir, notes_conflict)
            assert nxt is None

    def test_does_not_return_conflicts_for_different_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _create_multi_conflict_folder(tmpdir)
            conflicts = scan_folder(tmpdir)
            data_conflict = next(
                c for c in conflicts if c.relative_original == "data.csv"
            )
            nxt = find_next_sibling(tmpdir, data_conflict)
            assert nxt is None
