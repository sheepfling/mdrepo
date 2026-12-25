"""Command-line interface for focused repository Markdown policy checks."""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from collections import Counter
from collections.abc import Sequence
from itertools import chain
from pathlib import Path
from typing import Literal, TypeAlias, TypedDict, get_args

from ignore_walk import IgnoreError

from mdrepo import __version__
from mdrepo._config import (
    ApplicationConfig,
    ConfigurationError,
    LoadedConfig,
    load_configuration,
    rule_tokens,
)
from mdrepo._engine import EngineError, RunResult, run_repository
from mdrepo._files import FileDiscoveryError, exclusion_reason, resolve_input
from mdrepo._fixes import FixError, apply_fixes, collect_fixes
from mdrepo._graph import DocumentGraph
from mdrepo._inspection import write_doctor, write_route
from mdrepo._models import OutputFormat, RuleId, Severity
from mdrepo._reporting import TextWriter, escape_text, should_fail, write_diagnostics
from mdrepo._rules import RULE_METADATA, configured_severity, disabled_reason

_GraphFormat: TypeAlias = Literal["text", "json", "dot"]


class _Arguments(argparse.Namespace):
    """Keep shared defaults on the final namespace so subparsers preserve global options."""

    root: Path | None = None
    allow_vcs_network: bool = False
    config: list[Path] | None = None
    set: list[str] | None = None
    format: str | None = None
    fail_on: str | None = None
    select: list[str] | None = None
    ignore: list[str] | None = None

    # argparse supplies these attributes only on the commands that define them.
    command: str
    paths: list[str]
    orphan_root: list[str] | None
    standalone: bool
    scope: str | None
    show_suppressed: bool
    summary: bool
    dry_run: bool
    diff: bool
    explain: str | None
    graph_format: _GraphFormat | None
    rule_id: str | None
    effective: bool


class _CliError(RuntimeError):
    """Raised for invalid command combinations discovered after parsing."""


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit status."""

    parser = _build_parser()
    arguments = sys.argv[1:] if argv is None else argv
    if not arguments:
        parser.print_help(file=sys.stderr)
        return 2
    namespace = parser.parse_args(arguments, namespace=_Arguments())
    try:
        if namespace.command == "init":
            return _init(namespace=namespace, stdout=sys.stdout)
        loaded = _load_for_namespace(namespace)
        return _dispatch(namespace=namespace, loaded=loaded, stdout=sys.stdout, stderr=sys.stderr)
    except (FileDiscoveryError, IgnoreError) as error:
        print(f"mdrepo: error: {escape_text(str(error))}", file=sys.stderr)
        return 2
    except (
        _CliError,
        ConfigurationError,
        EngineError,
        FixError,
    ) as error:
        print(f"mdrepo: error: {error}", file=sys.stderr)
        return 2


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    common.add_argument(
        "--root",
        type=Path,
        help="Set the project root and resolve relative document paths from it.",
    )
    common.add_argument(
        "--allow-vcs-network",
        action="store_true",
        help="Allow connected Perforce queries for this invocation (off by default).",
    )
    common.add_argument(
        "--config",
        action="append",
        type=Path,
        help="Additional TOML configuration overlay. Repeat to layer files.",
    )
    common.add_argument(
        "--set",
        action="append",
        metavar="KEY=VALUE",
        help="Typed dotted TOML override. Repeat for multiple values.",
    )
    common.add_argument(
        "--format",
        choices=[item.value for item in OutputFormat],
        help="Diagnostic output format.",
    )
    common.add_argument(
        "--fail-on",
        choices=[item.value for item in Severity],
        help="Lowest diagnostic severity that produces exit status 1.",
    )
    common.add_argument(
        "--select",
        action="extend",
        type=rule_tokens,
        metavar="RULES",
        help="Select rule IDs (comma-separated or repeated). Optional checks still need settings.",
    )
    common.add_argument(
        "--ignore",
        action="extend",
        type=rule_tokens,
        metavar="RULES",
        help="Skip rule IDs (comma-separated or repeated). Use --set for workspace ignore rules.",
    )

    parser = argparse.ArgumentParser(
        prog="mdrepo",
        description=(
            "Repository-wide Markdown linter for links, reachability, and policy exceptions.\n"
            "Check paths against your workspace and preview safe repairs.\n"
            "Missing-file and reachability checks are opt-in."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Try these read-only commands from your project root\n"
            "  mdrepo doctor\n"
            "  mdrepo check . --summary\n"
            "  mdrepo rules --effective\n"
            "  mdrepo rules MDR002 --format text\n"
            "  mdrepo fix README.md --dry-run --format text"
        ),
        parents=[common],
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init = subparsers.add_parser(
        "init",
        help="Create a starter mdrepo.toml without overwriting existing configuration.",
        description="Create mdrepo.toml in a project without existing mdrepo settings.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Enable reachability checks from the README\n  mdrepo init --orphan-root README.md",
    )
    init.add_argument(
        "--root",
        type=Path,
        default=argparse.SUPPRESS,
        help="Explicit repository root.",
    )
    init.add_argument(
        "--orphan-root",
        action="append",
        metavar="PATH",
        help="Enable orphan checks from this root document. Repeat for multiple roots.",
    )
    init.add_argument(
        "--standalone",
        action="store_true",
        help="Enable mdrepo's missing-target fallback when rumdl is not used.",
    )

    doctor = subparsers.add_parser(
        "doctor",
        parents=[common],
        help="Show the workspace, ignore backend, file scope, and graph roots.",
        description=(
            "See which workspace and ignore backend mdrepo uses, why it fell back,\n"
            "and which pages it selects, without reading Markdown."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Inspect a file, the active backend, or the configured settings\n"
            "  mdrepo doctor docs/guide.md\n"
            "  mdrepo doctor --format json\n"
            "  mdrepo config\n\n"
            "Try portable rules without running a version control client\n"
            """  mdrepo doctor --set 'ignore={mode="auto",execution="portable"}'"""
        ),
    )
    doctor.add_argument(
        "scope", nargs="?", metavar="PATH", help="Explain a file's inclusion or count a directory."
    )

    summary_help = "Show document scope, severity, suppression, and per-rule counts on stderr."
    check = subparsers.add_parser(
        "check",
        parents=[common],
        help="Check repository policy.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples\n"
            "  mdrepo check . --summary\n"
            "  mdrepo check README.md --select MDR002\n"
            "  mdrepo check . --set links.check-missing-targets=true\n\n"
            "Look up a finding with mdrepo rules MDR002 or inspect scope with mdrepo doctor."
        ),
    )
    path_help = (
        "Files or directories relative to the working directory or explicit --root. "
        "Use . for this directory. Omit paths for the full project."
    )
    check.add_argument("paths", nargs="*", help=path_help)
    check.add_argument(
        "--show-suppressed",
        action="store_true",
        help="Render diagnostics hidden by structured exceptions.",
    )
    check.add_argument("--summary", action="store_true", help=summary_help)

    fix = subparsers.add_parser(
        "fix",
        parents=[common],
        help="Apply only unambiguous safe fixes.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Preview without writing\n"
            "  mdrepo fix README.md --dry-run --format text\n\n"
            "Apply the edits and print the diff\n"
            "  mdrepo fix README.md --diff --format text\n\n"
            "Look up a finding with mdrepo rules MDR002."
        ),
    )
    fix.add_argument("paths", nargs="*", help=path_help)
    fix.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Preview diffs on stdout and manual findings on stderr. "
            "Exit 1 for proposed edits or findings that meet --fail-on."
        ),
    )
    fix.add_argument(
        "--diff",
        action="store_true",
        help="Print unified diffs in addition to applying changes.",
    )
    fix.add_argument(
        "--show-suppressed",
        action="store_true",
        help="Render diagnostics hidden by structured exceptions after fixing.",
    )
    fix.add_argument("--summary", action="store_true", help=summary_help)

    graph = subparsers.add_parser(
        "graph",
        parents=[common],
        help="Render the document graph or explain how a page is reached.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples\n"
            "  mdrepo graph --explain docs/guide.md\n"
            "  mdrepo graph --format json\n"
            "  mdrepo graph --graph-format dot"
        ),
    )
    graph.add_argument("paths", nargs="*", help=argparse.SUPPRESS)
    graph.add_argument(
        "--explain",
        metavar="FILE",
        help="Show a shortest route and incoming links for one page (text or JSON).",
    )
    graph.add_argument(
        "--graph-format",
        choices=get_args(_GraphFormat),
        help="Graph output. Overrides --format json. Defaults to text.",
    )

    rules = subparsers.add_parser(
        "rules",
        parents=[common],
        help="List built-in rules or inspect project settings with --effective.",
        description=(
            "Show built-in defaults, including disabled rules. Use --select and --ignore "
            "to filter the catalog. Run mdrepo config to inspect project settings."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Show a repair example\n"
            "  mdrepo rules MDR002 --format text\n\n"
            "Explain whether a check is enabled\n"
            "  mdrepo rules MDR004 --effective"
        ),
    )
    rules.add_argument(
        "--effective",
        action="store_true",
        help=(
            "Show configured severity and why rules are disabled, without scanning files. "
            "Use ID to narrow the display. --select and --ignore simulate check options."
        ),
    )
    rules.add_argument(
        "rule_id",
        nargs="?",
        metavar="ID",
        help="Show an example, repair steps, and a read-only command for one rule.",
    )
    subparsers.add_parser(
        "config",
        parents=[common],
        help="Print resolved configuration as JSON.",
        description="Show the root, source files, and effective settings as JSON.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Try a setting without editing a file\n"
            "  mdrepo config --set orphans.enabled=true\n\n"
            "Run mdrepo doctor to see which ignore backend the workspace selects."
        ),
    )
    return parser


def _load_for_namespace(namespace: _Arguments) -> LoadedConfig:
    cwd = _prepare_inputs(namespace)
    overrides = list(namespace.set or ())
    if namespace.format is not None:
        overrides.append(f"output={json.dumps(namespace.format)}")
    if namespace.fail_on is not None:
        overrides.append(f"fail-on={json.dumps(namespace.fail_on)}")
    if namespace.select:
        overrides.append(f"rules.select={json.dumps(namespace.select)}")
    if namespace.ignore:
        overrides.append(f"rules.ignore={json.dumps(namespace.ignore)}")

    return load_configuration(
        cwd=cwd,
        root_override=namespace.root,
        config_paths=namespace.config or (),
        overrides=overrides,
        allow_vcs_network=namespace.allow_vcs_network,
    )


def _init(*, namespace: _Arguments, stdout: TextWriter) -> int:
    roots = namespace.orphan_root or ()
    if any(not root.strip() for root in roots):
        raise _CliError("orphan roots must not be blank")
    if len(set(roots)) != len(roots):
        raise _CliError("orphan roots must be unique")

    loaded = load_configuration(
        cwd=Path.cwd(),
        root_override=namespace.root,
        config_paths=[],
        overrides=[],
    )
    if loaded.sources:
        sources = ", ".join(str(path) for path in loaded.sources)
        raise _CliError(
            f"mdrepo configuration already exists ({sources}); refusing to overwrite it. "
            "Run mdrepo config from the project root and edit the existing settings."
        )

    destination = loaded.root / "mdrepo.toml"
    content = _starter_configuration(
        orphan_roots=roots,
        standalone=namespace.standalone,
    )
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as config_file:
            config_file.write(content)
    except FileExistsError as error:
        raise _CliError(f"configuration file already exists: {destination}") from error
    except OSError as error:
        raise _CliError(f"unable to create {destination}: {error}") from error

    print(
        f"Created {destination}. From the project root, review scope with "
        "`mdrepo doctor`, then run `mdrepo check . --summary`.",
        file=stdout,
    )
    if not roots:
        print(
            "Orphan checks are disabled. In mdrepo.toml under [orphans], "
            "set enabled = true and list your entry documents in roots.",
            file=stdout,
        )
    if not namespace.standalone:
        print(
            "Missing-target checks are disabled so rumdl can own ordinary link validation.",
            file=stdout,
        )
    return 0


def _starter_configuration(*, orphan_roots: Sequence[str], standalone: bool) -> str:
    serialized_roots = ", ".join(json.dumps(root) for root in orphan_roots)
    roots_line = (
        f"roots = [{serialized_roots}]\n"
        if orphan_roots
        else '# roots = ["README.md"]  # set enabled = true above and list your entry points\n'
    )
    return (
        "# Starter configuration created by mdrepo init. Review the scope before committing.\n"
        'include = ["*.md", "**/*.md"]\n'
        "respect-gitignore = true\n\n"
        "[links]\n"
        f"check-missing-targets = {str(standalone).lower()}\n\n"
        "[orphans]\n"
        f"enabled = {str(bool(orphan_roots)).lower()}\n"
        f"{roots_line}"
    )


def _prepare_inputs(namespace: _Arguments) -> Path:
    """Anchor explicit document paths before discovery can change their base."""

    cwd = Path.cwd()
    if namespace.root is not None:
        return cwd

    def anchor(value: str) -> str:
        # Keep the final symlink intact for input validation.
        return str(cwd / Path(value).expanduser())

    if namespace.command in {"check", "fix"} and namespace.paths:
        namespace.paths = [anchor(value) for value in namespace.paths]
        first = Path(namespace.paths[0])
    elif namespace.command == "doctor" and namespace.scope is not None:
        namespace.scope = anchor(namespace.scope)
        first = Path(namespace.scope)
    else:
        # Graph queries always use the project containing the working directory.
        if namespace.command == "graph" and namespace.explain is not None:
            namespace.explain = anchor(namespace.explain)
        return cwd

    if first.is_file():
        return first.resolve().parent
    if first.is_dir():
        return first.resolve()
    return cwd


def _dispatch(
    *,
    namespace: _Arguments,
    loaded: LoadedConfig,
    stdout: TextWriter,
    stderr: TextWriter,
) -> int:
    command = namespace.command
    if command == "doctor":
        write_doctor(loaded=loaded, requested=namespace.scope, stream=stdout)
        return 0
    if command == "check":
        return _check(namespace=namespace, loaded=loaded, stdout=stdout, stderr=stderr)
    if command == "fix":
        return _fix(namespace=namespace, loaded=loaded, stdout=stdout, stderr=stderr)
    if command == "graph":
        return _show_graph(namespace=namespace, loaded=loaded, stdout=stdout)
    if command == "rules":
        return _show_rules(namespace=namespace, loaded=loaded, stdout=stdout)
    if command == "config":
        return _show_config(loaded=loaded, stdout=stdout)
    raise _CliError(f"unknown command: {command}")


def _check(
    *,
    namespace: _Arguments,
    loaded: LoadedConfig,
    stdout: TextWriter,
    stderr: TextWriter,
) -> int:
    result = run_repository(
        loaded_config=loaded,
        requested_paths=namespace.paths,
    )
    rendered = result.diagnostics
    if namespace.show_suppressed:
        rendered = chain(rendered, result.suppressed)
    write_diagnostics(
        diagnostics=rendered,
        output_format=loaded.model.output,
        stream=stdout,
    )
    _write_check_notes(config=loaded.model, result=result, stream=stderr)
    if namespace.summary:
        _write_summary(result=result, stream=stderr)
    return int(should_fail(diagnostics=result.diagnostics, threshold=loaded.model.fail_on))


def _fix(
    *,
    namespace: _Arguments,
    loaded: LoadedConfig,
    stdout: TextWriter,
    stderr: TextWriter,
) -> int:
    if (namespace.dry_run or namespace.diff) and loaded.model.output is not OutputFormat.TEXT:
        raise _CliError("fix diffs require --format text")

    initial = run_repository(
        loaded_config=loaded,
        requested_paths=namespace.paths,
    )
    fixes = collect_fixes(initial.diagnostics)
    fix_result = apply_fixes(
        fixes=fixes,
        root=loaded.root,
        encoding=loaded.model.encoding,
        dry_run=namespace.dry_run,
    )

    if namespace.dry_run or namespace.diff:
        for diff in fix_result.diffs.values():
            stdout.write(diff)
            if diff and not diff.endswith("\n"):
                stdout.write("\n")

    if namespace.dry_run:
        remaining = initial
        _write_preview(
            result=initial,
            edits=fix_result.applied_count,
            files=len(fix_result.diffs),
            stream=stderr,
        )
    else:
        remaining = run_repository(
            loaded_config=loaded,
            requested_paths=namespace.paths,
        )
        rendered = remaining.diagnostics
        if namespace.show_suppressed:
            rendered = chain(rendered, remaining.suppressed)
        write_diagnostics(
            diagnostics=rendered,
            output_format=loaded.model.output,
            stream=stdout,
        )

        stderr.write(
            f"mdrepo: applied {_count(fix_result.applied_count, 'edit')} "
            f"in {_count(len(fix_result.diffs), 'file')}\n"
        )
    _write_check_notes(config=loaded.model, result=remaining, stream=stderr)
    if namespace.summary:
        _write_summary(result=remaining, stream=stderr)

    if namespace.dry_run and fix_result.applied_count:
        return 1
    threshold = loaded.model.fail_on
    failed = should_fail(diagnostics=remaining.diagnostics, threshold=threshold)
    if namespace.dry_run and failed:
        stderr.write(f"mdrepo: exit 1 because a finding meets --fail-on {threshold.value}\n")
    return int(failed)


def _show_graph(
    *,
    namespace: _Arguments,
    loaded: LoadedConfig,
    stdout: TextWriter,
) -> int:
    if namespace.paths:
        raise _CliError(
            "graph is repository-wide and does not accept path filters. "
            "Use mdrepo graph --explain FILE to inspect one page."
        )
    graph_format = namespace.graph_format
    if graph_format is None:
        graph_format = "json" if namespace.format == "json" else "text"
    target = None
    if namespace.explain is not None:
        if graph_format == "dot":
            raise _CliError("graph --explain requires --graph-format text or json")
        target = resolve_input(root=loaded.root, raw_path=namespace.explain)
        if not target.is_file():
            raise _CliError("graph --explain requires a document file")
    result = run_repository(
        loaded_config=loaded,
        requested_paths=[],
        force_graph=True,
    )
    if result.graph is None:
        raise _CliError("unable to construct the document graph")
    if target is not None:
        if target not in result.graph.eligible:
            reason = exclusion_reason(path=target, config=loaded.model, ignore=loaded.ignore)
            raise _CliError(f"document is outside the graph: {escape_text(reason)}")
        write_route(
            graph=result.graph,
            root=result.root,
            target=target,
            as_json=graph_format == "json",
            stream=stdout,
        )
        return 0
    _write_graph(
        graph=result.graph,
        root=result.root,
        graph_format=graph_format,
        stream=stdout,
    )
    return 0


def _show_rules(*, namespace: _Arguments, loaded: LoadedConfig, stdout: TextWriter) -> int:
    rule_id = None
    if namespace.rule_id is not None:
        try:
            rule_id = RuleId(namespace.rule_id)
        except ValueError as error:
            raise _CliError(
                f"unknown rule ID {namespace.rule_id!r}. Run mdrepo rules to list valid IDs."
            ) from error
    if namespace.effective:
        return _show_effective_rules(loaded=loaded, stdout=stdout, rule_id=rule_id)

    # Project selection controls checks. Only explicit filters narrow the catalog.
    selected = loaded.model.rules.select if namespace.select else ()
    ignored = loaded.model.rules.ignore if namespace.ignore else ()
    if rule_id is not None:
        selected = (*selected, rule_id)
    catalog = [
        rule
        for rule in RULE_METADATA
        if (not selected or rule.rule_id in selected) and rule.rule_id not in ignored
    ]
    if loaded.model.output is OutputFormat.JSON:
        json.dump(
            [
                {
                    "default_severity": metadata.default_severity.value,
                    "description": metadata.description,
                    "fixable": metadata.fixable,
                    "name": metadata.name,
                    "rule_id": metadata.rule_id,
                }
                for metadata in catalog
            ],
            stdout,
            indent=2,
            sort_keys=True,
        )
        stdout.write("\n")
        return 0

    for metadata in catalog:
        fixable = "fixable" if metadata.fixable else "check-only"
        stdout.write(
            f"{metadata.rule_id}  {metadata.default_severity.value:<7}  "
            f"{fixable:<10}  {metadata.name}\n"
        )
        if metadata.rule_id == rule_id:
            description = textwrap.fill(metadata.description, width=78, subsequent_indent="  ")
            stdout.write(
                f"  {description}\n"
                f"  Example  {metadata.example}\n"
                f"  Repair   {metadata.repair}\n"
                f"  Try      {metadata.next_command}\n"
            )
        else:
            stdout.write(f"  {metadata.description}\n")
    return 0


class _EffectiveRuleRecord(TypedDict):
    rule_id: RuleId
    name: str
    enabled: bool
    severity: Severity
    disabled_reason: str | None


def _show_effective_rules(
    *, loaded: LoadedConfig, stdout: TextWriter, rule_id: RuleId | None
) -> int:
    config = loaded.model
    records: list[_EffectiveRuleRecord] = []
    for rule in RULE_METADATA:
        if rule_id is not None and rule.rule_id != rule_id:
            continue
        reason = disabled_reason(config=config, rule_id=rule.rule_id)
        severity = configured_severity(config=config, rule_id=rule.rule_id)
        if config.output is OutputFormat.JSON:
            records.append(
                {
                    "rule_id": rule.rule_id,
                    "name": rule.name,
                    "enabled": reason is None,
                    "severity": severity,
                    "disabled_reason": reason,
                }
            )
        else:
            state = "disabled" if reason else "enabled"
            detail = f"  ({reason})" if reason else ""
            stdout.write(f"{rule.rule_id}  {state:<8}  {severity:<7}  {rule.name}{detail}\n")
    if config.output is OutputFormat.JSON:
        json.dump(records, stdout, indent=2, sort_keys=True)
        stdout.write("\n")
    return 0


def _show_config(*, loaded: LoadedConfig, stdout: TextWriter) -> int:
    payload = {
        "config": loaded.model.model_dump(by_alias=True, mode="json"),
        "root": str(loaded.root),
        "sources": [str(path) for path in loaded.sources],
    }
    json.dump(payload, stdout, indent=2, sort_keys=True)
    stdout.write("\n")
    return 0


def _write_graph(
    *,
    graph: DocumentGraph,
    root: Path,
    graph_format: _GraphFormat,
    stream: TextWriter,
) -> None:
    relative_edges = {
        source.relative_to(root).as_posix(): sorted(
            target.relative_to(root).as_posix() for target in targets
        )
        for source, targets in graph.edges.items()
    }
    roots = [path.relative_to(root).as_posix() for path in graph.roots]
    unreachable = sorted(
        path.relative_to(root).as_posix() for path in graph.edges if path not in graph.reachable
    )

    if graph_format == "json":
        json.dump(
            {"edges": relative_edges, "roots": roots, "unreachable": unreachable},
            stream,
            indent=2,
            sort_keys=True,
        )
        stream.write("\n")
        return

    if graph_format == "dot":
        stream.write("digraph markdown {\n")
        for root_path in roots:
            stream.write(f"  {json.dumps(root_path)} [shape=doublecircle];\n")
        for source, targets in relative_edges.items():
            if not targets:
                stream.write(f"  {json.dumps(source)};\n")
                continue
            for target in targets:
                stream.write(f"  {json.dumps(source)} -> {json.dumps(target)};\n")
        stream.write("}\n")
        return

    stream.write(f"roots: {', '.join(roots) if roots else '(none)'}\n")
    for source, targets in relative_edges.items():
        rendered = ", ".join(targets) if targets else "(none)"
        stream.write(f"{source} -> {rendered}\n")
    if roots:
        stream.write(f"unreachable: {', '.join(unreachable) if unreachable else '(none)'}\n")
    else:
        stream.write("Reachability unknown. No eligible root. Run mdrepo doctor\n")


def _write_check_notes(*, config: ApplicationConfig, result: RunResult, stream: TextWriter) -> None:
    """Explain skipped checks without manufacturing policy findings."""

    if not result.selected_documents:
        stream.write("mdrepo: no documents selected. Inspect the scope with mdrepo doctor\n")

    for rule_id in config.rules.select:
        reason = disabled_reason(config=config, rule_id=rule_id)
        if reason:
            stream.write(
                f"mdrepo: skipped {rule_id} ({reason}). Run mdrepo rules {rule_id} --format text\n"
            )

    if (
        result.graph is not None
        and not result.graph.roots
        and disabled_reason(config=config, rule_id=RuleId.ORPHAN) is None
        and not any(item.rule_id is RuleId.MISSING_ROOT for item in result.diagnostics)
    ):
        stream.write(
            "mdrepo: skipped MDR101 because no eligible root exists. "
            "Check orphans.roots and exclusions with mdrepo config\n"
        )


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _write_preview(*, result: RunResult, edits: int, files: int, stream: TextWriter) -> None:
    """Keep stdout usable as a patch, even when no edit can resolve a finding."""

    manual = [item for item in result.diagnostics if item.fix is None]
    edit_count = _count(edits, "automatic edit")
    if files:
        edit_count += f" in {_count(files, 'file')}"
    stream.write(
        f"mdrepo: {_count(len(result.selected_documents), 'document')} selected, "
        f"{edit_count}, {_count(len(manual), 'finding')} for manual review\n"
    )
    if manual:
        write_diagnostics(diagnostics=manual, output_format=OutputFormat.TEXT, stream=stream)
        stream.write(f"For a repair example, run mdrepo rules {manual[0].rule_id} --format text\n")


def _write_summary(*, result: RunResult, stream: TextWriter) -> None:
    errors = sum(diagnostic.severity is Severity.ERROR for diagnostic in result.diagnostics)
    warnings = sum(diagnostic.severity is Severity.WARNING for diagnostic in result.diagnostics)
    infos = sum(diagnostic.severity is Severity.INFO for diagnostic in result.diagnostics)
    scope = f"{len(result.selected_documents)} of {_count(len(result.documents), 'document')}"
    stream.write(
        f"mdrepo: {scope} selected, {errors} error(s), {warnings} warning(s), "
        f"{infos} info finding(s), {len(result.suppressed)} suppressed\n"
    )
    by_rule = Counter(item.rule_id for item in result.diagnostics)
    if by_rule:
        counts = ", ".join(f"{rule}={by_rule[rule]}" for rule in sorted(by_rule))
        stream.write(f"mdrepo: findings by rule: {counts}\n")
