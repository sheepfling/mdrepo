"""Repository collection, parsing, rule execution, and exception application."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date
from itertools import chain
from pathlib import Path

from mdrepo._config import LoadedConfig
from mdrepo._exceptions import apply_exceptions
from mdrepo._files import collect_project_markdown, select_requested_markdown
from mdrepo._graph import DocumentGraph, build_document_graph
from mdrepo._markdown import MarkdownParser
from mdrepo._models import Diagnostic, Document, RuleId
from mdrepo._resolution import resolve_local_target
from mdrepo._rules import BUILTIN_RULES, PolicyLink, RuleContext, configured_severity


class EngineError(RuntimeError):
    """Raised when repository files cannot be read or checked safely."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RunResult:
    """Complete repository run result."""

    root: Path
    documents: Mapping[Path, Document]
    selected_documents: tuple[Document, ...]
    graph: DocumentGraph | None
    diagnostics: tuple[Diagnostic, ...]
    suppressed: tuple[Diagnostic, ...]


def run_repository(
    *,
    loaded_config: LoadedConfig,
    requested_paths: Collection[str],
    force_graph: bool = False,
    today: date | None = None,
) -> RunResult:
    """Parse the repository and evaluate every enabled focused rule."""

    root = loaded_config.root
    project_paths = collect_project_markdown(
        root=root, config=loaded_config.model, ignore=loaded_config.ignore
    )
    selected_paths = select_requested_markdown(
        root=root,
        config=loaded_config.model,
        requested_paths=requested_paths,
        project_paths=project_paths,
        ignore=loaded_config.ignore,
    )

    parser = MarkdownParser()
    documents: dict[Path, Document] = {}
    for path in project_paths:
        try:
            text = path.read_bytes().decode(loaded_config.model.encoding)
        except (OSError, UnicodeError) as error:
            raise EngineError(f"unable to read Markdown document {path}: {error}") from error
        document = parser.parse(path=path, root=root, text=text)
        documents[document.path] = document

    selected_documents = tuple(documents[path] for path in selected_paths)
    policy_links: list[PolicyLink] = []
    for document in selected_documents:
        for occurrence in document.policy_occurrences:
            policy_links.append(
                PolicyLink(
                    document=document,
                    occurrence=occurrence,
                    local=resolve_local_target(
                        root=root,
                        document=document,
                        occurrence=occurrence,
                    ),
                )
            )

    graph: DocumentGraph | None = None
    if force_graph or loaded_config.model.orphans.enabled:
        graph = build_document_graph(
            root=root,
            documents=documents,
            config=loaded_config.model,
            ignore=loaded_config.ignore,
        )

    context = RuleContext(
        ignore=loaded_config.ignore,
        root=root,
        config=loaded_config.model,
        documents=documents,
        selected_documents=selected_documents,
        policy_links=tuple(policy_links),
        graph=graph,
    )
    raw_diagnostics = chain.from_iterable(rule.check(context) for rule in BUILTIN_RULES)
    configured = (
        diagnostic.with_severity(
            configured_severity(config=loaded_config.model, rule_id=diagnostic.rule_id)
        )
        for diagnostic in _deduplicate(raw_diagnostics)
    )
    exception_result = apply_exceptions(
        diagnostics=configured,
        config=loaded_config.model,
        today=today,
        report_unused=selected_paths == project_paths,
    )

    visible = _sort_diagnostics(chain(exception_result.visible, exception_result.health))
    suppressed = _sort_diagnostics(exception_result.suppressed)
    return RunResult(
        root=root,
        documents=documents,
        selected_documents=selected_documents,
        graph=graph,
        diagnostics=visible,
        suppressed=suppressed,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _DiagnosticKey:
    """Finding identity independent of severity, presentation hints and proposed edits."""

    rule_id: RuleId
    path: Path | None
    line: int | None
    column: int | None
    target: str | None
    message: str


def _deduplicate(diagnostics: Iterable[Diagnostic]) -> Iterator[Diagnostic]:
    seen: set[_DiagnosticKey] = set()
    for diagnostic in diagnostics:
        key = _DiagnosticKey(
            rule_id=diagnostic.rule_id,
            path=diagnostic.path,
            line=diagnostic.line,
            column=diagnostic.column,
            target=diagnostic.target,
            message=diagnostic.message,
        )
        if key not in seen:
            seen.add(key)
            yield diagnostic


def _sort_diagnostics(
    diagnostics: Iterable[Diagnostic],
) -> tuple[Diagnostic, ...]:
    return tuple(
        sorted(
            diagnostics,
            key=lambda diagnostic: (
                diagnostic.path.as_posix() if diagnostic.path is not None else "",
                diagnostic.line or 0,
                diagnostic.column or 0,
                diagnostic.rule_id,
                diagnostic.message,
            ),
        )
    )
