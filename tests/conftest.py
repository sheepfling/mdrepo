"""Shared test isolation fixtures."""

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from tests.constants import TOOL_TABLE
from tests.support import RepositoryBuilder

# Only an explicit native test run should require external VCS clients or start p4d.
collect_ignore = ["native"]


@pytest.fixture
def tmp_path() -> Iterator[Path]:
    """Provide temporary repositories inside the checkout for predictable cleanup."""

    repository_tmp = Path(__file__).resolve().parents[1] / ".tmp"
    repository_tmp.mkdir(exist_ok=True, parents=True)
    # Keep this patch separate from the test's monkeypatch fixture so its cwd
    # changes are undone before TemporaryDirectory cleanup (required on Windows).
    with (
        TemporaryDirectory(prefix="pytest-", dir=repository_tmp) as directory,
        pytest.MonkeyPatch.context() as environment,
    ):
        test_root = Path(directory)
        # Bound portable Git discovery and keep machine-global ignores out of fixtures.
        (test_root / ".git").mkdir()
        environment.setenv("XDG_CONFIG_HOME", str(test_root / ".git" / "test-config"))
        (test_root / "pyproject.toml").write_text(f"{TOOL_TABLE}\n", encoding="utf-8")
        yield test_root


@pytest.fixture
def repository(tmp_path: Path) -> RepositoryBuilder:
    """Provide a builder for readable, isolated repository integration tests."""

    return RepositoryBuilder(root=tmp_path)


@pytest.fixture
def git_repository(
    repository: RepositoryBuilder, monkeypatch: pytest.MonkeyPatch
) -> RepositoryBuilder:
    """Initialize a real index without inheriting the enclosing checkout or user settings."""
    if not shutil.which("git"):
        pytest.skip("Git needed to populate the index")
    monkeypatch.chdir(repository.root)
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    subprocess.run(["git", "init", "-q", "-b", "master"], check=True)
    return repository
