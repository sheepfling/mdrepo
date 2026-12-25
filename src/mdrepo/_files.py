"""Repository Markdown file discovery and CLI path selection."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from pathlib import Path
from stat import S_ISREG

from ignore_walk import IgnoreError, IgnoreWalker
from ignore_walk.discovery import WORKSPACE_MARKER_NAMES
from ignore_walk.git import GitIgnoreSpec, matches_gitignore, parse_gitignore

from mdrepo._config import ApplicationConfig
from mdrepo._workspace import ProjectIgnore, is_workspace


class FileDiscoveryError(RuntimeError):
    """Raised when requested repository inputs are invalid."""


def _pattern_reason(relative: str, *, include: GitIgnoreSpec, exclude: GitIgnoreSpec) -> str | None:
    if matches_gitignore(exclude, relative, is_directory=False):
        return "matches mdrepo exclude patterns"
    if not matches_gitignore(include, relative, is_directory=False):
        return "does not match mdrepo include patterns"
    return None


def exclusion_reason(*, path: Path, config: ApplicationConfig, ignore: ProjectIgnore) -> str:
    """Explain an existing file absent from discovery or the document graph."""

    root = ignore.policy.root
    if ignore.in_child_workspace(path):
        return "inside a nested workspace, run mdrepo from that checkout"
    pattern_reason = _pattern_reason(
        path.relative_to(root).as_posix(),
        include=parse_gitignore(config.include, source="mdrepo include policy"),
        exclude=parse_gitignore(config.exclude, source="mdrepo exclude policy"),
    )
    if pattern_reason and not config.respect_gitignore:
        return pattern_reason
    decision = ignore.policy.explain(path)
    if decision.ignored_for_walk:
        reason = f"{ignore.label}-ignored"
        if decision.source:
            reason += f" by {decision.source}"
            if decision.line:
                reason += f":{decision.line}"
        if decision.pattern:
            reason += f" ({decision.pattern})"
        return reason
    return pattern_reason or "outside the discovered document set"


def collect_project_markdown(
    *, root: Path, config: ApplicationConfig, ignore: ProjectIgnore | None = None
) -> tuple[Path, ...]:
    """Collect all configured Markdown files beneath the project root."""

    include_spec = parse_gitignore(config.include, source="mdrepo include policy")
    exclude_spec = parse_gitignore(config.exclude, source="mdrepo exclude policy")
    collected: list[Path] = []
    try:
        if ignore is None:
            ignore = ProjectIgnore.select(root, config.ignore)
        for entry in IgnoreWalker(ignore.policy).walk(
            selection="included" if config.respect_gitignore else "all",
            exclude_names=WORKSPACE_MARKER_NAMES,
        ):
            entry.dir_names[:] = [
                name for name in entry.dir_names if not is_workspace(entry.directory / name)
            ]
            for name in entry.file_names:
                path = entry.directory / name
                relative = path.relative_to(root).as_posix()
                if _pattern_reason(relative, include=include_spec, exclude=exclude_spec):
                    continue
                # A directory entry can change after the walker has listed its name.
                if S_ISREG(path.stat(follow_symlinks=False).st_mode):
                    collected.append(path.resolve())
    except (IgnoreError, OSError) as error:
        raise FileDiscoveryError(
            f"unable to inspect repository files under {root}: {error}"
        ) from error
    collected.sort(key=lambda candidate_path: candidate_path.relative_to(root).as_posix())
    return tuple(collected)


def resolve_input(*, root: Path, raw_path: str) -> Path:
    """Validate a CLI path before looking up its discovery or graph status."""

    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    if candidate.is_symlink():
        raise FileDiscoveryError(f"input path must not be a symlink: {candidate}")
    candidate = candidate.resolve()
    if not candidate.exists():
        raise FileDiscoveryError(f"input path does not exist: {candidate}")
    if not candidate.is_relative_to(root):
        raise FileDiscoveryError(f"input path is outside the project root: {candidate}")
    if not candidate.is_file() and not candidate.is_dir():
        raise FileDiscoveryError(f"expected a regular file or directory: {candidate}")
    return candidate


def select_requested_markdown(
    *,
    root: Path,
    config: ApplicationConfig,
    requested_paths: Collection[str],
    project_paths: Sequence[Path],
    ignore: ProjectIgnore | None = None,
) -> tuple[Path, ...]:
    """Resolve explicit files or directories against the project document set."""

    if not requested_paths:
        return tuple(project_paths)

    selected: set[Path] = set()
    project_set = set(project_paths)
    for raw_path in requested_paths:
        candidate = resolve_input(root=root, raw_path=raw_path)

        if candidate.is_file():
            if candidate not in project_set:
                reason = exclusion_reason(
                    path=candidate,
                    config=config,
                    ignore=ignore or ProjectIgnore.select(root, config.ignore),
                )
                raise FileDiscoveryError(
                    f"input file is not selected: {candidate} ({reason}). "
                    "Run mdrepo doctor with this path."
                )
            selected.add(candidate)
            continue

        selected.update(
            project_path for project_path in project_paths if project_path.is_relative_to(candidate)
        )
    return tuple(
        sorted(selected, key=lambda selected_path: selected_path.relative_to(root).as_posix())
    )
