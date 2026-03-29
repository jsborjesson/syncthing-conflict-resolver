"""Shared test fixtures for KDBX tests.

Creates test databases ONCE per session. Uses a pre-computed
transformed_key instead of password-based KDF to make creation
and opening near-instant (~0.001s vs ~0.6s per operation).

Route tests still need password-based databases since the Flask
routes use real password authentication.
"""

import hashlib
import os
import shutil
import tempfile

import pytest
from pykeepass import PyKeePass, create_database
from pykeepass.pykeepass import BLANK_DATABASE_LOCATION, BLANK_DATABASE_PASSWORD

TEST_PASSWORD = "testpassword123"

# Pre-computed transformed key — bypasses Argon2 KDF entirely.
# Only used for test databases that are opened directly (differ/resolver tests).
_TEST_TK = hashlib.sha256(b"test-fixture-key").digest()


def _create_fast_db(path):
    """Create an empty KDBX using transformed_key (no KDF cost)."""
    kp = PyKeePass(BLANK_DATABASE_LOCATION, BLANK_DATABASE_PASSWORD)
    kp.filename = path
    kp.password = None
    kp.keyfile = None
    kp.save(transformed_key=_TEST_TK)
    return PyKeePass(path, transformed_key=_TEST_TK)


def _open_fast(path):
    """Open a KDBX using the test transformed_key."""
    return PyKeePass(path, transformed_key=_TEST_TK)


def _save_fast(kp):
    """Save a KDBX using the test transformed_key."""
    kp.save(transformed_key=_TEST_TK)


@pytest.fixture(scope="session")
def kdbx_base_dir():
    """Build all base KDBX test databases once per session.

    Yields a dict of name -> path/info mappings.
    """
    tmpdir = tempfile.mkdtemp(prefix="scr-kdbx-base-")

    bases = {}

    # --- Base: single entry (GitHub) ---
    path = os.path.join(tmpdir, "single.kdbx")
    kp = _create_fast_db(path)
    kp.add_entry(kp.root_group, title="GitHub", username="user1",
                 password="pass1", url="https://github.com")
    _save_fast(kp)
    kp = _open_fast(path)
    single_uuid = str(kp.find_entries(title="GitHub", first=True).uuid)
    bases["single"] = {"path": path, "uuids": [single_uuid]}

    # --- Base: two entries (GitHub + Email) ---
    path = os.path.join(tmpdir, "double.kdbx")
    kp = _create_fast_db(path)
    kp.add_entry(kp.root_group, title="GitHub", username="user1", password="pass1")
    kp.add_entry(kp.root_group, title="Email", username="user2", password="pass2")
    _save_fast(kp)
    kp = _open_fast(path)
    double_uuids = [str(e.uuid) for e in kp.entries]
    bases["double"] = {"path": path, "uuids": double_uuids}

    # --- Base: two entries for delete test (Keep + Delete) ---
    path = os.path.join(tmpdir, "two_for_delete.kdbx")
    kp = _create_fast_db(path)
    kp.add_entry(kp.root_group, title="Keep", username="k", password="k")
    kp.add_entry(kp.root_group, title="Delete", username="d", password="d")
    _save_fast(kp)
    kp = _open_fast(path)
    del_uuids = [str(e.uuid) for e in kp.entries]
    bases["two_for_delete"] = {"path": path, "uuids": del_uuids}

    # --- Base: single entry with url (for modify test) ---
    path = os.path.join(tmpdir, "single_with_url.kdbx")
    kp = _create_fast_db(path)
    kp.add_entry(kp.root_group, title="GitHub", username="user1",
                 password="oldpass", url="https://github.com")
    _save_fast(kp)
    kp = _open_fast(path)
    swu_uuid = str(kp.find_entries(title="GitHub", first=True).uuid)
    bases["single_with_url"] = {"path": path, "uuids": [swu_uuid]}

    # --- Base: for removed test (GitHub + ToDelete) ---
    path = os.path.join(tmpdir, "with_to_delete.kdbx")
    kp = _create_fast_db(path)
    kp.add_entry(kp.root_group, title="GitHub", username="user1", password="pass1")
    kp.add_entry(kp.root_group, title="ToDelete", username="del", password="del123")
    _save_fast(kp)
    bases["with_to_delete"] = {"path": path}

    # --- Pre-built conflict pairs (read-only, for differ tests) ---
    # Identical pair
    identical_conf = os.path.join(tmpdir, "double_copy.kdbx")
    shutil.copy2(bases["double"]["path"], identical_conf)
    bases["identical_pair"] = {
        "original": bases["double"]["path"],
        "conflict": identical_conf,
    }

    # Added pair
    added_conf = os.path.join(tmpdir, "single_added.kdbx")
    shutil.copy2(bases["single"]["path"], added_conf)
    kp = _open_fast(added_conf)
    kp.add_entry(kp.root_group, title="NewSite", username="new", password="new123")
    _save_fast(kp)
    bases["added_pair"] = {
        "original": bases["single"]["path"],
        "conflict": added_conf,
    }

    # Removed pair
    removed_conf = os.path.join(tmpdir, "removed.kdbx")
    shutil.copy2(bases["with_to_delete"]["path"], removed_conf)
    kp = _open_fast(removed_conf)
    entry = kp.find_entries(title="ToDelete", first=True)
    kp.delete_entry(entry)
    _save_fast(kp)
    bases["removed_pair"] = {
        "original": bases["with_to_delete"]["path"],
        "conflict": removed_conf,
    }

    # Modified pair
    modified_conf = os.path.join(tmpdir, "modified.kdbx")
    shutil.copy2(bases["single_with_url"]["path"], modified_conf)
    kp = _open_fast(modified_conf)
    entry = kp.find_entries(title="GitHub", first=True)
    entry.password = "newpass"
    entry.url = "https://github.com/login"
    _save_fast(kp)
    bases["modified_pair"] = {
        "original": bases["single_with_url"]["path"],
        "conflict": modified_conf,
    }

    # Mtime pair
    mtime_conf = os.path.join(tmpdir, "mtime.kdbx")
    shutil.copy2(bases["single"]["path"], mtime_conf)
    kp = _open_fast(mtime_conf)
    entry = kp.find_entries(title="GitHub", first=True)
    entry.password = "changed"
    _save_fast(kp)
    bases["mtime_pair"] = {
        "original": bases["single"]["path"],
        "conflict": mtime_conf,
    }

    # --- Subgroup pair (entries inside nested groups) ---
    subgroup_orig = os.path.join(tmpdir, "subgroup_orig.kdbx")
    kp = _create_fast_db(subgroup_orig)
    social = kp.add_group(kp.root_group, "Social")
    kp.add_entry(social, title="Twitter", username="user1", password="pass1")
    _save_fast(kp)
    subgroup_conf = os.path.join(tmpdir, "subgroup_conf.kdbx")
    shutil.copy2(subgroup_orig, subgroup_conf)
    kp = _open_fast(subgroup_conf)
    entry = kp.find_entries(title="Twitter", first=True)
    entry.password = "newpass"
    _save_fast(kp)
    bases["subgroup_pair"] = {
        "original": subgroup_orig,
        "conflict": subgroup_conf,
    }

    # --- Route test folder (uses real password — created once) ---
    route_dir = os.path.join(tmpdir, "route_base")
    os.makedirs(route_dir)
    route_orig = os.path.join(route_dir, "passwords.kdbx")
    kp = create_database(route_orig, password=TEST_PASSWORD)
    kp.add_entry(kp.root_group, title="GitHub", username="user1", password="pass1")
    kp.save()
    route_conf = os.path.join(
        route_dir, "passwords.sync-conflict-20240101-120000-ABCDEFG.kdbx"
    )
    shutil.copy2(route_orig, route_conf)
    kp = PyKeePass(route_conf, password=TEST_PASSWORD)
    entry = kp.find_entries(title="GitHub", first=True)
    entry.password = "newpass123"
    kp.add_entry(kp.root_group, title="NewSite", username="new", password="new456")
    kp.save()
    bases["route_folder"] = route_dir

    # --- Multi-conflict route folder (2 conflicts for same kdbx) ---
    multi_dir = os.path.join(tmpdir, "multi_route_base")
    os.makedirs(multi_dir)
    multi_orig = os.path.join(multi_dir, "passwords.kdbx")
    kp = create_database(multi_orig, password=TEST_PASSWORD)
    kp.add_entry(kp.root_group, title="GitHub", username="user1", password="pass1")
    kp.save()
    # Conflict 1 (newer)
    multi_conf1 = os.path.join(
        multi_dir, "passwords.sync-conflict-20240201-120000-AAAAAAA.kdbx"
    )
    shutil.copy2(multi_orig, multi_conf1)
    kp = PyKeePass(multi_conf1, password=TEST_PASSWORD)
    entry = kp.find_entries(title="GitHub", first=True)
    entry.password = "newpass1"
    kp.save()
    # Conflict 2 (older)
    multi_conf2 = os.path.join(
        multi_dir, "passwords.sync-conflict-20240101-120000-BBBBBBB.kdbx"
    )
    shutil.copy2(multi_orig, multi_conf2)
    kp = PyKeePass(multi_conf2, password=TEST_PASSWORD)
    entry = kp.find_entries(title="GitHub", first=True)
    entry.password = "newpass2"
    kp.save()
    bases["multi_route_folder"] = multi_dir

    yield bases

    shutil.rmtree(tmpdir, ignore_errors=True)


def copy_pair_to_tmpdir(orig_src, conf_src):
    """Copy an original+conflict pair to a fresh temp directory."""
    tmpdir = tempfile.mkdtemp(prefix="scr-test-")
    orig = os.path.join(tmpdir, "orig.kdbx")
    conf = os.path.join(tmpdir, "conflict.kdbx")
    shutil.copy2(orig_src, orig)
    shutil.copy2(conf_src, conf)
    return tmpdir, orig, conf
