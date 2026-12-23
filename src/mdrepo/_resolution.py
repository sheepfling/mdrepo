"""Portable local-link resolution and safe replacement generation."""

from __future__ import annotations

import os
import re
from collections.abc import Container
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from urllib.parse import SplitResult, quote, unquote, urlsplit, urlunsplit

from markdown_it.common.utils import unescapeAll

from mdrepo._config import OrphanConfig
from mdrepo._models import Document, LinkOccurrence

# Tokens preserve source offsets while interpreting Markdown escapes and entities.
_RAW_DESTINATION_TOKEN: Final[re.Pattern[str]] = re.compile(
    r"\\[!\"#$%&'()*+,\-./:;<=>?@\[\]\\^_`{|}~]"
    r"|&(?:#[xX][0-9a-fA-F]{1,6}|#[0-9]{1,7}|[A-Za-z][A-Za-z0-9]{1,31});"
    r"|%[0-9a-fA-F]{2}|.",
    re.DOTALL,
)
_WINDOWS_ABSOLUTE: Final[re.Pattern[str]] = re.compile(r"^(?:[A-Za-z]:[\\/]|\\{2})")


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalTargetResolution:
    """Filesystem interpretation of one local Markdown destination."""

    occurrence: LinkOccurrence
    parsed: SplitResult
    decoded_path: str
    has_backslashes: bool
    windows_absolute: bool
    root_relative: bool
    protocol_relative: bool
    file_uri: bool
    home_relative: bool
    outside_root: bool
    candidate_path: Path | None
    canonical_path: Path | None
    exists: bool
    case_mismatch: bool
    suggested_target: str | None

    @property
    def directory_trailing_slash(self) -> bool:
        """Whether a trailing separator belongs to a safe, existing local directory."""

        return (
            self.decoded_path.endswith(("/", "\\"))
            and self.exists
            and not self.outside_root
            and self.canonical_path is not None
            and self.canonical_path.is_dir()
            and not self.absolute
        )

    @property
    def absolute(self) -> bool:
        """Return whether the destination is machine- or root-absolute."""

        return (
            self.windows_absolute
            or self.root_relative
            or self.protocol_relative
            or self.file_uri
            or self.home_relative
        )


def resolve_local_target(
    *,
    root: Path,
    document: Document,
    occurrence: LinkOccurrence,
) -> LocalTargetResolution | None:
    """Resolve a destination when it represents a local repository path."""

    target = occurrence.target.strip()
    if not target or target.startswith("#") or target.startswith("?"):
        return None

    decoded_whole = unquote(target)
    windows_absolute = bool(_WINDOWS_ABSOLUTE.match(decoded_whole))
    protocol_relative = target.startswith("//")
    home_relative = decoded_whole == "~" or decoded_whole.startswith(("~/", "~\\"))

    try:
        parsed = urlsplit(target)
    except ValueError:
        return None
    scheme = parsed.scheme.lower()
    file_uri = scheme == "file"
    if scheme and not windows_absolute and not file_uri:
        return None
    if parsed.netloc and not protocol_relative and not file_uri:
        return None

    decoded_path = unquote(parsed.path)
    has_backslashes = "\\" in decoded_path
    normalized_path = decoded_path.replace("\\", "/")
    root_relative = normalized_path.startswith("/") and not protocol_relative

    candidate_path: Path | None = None
    canonical_path: Path | None = None
    exists = False
    case_mismatch = False
    outside_root = False

    if (
        not windows_absolute
        and not protocol_relative
        and not file_uri
        and not home_relative
        and normalized_path
    ):
        base = root if root_relative else document.path.parent
        path_text = normalized_path.lstrip("/") if root_relative else normalized_path
        candidate_path = Path(os.path.abspath(os.path.join(base, path_text)))
        if not candidate_path.is_relative_to(root):
            outside_root = True
        else:
            match = canonicalize_case(root=root, candidate=candidate_path)
            canonical_path = match.path
            exists = match.exists
            case_mismatch = match.mismatch
            resolved_candidate = (canonical_path or candidate_path).resolve(strict=False)
            if not resolved_candidate.is_relative_to(root):
                outside_root = True

    suggested_target: str | None = None
    if candidate_path is not None and not outside_root:
        target_path = canonical_path or candidate_path
        suggested_target = _make_relative_target(
            source=document.path,
            target=target_path,
            query=parsed.query,
            fragment=parsed.fragment,
        )

    # Preserve source spelling for a slash-only edit, including percent escapes and
    # empty query/fragment delimiters. Other portability fixes share this suggestion.
    if (
        exists
        and canonical_path is not None
        and canonical_path.is_dir()
        and not outside_root
        and normalized_path.endswith("/")
        and suggested_target is not None
    ):
        corrected_path = None
        if case_mismatch or has_backslashes or root_relative:
            corrected_path = suggested_target.split("?", 1)[0].split("#", 1)[0]
        suggested_target = _trim_raw_directory_path(
            occurrence.raw_target, corrected_path=corrected_path
        )

    return LocalTargetResolution(
        occurrence=occurrence,
        parsed=parsed,
        decoded_path=decoded_path,
        has_backslashes=has_backslashes,
        windows_absolute=windows_absolute,
        root_relative=root_relative,
        protocol_relative=protocol_relative,
        file_uri=file_uri,
        home_relative=home_relative,
        outside_root=outside_root,
        candidate_path=candidate_path,
        canonical_path=canonical_path,
        exists=exists,
        case_mismatch=case_mismatch,
        suggested_target=suggested_target,
    )


def _trim_raw_directory_path(raw_target: str, *, corrected_path: str | None) -> str:
    """Remove trailing separators without rewriting Markdown escapes or URL suffixes."""

    path_parts: list[str] = []
    source_offsets: list[int] = []
    suffix_start = len(raw_target)
    for token in _RAW_DESTINATION_TOKEN.finditer(raw_target):
        # Percent-encoded delimiters belong to the path, but Markdown-escaped
        # delimiters become URL syntax when the Markdown parser decodes them.
        decoded = unescapeAll(token.group())
        if decoded in {"?", "#"}:
            suffix_start = token.start()
            break
        if corrected_path is not None:
            continue
        path_parts.append(decoded)
        source_offsets.extend([token.start()] * len(decoded))
    suffix = raw_target[suffix_start:]
    if corrected_path is not None:
        return corrected_path + suffix
    # Markdown entities can form part of a percent escape (e.g. &percnt;2F
    # or %2&#70;), so recognize URL separators after joining decoded tokens.
    trailing = re.search(r"(?:[/\\]|%2[fF]|%5[cC])+$", "".join(path_parts))
    path_end = source_offsets[trailing.start()] if trailing is not None else suffix_start
    return (raw_target[:path_end] or ".") + suffix


@dataclass(frozen=True, slots=True, kw_only=True)
class CaseMatch:
    """On-disk spelling, including partial mismatches and dangling symlinks."""

    path: Path | None = None
    exists: bool = False
    mismatch: bool = False


def canonicalize_case(
    *,
    root: Path,
    candidate: Path,
) -> CaseMatch:
    """Find the exact on-disk path spelling independent of host case sensitivity."""

    try:
        relative = candidate.relative_to(root)
    except ValueError:
        return CaseMatch()

    current = root
    mismatch = False
    for part in relative.parts:
        if not current.is_dir():
            return CaseMatch(mismatch=mismatch)
        try:
            children = list(current.iterdir())
        except OSError:
            return CaseMatch(mismatch=mismatch)

        exact = next((child for child in children if child.name == part), None)
        if exact is not None:
            current = exact
            continue

        folded = [child for child in children if child.name.casefold() == part.casefold()]
        if len(folded) != 1:
            return CaseMatch(mismatch=mismatch)
        current = folded[0]
        mismatch = True
    return CaseMatch(path=current, exists=current.exists(), mismatch=mismatch)


def _make_relative_target(
    *,
    source: Path,
    target: Path,
    query: str = "",
    fragment: str = "",
) -> str:
    """Create a POSIX, percent-encoded destination relative to a source document."""

    relative = os.path.relpath(target, start=source.parent).replace(os.sep, "/")
    encoded = quote(relative, safe="/.-_~")
    return urlunsplit(("", "", encoded, query, fragment))


def resolve_graph_document(
    *,
    root: Path,
    resolution: LocalTargetResolution,
    documents: Container[Path],
    config: OrphanConfig,
) -> Path | None:
    """Resolve local paths, extensionless routes, and directory indexes to Markdown documents."""

    if resolution.outside_root or (resolution.absolute and resolution.candidate_path is None):
        return None
    base_candidate = resolution.canonical_path or resolution.candidate_path
    if base_candidate is None:
        return None

    candidate = _document_candidate(
        root=root,
        candidate=base_candidate,
        documents=documents,
    )
    if candidate is not None:
        return candidate

    if base_candidate.is_dir():
        for index_name in config.directory_indexes:
            indexed = _document_candidate(
                root=root,
                candidate=base_candidate / index_name,
                documents=documents,
            )
            if indexed is not None:
                return indexed

    if config.extensionless_links and not base_candidate.suffix:
        for extension in config.markdown_extensions:
            extended = _document_candidate(
                root=root,
                candidate=base_candidate.with_suffix(extension),
                documents=documents,
            )
            if extended is not None:
                return extended
    return None


def _document_candidate(
    *,
    root: Path,
    candidate: Path,
    documents: Container[Path],
) -> Path | None:
    match = canonicalize_case(root=root, candidate=candidate)
    if not match.exists or match.path is None:
        return None
    resolved = match.path.resolve()
    return resolved if resolved in documents else None
