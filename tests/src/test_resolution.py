"""Filesystem target classification and document resolution coverage."""

from pathlib import Path

import pytest

from mdrepo._config import OrphanConfig
from mdrepo._markdown import MarkdownParser
from mdrepo._models import Document, LinkKind, LinkOccurrence, LinkSourceKind
from mdrepo._resolution import canonicalize_case, resolve_graph_document, resolve_local_target


def _document(root: Path, relative: str = "README.md") -> Document:
    path = root / relative
    return Document(
        path=path,
        relative_path=Path(relative),
        text="",
        links=(),
        reference_definitions=(),
    )


def _occurrence(target: str) -> LinkOccurrence:
    return LinkOccurrence(
        target=target,
        raw_target=target,
        kind=LinkKind.LINK,
        source_kind=LinkSourceKind.DIRECT,
        line=1,
        column=1,
        span=None,
    )


@pytest.mark.parametrize(
    ("target", "attribute"),
    [
        ("C:/Users/example/docs/guide.md", "windows_absolute"),
        ("\\\\server\\share\\guide.md", "windows_absolute"),
        ("/docs/guide.md", "root_relative"),
        ("//example.com/docs/guide.md", "protocol_relative"),
        ("file:///Users/example/docs/guide.md", "file_uri"),
        ("~/docs/guide.md", "home_relative"),
    ],
)
def test_local_target_classifies_machine_and_root_absolute_forms(
    tmp_path: Path,
    target: str,
    attribute: str,
) -> None:
    resolution = resolve_local_target(
        root=tmp_path,
        document=_document(tmp_path),
        occurrence=_occurrence(target),
    )

    assert resolution is not None
    assert getattr(resolution, attribute) is True
    assert resolution.absolute is True
    if attribute == "root_relative":
        assert resolution.candidate_path == tmp_path / "docs" / "guide.md"
    else:
        assert resolution.candidate_path is None


@pytest.mark.parametrize("target", ("", "#section", "?query", "https://example.com/docs"))
def test_non_local_or_fragment_targets_are_not_resolved(tmp_path: Path, target: str) -> None:
    assert (
        resolve_local_target(
            root=tmp_path,
            document=_document(tmp_path),
            occurrence=_occurrence(target),
        )
        is None
    )


def test_local_target_resolves_case_and_repository_escape(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "Guide.md").write_text("# Guide\n", encoding="utf-8")
    document = _document(tmp_path, "docs/README.md")

    mismatch = resolve_local_target(
        root=tmp_path,
        document=document,
        occurrence=_occurrence("guide.md"),
    )
    assert mismatch is not None
    assert mismatch.exists is True
    assert mismatch.case_mismatch is True
    assert mismatch.canonical_path == tmp_path / "docs" / "Guide.md"

    escaped = resolve_local_target(
        root=tmp_path,
        document=document,
        occurrence=_occurrence("../../outside.md"),
    )
    assert escaped is not None
    assert escaped.outside_root is True
    assert escaped.suggested_target is None


def test_case_canonicalization_distinguishes_exact_missing_and_outside_paths(
    tmp_path: Path,
) -> None:
    (tmp_path / "Docs").mkdir()
    (tmp_path / "Docs" / "Guide.md").write_text("# Guide\n", encoding="utf-8")

    canonical = canonicalize_case(
        root=tmp_path,
        candidate=tmp_path / "docs" / "guide.md",
    )
    assert canonical.path == tmp_path / "Docs" / "Guide.md"
    assert canonical.exists is True
    assert canonical.mismatch is True

    missing = canonicalize_case(
        root=tmp_path,
        candidate=tmp_path / "missing.md",
    )
    assert missing.path is None
    assert missing.exists is False
    assert missing.mismatch is False

    outside = canonicalize_case(
        root=tmp_path,
        candidate=tmp_path.parent / "outside.md",
    )
    assert outside.path is None
    assert outside.exists is False
    assert outside.mismatch is False


def test_target_rendering_quotes_paths_and_preserves_query_fragments(tmp_path: Path) -> None:
    resolution = resolve_local_target(
        root=tmp_path,
        document=_document(tmp_path, "docs/README.md"),
        occurrence=_occurrence("guide with space.md?raw=1#setup"),
    )
    assert resolution is not None
    assert resolution.suggested_target == "guide%20with%20space.md?raw=1#setup"


def test_extensionless_graph_resolution_uses_configured_markdown_extensions(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    guide = tmp_path / "docs" / "guide.markdown"
    guide.write_text("# Guide\n", encoding="utf-8")
    source = tmp_path / "README.md"
    source.write_text("[Guide](docs/guide)\n", encoding="utf-8")
    document = MarkdownParser().parse(path=source, root=tmp_path, text=source.read_text())
    resolution = resolve_local_target(
        root=tmp_path,
        document=document,
        occurrence=document.links[0],
    )
    assert resolution is not None
    documents = {guide.resolve(): _document(tmp_path, "docs/guide.markdown")}

    assert (
        resolve_graph_document(
            root=tmp_path,
            resolution=resolution,
            documents=documents,
            config=OrphanConfig(markdown_extensions=(".md", ".markdown")),
        )
        == guide.resolve()
    )
