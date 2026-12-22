"""Repository collection, parsing, rule execution, and exception application."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from mdrepo import _config, _exceptions, _files, _graph, _markdown, _models, _resolution, _rules


class EngineError(RuntimeError):
    """Raised when repository files cannot be read or checked safely."""


@dataclass(frozen=True, slots=True)
class RunResult:
    """Complete repository run result."""

    root: Path
    documents: dict[Path, _models.Document]
    selected_documents: tuple[_models.Document, ...]
    graph: _graph.DocumentGraph | None
    diagnostics: tuple[_models.Diagnostic, ...]
    suppressed: tuple[_models.Diagnostic, ...]


def run_repository(
    *,
    loaded_config: _config.LoadedConfig,
    requested_paths: list[str],
    force_graph: bool = False,
    today: date | None = None,
) -> RunResult:
    """Parse the repository and evaluate every enabled focused rule."""

    root = loaded_config.root
    project_paths = _files.collect_project_markdown(root=root, config=loaded_config.model)
    selected_paths = _files.select_requested_markdown(
        root=root,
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
    raw_diagnostics: list[_models.Diagnostic] = []
    for rule in _rules.BUILTIN_RULES:
        if not _rules.rule_enabled(config=loaded_config.model, rule_id=rule.metadata.rule_id):
            continue
        raw_diagnostics.extend(rule.check(context))

    configured = tuple(
        diagnostic.with_severity(
            _rules.configured_severity(config=loaded_config.model, diagnostic=diagnostic)
        )
        for diagnostic in _deduplicate(raw_diagnostics)
    )
    exception_result = _exceptions.apply_exceptions(
        diagnostics=configured,
        config=loaded_config.model,
        today=today,
        report_unused=selected_paths == project_paths,
        enabled_rules={
            rule_id
            for rule_id in _rules.RULES_BY_ID
            if _rules.rule_enabled(config=loaded_config.model, rule_id=rule_id)
        },
    )

    health = tuple(
        diagnostic.with_severity(
            _rules.configured_severity(config=loaded_config.model, diagnostic=diagnostic)
        )
        for diagnostic in exception_result.health
        if _rules.rule_enabled(config=loaded_config.model, rule_id=diagnostic.rule_id)
    )
    visible = _sort_diagnostics((*exception_result.visible, *health))
    suppressed = _sort_diagnostics(exception_result.suppressed)
    return RunResult(
        root=root,
        documents=documents,
        selected_documents=selected_documents,
        graph=graph,
        diagnostics=visible,
        suppressed=suppressed,
    )


def _deduplicate(diagnostics: list[_models.Diagnostic]) -> tuple[_models.Diagnostic, ...]:
    unique: dict[tuple[object, ...], _models.Diagnostic] = {}
    for diagnostic in diagnostics:
        key = (
            diagnostic.rule_id,
            diagnostic.path,
            diagnostic.line,
            diagnostic.column,
            diagnostic.target,
            diagnostic.message,
        )
        unique.setdefault(key, diagnostic)
    return tuple(diagnostic for diagnostic in unique.values())


def _sort_diagnostics(
    diagnostics: tuple[_models.Diagnostic, ...],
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
