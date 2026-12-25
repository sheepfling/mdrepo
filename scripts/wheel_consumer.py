"""Exercise the installed mdrepo wheel through its supported public imports."""

# pyright: strict
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import ignore_walk
import ignore_walk.git

from mdrepo import __version__
from mdrepo.gitignore import (
    GitIgnoreDecision,
    GitIgnoreError,
    GitIgnorePolicy,
    GitIgnoreWalkEntry,
    GitIgnoreWalker,
    is_gitignored,
)


def main() -> None:
    """Verify package metadata, typed decisions and the traversal protocol."""

    assert __version__ == version("mdrepo")
    assert files("mdrepo").joinpath("py.typed").is_file()
    assert GitIgnoreDecision is ignore_walk.IgnoreDecision
    assert GitIgnoreError is ignore_walk.git.GitIgnoreError
    assert GitIgnoreWalkEntry is ignore_walk.IgnoreWalkEntry
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        (root / ".git").mkdir()
        (root / "docs").mkdir()
        (root / "README.md").touch()
        ignored = root / "scratch.md"
        ignored.touch()
        (root / ".gitignore").write_text("scratch.md\n", encoding="utf-8")
        policy = GitIgnorePolicy(root, initial_excludes=iter(["build/"]))
        decision: GitIgnoreDecision = policy.explain(ignored)
        assert type(decision) is GitIgnoreDecision
        assert decision.scheme == "git" and decision.discovery_complete
        assert decision.ignored and is_gitignored(root, ignored)
        results: tuple[bool, ...] = policy.is_ignored_many(["README.md", ignored])
        assert results == (False, True)
        walker = GitIgnoreWalker(root, policy=policy)
        assert walker.policy is policy
        traversal = walker.walk(ignored=False)
        entry: GitIgnoreWalkEntry = next(traversal)
        assert type(entry) is GitIgnoreWalkEntry
        path, directories, filenames = entry
        assert path == entry.directory == root
        assert directories is entry.dir_names and "docs" in directories
        assert filenames is entry.file_names and "README.md" in filenames
        assert ignored.name not in filenames
        entry.dir_names.clear()
        assert next(traversal, None) is None
        assert root / "README.md" in walker.iter_files(ignored=False)
        error = GitIgnoreError("read failed", operation="read", path=str(ignored))
        assert error.operation == "read" and error.path == str(ignored)


if __name__ == "__main__":
    main()
