"""Direct rule behavior for the repository-policy contract."""

from dataclasses import FrozenInstanceError, fields
from types import MappingProxyType
from typing import Final

import pytest

from mdrepo._config import ApplicationConfig
from mdrepo._graph import DocumentGraph
from mdrepo._markdown import MarkdownParser
from mdrepo._models import LinkKind, LinkOccurrence, LinkSourceKind, RuleId
from mdrepo._resolution import resolve_local_target
from mdrepo._rules import BUILTIN_RULES, RULE_METADATA, RULES_BY_ID, PolicyLink, RuleContext
from tests.support import RepositoryBuilder

_RULES: Final = MappingProxyType({rule.metadata.rule_id: rule for rule in BUILTIN_RULES})


def test_catalog_covers_each_rule_once_in_id_order() -> None:
    assert tuple(entry.rule_id for entry in RULE_METADATA) == tuple(RuleId)
    assert {rule.metadata.rule_id for rule in BUILTIN_RULES} == set(RuleId) - {
        RuleId.EXPIRED_EXCEPTION,
        RuleId.UNUSED_EXCEPTION,
    }


def test_shared_checks_are_bound_to_read_only_catalog_entries() -> None:
    assert isinstance(RULES_BY_ID, MappingProxyType)
    for rule in BUILTIN_RULES:
        assert rule.metadata is RULES_BY_ID[rule.metadata.rule_id]
        for field in fields(rule):
            with pytest.raises(FrozenInstanceError):
                setattr(rule, field.name, getattr(rule, field.name))


def _context(
    repository: RepositoryBuilder,
    text: str,
    config_data: dict[str, object],
) -> RuleContext:
    source = repository.markdown("README.md", text)
    document = MarkdownParser().parse(
        path=source,
        root=repository.root,
        text=text,
    )
    local_links = tuple(
        PolicyLink(
            document=document,
            occurrence=occurrence,
            local=resolve_local_target(
                root=repository.root,
                document=document,
                occurrence=occurrence,
            ),
        )
        for occurrence in document.policy_occurrences
    )
    return RuleContext(
        ignore=repository.ignore,
        root=repository.root,
        config=ApplicationConfig.model_validate(config_data),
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

    assert len(_RULES[RuleId.NON_POSIX_LINK].check(context)) == 1
    assert len(_RULES[RuleId.ABSOLUTE_LINK].check(context)) == 1
    assert len(_RULES[RuleId.REPOSITORY_ESCAPE].check(context)) == 1
    assert len(_RULES[RuleId.MISSING_TARGET].check(context)) == 2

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
    assert _RULES[RuleId.ABSOLUTE_LINK].check(relaxed) == []
    assert _RULES[RuleId.REPOSITORY_ESCAPE].check(relaxed) == []
    assert _RULES[RuleId.NON_POSIX_LINK].check(relaxed) == []


@pytest.mark.parametrize(
    "target",
    ("C:/temp/file.md", r"\\server\share\file.md", "file:///temp/file.md"),
)
def test_root_relative_allowance_does_not_allow_machine_absolute_links(
    repository: RepositoryBuilder,
    target: str,
) -> None:
    source = repository.markdown("README.md", "")
    document = MarkdownParser().parse(path=source, root=repository.root, text="")
    occurrence = LinkOccurrence(
        target=target,
        raw_target=target,
        kind=LinkKind.LINK,
        source_kind=LinkSourceKind.DIRECT,
        line=1,
        column=1,
        span=None,
    )
    context = RuleContext(
        ignore=repository.ignore,
        root=repository.root,
        config=ApplicationConfig.model_validate({"links": {"allow-root-relative": True}}),
        documents={document.path: document},
        selected_documents=(document,),
        policy_links=(
            PolicyLink(
                document=document,
                occurrence=occurrence,
                local=resolve_local_target(
                    root=repository.root,
                    document=document,
                    occurrence=occurrence,
                ),
            ),
        ),
        graph=None,
    )

    diagnostics = _RULES[RuleId.ABSOLUTE_LINK].check(context)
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

    diagnostics = _RULES[RuleId.MISSING_TARGET].check(context)
    assert [diagnostic.message for diagnostic in diagnostics] == [
        "local image target does not exist: assets/nope.png",
        "local link target does not exist: /missing.md",
    ]


def test_case_rule_and_missing_graph_root_are_guarded(repository: RepositoryBuilder) -> None:
    repository.markdown("README.md", "# Root\n")
    repository.markdown("Docs/Guide.md", "# Guide\n")
    context = _context(repository, "[Guide](docs/guide.md)\n", {})
    assert _RULES[RuleId.TARGET_CASE].check(context)[0].rule_id == "MDR005"

    no_root = RuleContext(
        ignore=context.ignore,
        root=repository.root,
        config=ApplicationConfig.model_validate({"orphans": {"enabled": True}}),
        documents=context.documents,
        selected_documents=context.selected_documents,
        policy_links=(),
        graph=DocumentGraph(edges={}, eligible=frozenset(), roots=(), predecessors={}),
    )
    assert _RULES[RuleId.MISSING_ROOT].check(no_root)[0].rule_id == "MDR100"
