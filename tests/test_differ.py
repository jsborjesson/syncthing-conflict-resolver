"""Tests for the diff computation module."""

from app.differ import compute_diff, compute_inline_diff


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


class TestComputeInlineDiff:
    def test_single_word_change(self):
        orig_segments, conf_segments = compute_inline_diff(
            "hello world", "hello WORLD"
        )
        # "hello " is unchanged, "world"/"WORLD" is changed
        assert any(text == "hello " and not changed for text, changed in orig_segments)
        assert any(text == "world" and changed for text, changed in orig_segments)
        assert any(text == "WORLD" and changed for text, changed in conf_segments)

    def test_identical_lines_no_changes(self):
        orig_segments, conf_segments = compute_inline_diff(
            "same text", "same text"
        )
        assert all(not changed for _, changed in orig_segments)
        assert all(not changed for _, changed in conf_segments)
        assert "".join(t for t, _ in orig_segments) == "same text"

    def test_completely_different_lines(self):
        orig_segments, conf_segments = compute_inline_diff("aaa", "zzz")
        changed_orig = [t for t, c in orig_segments if c]
        changed_conf = [t for t, c in conf_segments if c]
        assert "".join(changed_orig) == "aaa"
        assert "".join(changed_conf) == "zzz"

    def test_change_in_middle_of_long_line(self):
        orig = "the quick brown fox jumps over the lazy dog"
        conf = "the quick brown cat jumps over the lazy dog"
        orig_segments, conf_segments = compute_inline_diff(orig, conf)
        # Only "fox"/"cat" should be marked as changed
        changed_orig = "".join(t for t, c in orig_segments if c)
        changed_conf = "".join(t for t, c in conf_segments if c)
        assert "fox" in changed_orig
        assert "cat" in changed_conf
        # Unchanged parts should be preserved
        full_orig = "".join(t for t, _ in orig_segments)
        full_conf = "".join(t for t, _ in conf_segments)
        assert full_orig == orig
        assert full_conf == conf

    def test_empty_strings(self):
        orig_segments, conf_segments = compute_inline_diff("", "")
        assert orig_segments == []
        assert conf_segments == []


class TestComputeDiffInlineIntegration:
    def test_replace_hunk_with_matching_line_count_has_inline_diff(self):
        original = "line 1\nhello world\nline 3\n"
        conflict = "line 1\nhello WORLD\nline 3\n"
        hunks = compute_diff(original, conflict)
        replace_hunk = [h for h in hunks if h["type"] == "replace"][0]
        assert "inline_diff" in replace_hunk
        # Should have one pair of inline diffs (one line replaced)
        assert len(replace_hunk["inline_diff"]) == 1
        orig_segs, conf_segs = replace_hunk["inline_diff"][0]
        # The changed part should be "world" / "WORLD"
        changed_orig = "".join(t for t, c in orig_segs if c)
        changed_conf = "".join(t for t, c in conf_segs if c)
        assert "world" in changed_orig
        assert "WORLD" in changed_conf

    def test_replace_hunk_with_mismatched_line_count_has_no_inline_diff(self):
        original = "line 1\nold line\nline 3\n"
        conflict = "line 1\nnew line A\nnew line B\nline 3\n"
        hunks = compute_diff(original, conflict)
        replace_hunks = [h for h in hunks if h["type"] == "replace"]
        if replace_hunks:
            assert "inline_diff" not in replace_hunks[0]

    def test_equal_hunks_have_no_inline_diff(self):
        original = "same\n"
        conflict = "same\n"
        hunks = compute_diff(original, conflict)
        for hunk in hunks:
            assert "inline_diff" not in hunk

    def test_multi_line_replace_with_matching_counts(self):
        original = "aaa\nbbb\n"
        conflict = "AAA\nBBB\n"
        hunks = compute_diff(original, conflict)
        replace_hunk = [h for h in hunks if h["type"] == "replace"][0]
        assert "inline_diff" in replace_hunk
        assert len(replace_hunk["inline_diff"]) == 2
