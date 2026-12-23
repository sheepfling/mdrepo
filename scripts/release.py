"""Build and validate release distributions outside the hosting-provider workflow."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path

import mdrepo
from scripts._environment import RELEASE_TAG_ENV, ROOT, build_environment


class ReleaseError(RuntimeError):
    """Raised when release metadata or artifacts are invalid."""


def project_version() -> str:
    """Read the dynamically resolved version from installed package metadata."""

    try:
        return package_version(mdrepo.__name__)
    except PackageNotFoundError as error:
        raise ReleaseError(
            "package metadata is unavailable; install the project before building a release"
        ) from error


def verify_tag(tag: str | None) -> str:
    """Return the project version if the supplied release tag matches it."""

    if not tag:
        raise ReleaseError(f"{RELEASE_TAG_ENV} is required for a release build")
    version = project_version()
    if tag.removeprefix("v") != version:
        raise ReleaseError(f"{RELEASE_TAG_ENV} does not match project version {version!r}")
    return version


def build_release(*, output: Path, tag: str | None = None) -> tuple[Path, ...]:
    """Build sdist and wheel, validate them with twine, and return their paths."""

    version = verify_tag(tag or os.environ.get(RELEASE_TAG_ENV))
    output.mkdir(parents=True, exist_ok=True)
    _clean_distribution_artifacts(output)
    build_command = [
        sys.executable,
        "-m",
        "build",
        "--sdist",
        "--wheel",
        "--outdir",
        str(output),
    ]
    result = subprocess.run(build_command, cwd=ROOT, env=build_environment(version), check=False)
    if result.returncode:
        raise ReleaseError(f"distribution build failed with status {result.returncode}")

    distributions = tuple(
        path
        for path in sorted(output.glob("*.whl")) + sorted(output.glob("*.tar.gz"))
        if path.is_file() and not path.is_symlink()
    )
    if not distributions:
        raise ReleaseError(f"no distributions were produced in {output}")

    check_command = [sys.executable, "-m", "twine", "check", *(str(path) for path in distributions)]
    result = subprocess.run(check_command, cwd=ROOT, check=False)
    if result.returncode:
        raise ReleaseError(f"twine validation failed with status {result.returncode}")
    return distributions


def _clean_distribution_artifacts(output: Path) -> None:
    """Remove prior wheel and source-distribution artifacts from the output directory."""

    artifacts = {*output.glob("*.whl"), *output.glob("*.tar.gz")}
    for artifact in artifacts:
        if artifact.is_file() or artifact.is_symlink():
            artifact.unlink()


def main(argv: Sequence[str] = ()) -> int:
    """Run one provider-neutral release operation."""

    parser = argparse.ArgumentParser(description="Build and validate mdrepo release artifacts.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build", help="Build and validate the release distributions.")
    build.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args(argv)

    try:
        if args.command == "build":
            build_release(output=args.output)
    except (OSError, ReleaseError) as error:
        print(f"release: error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
