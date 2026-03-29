"""Tests for KeePass database diffing."""

import os
import shutil
import tempfile

from pykeepass import PyKeePass, create_database

from app.kdbx_differ import compare_databases


TEST_PASSWORD = "testpassword123"


def _create_db(path, password=TEST_PASSWORD, entries=None):
    """Create a test KDBX database with optional entries.

    entries: list of dicts with keys: title, username, password, url, notes, group
    """
    kp = create_database(path, password=password)
    for entry_data in (entries or []):
        group_name = entry_data.get("group")
        if group_name:
            group = kp.find_groups(name=group_name, first=True)
            if group is None:
                group = kp.add_group(kp.root_group, group_name)
        else:
            group = kp.root_group
        kp.add_entry(
            group,
            title=entry_data.get("title", ""),
            username=entry_data.get("username", ""),
            password=entry_data.get("password", ""),
            url=entry_data.get("url", ""),
            notes=entry_data.get("notes", ""),
        )
    kp.save()
    return path


class TestCompareIdentical:
    def test_identical_databases_no_changes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            entries = [
                {"title": "GitHub", "username": "user1", "password": "pass1"},
                {"title": "Email", "username": "user2", "password": "pass2"},
            ]
            orig_path = _create_db(
                os.path.join(tmpdir, "orig.kdbx"), entries=entries
            )
            # Copy to create identical conflict
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)

            result = compare_databases(orig_path, conf_path, TEST_PASSWORD)

            assert len(result["added"]) == 0
            assert len(result["removed"]) == 0
            assert len(result["modified"]) == 0
            assert result["unchanged"] == 2


class TestCompareAdded:
    def test_entry_added_in_conflict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path = _create_db(
                os.path.join(tmpdir, "orig.kdbx"),
                entries=[{"title": "GitHub", "username": "user1", "password": "pass1"}],
            )
            # Copy, then add an entry to the conflict copy
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)
            kp = PyKeePass(conf_path, password=TEST_PASSWORD)
            kp.add_entry(kp.root_group, title="NewSite", username="new", password="new123")
            kp.save()

            result = compare_databases(orig_path, conf_path, TEST_PASSWORD)

            assert len(result["added"]) == 1
            assert result["added"][0]["title"] == "NewSite"
            assert result["unchanged"] == 1


class TestCompareRemoved:
    def test_entry_removed_in_conflict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path = _create_db(
                os.path.join(tmpdir, "orig.kdbx"),
                entries=[
                    {"title": "GitHub", "username": "user1", "password": "pass1"},
                    {"title": "ToDelete", "username": "del", "password": "del123"},
                ],
            )
            # Copy, then remove an entry from the conflict copy
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)
            kp = PyKeePass(conf_path, password=TEST_PASSWORD)
            entry = kp.find_entries(title="ToDelete", first=True)
            kp.delete_entry(entry)
            kp.save()

            result = compare_databases(orig_path, conf_path, TEST_PASSWORD)

            assert len(result["removed"]) == 1
            assert result["removed"][0]["title"] == "ToDelete"
            assert result["unchanged"] == 1


class TestCompareModified:
    def test_modified_entry_detected_with_changed_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path = _create_db(
                os.path.join(tmpdir, "orig.kdbx"),
                entries=[{"title": "GitHub", "username": "user1", "password": "oldpass", "url": "https://github.com"}],
            )
            # Copy, then modify the entry in the conflict copy
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)
            kp = PyKeePass(conf_path, password=TEST_PASSWORD)
            entry = kp.find_entries(title="GitHub", first=True)
            entry.password = "newpass"
            entry.url = "https://github.com/login"
            kp.save()

            result = compare_databases(orig_path, conf_path, TEST_PASSWORD)

            assert len(result["modified"]) == 1
            mod = result["modified"][0]
            assert "password" in mod["changed_fields"]
            assert "url" in mod["changed_fields"]
            assert "username" not in mod["changed_fields"]
            assert mod["original"]["password"] == "oldpass"
            assert mod["conflict"]["password"] == "newpass"

    def test_modified_entry_has_mtime(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path = _create_db(
                os.path.join(tmpdir, "orig.kdbx"),
                entries=[{"title": "Site", "username": "u", "password": "p"}],
            )
            conf_path = os.path.join(tmpdir, "conflict.kdbx")
            shutil.copy2(orig_path, conf_path)
            kp = PyKeePass(conf_path, password=TEST_PASSWORD)
            entry = kp.find_entries(title="Site", first=True)
            entry.password = "changed"
            kp.save()

            result = compare_databases(orig_path, conf_path, TEST_PASSWORD)

            mod = result["modified"][0]
            assert mod["original"]["mtime"] is not None
            assert mod["conflict"]["mtime"] is not None
