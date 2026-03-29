"""Integration tests for the KeePass KDBX routes."""

import os
import shutil
import tempfile

import pytest
from pykeepass import PyKeePass

from tests.conftest import TEST_PASSWORD

from app import create_app
from app.config import Config
from app.scanner import scan_folder


class TestConfig(Config):
    TESTING = True


@pytest.fixture
def kdbx_folder(kdbx_base_dir):
    """Copy the pre-built route folder to a fresh temp dir for mutation."""
    src = kdbx_base_dir["route_folder"]
    tmpdir = tempfile.mkdtemp(prefix="scr-route-test-")
    dst = tmpdir
    # Copy all files from the route base folder
    for name in os.listdir(src):
        shutil.copy2(os.path.join(src, name), os.path.join(dst, name))
    yield dst
    shutil.rmtree(tmpdir, ignore_errors=True)


@pytest.fixture
def kdbx_app(kdbx_folder):
    test_config = TestConfig()
    test_config.SCR_FOLDER = kdbx_folder
    return create_app(test_config)


@pytest.fixture
def kdbx_client(kdbx_app):
    return kdbx_app.test_client()


def _get_kdbx_conflict_id(folder):
    conflicts = scan_folder(folder)
    kdbx = [c for c in conflicts if c.is_kdbx]
    assert len(kdbx) == 1
    return kdbx[0].id


class TestKdbxUnlockRoute:
    def test_unlock_page_returns_200(self, kdbx_client, kdbx_folder):
        cid = _get_kdbx_conflict_id(kdbx_folder)
        response = kdbx_client.get(f"/resolve-kdbx/{cid}")
        assert response.status_code == 200
        assert b"Master Password" in response.data

    def test_unlock_with_correct_password_shows_diff(self, kdbx_client, kdbx_folder):
        cid = _get_kdbx_conflict_id(kdbx_folder)
        response = kdbx_client.post(
            f"/resolve-kdbx/{cid}/unlock",
            data={"password": TEST_PASSWORD},
        )
        assert response.status_code == 200
        assert b"modified" in response.data
        assert b"GitHub" in response.data
        assert b"NewSite" in response.data

    def test_unlock_with_wrong_password_redirects(self, kdbx_client, kdbx_folder):
        cid = _get_kdbx_conflict_id(kdbx_folder)
        response = kdbx_client.post(
            f"/resolve-kdbx/{cid}/unlock",
            data={"password": "wrongpassword"},
        )
        assert response.status_code == 302

    def test_unlock_without_password_redirects(self, kdbx_client, kdbx_folder):
        cid = _get_kdbx_conflict_id(kdbx_folder)
        response = kdbx_client.post(
            f"/resolve-kdbx/{cid}/unlock",
            data={"password": ""},
        )
        assert response.status_code == 302


class TestKdbxMergeRoute:
    def test_merge_applies_choices(self, kdbx_client, kdbx_folder):
        cid = _get_kdbx_conflict_id(kdbx_folder)

        response = kdbx_client.post(
            f"/resolve-kdbx/{cid}/unlock",
            data={"password": TEST_PASSWORD},
        )
        assert response.status_code == 200

        orig_path = os.path.join(kdbx_folder, "passwords.kdbx")
        kp = PyKeePass(orig_path, password=TEST_PASSWORD)
        github_uuid = str(kp.find_entries(title="GitHub", first=True).uuid)

        conf_path = os.path.join(
            kdbx_folder, "passwords.sync-conflict-20240101-120000-ABCDEFG.kdbx"
        )
        kp_conf = PyKeePass(conf_path, password=TEST_PASSWORD)
        new_uuid = str(kp_conf.find_entries(title="NewSite", first=True).uuid)

        response = kdbx_client.post(
            f"/resolve-kdbx/{cid}/merge",
            data={
                "password": TEST_PASSWORD,
                f"entry_{github_uuid}": "conflict",
                f"entry_{new_uuid}": "add",
            },
        )
        assert response.status_code == 302

        kp_result = PyKeePass(orig_path, password=TEST_PASSWORD)
        github = kp_result.find_entries(title="GitHub", first=True)
        assert github.password == "newpass123"
        new_site = kp_result.find_entries(title="NewSite", first=True)
        assert new_site is not None

        assert not os.path.exists(conf_path)

    def test_merge_without_password_redirects(self, kdbx_client, kdbx_folder):
        cid = _get_kdbx_conflict_id(kdbx_folder)
        response = kdbx_client.post(
            f"/resolve-kdbx/{cid}/merge",
            data={"password": ""},
        )
        assert response.status_code == 302
