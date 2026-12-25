"""Classify existing targets against repository exclusion policies."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path

from ignore_walk.git import GitIgnoreSpec, matches_gitignore, parse_gitignore

from mdrepo._compat import Self
from mdrepo._workspace import ProjectIgnore


@dataclass(frozen=True, slots=True, kw_only=True)
class _TargetDurability:
    """Ignore and mdrepo policies that exclude one existing local target."""

    ignored: bool
    mdrepo_excluded: bool

    @property
    def excluded(self) -> bool:
        """Return whether the target is excluded by any repository policy."""

        return self.ignored or self.mdrepo_excluded


@dataclass(frozen=True, slots=True, kw_only=True)
class TargetDurabilityPolicy:
    """Classify existing targets against workspace ignore and mdrepo policies."""

    ignore: ProjectIgnore
    mdrepo_exclude: GitIgnoreSpec

    @classmethod
    def from_repository(
        cls,
        *,
        ignore: ProjectIgnore,
        exclude_patterns: Iterable[str],
    ) -> Self:
        """Load mdrepo exclusions for one repository."""

        return cls(
            ignore=ignore,
            mdrepo_exclude=parse_gitignore(exclude_patterns, source="mdrepo exclude policy"),
        )

    def classify(self, targets: Collection[Path]) -> dict[Path, _TargetDurability]:
        """Read membership once per batch, without applying parent rules to child checkouts."""

        local = (path for path in targets if not self.ignore.in_child_workspace(path))
        ignored = {
            item.path for item in self.ignore.policy.iter_explain(local) if item.ignored_for_walk
        }
        return {
            path: _TargetDurability(
                ignored=path in ignored,
                mdrepo_excluded=matches_gitignore(
                    self.mdrepo_exclude,
                    path.relative_to(self.ignore.policy.root).as_posix(),
                    is_directory=path.is_dir(),
                ),
            )
            for path in targets
        }
