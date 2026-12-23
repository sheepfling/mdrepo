"""Repository paths and process environments for development tools.

Keep this module standard-library only so CI can bootstrap an empty checkout.
"""

import os
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parents[1]
PYTHON_ROOTS: Final[tuple[str, ...]] = ("src", "scripts", "tests")
RELEASE_TAG_ENV: Final[str] = "RELEASE_TAG"
SCM_VERSION_ENV: Final[str] = "SETUPTOOLS_SCM_PRETEND_VERSION_FOR_MDREPO"

_PATH_ENV: Final[str] = "PATH"
_PRE_COMMIT_HOME_ENV: Final[str] = "PRE_COMMIT_HOME"
_LAUNCHER_INSTALL_FLAGS: Final[tuple[str, ...]] = (
    "PYLAUNCHER_ALLOW_INSTALL",
    "PYLAUNCHER_ALWAYS_INSTALL",
)


def build_environment(version: str | None) -> dict[str, str]:
    """Supply the resolved distribution version to builds without Git metadata."""

    environment = os.environ.copy()
    if version is not None:
        environment[SCM_VERSION_ENV] = version
    return environment


def ci_environment(executable: str) -> dict[str, str]:
    """Keep the hook cache local and prefer tools from the selected interpreter."""

    environment = os.environ.copy()
    environment[_PRE_COMMIT_HOME_ENV] = str(ROOT / ".pre-commit-cache")
    python = Path(executable)
    if python.is_absolute():
        environment[_PATH_ENV] = os.pathsep.join(
            path for path in (str(python.parent), environment.get(_PATH_ENV)) if path
        )
    return environment


def probe_environment() -> dict[str, str]:
    """Prevent the Windows launcher from installing Python during discovery."""

    environment = os.environ.copy()
    for name in _LAUNCHER_INSTALL_FLAGS:
        environment.pop(name, None)
    return environment
