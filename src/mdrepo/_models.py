"""Immutable models shared by parsing, rules, reporting, and fixes."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from mdrepo._compat import Self, StrEnum


class RuleId(StrEnum):
    """Built-in policy identifiers, including exception health checks."""

    NON_POSIX_LINK = "MDR001"
    ABSOLUTE_LINK = "MDR002"
    REPOSITORY_ESCAPE = "MDR003"
    MISSING_TARGET = "MDR004"
    TARGET_CASE = "MDR005"
    NON_DURABLE_TARGET = "MDR006"
    DIRECTORY_SLASH = "MDR007"
    MISSING_ROOT = "MDR100"
    ORPHAN = "MDR101"
    EXPIRED_EXCEPTION = "MDR201"
    UNUSED_EXCEPTION = "MDR202"

    @classmethod
    def _missing_(cls, value: object) -> Self | None:
        if isinstance(value, str):
            normalized = value.strip().upper()
            return next((member for member in cls if member.value == normalized), None)
        return None


class Severity(StrEnum):
    """Diagnostic severity."""

    # Declaration order sets the ascending failure thresholds.
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class OutputFormat(StrEnum):
    """Supported diagnostic output formats."""

    TEXT = "text"
    JSON = "json"
    GITHUB = "github"


class LinkKind(StrEnum):
    """Markdown construct that uses a destination."""

    LINK = "link"
    IMAGE = "image"
    REFERENCE_DEFINITION = "reference-definition"


class LinkSourceKind(StrEnum):
    """How a parsed destination is represented in source Markdown."""

    DIRECT = "direct"
    AUTOLINK = "autolink"
    REFERENCE_USE = "reference-use"
    REFERENCE_DEFINITION = "reference-definition"


@dataclass(frozen=True, slots=True, kw_only=True)
class TextSpan:
    """Half-open character range in a UTF-8-decoded source string."""

    start: int
    end: int
    line: int
    column: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError(f"invalid text span: {self.start}:{self.end}")
        if self.line < 1 or self.column < 1:
            raise ValueError("line and column must be one-based positive integers")


@dataclass(frozen=True, slots=True, kw_only=True)
class Fix:
    """One safe, source-level replacement."""

    path: Path
    span: TextSpan
    expected: str
    replacement: str
    description: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Diagnostic:
    """One repository policy finding."""

    rule_id: RuleId
    message: str
    severity: Severity
    path: Path | None = None
    line: int | None = None
    column: int | None = None
    target: str | None = None
    hint: str | None = None
    fix: Fix | None = None
    suppressed_by: str | None = None

    def __post_init__(self) -> None:
        if self.suppressed_by is not None and self.fix is not None:
            raise ValueError("a suppressed diagnostic cannot carry an automatic fix")

    def with_severity(self, severity: Severity) -> Self:
        """Reuse this finding unless the configured severity changes."""

        return self if severity is self.severity else replace(self, severity=severity)

    def suppressed(self, exception_id: str) -> Self:
        """Mark the finding as suppressed and remove any proposed edit."""

        if self.suppressed_by == exception_id:
            return self
        return replace(self, suppressed_by=exception_id, fix=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkOccurrence:
    """One parsed Markdown destination or reference definition."""

    target: str
    raw_target: str
    kind: LinkKind
    source_kind: LinkSourceKind
    line: int
    column: int | None
    span: TextSpan | None
    reference_label: str | None = None

    @property
    def can_edit(self) -> bool:
        """Return whether the destination has an exact source span."""

        return self.span is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class Document:
    """One parsed Markdown file."""

    path: Path
    relative_path: Path
    text: str
    links: tuple[LinkOccurrence, ...]
    reference_definitions: tuple[LinkOccurrence, ...]

    @property
    def policy_occurrences(self) -> Iterator[LinkOccurrence]:
        """Return destinations that own editable policy text.

        Reference uses inherit their destination from a definition. The definition is checked once
        instead of reporting the same problem at every use site.
        """

        for occurrence in self.links:
            if occurrence.source_kind is not LinkSourceKind.REFERENCE_USE:
                yield occurrence
        yield from self.reference_definitions
