"""Tests for KeePass database merge/resolution."""

import os
import shutil
import tempfile
from uuid import UUID

from pykeepass import PyKeePass, create_database

from app.kdbx_resolver import merge_databases


TEST_PASSWORD = "testpassword123"


def _create_db(path, password=TEST_PASSWORD, entries=None):
    """Create a test KDBX database with optional entries."""
    kp = create_database(path, password=password)
    created = []
    for entry_data in (entries or []):
        group = kp.root_group
        e = kp.add_entry(
            group,
            title=entry_data.get("title", ""),
            username=entry_data.get("username", ""),
            password=entry_data.get("password", ""),
            url=entry_data.get("url", ""),
            notes=entry_data.get("notes", ""),
        )
        created.append(str(e.uuid))
    kp.save()
    return path, created


class TestMergeKeepOriginal:
    def test_keep_all_original_no_changes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path, uuids = _create_db(
                os.path.join(tmpdir, "orig.kdbx"),
                entries=[{"title": "GitHub", "username": "user1", "password": "pass1"}],
            )
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)
            kp = PyKeePass(conf_path, password=TEST_PASSWORD)
            entry = kp.find_entries(title="GitHub", first=True)
            entry.password = "newpass"
            kp.save()

            # Keep original for modified entry
            choices = {uuids[0]: "original"}
            merge_databases(orig_path, conf_path, TEST_PASSWORD, choices)

            # Verify original kept
            kp_result = PyKeePass(orig_path, password=TEST_PASSWORD)
            entry = kp_result.find_entries(title="GitHub", first=True)
            assert entry.password == "pass1"
            # Conflict file should be deleted
            assert not os.path.exists(conf_path)


class TestMergeAcceptConflict:
    def test_accept_conflict_updates_entry(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path, uuids = _create_db(
                os.path.join(tmpdir, "orig.kdbx"),
                entries=[{"title": "GitHub", "username": "user1", "password": "oldpass", "url": "https://github.com"}],
            )
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)
            kp = PyKeePass(conf_path, password=TEST_PASSWORD)
            entry = kp.find_entries(title="GitHub", first=True)
            entry.password = "newpass"
            entry.url = "https://github.com/login"
            kp.save()

            choices = {uuids[0]: "conflict"}
            merge_databases(orig_path, conf_path, TEST_PASSWORD, choices)

            kp_result = PyKeePass(orig_path, password=TEST_PASSWORD)
            entry = kp_result.find_entries(title="GitHub", first=True)
            assert entry.password == "newpass"
            assert entry.url == "https://github.com/login"
            assert not os.path.exists(conf_path)


class TestMergeAddEntry:
    def test_add_new_entry_from_conflict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path, _ = _create_db(
                os.path.join(tmpdir, "orig.kdbx"),
                entries=[{"title": "GitHub", "username": "user1", "password": "pass1"}],
            )
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)
            kp = PyKeePass(conf_path, password=TEST_PASSWORD)
            new_entry = kp.add_entry(kp.root_group, title="NewSite", username="new", password="new123")
            new_uuid = str(new_entry.uuid)
            kp.save()

            choices = {new_uuid: "add"}
            merge_databases(orig_path, conf_path, TEST_PASSWORD, choices)

            kp_result = PyKeePass(orig_path, password=TEST_PASSWORD)
            assert len(kp_result.entries) == 2
            added = kp_result.find_entries(title="NewSite", first=True)
            assert added is not None
            assert added.username == "new"
            assert not os.path.exists(conf_path)


class TestMergeDeleteEntry:
    def test_delete_entry(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path, uuids = _create_db(
                os.path.join(tmpdir, "orig.kdbx"),
                entries=[
                    {"title": "Keep", "username": "k", "password": "k"},
                    {"title": "Delete", "username": "d", "password": "d"},
                ],
            )
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)

            # Delete the second entry (removed in conflict)
            choices = {uuids[1]: "delete"}
            merge_databases(orig_path, conf_path, TEST_PASSWORD, choices)

            kp_result = PyKeePass(orig_path, password=TEST_PASSWORD)
            assert len(kp_result.entries) == 1
            assert kp_result.find_entries(title="Keep", first=True) is not None
            assert kp_result.find_entries(title="Delete", first=True) is None
            assert not os.path.exists(conf_path)
