"""Tests for KeePass database merge/resolution."""

import os
import shutil

from pykeepass import PyKeePass

from tests.conftest_kdbx import _TEST_TK, copy_pair_to_tmpdir

from app.kdbx_resolver import merge_databases


def _open(path):
    return PyKeePass(path, transformed_key=_TEST_TK)


class TestMergeKeepOriginal:
    def test_keep_all_original_no_changes(self, kdbx_base_dir):
        base = kdbx_base_dir["single"]
        tmpdir, orig, conf = copy_pair_to_tmpdir(
            base["path"], kdbx_base_dir["mtime_pair"]["conflict"]
        )
        try:
            choices = {base["uuids"][0]: "original"}
            merge_databases(orig, conf, choices=choices, transformed_key=_TEST_TK)

            kp = _open(orig)
            entry = kp.find_entries(title="GitHub", first=True)
            assert entry.password == "pass1"
            assert not os.path.exists(conf)
        finally:
            shutil.rmtree(tmpdir)


class TestMergeAcceptConflict:
    def test_accept_conflict_updates_entry(self, kdbx_base_dir):
        base = kdbx_base_dir["single_with_url"]
        tmpdir, orig, conf = copy_pair_to_tmpdir(
            base["path"], kdbx_base_dir["modified_pair"]["conflict"]
        )
        try:
            choices = {base["uuids"][0]: "conflict"}
            merge_databases(orig, conf, choices=choices, transformed_key=_TEST_TK)

            kp = _open(orig)
            entry = kp.find_entries(title="GitHub", first=True)
            assert entry.password == "newpass"
            assert entry.url == "https://github.com/login"
            assert not os.path.exists(conf)
        finally:
            shutil.rmtree(tmpdir)


class TestMergeAddEntry:
    def test_add_new_entry_from_conflict(self, kdbx_base_dir):
        base = kdbx_base_dir["single"]
        added_conf = kdbx_base_dir["added_pair"]["conflict"]
        tmpdir, orig, conf = copy_pair_to_tmpdir(base["path"], added_conf)
        try:
            kp_conf = _open(conf)
            new_uuid = str(kp_conf.find_entries(title="NewSite", first=True).uuid)

            choices = {new_uuid: "add"}
            merge_databases(orig, conf, choices=choices, transformed_key=_TEST_TK)

            kp = _open(orig)
            assert len(kp.entries) == 2
            added = kp.find_entries(title="NewSite", first=True)
            assert added is not None
            assert added.username == "new"
            assert not os.path.exists(conf)
        finally:
            shutil.rmtree(tmpdir)


class TestMergeDeleteEntry:
    def test_delete_entry(self, kdbx_base_dir):
        base = kdbx_base_dir["two_for_delete"]
        tmpdir, orig, conf = copy_pair_to_tmpdir(base["path"], base["path"])
        try:
            choices = {base["uuids"][1]: "delete"}
            merge_databases(orig, conf, choices=choices, transformed_key=_TEST_TK)

            kp = _open(orig)
            assert len(kp.entries) == 1
            assert kp.find_entries(title="Keep", first=True) is not None
            assert kp.find_entries(title="Delete", first=True) is None
            assert not os.path.exists(conf)
        finally:
            shutil.rmtree(tmpdir)
