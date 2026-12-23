"""Classify existing targets against repository exclusion policies."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from gitignore_walk import GitIgnoreSpec, matches_gitignore, parse_gitignore

from mdrepo import _compat
from mdrepo.gitignore import GitIgnorePolicy


@dataclass(frozen=True, slots=True, kw_only=True)
class _TargetDurability:
    """Ignore and mdrepo policies that exclude one existing local target."""

    gitignored: bool
    mdrepo_excluded: bool

    @property
    def excluded(self) -> bool:
        """Return whether the target is excluded by any repository policy."""

        return self.gitignored or self.mdrepo_excluded


@dataclass(frozen=True, slots=True, kw_only=True)
class TargetDurabilityPolicy:
    """Classify existing targets against portable ignore and mdrepo policies."""

    root: Path
    mdrepo_exclude: GitIgnoreSpec
    gitignore: GitIgnorePolicy

    @classmethod
    def from_repository(
        cls,
        *,
        root: Path,
        exclude_patterns: Iterable[str],
    ) -> _compat.Self:
        """Load mdrepo exclusions for one repository."""

        return cls(
            root=root,
            mdrepo_exclude=parse_gitignore(exclude_patterns, source="mdrepo exclude policy"),
            gitignore=GitIgnorePolicy(root),
        )

    def classify(self, target: Path) -> _TargetDurability:
        """Return the exclusion status for one existing repository target."""

        relative = target.relative_to(self.root).as_posix()
        return _TargetDurability(
            gitignored=self.gitignore.is_ignored(target),
            mdrepo_excluded=matches_gitignore(
                self.mdrepo_exclude,
                relative,
                is_directory=target.is_dir(),
            ),
        )
