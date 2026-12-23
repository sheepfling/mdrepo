"""Exercise the installed mdrepo wheel through its supported public imports."""

# pyright: strict
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

from mdrepo import __version__
from mdrepo.gitignore import (
    GitIgnoreDecision,
    GitIgnoreError,
    GitIgnorePolicy,
    GitIgnoreWalker,
    is_gitignored,
)


def main() -> None:
    """Verify package metadata, typed decisions and the traversal protocol."""

    assert __version__ == version("mdrepo")
    assert files("mdrepo").joinpath("py.typed").is_file()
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
        assert decision.ignored and is_gitignored(root, ignored)
        results: tuple[bool, ...] = policy.is_ignored_many(["README.md", ignored])
        assert results == (False, True)
        walker = GitIgnoreWalker(root, policy=policy)
        assert walker.policy is policy
        traversal = walker.walk(ignored=False)
        path, directories, filenames = next(traversal)
        assert path == root and "docs" in directories
        assert "README.md" in filenames and ignored.name not in filenames
        directories.clear()
        assert next(traversal, None) is None
        assert root / "README.md" in walker.iter_files(ignored=False)
        error = GitIgnoreError("read failed", operation="read", path=str(ignored))
        assert error.operation == "read" and error.path == str(ignored)


if __name__ == "__main__":
    main()
