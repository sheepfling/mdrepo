"""Supported Git-ignore queries and traversal for mdrepo consumers."""

from collections.abc import Callable, Iterable, Iterator, Sequence
from os import PathLike
from pathlib import Path

import gitignore_walk
from gitignore_walk import GitIgnoreDecision, GitIgnoreError

__all__ = [
    "GitIgnoreDecision",
    "GitIgnoreError",
    "GitIgnorePolicy",
    "GitIgnoreWalker",
    "is_gitignored",
]


class GitIgnorePolicy:
    """Adapt the library policy while preserving mdrepo's tuple batch results.

    Empty initial exclusions preserve mdrepo's historical baseline. Portable library scope
    includes conventional global excludes, repository info/exclude, and repository ignore files.
    """

    root: Path

    def __init__(
        self,
        root: str | PathLike[str],
        *,
        initial_excludes: Sequence[str] = (),
    ) -> None:
        self._backend = gitignore_walk.GitIgnorePolicy(root, initial_excludes=initial_excludes)
        self.root = self._backend.root

    def is_ignored(self, target: str | PathLike[str]) -> bool:
        """Return whether the target is ignored."""
        return self._backend.is_ignored(target)

    def explain(self, target: str | PathLike[str]) -> GitIgnoreDecision:
        """Explain the effective ignore decision and its source."""
        return self._backend.explain(target)

    def is_ignored_many(self, targets: Iterable[str | PathLike[str]]) -> tuple[bool, ...]:
        """Return decisions in input order using one fresh policy snapshot."""
        return tuple(self._backend.is_ignored_many(targets))

    def resolve_target(self, target: str | PathLike[str]) -> Path:
        """Resolve a target within the policy root."""
        return self._backend.resolve_target(target)


class GitIgnoreWalker:
    """Adapt mdrepo's ignored selector to gitignore-walk's selection API."""

    root: Path
    policy: GitIgnorePolicy

    def __init__(
        self,
        root: str | PathLike[str],
        *,
        policy: GitIgnorePolicy | None = None,
        initial_excludes: Sequence[str] = (),
    ) -> None:
        self.policy = policy or GitIgnorePolicy(root, initial_excludes=initial_excludes)
        # These two adapters share one policy instance within this module.
        self._walker = gitignore_walk.GitIgnoreWalker(
            root,
            policy=self.policy._backend,  # pyright: ignore[reportPrivateUsage]
        )
        self.root = self._walker.root

    def walk(
        self,
        top: str | PathLike[str] | None = None,
        *,
        topdown: bool = True,
        onerror: Callable[[OSError], object] | None = None,
        follow_links: bool = False,
        ignored: bool | None = None,
    ) -> Iterator[tuple[Path, list[str], list[str]]]:
        """Walk safe entries; None selects all, True ignored, and False included."""
        if follow_links:
            raise ValueError("GitIgnoreWalker.walk does not follow symlinks")
        yield from self._walker.walk(
            top,
            topdown=topdown,
            onerror=onerror,
            selection="all" if ignored is None else "ignored" if ignored else "included",
        )

    def iter_files(
        self,
        top: str | PathLike[str] | None = None,
        *,
        topdown: bool = True,
        onerror: Callable[[OSError], object] | None = None,
        follow_links: bool = False,
        ignored: bool | None = None,
    ) -> Iterator[Path]:
        """Yield safe file paths with the same options as walk()."""
        for directory, _, filenames in self.walk(
            top,
            topdown=topdown,
            onerror=onerror,
            follow_links=follow_links,
            ignored=ignored,
        ):
            yield from (directory / filename for filename in filenames)


def is_gitignored(
    root: str | PathLike[str],
    target: str | PathLike[str],
) -> bool:
    """Return whether ``target`` is ignored by the portable policy rooted at ``root``.

    ``root`` and ``target`` may be strings or path-like objects. Relative targets are interpreted
    relative to ``root``. The target must be inside the root; passing an outside path raises
    :class:`ValueError` rather than silently reporting a false result. Ignore-file read and parse
    failures raise :class:`GitIgnoreError`.
    """

    return GitIgnorePolicy(root).is_ignored(target)
