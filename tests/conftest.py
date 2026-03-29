"""Shared pytest fixtures.

KDBX-specific fixtures and helpers live in conftest_kdbx.py.
This file re-exports the fixtures so pytest auto-discovers them.
"""

from tests.conftest_kdbx import kdbx_base_dir  # noqa: F401
