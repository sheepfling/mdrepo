"""Markdown parsing with source-aware link destination extraction."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TypeGuard, cast

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token

from mdrepo import _models

_AUTOLINK_SCHEME: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]{1,31}:")


@dataclass(frozen=True, slots=True)
class _ScannedDestination:
    raw_target: str
    normalized_target: str
    kind: _models.LinkKind
    source_kind: _models.LinkSourceKind
    raw_start: int
    raw_end: int


class _SourceMap:
    """Map absolute character offsets to one-based source locations."""

    def __init__(self, text: str) -> None:
        starts = [0]
        for index, character in enumerate(text):
            if character == "\n":
                starts.append(index + 1)
        self.text = text
        self.line_starts = tuple(starts)

    def line_range(self, start_line: int, end_line: int) -> tuple[int, int]:
        """Return a half-open absolute range for zero-based Markdown token lines."""

        safe_start = max(0, min(start_line, len(self.line_starts) - 1))
        start = self.line_starts[safe_start]
        if end_line < len(self.line_starts):
            end = self.line_starts[max(end_line, safe_start)]
        else:
            end = len(self.text)
        return start, end

    def position(self, offset: int) -> tuple[int, int]:
        """Convert an absolute offset to one-based line and column."""

        safe_offset = max(0, min(offset, len(self.text)))
        line_index = max(0, bisect_right(self.line_starts, safe_offset) - 1)
        column = safe_offset - self.line_starts[line_index] + 1
        return line_index + 1, column

    def span(self, start: int, end: int) -> _models.TextSpan:
        line, column = self.position(start)
        return _models.TextSpan(start=start, end=end, line=line, column=column)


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

    def parse(self, *, path: Path, root: Path, text: str) -> _models.Document:
        """Parse one UTF-8-decoded Markdown document."""

        resolved_path = path.resolve()
        relative_path = resolved_path.relative_to(root)
        environment: dict[str, object] = {}
        tokens = tuple(self._parser.parse(text, environment))
        source_map = _SourceMap(text)

        links: list[_models.LinkOccurrence] = []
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
        return _models.Document(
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
    ) -> tuple[_models.LinkOccurrence, ...]:
        line_map = token.map or [0, 1]
        start_line = int(line_map[0])
        end_line = int(line_map[1])
        region_start, region_end = source_map.line_range(start_line, end_line)
        scanned = _scan_inline_destinations(token.content, self._parser)
        content_start = source_map.text.find(token.content, region_start, region_end)
        scanned_index = 0
        occurrences: list[_models.LinkOccurrence] = []

        for child in token.children or []:
            semantic = _semantic_link(child)
            if semantic is None:
                continue
            target, kind, source_kind, reference_label = semantic
            if source_kind is _models.LinkSourceKind.REFERENCE_USE:
                line, column = source_map.position(region_start)
                occurrences.append(
                    _models.LinkOccurrence(
                        target=target,
                        raw_target=target,
                        kind=kind,
                        source_kind=source_kind,
                        line=line,
                        column=column,
                        span=None,
                        reference_label=reference_label,
                    )
                )
                continue

            matched: _ScannedDestination | None = None
            while scanned_index < len(scanned):
                candidate = scanned[scanned_index]
                scanned_index += 1
                if candidate.kind is kind and candidate.normalized_target == target:
                    matched = candidate
                    break

            if matched is None:
                line, column = source_map.position(region_start)
                occurrences.append(
                    _models.LinkOccurrence(
                        target=target,
                        raw_target=target,
                        kind=kind,
                        source_kind=source_kind,
                        line=line,
                        column=column,
                        span=None,
                        reference_label=None,
                    )
                )
                continue

            span = _span_for_scanned_destination(
                source_map=source_map,
                content_start=content_start,
                region_end=region_end,
                candidate=matched,
            )
            if span is not None:
                line = span.line
                column = span.column
            else:
                line, column = source_map.position(region_start)
            occurrences.append(
                _models.LinkOccurrence(
                    target=target,
                    raw_target=matched.raw_target,
                    kind=kind,
                    source_kind=matched.source_kind,
                    line=line,
                    column=column,
                    span=span,
                    reference_label=None,
                )
            )
        return tuple(occurrences)

    def _extract_reference_definitions(
        self,
        *,
        environment: Mapping[str, object],
        source_map: _SourceMap,
    ) -> tuple[_models.LinkOccurrence, ...]:
        references = environment.get("references", {})
        if not isinstance(references, dict):
            return ()

        occurrences: list[_models.LinkOccurrence] = []
        typed_references = cast(Mapping[str, object], references)
        for label, raw_data in typed_references.items():
            if not isinstance(raw_data, dict):
                continue
            data = cast(Mapping[str, object], raw_data)
            target = data.get("href")
            line_map = data.get("map")
            if not isinstance(target, str) or not _is_line_map(line_map):
                continue

            start_line, end_line = line_map
            region_start, region_end = source_map.line_range(start_line, end_line)
            span, raw_target = _locate_reference_destination(
                parser=self._parser,
                source_map=source_map,
                target=target,
                region_start=region_start,
                region_end=region_end,
            )
            if span is None:
                line, column = source_map.position(region_start)
                raw_target = target
            else:
                line = span.line
                column = span.column

            occurrences.append(
                _models.LinkOccurrence(
                    target=target,
                    raw_target=raw_target,
                    kind=_models.LinkKind.REFERENCE_DEFINITION,
                    source_kind=_models.LinkSourceKind.REFERENCE_DEFINITION,
                    line=line,
                    column=column,
                    span=span,
                    reference_label=str(label),
                )
            )
        return tuple(
            sorted(
                occurrences,
                key=lambda occurrence: (occurrence.line, occurrence.column or 0),
            )
        )


def _semantic_link(
    token: Token,
) -> tuple[str, _models.LinkKind, _models.LinkSourceKind, str | None] | None:
    if token.type == "link_open":
        target = token.attrGet("href")
        if not isinstance(target, str):
            return None
        label = token.meta.get("label")
        if isinstance(label, str):
            return target, _models.LinkKind.LINK, _models.LinkSourceKind.REFERENCE_USE, label
        source_kind = (
            _models.LinkSourceKind.AUTOLINK
            if token.markup == "autolink"
            else _models.LinkSourceKind.DIRECT
        )
        return target, _models.LinkKind.LINK, source_kind, None

    if token.type == "image":
        target = token.attrGet("src")
        if not isinstance(target, str):
            return None
        label = token.meta.get("label")
        if isinstance(label, str):
            return target, _models.LinkKind.IMAGE, _models.LinkSourceKind.REFERENCE_USE, label
        return target, _models.LinkKind.IMAGE, _models.LinkSourceKind.DIRECT, None
    return None


def _scan_inline_destinations(
    source: str,
    parser: MarkdownIt,
) -> tuple[_ScannedDestination, ...]:
    candidates: list[_ScannedDestination] = []
    position = 0
    while position < len(source):
        character = source[position]
        if character == "\\":
            position += 2
            continue
        if character == "`":
            position = _skip_code_span(source, position)
            continue

        if source.startswith("![", position):
            parsed = _parse_direct_destination(
                source=source,
                parser=parser,
                bracket_position=position + 1,
                kind=_models.LinkKind.IMAGE,
            )
            if parsed is not None:
                candidate, end = parsed
                candidates.append(candidate)
                position = end
                continue
        elif character == "[":
            parsed = _parse_direct_destination(
                source=source,
                parser=parser,
                bracket_position=position,
                kind=_models.LinkKind.LINK,
            )
            if parsed is not None:
                candidate, end = parsed
                candidates.append(candidate)
                position = end
                continue
        elif character == "<":
            close = source.find(">", position + 1)
            if close >= 0 and "\n" not in source[position + 1 : close]:
                raw_target = source[position + 1 : close]
                if _AUTOLINK_SCHEME.match(raw_target):
                    candidates.append(
                        _ScannedDestination(
                            raw_target=raw_target,
                            normalized_target=parser.normalizeLink(raw_target),
                            kind=_models.LinkKind.LINK,
                            source_kind=_models.LinkSourceKind.AUTOLINK,
                            raw_start=position + 1,
                            raw_end=close,
                        )
                    )
                    position = close + 1
                    continue
        position += 1
    return tuple(candidates)


def _parse_direct_destination(
    *,
    source: str,
    parser: MarkdownIt,
    bracket_position: int,
    kind: _models.LinkKind,
) -> tuple[_ScannedDestination, int] | None:
    state = StateInline(source, parser, {}, [])
    disable_nested = kind is _models.LinkKind.LINK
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

    _ = raw_start, raw_end
    return (
        _ScannedDestination(
            raw_target=raw_target,
            normalized_target=normalized,
            kind=kind,
            source_kind=_models.LinkSourceKind.DIRECT,
            raw_start=raw_start,
            raw_end=raw_end,
        ),
        position + 1,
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
) -> _models.TextSpan | None:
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
    region_start: int,
    region_end: int,
) -> tuple[_models.TextSpan | None, str]:
    region = source_map.text[region_start:region_end]
    delimiter = region.find("]:")
    if delimiter < 0:
        return None, target

    position = delimiter + 2
    while position < len(region) and (region[position].isspace() or region[position] == "\n"):
        position += 1
    result = parser.helpers.parseLinkDestination(region, position, len(region))
    if not result.ok:
        return None, target

    if region[position] == "<":
        raw_start = position + 1
        raw_end = max(raw_start, result.pos - 1)
    else:
        raw_start = position
        raw_end = result.pos
    raw_target = region[raw_start:raw_end]
    if parser.normalizeLink(result.str) != target:
        return None, raw_target
    absolute_start = region_start + raw_start
    return source_map.span(absolute_start, region_start + raw_end), raw_target


def _is_line_map(value: object) -> TypeGuard[list[int]]:
    if not isinstance(value, list):
        return False
    typed_value = cast(list[object], value)
    return len(typed_value) == 2 and all(isinstance(item, int) for item in typed_value)
