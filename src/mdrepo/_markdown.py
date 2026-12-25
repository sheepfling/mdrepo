"""Markdown parsing with source-aware link destination extraction."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterator, Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TypeGuard, cast

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token

from mdrepo._models import Document, LinkKind, LinkOccurrence, LinkSourceKind, TextSpan

_AUTOLINK_SCHEME: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]{1,31}:")


@dataclass(frozen=True, slots=True, kw_only=True)
class _SemanticLink:
    target: str
    kind: LinkKind
    source_kind: LinkSourceKind
    reference_label: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _ScannedDestination:
    raw_target: str
    normalized_target: str
    kind: LinkKind
    source_kind: LinkSourceKind
    raw_start: int
    raw_end: int
    next_position: int


class _SourceMap:
    """Map absolute character offsets to one-based source locations."""

    def __init__(self, text: str) -> None:
        starts = [0]
        for index, character in enumerate(text):
            if character == "\n":
                starts.append(index + 1)
        self.text: str = text
        self._line_starts = starts

    def line_range(self, start_line: int, end_line: int) -> TextSpan:
        """Return a half-open absolute range for zero-based Markdown token lines."""

        safe_start = max(0, min(start_line, len(self._line_starts) - 1))
        start = self._line_starts[safe_start]
        if end_line < len(self._line_starts):
            end = self._line_starts[max(end_line, safe_start)]
        else:
            end = len(self.text)
        return self.span(start, end)

    def span(self, start: int, end: int) -> TextSpan:
        """Locate a character range in the original document."""

        line_index = bisect_right(self._line_starts, start) - 1
        return TextSpan(
            start=start,
            end=end,
            line=line_index + 1,
            column=start - self._line_starts[line_index] + 1,
        )


class _PolicyMarkdownIt(MarkdownIt):
    """Parse file URIs for MDR002 diagnostics only. Never use this parser to render HTML."""

    def validateLink(self, url: str) -> bool:
        return url[:5].lower() == "file:" or super().validateLink(url)


class MarkdownParser:
    """CommonMark parser that records direct and reference link destinations."""

    def __init__(self) -> None:
        parser = _PolicyMarkdownIt(
            "commonmark",
            options_update={
                "html": True,
                "linkify": False,
                "store_labels": True,
                "typographer": False,
            },
        )
        with suppress(KeyError):
            parser.enable("table")
        self._parser = parser

    def parse(self, *, path: Path, root: Path, text: str) -> Document:
        """Parse one UTF-8-decoded Markdown document."""

        resolved_path = path.resolve()
        relative_path = resolved_path.relative_to(root)
        environment: dict[str, object] = {}
        tokens = self._parser.parse(text, environment)
        source_map = _SourceMap(text)

        links: list[LinkOccurrence] = []
        for token in tokens:
            if token.type != "inline" or token.children is None:
                continue
            links.extend(
                self._extract_inline_links(
                    token=token,
                    source_map=source_map,
                )
            )

        definitions = self._extract_reference_definitions(
            environment=environment,
            source_map=source_map,
        )
        return Document(
            path=resolved_path,
            relative_path=relative_path,
            text=text,
            links=tuple(links),
            reference_definitions=definitions,
        )

    def _extract_inline_links(
        self,
        *,
        token: Token,
        source_map: _SourceMap,
    ) -> list[LinkOccurrence]:
        line_map = token.map or [0, 1]
        region = source_map.line_range(line_map[0], line_map[1])
        content = token.content
        if "\n" in content:
            # MarkdownIt normalizes CRLF. Scan the original spelling only when line
            # endings account for the difference, so edits keep exact source offsets.
            original = source_map.text[region.start : region.end].strip()
            if original.replace("\r\n", "\n") == content:
                content = original
        scanned = _scan_inline_destinations(content, self._parser)
        content_start = source_map.text.find(content, region.start, region.end)
        occurrences: list[LinkOccurrence] = []

        for child in token.children or []:
            semantic = _semantic_link(child)
            if semantic is None:
                continue
            matched = None
            if semantic.source_kind is not LinkSourceKind.REFERENCE_USE:
                for candidate in scanned:
                    if (
                        candidate.kind is semantic.kind
                        and candidate.normalized_target == semantic.target
                    ):
                        matched = candidate
                        break

            span = None
            if matched is not None:
                span = _span_for_scanned_destination(
                    source_map=source_map,
                    content_start=content_start,
                    region_end=region.end,
                    candidate=matched,
                )
            location = span or region
            occurrences.append(
                LinkOccurrence(
                    target=semantic.target,
                    raw_target=matched.raw_target if matched else semantic.target,
                    kind=semantic.kind,
                    source_kind=matched.source_kind if matched else semantic.source_kind,
                    line=location.line,
                    column=location.column,
                    span=span,
                    reference_label=semantic.reference_label,
                )
            )
        return occurrences

    def _extract_reference_definitions(
        self,
        *,
        environment: Mapping[str, object],
        source_map: _SourceMap,
    ) -> tuple[LinkOccurrence, ...]:
        references = environment.get("references", {})
        if not isinstance(references, dict):
            return ()

        occurrences: list[LinkOccurrence] = []
        typed_references = cast(Mapping[str, object], references)
        for label, raw_data in typed_references.items():
            if not isinstance(raw_data, dict):
                continue
            data = cast(Mapping[str, object], raw_data)
            target = data.get("href")
            line_map = data.get("map")
            if not isinstance(target, str) or not _is_line_map(line_map):
                continue

            region = source_map.line_range(line_map[0], line_map[1])
            span = _locate_reference_destination(
                parser=self._parser,
                source_map=source_map,
                target=target,
                region=region,
            )
            location = span or region
            occurrences.append(
                LinkOccurrence(
                    target=target,
                    raw_target=source_map.text[span.start : span.end] if span else target,
                    kind=LinkKind.REFERENCE_DEFINITION,
                    source_kind=LinkSourceKind.REFERENCE_DEFINITION,
                    line=location.line,
                    column=location.column,
                    span=span,
                    reference_label=label,
                )
            )
        occurrences.sort(key=lambda occurrence: (occurrence.line, occurrence.column or 0))
        return tuple(occurrences)


def _semantic_link(token: Token) -> _SemanticLink | None:
    if token.type == "link_open":
        target = token.attrGet("href")
        kind = LinkKind.LINK
    elif token.type == "image":
        target = token.attrGet("src")
        kind = LinkKind.IMAGE
    else:
        return None
    if not isinstance(target, str):
        return None

    label = token.meta.get("label")
    if isinstance(label, str):
        return _SemanticLink(
            target=target,
            kind=kind,
            source_kind=LinkSourceKind.REFERENCE_USE,
            reference_label=label,
        )
    source_kind = (
        LinkSourceKind.AUTOLINK
        if kind is LinkKind.LINK and token.markup == "autolink"
        else LinkSourceKind.DIRECT
    )
    return _SemanticLink(target=target, kind=kind, source_kind=source_kind)


def _scan_inline_destinations(
    source: str,
    parser: MarkdownIt,
) -> Iterator[_ScannedDestination]:
    position = 0
    while position < len(source):
        character = source[position]
        if character == "\\":
            position += 2
            continue
        if character == "`":
            position = _skip_code_span(source, position)
            continue

        image = source.startswith("![", position)
        if image or character == "[":
            parsed = _parse_direct_destination(
                source=source,
                parser=parser,
                bracket_position=position + 1 if image else position,
                kind=LinkKind.IMAGE if image else LinkKind.LINK,
            )
            if parsed is not None:
                yield parsed
                position = parsed.next_position
                continue
        elif character == "<":
            close = source.find(">", position + 1)
            if close >= 0 and "\n" not in source[position + 1 : close]:
                raw_target = source[position + 1 : close]
                if _AUTOLINK_SCHEME.match(raw_target):
                    yield _ScannedDestination(
                        raw_target=raw_target,
                        normalized_target=parser.normalizeLink(raw_target),
                        kind=LinkKind.LINK,
                        source_kind=LinkSourceKind.AUTOLINK,
                        raw_start=position + 1,
                        raw_end=close,
                        next_position=close + 1,
                    )
                    position = close + 1
                    continue
        position += 1


def _parse_direct_destination(
    *,
    source: str,
    parser: MarkdownIt,
    bracket_position: int,
    kind: LinkKind,
) -> _ScannedDestination | None:
    state = StateInline(source, parser, {}, [])
    disable_nested = kind is LinkKind.LINK
    label_end = parser.helpers.parseLinkLabel(state, bracket_position, disable_nested)
    if label_end < 0:
        return None

    position = label_end + 1
    if position >= len(source) or source[position] != "(":
        return None
    position += 1
    while position < len(source) and (source[position].isspace() or source[position] == "\n"):
        position += 1
    if position >= len(source):
        return None

    destination_start = position
    result = parser.helpers.parseLinkDestination(source, position, len(source))
    if result.ok:
        normalized = parser.normalizeLink(result.str)
        position = result.pos
        if source[destination_start] == "<":
            raw_start = destination_start + 1
            raw_end = max(raw_start, result.pos - 1)
        else:
            raw_start = destination_start
            raw_end = result.pos
        raw_target = source[raw_start:raw_end]
    elif source[position] == ")":
        normalized = ""
        raw_target = ""
        raw_start = position
        raw_end = position
    else:
        return None

    before_title = position
    while position < len(source) and (source[position].isspace() or source[position] == "\n"):
        position += 1
    title = parser.helpers.parseLinkTitle(source, position, len(source))
    has_title_spacing = before_title != position
    has_valid_title = position < len(source) and title.ok
    if has_title_spacing and has_valid_title:
        position = title.pos
        while position < len(source) and (source[position].isspace() or source[position] == "\n"):
            position += 1
    if position >= len(source) or source[position] != ")":
        return None

    return _ScannedDestination(
        raw_target=raw_target,
        normalized_target=normalized,
        kind=kind,
        source_kind=LinkSourceKind.DIRECT,
        raw_start=raw_start,
        raw_end=raw_end,
        next_position=position + 1,
    )


def _skip_code_span(source: str, start: int) -> int:
    run_length = 1
    while start + run_length < len(source) and source[start + run_length] == "`":
        run_length += 1
    marker = "`" * run_length
    close = source.find(marker, start + run_length)
    return close + run_length if close >= 0 else start + run_length


def _span_for_scanned_destination(
    *,
    source_map: _SourceMap,
    content_start: int,
    region_end: int,
    candidate: _ScannedDestination,
) -> TextSpan | None:
    if content_start < 0 or not candidate.raw_target:
        return None

    absolute_start = content_start + candidate.raw_start
    absolute_end = content_start + candidate.raw_end
    if absolute_end > region_end:
        return None
    if source_map.text[absolute_start:absolute_end] != candidate.raw_target:
        return None
    return source_map.span(absolute_start, absolute_end)


def _locate_reference_destination(
    *,
    parser: MarkdownIt,
    source_map: _SourceMap,
    target: str,
    region: TextSpan,
) -> TextSpan | None:
    source = source_map.text[region.start : region.end]
    delimiter = source.find("]:")
    if delimiter < 0:
        return None

    position = delimiter + 2
    while position < len(source) and (source[position].isspace() or source[position] == "\n"):
        position += 1
    result = parser.helpers.parseLinkDestination(source, position, len(source))
    if not result.ok:
        return None

    if source[position] == "<":
        raw_start = position + 1
        raw_end = max(raw_start, result.pos - 1)
    else:
        raw_start = position
        raw_end = result.pos
    if parser.normalizeLink(result.str) != target:
        return None
    return source_map.span(region.start + raw_start, region.start + raw_end)


def _is_line_map(value: object) -> TypeGuard[list[int]]:
    if not isinstance(value, list):
        return False
    typed_value = cast(list[object], value)
    return len(typed_value) == 2 and all(isinstance(item, int) for item in typed_value)
