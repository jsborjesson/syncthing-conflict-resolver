"""Tests for the diff computation module."""

from app.differ import compute_diff


class TestComputeDiffIdentical:
    def test_identical_files_produce_single_equal_hunk(self):
        original = "line 1\nline 2\nline 3\n"
        conflict = "line 1\nline 2\nline 3\n"
        result = compute_diff(original, conflict)
        assert len(result) == 1
        assert result[0]["type"] == "equal"
        assert result[0]["original_lines"] == ["line 1", "line 2", "line 3", ""]
        assert result[0]["conflict_lines"] == ["line 1", "line 2", "line 3", ""]

    def test_empty_files_produce_single_equal_hunk(self):
        result = compute_diff("", "")
        assert len(result) == 1
        assert result[0]["type"] == "equal"


class TestComputeDiffWithChanges:
    def test_modified_line_produces_replace_hunk(self):
        original = "line 1\nline 2\nline 3\n"
        conflict = "line 1\nLINE TWO\nline 3\n"
        result = compute_diff(original, conflict)
        # Should have: equal, replace, equal
        types = [h["type"] for h in result]
        assert "replace" in types
        # The replace hunk should contain the differing lines
        replace_hunk = [h for h in result if h["type"] == "replace"][0]
        assert replace_hunk["original_lines"] == ["line 2"]
        assert replace_hunk["conflict_lines"] == ["LINE TWO"]

    def test_inserted_lines_produce_insert_hunk(self):
        original = "line 1\nline 3\n"
        conflict = "line 1\nline 2\nline 3\n"
        result = compute_diff(original, conflict)
        types = [h["type"] for h in result]
        assert "insert" in types
        insert_hunk = [h for h in result if h["type"] == "insert"][0]
        assert insert_hunk["original_lines"] == []
        assert insert_hunk["conflict_lines"] == ["line 2"]

    def test_deleted_lines_produce_delete_hunk(self):
        original = "line 1\nline 2\nline 3\n"
        conflict = "line 1\nline 3\n"
        result = compute_diff(original, conflict)
        types = [h["type"] for h in result]
        assert "delete" in types
        delete_hunk = [h for h in result if h["type"] == "delete"][0]
        assert delete_hunk["original_lines"] == ["line 2"]
        assert delete_hunk["conflict_lines"] == []

    def test_hunks_are_numbered_sequentially(self):
        original = "a\nb\nc\n"
        conflict = "a\nB\nc\n"
        result = compute_diff(original, conflict)
        indices = [h["index"] for h in result]
        assert indices == list(range(len(result)))

    def test_multiple_changes_produce_multiple_hunks(self):
        original = "a\nb\nc\nd\ne\n"
        conflict = "a\nB\nc\nD\ne\n"
        result = compute_diff(original, conflict)
        replace_hunks = [h for h in result if h["type"] == "replace"]
        assert len(replace_hunks) == 2
