"""Select one ignore policy for a project without crossing checkout boundaries."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ignore_walk import IgnoreError, IgnorePolicy
from ignore_walk.discovery import (
    WORKSPACE_MARKER_NAMES,
    Workspace,
    WorkspaceDiscoveryError,
    discover_workspace,
)
from ignore_walk.git import GitPortablePolicyConfig
from ignore_walk.perforce import PerforcePolicyConfig
from ignore_walk.runtime import PolicyRuntime
from ignore_walk.selection import AutoPolicyConfig, PolicyConfig

from mdrepo._compat import Self


def _workspace(start: Path, *, require_unique: bool) -> Workspace | None:
    try:
        return discover_workspace(start)
    except WorkspaceDiscoveryError as error:
        if not error.candidates:
            return None
        if require_unique:
            raise IgnoreError(f"{error} Set ignore.mode explicitly.") from error
        # Tied markers share a root. Configuration there can resolve the ambiguity.
        return error.candidates[0]


def workspace_root(start: Path) -> Path | None:
    """Find the boundary for configuration discovery before reading ignore.mode."""
    workspace = _workspace(start, require_unique=False)
    return workspace.root if workspace else None


def _portable_fallback(workspace: Workspace | None, settings: AutoPolicyConfig) -> str | None:
    if workspace is None:
        if (
            settings.execution in {"native", "prefer-native"}
            or settings.membership == "require-membership"
        ):
            raise IgnoreError("No workspace detected. Set ignore.mode explicitly.")
        return "no-workspace"
    if (
        workspace.scheme == "git"
        and settings.execution is None
        and settings.membership in {None, "prefer-membership"}
        and workspace.marker.is_dir()
        and not (workspace.marker / "index").exists()
    ):
        # A source snapshot or newly initialized Git directory can lack an index.
        return "no-index"
    return None


def is_workspace(directory: Path) -> bool:
    """Only actual checkout markers create a boundary while walking down the tree."""
    # Avoid a full ancestor search for every directory. Let ignore-walk check marker
    # types before pruning, since a regular file named .svn is not a checkout.
    return (
        any((directory / name).exists() for name in WORKSPACE_MARKER_NAMES)
        and workspace_root(directory) == directory
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectIgnore:
    """The bound evaluator and discovery details for one scan."""

    policy: IgnorePolicy
    workspace_root: Path | None
    backend: str
    fallback_reason: str | None

    @property
    def label(self) -> str:
        return "Git" if self.policy.scheme == "git" else self.policy.scheme.capitalize()

    def in_child_workspace(self, path: Path) -> bool:
        """Keep parent ignore rules out of nested checkouts, including linked targets."""
        directory = path if path.is_dir() else path.parent
        while directory != self.policy.root and directory.is_relative_to(self.policy.root):
            if is_workspace(directory):
                return True
            directory = directory.parent
        return False

    @classmethod
    def select(cls, root: Path, settings: PolicyConfig, *, allow_network: bool = False) -> Self:
        runtime = PolicyRuntime(allow_network=allow_network)
        workspace = _workspace(root, require_unique=isinstance(settings, AutoPolicyConfig))
        fallback = None
        if isinstance(settings, AutoPolicyConfig):
            fallback = _portable_fallback(workspace, settings)
            if fallback:
                settings = GitPortablePolicyConfig(initial_excludes=())

        try:
            selected = settings.select(root, runtime=runtime)
        except IgnoreError as error:
            if error.operation == "network-disabled":
                raise IgnoreError("Perforce membership requires --allow-vcs-network.") from error
            raise
        except (ValueError, OSError) as error:
            if (
                isinstance(settings, PerforcePolicyConfig)
                and not allow_network
                and (settings.discover_client_workspace or settings.membership_aware)
            ):
                raise IgnoreError(
                    "Connected Perforce queries require --allow-vcs-network."
                ) from error
            raise IgnoreError(f"Unable to select ignore mode {settings.mode}: {error}") from error
        return cls(
            policy=selected.policy,
            workspace_root=workspace.root if workspace else None,
            backend=selected.backend,
            fallback_reason=fallback or selected.fallback_reason,
        )
