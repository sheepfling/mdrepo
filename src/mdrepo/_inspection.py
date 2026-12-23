"""Read-only discovery and navigation reports for the CLI."""

from __future__ import annotations

import json
from collections.abc import Container
from pathlib import Path

from mdrepo import _config, _files, _graph, _models, _reporting, _rules


def _root_reason(
    configured: str, *, loaded: _config.LoadedConfig, eligible: Container[Path]
) -> str | None:
    path = _graph.resolve_root(root=loaded.root, configured=configured)
    if path is None or not path.is_relative_to(loaded.root):
        return "no matching path in the repository"
    if not path.is_file():
        return "expected a document file"
    if path not in eligible:
        return _files.exclusion_reason(path=path, root=loaded.root, config=loaded.model)
    return None


def write_doctor(
    *, loaded: _config.LoadedConfig, requested: str | None, stream: _reporting.TextWriter
) -> None:
    """Report actual scope and effective policy without parsing Markdown."""

    root = loaded.root
    config = loaded.model
    path = root if requested is None else _files.resolve_input(root=root, raw_path=requested)
    project = _files.collect_project_markdown(root=root, config=config)
    eligible = _graph.eligible_paths(root=root, paths=project)
    selected = sum(doc.is_relative_to(path) for doc in project)
    reason = None
    if path.is_file() and path not in eligible:
        reason = _files.exclusion_reason(path=path, root=loaded.root, config=loaded.model)
    relative = path.relative_to(root).as_posix()
    roots = {
        entry: _root_reason(entry, loaded=loaded, eligible=eligible)
        for entry in config.orphans.roots
    }
    disabled = {
        rule_id: blocker
        for rule_id in _rules.RULES_BY_ID
        if (blocker := _rules.disabled_reason(config=config, rule_id=rule_id))
    }
    sources = [str(source) for source in loaded.sources]
    if config.output is _models.OutputFormat.JSON:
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
            },
            stream,
            indent=2,
            sort_keys=True,
        )
        stream.write("\n")
        return

    escape = _reporting.escape_text
    stream.write(f"Project root: {escape(str(root))}\n")
    if sources:
        stream.write("Configuration in load order:\n")
        for source in sources:
            stream.write(f"  {escape(source)}\n")
    else:
        stream.write("Configuration: no files loaded (defaults plus any CLI overrides)\n")
    stream.write(
        f"Scope ({escape(relative)}): {selected} selected, {len(project)} discovered\n"
        f"Discovery: include={json.dumps(config.include)}, {len(config.exclude)} exclude patterns, "
        f"respect-gitignore={str(config.respect_gitignore).lower()}\n"
    )
    if reason:
        label = "Selected but excluded from graph" if selected else "Excluded from discovery"
        stream.write(f"{label}: {escape(reason)}\n")
    elif not selected:
        stream.write("No documents selected. Review include, exclude and Git ignores.\n")
    stream.write(f"Graph: {len(eligible)} eligible across the repository\n")
    for entry, problem in roots.items():
        stream.write(f"  {escape(entry)}: {escape(problem) if problem else 'eligible root'}\n")
    if not any(problem is None for problem in roots.values()):
        stream.write(
            "No eligible graph root. For reachability, set orphans.roots to an included page.\n"
        )
    stream.write(f"Failure threshold: {config.fail_on.value}\n")
    labels = {
        _models.RuleId.MISSING_TARGET: "Missing targets",
        _models.RuleId.ORPHAN: "Reachability",
    }
    for rule_id, label in labels.items():
        state = f"disabled ({disabled[rule_id]})" if rule_id in disabled else "enabled"
        stream.write(f"{label} ({rule_id}): {state}\n")
    if selected:
        stream.write("From the project root, run mdrepo check . --summary\n")


def write_route(
    *,
    graph: _graph.DocumentGraph,
    root: Path,
    target: Path,
    graph_format: str,
    stream: _reporting.TextWriter,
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
    if graph_format == "json":
        json.dump(
            {"path": name, "roots": roots, "status": status, "route": route, "incoming": incoming},
            stream,
            indent=2,
            sort_keys=True,
        )
        stream.write("\n")
        return

    escape = _reporting.escape_text
    stream.write(f"{escape(name)}: {status}\n")
    stream.write(f"Roots: {', '.join(map(escape, roots)) or '(none)'}\n")
    if route:
        stream.write(f"Shortest route: {' -> '.join(map(escape, route))}\n")
    stream.write(f"Incoming links from: {', '.join(map(escape, incoming)) or '(none)'}\n")
    if not roots:
        stream.write("No eligible graph root. Inspect orphans.roots with mdrepo doctor\n")
    elif not route:
        if incoming:
            stream.write("Only unreachable pages link here. ")
        stream.write("Add a link from a reachable page.\n")
