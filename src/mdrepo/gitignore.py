"""Supported Git-ignore queries and traversal for mdrepo consumers."""

from collections.abc import Callable, Iterable, Iterator
from os import PathLike
from pathlib import Path

import gitignore_walk
from gitignore_walk import GitIgnoreDecision, GitIgnoreError, GitIgnoreWalkEntry

__all__ = [
    "GitIgnoreDecision",
    "GitIgnoreError",
    "GitIgnorePolicy",
    "GitIgnoreWalkEntry",
    "GitIgnoreWalker",
    "is_gitignored",
]


class GitIgnorePolicy:
    """Check paths against the portable ignore rules for one repository.

    Relative paths start at the root. Outside paths raise ValueError. Reading
    or parsing an ignore file can raise GitIgnoreError.

    Attributes:
        root: Resolved directory used as the base for relative targets.
    """

    root: Path

    def __init__(
        self,
        root: str | PathLike[str],
        *,
        initial_excludes: Iterable[str] = (),
    ) -> None:
        """Bind the policy to an existing directory.

        Args:
            root: Directory to inspect.
            initial_excludes: Baseline patterns that repository rules cannot undo.

        Raises:
            ValueError: The root is not a directory.
            GitIgnoreError: A baseline pattern cannot be parsed.
        """
        self._backend = gitignore_walk.GitIgnorePolicy(
            root, initial_excludes=tuple(initial_excludes)
        )
        self.root = self._backend.root

    def is_ignored(self, target: str | PathLike[str]) -> bool:
        """Check one target using the current ignore files."""
        return self._backend.is_ignored(target)

    def explain(self, target: str | PathLike[str]) -> GitIgnoreDecision:
        """Return the decision and the matching source, pattern and line when available."""
        return self._backend.explain(target)

    def is_ignored_many(self, targets: Iterable[str | PathLike[str]]) -> tuple[bool, ...]:
        """Return decisions in input order using one fresh snapshot of the ignore files."""
        return tuple(self._backend.is_ignored_many(targets))

    def resolve_target(self, target: str | PathLike[str]) -> Path:
        """Resolve a target under the root, raising ValueError for an outside path."""
        return self._backend.resolve_target(target)


class GitIgnoreWalker:
    """Traverse regular files without following symlinks.

    Attributes:
        root: Resolved traversal directory.
        policy: Policy used to decide which entries are ignored.
    """

    root: Path
    policy: GitIgnorePolicy

    def __init__(
        self,
        root: str | PathLike[str],
        *,
        policy: GitIgnorePolicy | None = None,
        initial_excludes: Iterable[str] = (),
    ) -> None:
        """Use the supplied policy or create one for the traversal root.

        Args:
            root: Existing directory to traverse.
            policy: Reusable policy for the same root.
            initial_excludes: Baseline patterns used only when creating a policy.

        Raises:
            ValueError: The root is invalid or differs from the policy root.
            GitIgnoreError: A baseline pattern cannot be parsed.
        """
        if policy is None:
            policy = GitIgnorePolicy(root, initial_excludes=initial_excludes)
        self.policy = policy
        # Share the adapter's backend here without exposing it in the public contract.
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
    ) -> Iterator[GitIgnoreWalkEntry]:
        """Yield entries with directory, dir_names and file_names fields.

        Entries support os.walk-style unpacking. In top-down walks, edit dir_names
        in place to prune traversal when ignored is None or False.

        Args:
            top: Starting directory, defaulting to the policy root.
            topdown: Visit parents first. Ignored-only walks still descend through
                included directories to find nested ignored entries.
            onerror: Called for filesystem errors during traversal.
            follow_links: Must remain false.
            ignored: Select ignored entries with true, included entries with false,
                or both with None.

        Raises:
            ValueError: The start path is outside the root or follow_links is true.
            GitIgnoreError: An ignore file cannot be read or parsed.
        """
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
        """Yield file paths with the same selection and error behavior as walk()."""
        # Keep unpacking here for existing walk() overrides that yield plain triples.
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
    """Check whether a target is ignored, resolving relative targets from root.

    Raises:
        ValueError: The root is invalid or the target is outside it.
        GitIgnoreError: An ignore file cannot be read or parsed.
    """
    return GitIgnorePolicy(root).is_ignored(target)
