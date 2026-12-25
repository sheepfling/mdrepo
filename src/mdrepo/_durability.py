"""Classify existing targets against repository exclusion policies."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ignore_walk.discovery import discover_workspaces
from ignore_walk.git import (
    GitIgnoreSpec,
    GitNativePolicy,
    GitPortablePolicy,
    GitPreferNativePolicyConfig,
    matches_gitignore,
    parse_gitignore,
)

from mdrepo._compat import Self


def project_policy(root: Path) -> GitPortablePolicy:
    """Keep local rule parsing and consult the nearest Git index when available."""
    marker = next(
        (workspace.marker for workspace in discover_workspaces(root) if workspace.scheme == "git"),
        None,
    )
    if marker is None or (marker.is_dir() and not (marker / "index").exists()):
        return GitPortablePolicy(root, initial_excludes=())
    policy = (
        GitPreferNativePolicyConfig(allow_subdirectory=True, initial_excludes=())
        .select(root)
        .policy
    )
    if isinstance(policy, GitNativePolicy):
        return GitPortablePolicy(root, initial_excludes=(), index=policy.read_index())
    return policy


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
    gitignore: GitPortablePolicy

    @classmethod
    def from_repository(
        cls,
        *,
        root: Path,
        exclude_patterns: Iterable[str],
    ) -> Self:
        """Load mdrepo exclusions for one repository."""

        return cls(
            root=root,
            mdrepo_exclude=parse_gitignore(exclude_patterns, source="mdrepo exclude policy"),
            gitignore=project_policy(root),
        )

    def classify(self, target: Path) -> _TargetDurability:
        """Return the exclusion status for one existing repository target."""

        relative = target.relative_to(self.root).as_posix()
        return _TargetDurability(
            gitignored=self.gitignore.explain(target).ignored_for_walk,
            mdrepo_excluded=matches_gitignore(
                self.mdrepo_exclude,
                relative,
                is_directory=target.is_dir(),
            ),
        )
