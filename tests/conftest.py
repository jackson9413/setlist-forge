"""Shared pytest setup: keep the test database out of the real data folder."""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


@pytest.fixture(autouse=True)
def temp_database(monkeypatch, tmp_path):
    monkeypatch.setenv("SETLISTFORGE_DB", str(tmp_path / "setlistforge-test.db"))
    yield
