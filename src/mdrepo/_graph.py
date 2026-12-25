"""Repository Markdown document graph construction."""

from __future__ import annotations

import os
from collections import deque
from collections.abc import Collection, Iterable, KeysView, Mapping
from dataclasses import dataclass
from pathlib import Path

from mdrepo._config import ApplicationConfig
from mdrepo._models import Document, LinkKind, LinkOccurrence
from mdrepo._resolution import canonicalize_case, resolve_graph_document, resolve_local_target
from mdrepo._workspace import ProjectIgnore


@dataclass(frozen=True, slots=True, kw_only=True)
class DocumentGraph:
    """Directed graph of Markdown documents linked from other Markdown documents."""

    edges: Mapping[Path, frozenset[Path]]
    eligible: frozenset[Path]
    roots: tuple[Path, ...]
    predecessors: Mapping[Path, Path | None]

    @property
    def reachable(self) -> KeysView[Path]:
        """Documents visited by the walk, including entry pages."""

        return self.predecessors.keys()

    def route_to(self, target: Path) -> list[Path]:
        """Trace one shortest route from an eligible root, or return no route."""

        if target not in self.predecessors:
            return []
        route: list[Path] = []
        current: Path | None = target
        while current is not None:
            route.append(current)
            current = self.predecessors[current]
        route.reverse()
        return route


def eligible_paths(*, ignore: ProjectIgnore, paths: Collection[Path]) -> frozenset[Path]:
    """Keep ignored files out of the graph even if discovery includes them."""

    decisions = ignore.policy.iter_explain(paths)
    return frozenset(decision.path for decision in decisions if not decision.ignored_for_walk)


def build_document_graph(
    *,
    root: Path,
    documents: Mapping[Path, Document],
    config: ApplicationConfig,
    ignore: ProjectIgnore,
) -> DocumentGraph:
    """Build local Markdown-link edges, then walk configured roots."""

    eligible = eligible_paths(ignore=ignore, paths=documents)
    eligible_documents = {path: doc for path, doc in documents.items() if path in eligible}
    mutable_edges: dict[Path, set[Path]] = {path: set() for path in eligible_documents}
    for document in eligible_documents.values():
        for occurrence in document.links:
            if occurrence.kind is LinkKind.IMAGE:
                continue

            target_document = _link_document_target(
                root=root,
                document=document,
                occurrence=occurrence,
                documents=eligible_documents,
                config=config,
            )
            if target_document is not None:
                mutable_edges[document.path].add(target_document)

    roots = tuple(
        dict.fromkeys(
            path
            for value in config.orphans.roots
            if (path := resolve_root(root=root, configured=value)) in eligible
        )
    )
    frozen_edges = {
        path: frozenset(targets)
        for path, targets in sorted(
            mutable_edges.items(),
            key=lambda item: item[0].relative_to(root).as_posix(),
        )
    }
    return DocumentGraph(
        edges=frozen_edges,
        eligible=eligible,
        roots=roots,
        predecessors=_walk(edges=frozen_edges, roots=roots),
    )


def _link_document_target(
    *,
    root: Path,
    document: Document,
    occurrence: LinkOccurrence,
    documents: Mapping[Path, Document],
    config: ApplicationConfig,
) -> Path | None:
    local = resolve_local_target(
        root=root,
        document=document,
        occurrence=occurrence,
    )
    if local is not None:
        return resolve_graph_document(
            root=root,
            resolution=local,
            documents=documents,
            config=config.orphans,
        )
    return None


def resolve_root(*, root: Path, configured: str) -> Path | None:
    """Resolve the configured spelling before testing graph membership."""

    candidate = Path(os.path.abspath(os.path.join(root, configured)))
    match = canonicalize_case(root=root, candidate=candidate)
    return match.path.resolve() if match.exists and match.path is not None else None


def _walk(
    *,
    edges: Mapping[Path, frozenset[Path]],
    roots: Iterable[Path],
) -> dict[Path, Path | None]:
    """Visit once in breadth-first order, breaking ties by root order then path."""

    queue: deque[Path] = deque(roots)
    parents: dict[Path, Path | None] = dict.fromkeys(queue)
    while queue:
        current = queue.popleft()
        for target in sorted(edges[current], key=Path.as_posix):
            if target not in parents:
                parents[target] = current
                queue.append(target)
    return parents
