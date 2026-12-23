"""Repository collection, parsing, rule execution, and exception application."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date
from itertools import chain
from pathlib import Path

from mdrepo import _config, _exceptions, _files, _graph, _markdown, _models, _resolution, _rules


class EngineError(RuntimeError):
    """Raised when repository files cannot be read or checked safely."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RunResult:
    """Complete repository run result."""

    root: Path
    documents: Mapping[Path, _models.Document]
    selected_documents: tuple[_models.Document, ...]
    graph: _graph.DocumentGraph | None
    diagnostics: tuple[_models.Diagnostic, ...]
    suppressed: tuple[_models.Diagnostic, ...]


def run_repository(
    *,
    loaded_config: _config.LoadedConfig,
    requested_paths: Collection[str],
    force_graph: bool = False,
    today: date | None = None,
) -> RunResult:
    """Parse the repository and evaluate every enabled focused rule."""

    root = loaded_config.root
    project_paths = _files.collect_project_markdown(root=root, config=loaded_config.model)
    selected_paths = _files.select_requested_markdown(
        root=root,
        config=loaded_config.model,
        requested_paths=requested_paths,
        project_paths=project_paths,
    )

    parser = _markdown.MarkdownParser()
    documents: dict[Path, _models.Document] = {}
    for path in project_paths:
        try:
            text = path.read_bytes().decode(loaded_config.model.encoding)
        except (OSError, UnicodeError) as error:
            raise EngineError(f"unable to read Markdown document {path}: {error}") from error
        document = parser.parse(path=path, root=root, text=text)
        documents[document.path] = document

    selected_documents = tuple(documents[path] for path in selected_paths)
    policy_links: list[_rules.PolicyLink] = []
    for document in selected_documents:
        for occurrence in document.policy_occurrences:
            policy_links.append(
                _rules.PolicyLink(
                    document=document,
                    occurrence=occurrence,
                    local=_resolution.resolve_local_target(
                        root=root,
                        document=document,
                        occurrence=occurrence,
                    ),
                )
            )

    graph: _graph.DocumentGraph | None = None
    if force_graph or loaded_config.model.orphans.enabled:
        graph = _graph.build_document_graph(
            root=root,
            documents=documents,
            config=loaded_config.model,
        )

    context = _rules.RuleContext(
        root=root,
        config=loaded_config.model,
        documents=documents,
        selected_documents=selected_documents,
        policy_links=tuple(policy_links),
        graph=graph,
    )
    raw_diagnostics = chain.from_iterable(rule.check(context) for rule in _rules.BUILTIN_RULES)
    configured = (
        diagnostic.with_severity(
            _rules.configured_severity(config=loaded_config.model, rule_id=diagnostic.rule_id)
        )
        for diagnostic in _deduplicate(raw_diagnostics)
    )
    exception_result = _exceptions.apply_exceptions(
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

    rule_id: _models.RuleId
    path: Path | None
    line: int | None
    column: int | None
    target: str | None
    message: str


def _deduplicate(diagnostics: Iterable[_models.Diagnostic]) -> Iterator[_models.Diagnostic]:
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
    diagnostics: Iterable[_models.Diagnostic],
) -> tuple[_models.Diagnostic, ...]:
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
