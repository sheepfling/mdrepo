"""Direct rule behavior for the repository-policy contract."""

import pytest

from mdrepo import _config, _graph, _markdown, _models, _resolution, _rules
from tests.support import RepositoryBuilder

_RULES = {rule.metadata.rule_id: rule for rule in _rules.BUILTIN_RULES}


def _context(
    repository: RepositoryBuilder,
    text: str,
    config_data: dict[str, object],
) -> _rules.RuleContext:
    source = repository.markdown("README.md", text)
    document = _markdown.MarkdownParser().parse(
        path=source,
        root=repository.root,
        text=text,
    )
    local_links = tuple(
        _rules.PolicyLink(
            document=document,
            occurrence=occurrence,
            local=_resolution.resolve_local_target(
                root=repository.root,
                document=document,
                occurrence=occurrence,
            ),
        )
        for occurrence in document.policy_occurrences
    )
    return _rules.RuleContext(
        root=repository.root,
        config=_config.ApplicationConfig.model_validate(config_data),
        documents={document.path: document},
        selected_documents=(document,),
        policy_links=local_links,
        graph=None,
    )


def test_link_rules_respect_portability_toggles(repository: RepositoryBuilder) -> None:
    context = _context(
        repository,
        "[Back](docs\\guide.md)\n[Root](/README.md)\n[Escape](../outside.md)\n[Missing](missing.md)\n",
        {"links": {"check-missing-targets": True}},
    )

    assert len(_RULES["MDR001"].check(context)) == 1
    assert len(_RULES["MDR002"].check(context)) == 1
    assert len(_RULES["MDR003"].check(context)) == 1
    assert len(_RULES["MDR004"].check(context)) == 2

    relaxed = _context(
        repository,
        "[Root](/README.md)\n[Escape](../outside.md)\n",
        {
            "links": {
                "allow-root-relative": True,
                "allow-outside-root": True,
                "require-posix": False,
            }
        },
    )
    assert _RULES["MDR002"].check(relaxed) == ()
    assert _RULES["MDR003"].check(relaxed) == ()
    assert _RULES["MDR001"].check(relaxed) == ()


@pytest.mark.parametrize(
    "target",
    ("C:/temp/file.md", r"\\server\share\file.md", "file:///temp/file.md"),
)
def test_root_relative_allowance_does_not_allow_machine_absolute_links(
    repository: RepositoryBuilder,
    target: str,
) -> None:
    source = repository.markdown("README.md", "")
    document = _markdown.MarkdownParser().parse(path=source, root=repository.root, text="")
    occurrence = _models.LinkOccurrence(
        target=target,
        raw_target=target,
        kind=_models.LinkKind.LINK,
        source_kind=_models.LinkSourceKind.DIRECT,
        line=1,
        column=1,
        span=None,
    )
    context = _rules.RuleContext(
        root=repository.root,
        config=_config.ApplicationConfig.model_validate({"links": {"allow-root-relative": True}}),
        documents={document.path: document},
        selected_documents=(document,),
        policy_links=(
            _rules.PolicyLink(
                document=document,
                occurrence=occurrence,
                local=_resolution.resolve_local_target(
                    root=repository.root,
                    document=document,
                    occurrence=occurrence,
                ),
            ),
        ),
        graph=None,
    )

    diagnostics = _RULES["MDR002"].check(context)
    assert len(diagnostics) == 1
    assert diagnostics[0].rule_id == "MDR002"


def test_missing_target_rule_distinguishes_images_and_absolute_routes(
    repository: RepositoryBuilder,
) -> None:
    context = _context(
        repository,
        "![Missing](assets/nope.png)\n[Root](/missing.md)\n",
        {"links": {"check-missing-targets": True, "allow-root-relative": True}},
    )

    diagnostics = _RULES["MDR004"].check(context)
    assert [diagnostic.message for diagnostic in diagnostics] == [
        "local image target does not exist: assets/nope.png",
        "local link target does not exist: /missing.md",
    ]


def test_case_rule_and_missing_graph_root_are_guarded(repository: RepositoryBuilder) -> None:
    repository.markdown("README.md", "# Root\n")
    repository.markdown("Docs/Guide.md", "# Guide\n")
    context = _context(repository, "[Guide](docs/guide.md)\n", {})
    assert _RULES["MDR005"].check(context)[0].rule_id == "MDR005"

    no_root = _rules.RuleContext(
        root=repository.root,
        config=_config.ApplicationConfig.model_validate({"orphans": {"enabled": True}}),
        documents=context.documents,
        selected_documents=context.selected_documents,
        policy_links=(),
        graph=_graph.DocumentGraph(edges={}, eligible=frozenset(), roots=(), reachable=frozenset()),
    )
    assert _RULES["MDR100"].check(no_root)[0].rule_id == "MDR100"
