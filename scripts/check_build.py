"""Build clean PyPI artifacts in an isolated temporary output directory."""

from __future__ import annotations

import os
import subprocess
import sys
from contextlib import suppress
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from shutil import copyfile, copytree, ignore_patterns
from tempfile import TemporaryDirectory

import mdrepo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = mdrepo.__name__
SCM_VERSION_ENV = f"SETUPTOOLS_SCM_PRETEND_VERSION_FOR_{PACKAGE_NAME.upper()}"


def main() -> int:
    """Verify both wheel and source-distribution packaging."""

    ignored = ignore_patterns(
        ".git",
        ".venv*",
        ".codex_pydeps",
        ".pip-cache",
        ".pre-commit-cache",
        ".pytest_cache",
        ".ruff_cache",
        ".rumdl_cache",
        ".tmp",
        "__pycache__",
        "build",
        "dist",
        "*.egg-info",
        ".coverage",
        ".idea",
        "inbox",
    )
    with TemporaryDirectory(prefix="mdrepo-build-") as temporary:
        temporary_root = Path(temporary)
        source = temporary_root / "source"
        output = temporary_root / "dist"
        copytree(ROOT, source, ignore=ignored)
        build_result = subprocess.run(
            [
                sys.executable,
                "-m",
                "build",
                "--sdist",
                "--wheel",
                "--outdir",
                output,
            ],
            cwd=source,
            env=_build_environment(),
            check=False,
        )
        if build_result.returncode:
            return build_result.returncode
        distributions = [
            path
            for path in sorted(Path(output).glob("*"))
            if path.is_file() and not path.is_symlink()
        ]
        checked = subprocess.run(
            [sys.executable, "-m", "twine", "check", *(str(path) for path in distributions)],
            cwd=ROOT,
            check=False,
        )
        if checked.returncode:
            return checked.returncode
        wheels = [path for path in distributions if path.suffix == ".whl"]
        if len(wheels) != 1:
            print(f"Expected one wheel, found {len(wheels)}.", file=sys.stderr)
            return 1
        return _check_consumer(wheel=wheels[0], directory=temporary_root)


def _check_consumer(*, wheel: Path, directory: Path) -> int:
    """Install the built wheel away from the checkout and the editable install."""

    environment = directory / "consumer-env"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    example = directory / "wheel_consumer.py"
    copyfile(ROOT / "scripts" / example.name, example)
    commands = [
        [sys.executable, "-I", "-m", "venv", str(environment)],
        [str(python), "-I", "-m", "pip", "install", "--disable-pip-version-check", str(wheel)],
        [str(python), "-I", str(example)],
        [sys.executable, "-I", "-m", "pyright", "--pythonpath", str(python), str(example)],
    ]
    for command in commands:
        result = subprocess.run(command, cwd=directory, check=False)
        if result.returncode:
            return result.returncode
    return 0


def _build_environment() -> dict[str, str]:
    """Pass the installed SCM-resolved version into a metadata-free source copy."""

    environment = os.environ.copy()
    with suppress(PackageNotFoundError):
        environment[SCM_VERSION_ENV] = package_version(PACKAGE_NAME)
    return environment


if __name__ == "__main__":
    raise SystemExit(main())
