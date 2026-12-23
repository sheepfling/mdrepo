"""Check the implementation and the completeness of the installed public API."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    """Run Pyright using the active development environment."""

    command = [
        sys.executable,
        "-m",
        "pyright",
        "--pythonpath",
        sys.executable,
        f"--pythonversion={sys.version_info.major}.{sys.version_info.minor}",
    ]
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode:
        return result.returncode
    return subprocess.run([*command, "--verifytypes", "mdrepo"], cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
