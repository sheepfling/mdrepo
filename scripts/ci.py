"""Run the repository's CI checks locally and in hosted CI."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence

from scripts._environment import PYTHON_ROOTS, ROOT, ci_environment


def ci_commands(
    python: str = sys.executable,
    *,
    fix: bool = False,
) -> list[tuple[str, ...]]:
    """Return the ordered, platform-independent commands used by CI."""

    ruff_check = (python, "-m", "ruff", "check")
    ruff_format = (python, "-m", "ruff", "format")
    rumdl = (python, "-m", "scripts.check_rumdl")
    mdrepo_fix = (python, "-m", "mdrepo", "fix", ".")

    commands: list[tuple[str, ...]] = [
        (python, "-m", "compileall", "-q", *PYTHON_ROOTS),
    ]
    if fix:
        commands.extend(
            [
                (*ruff_check, "--fix", *PYTHON_ROOTS),
                ruff_format + PYTHON_ROOTS,
                (*rumdl, "--fix"),
                mdrepo_fix,
            ]
        )
    commands.extend(
        [
            ruff_check + PYTHON_ROOTS,
            (python, "-m", "scripts.check_format"),
            (
                python,
                "-m",
                "pytest",
                "--cov=mdrepo",
                "--cov-report=term-missing",
            ),
            (python, "-m", "scripts.check_build"),
            (python, "-m", "scripts.check_pre_commit"),
            (python, "-m", "scripts.check_pyright"),
            rumdl,
            (python, "-m", "pre_commit", "run", "--all-files"),
            (python, "-m", "mdrepo", "check", "."),
        ]
    )
    return commands


def run_command(command: Sequence[str]) -> int:
    """Run one CI command from the repository root and return its exit code."""

    try:
        completed = subprocess.run(command, cwd=ROOT, env=ci_environment(command[0]), check=False)
    except OSError as error:
        print(f"CI command could not start: {' '.join(command)}: {error}", file=sys.stderr)
        return 1
    return completed.returncode


def main(argv: Sequence[str] = ()) -> int:
    """Run each CI command in order, stopping at the first failure."""

    parser = argparse.ArgumentParser(
        description="Run the repository's checks in the same order as CI.",
        epilog=(
            "By default every check is read-only. With --fix, Ruff, rumdl, "
            "and mdrepo may update files."
        ),
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--fix",
        action="store_true",
        help="allow formatting and lint tools to rewrite files",
    )
    modes.add_argument(
        "--native",
        action="store_true",
        help="run only the real workspace tests, requiring all VCS clients and a local p4d",
    )
    args = parser.parse_args(argv)
    if args.native:
        return run_command(
            (sys.executable, "-m", "pytest", "-v", "--tb=short", "tests/native/test_workspaces.py")
        )
    for command in ci_commands(fix=args.fix):
        print(f"$ {' '.join(command)}")
        return_code = run_command(command)
        if return_code:
            return return_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
