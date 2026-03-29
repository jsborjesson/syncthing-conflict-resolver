"""Tests for the conflict resolver module."""

import os
import tempfile

from app.differ import compute_diff
from app.resolver import keep_original, keep_conflict, resolve_hunks


class TestKeepOriginal:
    def test_deletes_conflict_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = os.path.join(tmpdir, "notes.txt")
            conflict = os.path.join(tmpdir, "notes.sync-conflict-20231215-140530-ABCDEFG.txt")
            with open(original, "w") as f:
                f.write("original content\n")
            with open(conflict, "w") as f:
                f.write("conflict content\n")

            keep_original(original, conflict, tmpdir)

            assert os.path.exists(original)
            assert not os.path.exists(conflict)

    def test_original_content_unchanged(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = os.path.join(tmpdir, "notes.txt")
            conflict = os.path.join(tmpdir, "notes.sync-conflict-20231215-140530-ABCDEFG.txt")
            with open(original, "w") as f:
                f.write("original content\n")
            with open(conflict, "w") as f:
                f.write("conflict content\n")

            keep_original(original, conflict, tmpdir)

            with open(original) as f:
                assert f.read() == "original content\n"


class TestKeepConflict:
    def test_replaces_original_with_conflict_content(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = os.path.join(tmpdir, "notes.txt")
            conflict = os.path.join(tmpdir, "notes.sync-conflict-20231215-140530-ABCDEFG.txt")
            with open(original, "w") as f:
                f.write("original content\n")
            with open(conflict, "w") as f:
                f.write("conflict content\n")

            keep_conflict(original, conflict, tmpdir)

            with open(original) as f:
                assert f.read() == "conflict content\n"

    def test_deletes_conflict_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = os.path.join(tmpdir, "notes.txt")
            conflict = os.path.join(tmpdir, "notes.sync-conflict-20231215-140530-ABCDEFG.txt")
            with open(original, "w") as f:
                f.write("original content\n")
            with open(conflict, "w") as f:
                f.write("conflict content\n")

            keep_conflict(original, conflict, tmpdir)

            assert not os.path.exists(conflict)


class TestResolveHunks:
    def _setup_files(self, tmpdir, original_content, conflict_content):
        original = os.path.join(tmpdir, "notes.txt")
        conflict = os.path.join(
            tmpdir, "notes.sync-conflict-20231215-140530-ABCDEFG.txt"
        )
        with open(original, "w") as f:
            f.write(original_content)
        with open(conflict, "w") as f:
            f.write(conflict_content)
        return original, conflict

    def test_keep_all_original(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_text = "line 1\nline 2\nline 3\n"
            conf_text = "line 1\nLINE TWO\nline 3\n"
            original, conflict = self._setup_files(tmpdir, orig_text, conf_text)

            hunks = compute_diff(orig_text, conf_text)
            choices = {
                h["index"]: "original"
                for h in hunks
                if h["type"] != "equal"
            }
            resolve_hunks(original, conflict, tmpdir, hunks, choices)

            with open(original) as f:
                assert f.read() == orig_text
            assert not os.path.exists(conflict)

    def test_keep_all_conflict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_text = "line 1\nline 2\nline 3\n"
            conf_text = "line 1\nLINE TWO\nline 3\n"
            original, conflict = self._setup_files(tmpdir, orig_text, conf_text)

            hunks = compute_diff(orig_text, conf_text)
            choices = {
                h["index"]: "conflict"
                for h in hunks
                if h["type"] != "equal"
            }
            resolve_hunks(original, conflict, tmpdir, hunks, choices)

            with open(original) as f:
                assert f.read() == conf_text
            assert not os.path.exists(conflict)

    def test_mixed_choices(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_text = "a\nb\nc\nd\ne\n"
            conf_text = "a\nB\nc\nD\ne\n"
            original, conflict = self._setup_files(tmpdir, orig_text, conf_text)

            hunks = compute_diff(orig_text, conf_text)
            replace_hunks = [h for h in hunks if h["type"] == "replace"]
            choices = {
                replace_hunks[0]["index"]: "conflict",
                replace_hunks[1]["index"]: "original",
            }
            resolve_hunks(original, conflict, tmpdir, hunks, choices)

            with open(original) as f:
                content = f.read()
            assert content == "a\nB\nc\nd\ne\n"

    def test_keep_both(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_text = "a\nb\nc\n"
            conf_text = "a\nB\nc\n"
            original, conflict = self._setup_files(tmpdir, orig_text, conf_text)

            hunks = compute_diff(orig_text, conf_text)
            replace_hunks = [h for h in hunks if h["type"] == "replace"]
            choices = {replace_hunks[0]["index"]: "both"}
            resolve_hunks(original, conflict, tmpdir, hunks, choices)

            with open(original) as f:
                content = f.read()
            assert "b" in content
            assert "B" in content


class TestPathTraversal:
    def test_keep_original_rejects_path_outside_root(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = os.path.join(tmpdir, "notes.txt")
            with open(original, "w") as f:
                f.write("x")
            # conflict path is outside tmpdir
            evil_conflict = "/tmp/evil-file.txt"
            try:
                with open(evil_conflict, "w") as f:
                    f.write("evil")
                try:
                    keep_original(original, evil_conflict, tmpdir)
                    assert False, "Should have raised ValueError"
                except ValueError as e:
                    assert "traversal" in str(e).lower()
            finally:
                if os.path.exists(evil_conflict):
                    os.unlink(evil_conflict)

    def test_keep_conflict_rejects_path_outside_root(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            conflict = os.path.join(tmpdir, "conflict.txt")
            with open(conflict, "w") as f:
                f.write("x")
            evil_original = "/tmp/evil-target.txt"
            try:
                keep_conflict(evil_original, conflict, tmpdir)
                assert False, "Should have raised ValueError"
            except ValueError as e:
                assert "traversal" in str(e).lower()

    def test_symlink_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a symlink inside tmpdir that points outside
            target = "/tmp/symlink-target-test.txt"
            try:
                with open(target, "w") as f:
                    f.write("secret")
                link = os.path.join(tmpdir, "evil-link.txt")
                os.symlink(target, link)
                conflict = os.path.join(tmpdir, "conflict.txt")
                with open(conflict, "w") as f:
                    f.write("x")
                try:
                    keep_original(link, conflict, tmpdir)
                    assert False, "Should have raised ValueError"
                except ValueError as e:
                    assert "traversal" in str(e).lower()
            finally:
                if os.path.exists(target):
                    os.unlink(target)
