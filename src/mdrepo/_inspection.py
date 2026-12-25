"""Read-only discovery and navigation reports for the CLI."""

from __future__ import annotations

import json
from collections.abc import Container
from pathlib import Path

from mdrepo._config import LoadedConfig
from mdrepo._files import collect_project_markdown, exclusion_reason, resolve_input
from mdrepo._graph import DocumentGraph, eligible_paths, resolve_root
from mdrepo._models import OutputFormat, RuleId
from mdrepo._reporting import TextWriter, escape_text
from mdrepo._rules import RULES_BY_ID, disabled_reason


def _root_reason(configured: str, *, loaded: LoadedConfig, eligible: Container[Path]) -> str | None:
    path = resolve_root(root=loaded.root, configured=configured)
    if path is None or not path.is_relative_to(loaded.root):
        return "no matching path in the repository"
    if not path.is_file():
        return "expected a document file"
    if path not in eligible:
        return exclusion_reason(path=path, config=loaded.model, ignore=loaded.ignore)
    return None


def write_doctor(*, loaded: LoadedConfig, requested: str | None, stream: TextWriter) -> None:
    """Report actual scope and effective policy without parsing Markdown."""

    root = loaded.root
    config = loaded.model
    path = root if requested is None else resolve_input(root=root, raw_path=requested)
    ignore = loaded.ignore
    project = collect_project_markdown(root=root, config=config, ignore=ignore)
    eligible = eligible_paths(ignore=ignore, paths=project)
    selected = sum(doc.is_relative_to(path) for doc in project)
    reason = None
    if path.is_file() and path not in eligible:
        reason = exclusion_reason(path=path, config=loaded.model, ignore=loaded.ignore)
    relative = path.relative_to(root).as_posix()
    roots = {
        entry: _root_reason(entry, loaded=loaded, eligible=eligible)
        for entry in config.orphans.roots
    }
    disabled = {
        rule_id: blocker
        for rule_id in RULES_BY_ID
        if (blocker := disabled_reason(config=config, rule_id=rule_id))
    }
    sources = [str(source) for source in loaded.sources]
    if config.output is OutputFormat.JSON:
        json.dump(
            {
                "root": str(root),
                "sources": sources,
                "path": relative,
                "selected_documents": selected,
                "project_documents": len(project),
                "eligible_documents": len(eligible),
                "graph_exclusion": reason,
                "graph_roots": roots,
                "disabled_rules": disabled,
                "fail_on": config.fail_on.value,
                "include": config.include,
                "exclude": config.exclude,
                "respect_gitignore": config.respect_gitignore,
                "ignore": {
                    "mode": config.ignore.mode,
                    "scheme": ignore.policy.scheme,
                    "backend": ignore.backend,
                    "workspace_root": str(ignore.workspace_root) if ignore.workspace_root else None,
                    "fallback_reason": ignore.fallback_reason,
                },
            },
            stream,
            indent=2,
            sort_keys=True,
        )
        stream.write("\n")
        return

    stream.write(f"Project root: {escape_text(str(root))}\n")
    workspace = escape_text(str(ignore.workspace_root)) if ignore.workspace_root else "none"
    stream.write(f"Workspace root: {workspace}\n")
    stream.write(
        f"Ignore policy: {ignore.policy.scheme} ({ignore.backend}, mode={config.ignore.mode})\n"
    )
    if ignore.fallback_reason:
        stream.write(f"Ignore fallback: {ignore.fallback_reason}\n")
    if sources:
        stream.write("Configuration in load order:\n")
        for source in sources:
            stream.write(f"  {escape_text(source)}\n")
    else:
        stream.write("Configuration: no files loaded (defaults plus any CLI overrides)\n")
    stream.write(
        f"Scope ({escape_text(relative)}): {selected} selected, {len(project)} discovered\n"
        f"Discovery: include={json.dumps(config.include)}, {len(config.exclude)} exclude patterns, "
        f"respect-gitignore={str(config.respect_gitignore).lower()}\n"
    )
    if reason:
        label = "Selected but excluded from graph" if selected else "Excluded from discovery"
        stream.write(f"{label}: {escape_text(reason)}\n")
    elif not selected:
        stream.write("No documents selected. Review include, exclude and workspace ignores.\n")
    stream.write(f"Graph: {len(eligible)} eligible across the repository\n")
    for entry, problem in roots.items():
        stream.write(
            f"  {escape_text(entry)}: {escape_text(problem) if problem else 'eligible root'}\n"
        )
    if not any(problem is None for problem in roots.values()):
        stream.write(
            "No eligible graph root. For reachability, set orphans.roots to an included page.\n"
        )
    stream.write(f"Failure threshold: {config.fail_on.value}\n")
    labels = {
        RuleId.MISSING_TARGET: "Missing targets",
        RuleId.ORPHAN: "Reachability",
    }
    for rule_id, label in labels.items():
        state = f"disabled ({disabled[rule_id]})" if rule_id in disabled else "enabled"
        stream.write(f"{label} ({rule_id}): {state}\n")
    if selected:
        stream.write("From the project root, run mdrepo check . --summary\n")


def write_route(
    *,
    graph: DocumentGraph,
    root: Path,
    target: Path,
    as_json: bool,
    stream: TextWriter,
) -> None:
    """Explain the path to an eligible page, including disconnected incoming links."""

    name = target.relative_to(root).as_posix()
    roots = [entry.relative_to(root).as_posix() for entry in graph.roots]
    route = [step.relative_to(root).as_posix() for step in graph.route_to(target)]
    incoming = sorted(
        source.relative_to(root).as_posix()
        for source, targets in graph.edges.items()
        if target in targets
    )
    if not roots:
        status = "unknown"
    elif route:
        status = "reachable"
    else:
        status = "unreachable"
    if as_json:
        json.dump(
            {"path": name, "roots": roots, "status": status, "route": route, "incoming": incoming},
            stream,
            indent=2,
            sort_keys=True,
        )
        stream.write("\n")
        return

    stream.write(f"{escape_text(name)}: {status}\n")
    stream.write(f"Roots: {', '.join(map(escape_text, roots)) or '(none)'}\n")
    if route:
        stream.write(f"Shortest route: {' -> '.join(map(escape_text, route))}\n")
    stream.write(f"Incoming links from: {', '.join(map(escape_text, incoming)) or '(none)'}\n")
    if not roots:
        stream.write("No eligible graph root. Inspect orphans.roots with mdrepo doctor\n")
    elif not route:
        if incoming:
            stream.write("Only unreachable pages link here. ")
        stream.write("Add a link from a reachable page.\n")
