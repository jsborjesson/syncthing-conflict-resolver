"""Integration tests for the Flask routes."""

import os
import tempfile

import pytest

from app import create_app
from app.config import Config
from app.scanner import scan_folder


class TestConfig(Config):
    TESTING = True


@pytest.fixture
def conflict_folder():
    """Create a temp folder with conflict files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Original file
        orig = os.path.join(tmpdir, "notes.txt")
        with open(orig, "w") as f:
            f.write("line 1\nline 2\nline 3\n")

        # Conflict file
        conflict = os.path.join(
            tmpdir, "notes.sync-conflict-20231215-140530-ABCDEFG.txt"
        )
        with open(conflict, "w") as f:
            f.write("line 1\nLINE TWO\nline 3\n")

        yield tmpdir


@pytest.fixture
def app(conflict_folder):
    """Create a Flask test app pointed at the conflict folder."""
    test_config = TestConfig()
    test_config.SCR_FOLDER = conflict_folder
    application = create_app(test_config)
    return application


@pytest.fixture
def client(app):
    return app.test_client()


class TestIndexRoute:
    def test_index_returns_200(self, client):
        response = client.get("/")
        assert response.status_code == 200

    def test_index_lists_conflicts(self, client):
        response = client.get("/")
        assert b"notes.txt" in response.data

    def test_index_htmx_returns_partial(self, client):
        response = client.get("/", headers={"HX-Request": "true"})
        assert response.status_code == 200
        assert b"notes.txt" in response.data
        # Partial should not include full page structure
        assert b"<!DOCTYPE html>" not in response.data


class TestResolveRoute:
    def _get_conflict_id(self, conflict_folder):
        conflicts = scan_folder(conflict_folder)
        assert len(conflicts) > 0
        return conflicts[0].id

    def test_resolve_returns_200(self, client, conflict_folder):
        cid = self._get_conflict_id(conflict_folder)
        response = client.get(f"/resolve/{cid}")
        assert response.status_code == 200

    def test_resolve_shows_diff(self, client, conflict_folder):
        cid = self._get_conflict_id(conflict_folder)
        response = client.get(f"/resolve/{cid}")
        # Equal hunks render as plain text
        assert b"line 1" in response.data
        # Changed content appears (possibly inside inline diff marks)
        assert b"LINE TWO" in response.data or b"LINE" in response.data

    def test_resolve_unknown_id_redirects(self, client):
        response = client.get("/resolve/nonexistent1234")
        assert response.status_code == 302

    def test_keep_original_deletes_conflict(self, client, conflict_folder):
        cid = self._get_conflict_id(conflict_folder)
        response = client.post(f"/resolve/{cid}/keep-original")
        assert response.status_code == 302

        # Conflict should be resolved
        remaining = scan_folder(conflict_folder)
        assert len(remaining) == 0

        # Original should be unchanged
        orig = os.path.join(conflict_folder, "notes.txt")
        with open(orig) as f:
            assert f.read() == "line 1\nline 2\nline 3\n"

    def test_keep_conflict_replaces_original(self, client, conflict_folder):
        cid = self._get_conflict_id(conflict_folder)
        response = client.post(f"/resolve/{cid}/keep-conflict")
        assert response.status_code == 302

        remaining = scan_folder(conflict_folder)
        assert len(remaining) == 0

        orig = os.path.join(conflict_folder, "notes.txt")
        with open(orig) as f:
            assert f.read() == "line 1\nLINE TWO\nline 3\n"

    def test_merge_applies_choices(self, client, conflict_folder):
        cid = self._get_conflict_id(conflict_folder)

        # First get the resolve page to see hunks
        response = client.get(f"/resolve/{cid}")
        assert response.status_code == 200

        # The diff should have a replace hunk for "line 2" -> "LINE TWO"
        # Submit merge choosing conflict for that hunk
        # We need to figure out the hunk index - hunk 1 is the replace
        response = client.post(
            f"/resolve/{cid}/merge",
            data={"hunk_1": "conflict"},
        )
        assert response.status_code == 302

        remaining = scan_folder(conflict_folder)
        assert len(remaining) == 0

        orig = os.path.join(conflict_folder, "notes.txt")
        with open(orig) as f:
            content = f.read()
        assert "LINE TWO" in content


@pytest.fixture
def multi_conflict_folder():
    """Create a temp folder with multiple conflicts for the same file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        orig = os.path.join(tmpdir, "notes.txt")
        with open(orig, "w") as f:
            f.write("original\n")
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
        yield tmpdir


@pytest.fixture
def multi_app(multi_conflict_folder):
    test_config = TestConfig()
    test_config.SCR_FOLDER = multi_conflict_folder
    return create_app(test_config)


@pytest.fixture
def multi_client(multi_app):
    return multi_app.test_client()


class TestMultiConflict:
    def test_resolve_shows_sibling_progress(self, multi_client, multi_conflict_folder):
        conflicts = scan_folder(multi_conflict_folder)
        cid = conflicts[0].id
        response = multi_client.get(f"/resolve/{cid}")
        assert response.status_code == 200
        assert b"1 of 2" in response.data

    def test_index_shows_grouped_row_with_count(self, multi_client):
        response = multi_client.get("/")
        assert response.status_code == 200
        # Should show "2 conflicts" badge in a single grouped row
        assert b"2 conflicts" in response.data
        # notes.txt should appear only once (grouped), not twice
        assert response.data.count(b"notes.txt") == 1

    def test_keep_original_redirects_to_next_sibling(
        self, multi_client, multi_conflict_folder
    ):
        conflicts = scan_folder(multi_conflict_folder)
        # conflicts[0] is newest (2024-01-01), conflicts[1] is older (2023-12-15)
        newest = conflicts[0]
        older = conflicts[1]
        response = multi_client.post(
            f"/resolve/{newest.id}/keep-original", follow_redirects=False
        )
        assert response.status_code == 302
        assert f"/resolve/{older.id}" in response.headers["Location"]

    def test_keep_conflict_redirects_to_next_sibling(
        self, multi_client, multi_conflict_folder
    ):
        conflicts = scan_folder(multi_conflict_folder)
        newest = conflicts[0]
        older = conflicts[1]
        response = multi_client.post(
            f"/resolve/{newest.id}/keep-conflict", follow_redirects=False
        )
        assert response.status_code == 302
        assert f"/resolve/{older.id}" in response.headers["Location"]

    def test_merge_redirects_to_next_sibling(
        self, multi_client, multi_conflict_folder
    ):
        conflicts = scan_folder(multi_conflict_folder)
        newest = conflicts[0]
        older = conflicts[1]
        response = multi_client.post(
            f"/resolve/{newest.id}/merge",
            data={"hunk_1": "original"},
            follow_redirects=False,
        )
        assert response.status_code == 302
        assert f"/resolve/{older.id}" in response.headers["Location"]

    def test_resolving_last_sibling_redirects_to_index(
        self, multi_client, multi_conflict_folder
    ):
        conflicts = scan_folder(multi_conflict_folder)
        # Resolve both, newest first
        multi_client.post(f"/resolve/{conflicts[0].id}/keep-original")
        response = multi_client.post(
            f"/resolve/{conflicts[1].id}/keep-original", follow_redirects=False
        )
        assert response.status_code == 302
        assert response.headers["Location"] == "/"
