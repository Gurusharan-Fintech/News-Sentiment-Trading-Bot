"""Test fixtures.

Nothing here opens a network connection or an LSEG session. The suite must pass
on a machine with no Workspace, no .env and no credentials, which is what makes
it safe to run in CI.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.config import AppConfig, load_config
from app.store import Database

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_CONFIG_DIR = REPO_ROOT / "config"


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    """A writable copy of the real config directory.

    Tests that need a broken configuration edit this copy, so the repository
    files are never touched and the tests can run in parallel later.
    """
    target = tmp_path / "config"
    shutil.copytree(REAL_CONFIG_DIR, target)
    return target


@pytest.fixture
def paper_config(config_dir: Path) -> AppConfig:
    """The paper configuration, loaded from the temporary copy."""
    return load_config("paper", config_dir=config_dir)


@pytest.fixture
def live_config(config_dir: Path) -> AppConfig:
    """The live configuration. Parsed only: nothing here authorises trading."""
    return load_config("live", config_dir=config_dir)


@pytest.fixture
def db(tmp_path: Path):
    """An isolated SQLite database with the current schema applied."""
    database = Database(tmp_path / "intraday.db").connect()
    try:
        yield database
    finally:
        database.close()
