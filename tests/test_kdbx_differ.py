"""Tests for KeePass database diffing."""

from tests.conftest_kdbx import _TEST_TK

from app.kdbx_differ import compare_databases


class TestCompareIdentical:
    def test_identical_databases_no_changes(self, kdbx_base_dir):
        pair = kdbx_base_dir["identical_pair"]
        result = compare_databases(
            pair["original"], pair["conflict"], transformed_key=_TEST_TK
        )
        assert len(result["added"]) == 0
        assert len(result["removed"]) == 0
        assert len(result["modified"]) == 0
        assert result["unchanged"] == 2


class TestCompareAdded:
    def test_entry_added_in_conflict(self, kdbx_base_dir):
        pair = kdbx_base_dir["added_pair"]
        result = compare_databases(
            pair["original"], pair["conflict"], transformed_key=_TEST_TK
        )
        assert len(result["added"]) == 1
        assert result["added"][0]["title"] == "NewSite"
        assert result["unchanged"] == 1


class TestCompareRemoved:
    def test_entry_removed_in_conflict(self, kdbx_base_dir):
        pair = kdbx_base_dir["removed_pair"]
        result = compare_databases(
            pair["original"], pair["conflict"], transformed_key=_TEST_TK
        )
        assert len(result["removed"]) == 1
        assert result["removed"][0]["title"] == "ToDelete"
        assert result["unchanged"] == 1


class TestCompareModified:
    def test_modified_entry_detected_with_changed_fields(self, kdbx_base_dir):
        pair = kdbx_base_dir["modified_pair"]
        result = compare_databases(
            pair["original"], pair["conflict"], transformed_key=_TEST_TK
        )
        assert len(result["modified"]) == 1
        mod = result["modified"][0]
        assert "password" in mod["changed_fields"]
        assert "url" in mod["changed_fields"]
        assert "username" not in mod["changed_fields"]
        assert mod["original"]["password"] == "oldpass"
        assert mod["conflict"]["password"] == "newpass"

    def test_modified_entry_has_mtime(self, kdbx_base_dir):
        pair = kdbx_base_dir["mtime_pair"]
        result = compare_databases(
            pair["original"], pair["conflict"], transformed_key=_TEST_TK
        )
        mod = result["modified"][0]
        assert mod["original"]["mtime"] is not None
        assert mod["conflict"]["mtime"] is not None


class TestCompareSubgroup:
    def test_entry_in_subgroup_has_group_path(self, kdbx_base_dir):
        pair = kdbx_base_dir["subgroup_pair"]
        result = compare_databases(
            pair["original"], pair["conflict"], transformed_key=_TEST_TK
        )
        assert len(result["modified"]) == 1
        mod = result["modified"][0]
        assert mod["original"]["group_path"] == "Social"
        assert mod["conflict"]["group_path"] == "Social"
        assert "password" in mod["changed_fields"]
