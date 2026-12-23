"""Focused built-in repository policy rules."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from mdrepo import _config, _durability, _graph, _models, _resolution


@dataclass(frozen=True, slots=True, kw_only=True)
class _RuleMetadata:
    """Catalog entry and feature setting for one built-in rule."""

    rule_id: _models.RuleId
    name: str
    description: str
    default_severity: _models.Severity
    fixable: bool
    example: str
    repair: str
    next_command: str
    blocked_by: Callable[[_config.ApplicationConfig], str | None] | None = None


def _orphan_blocker(config: _config.ApplicationConfig) -> str | None:
    return None if config.orphans.enabled else "orphans.enabled=false"


RULE_METADATA: tuple[_RuleMetadata, ...] = (
    _RuleMetadata(
        rule_id=_models.RuleId.NON_POSIX_LINK,
        name="non-posix-local-link",
        description="Local Markdown destinations must use POSIX forward slashes.",
        default_severity=_models.Severity.ERROR,
        fixable=True,
        example="[Guide](docs\\guide.md) -> [Guide](docs/guide.md)",
        repair="Use / for folders. Preserve escapes for Markdown punctuation.",
        next_command="mdrepo fix . --select MDR001 --dry-run --format text",
        blocked_by=lambda config: (
            None if config.links.require_posix else "links.require-posix=false"
        ),
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.ABSOLUTE_LINK,
        name="absolute-local-link",
        description=(
            "Use relative paths. Only existing root-relative targets can be fixed. "
            "Replace machine paths and protocol-relative URLs manually."
        ),
        default_severity=_models.Severity.ERROR,
        fixable=True,
        example="From docs/start.md, /README.md can become ../README.md.",
        repair="Use a shared copy for file: or drive paths. Give // URLs a scheme.",
        next_command="mdrepo fix . --select MDR002 --dry-run --format text",
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.REPOSITORY_ESCAPE,
        name="link-escapes-repository",
        description="A local destination must remain inside the configured repository root.",
        default_severity=_models.Severity.ERROR,
        fixable=False,
        example="In the root README, ../plan.md leaves the checkout.",
        repair="Check symlinks. Use an in-repo target or a published URL.",
        next_command="mdrepo check . --select MDR003",
        blocked_by=lambda config: (
            "links.allow-outside-root=true" if config.links.allow_outside_root else None
        ),
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.MISSING_TARGET,
        name="missing-local-target",
        description="Missing files. Off by default. Set links.check-missing-targets=true.",
        default_severity=_models.Severity.ERROR,
        fixable=False,
        example="[Guide](docs/old.md) points to a file that moved.",
        repair="Restore the file or update the link. With rumdl, use MD057.",
        next_command="mdrepo check . --select MDR004 --set links.check-missing-targets=true",
        blocked_by=lambda config: (
            None if config.links.check_missing_targets else "links.check-missing-targets=false"
        ),
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.TARGET_CASE,
        name="local-target-case",
        description="Local path spelling must match on-disk case for cross-platform builds.",
        default_severity=_models.Severity.ERROR,
        fixable=True,
        example="docs/guide.md -> docs/Guide.md if the file is named Guide.md.",
        repair="Match every directory and filename to the spelling on disk.",
        next_command="mdrepo fix . --select MDR005 --dry-run --format text",
        blocked_by=lambda config: None if config.links.check_case else "links.check-case=false",
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.NON_DURABLE_TARGET,
        name="non-durable-local-target",
        description="Local targets must not be excluded by Git or mdrepo discovery policy.",
        default_severity=_models.Severity.ERROR,
        fixable=False,
        example="build/report.md exists locally but matches an exclusion.",
        repair="Check Git and mdrepo exclusions. Link to a tracked source.",
        next_command="mdrepo check . --select MDR006",
        blocked_by=lambda config: (
            None if config.links.check_durable_targets else "links.check-durable-targets=false"
        ),
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.DIRECTORY_SLASH,
        name="directory-trailing-slash",
        description="Existing local directory destinations must omit trailing slashes.",
        default_severity=_models.Severity.ERROR,
        fixable=True,
        example="[Guide/](docs/?q=1#start) -> [Guide/](docs?q=1#start)",
        repair="Trim trailing slashes from the path. Keep the label and suffix.",
        next_command="mdrepo fix . --select MDR007 --dry-run --format text",
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.MISSING_ROOT,
        name="missing-document-root",
        description="With orphans.enabled=true, at least one configured root must be a graph node.",
        default_severity=_models.Severity.ERROR,
        fixable=False,
        example="The only configured root, docs/index.md, has moved.",
        repair="Set orphans.roots to existing Markdown pages included in discovery.",
        next_command="mdrepo graph",
        blocked_by=_orphan_blocker,
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.ORPHAN,
        name="orphan-document",
        description="With orphans.enabled=true, link each page from a reachable document.",
        default_severity=_models.Severity.ERROR,
        fixable=False,
        example="No link leads from README.md to docs/setup.md.",
        repair="Link from a reachable page or add a genuine entry point to roots.",
        next_command="mdrepo graph",
        blocked_by=_orphan_blocker,
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.EXPIRED_EXCEPTION,
        name="expired-exception",
        description="Structured exceptions should not remain active past their expiry date.",
        default_severity=_models.Severity.WARNING,
        fixable=False,
        example="An exception expiring on January 1 stops suppressing on January 2.",
        repair="Find the ID. Fix the cause or renew with a current reason.",
        next_command="mdrepo check . --show-suppressed --summary",
        blocked_by=lambda config: (
            None
            if config.exception_policy.report_expired
            else "exception-policy.report-expired=false"
        ),
    ),
    _RuleMetadata(
        rule_id=_models.RuleId.UNUSED_EXCEPTION,
        name="unused-exception",
        description="Review unused exceptions on a full check with the covered rule selected.",
        default_severity=_models.Severity.WARNING,
        fixable=False,
        example="A standalone page gained a link. Its orphan exception may be stale.",
        repair="Check the whole repo with the covered rule enabled before removal.",
        next_command="mdrepo check . --show-suppressed --summary",
        blocked_by=lambda config: (
            None
            if config.exception_policy.report_unused
            else "exception-policy.report-unused=false"
        ),
    ),
)
RULES_BY_ID: Mapping[_models.RuleId, _RuleMetadata] = {
    metadata.rule_id: metadata for metadata in RULE_METADATA
}


@dataclass(frozen=True, slots=True)
class PolicyLink:
    """One editable policy destination with its local interpretation, when applicable."""

    document: _models.Document
    occurrence: _models.LinkOccurrence
    local: _resolution.LocalTargetResolution | None


@dataclass(frozen=True, slots=True)
class RuleContext:
    """Read-only data supplied to every built-in rule."""

    root: Path
    config: _config.ApplicationConfig
    # The complete parsed repository; use this for repository-wide graph context only.
    documents: Mapping[Path, _models.Document]
    # The files selected by the current check/fix invocation; scope file diagnostics to this set.
    selected_documents: tuple[_models.Document, ...]
    # Resolved destinations belonging only to selected documents.
    policy_links: tuple[PolicyLink, ...]
    # Reachability is intentionally computed over the complete document set.
    graph: _graph.DocumentGraph | None


class _Rule(Protocol):
    """Small future-compatible seam for repository rules."""

    metadata: _RuleMetadata

    def check(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:
        """Apply the same configuration gates used by the effective rule listing."""

        if disabled_reason(config=context.config, rule_id=self.metadata.rule_id):
            return ()
        return self._evaluate(context)

    @abstractmethod
    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]: ...


class _NonPosixLocalLinkRule(_Rule):
    """MDR001 implementation."""

    metadata = RULES_BY_ID[_models.RuleId.NON_POSIX_LINK]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:
        diagnostics: list[_models.Diagnostic] = []
        for link in context.policy_links:
            if link.local is None or not link.local.has_backslashes:
                continue
            diagnostics.append(
                _link_diagnostic(
                    metadata=self.metadata,
                    link=link,
                    message="local destination uses backslashes instead of POSIX '/' separators",
                    replacement=link.local.suggested_target,
                    fix_description="normalize the local destination to a POSIX relative path",
                )
            )
        return tuple(diagnostics)


class _AbsoluteLocalLinkRule(_Rule):
    """MDR002 implementation."""

    metadata = RULES_BY_ID[_models.RuleId.ABSOLUTE_LINK]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:
        diagnostics: list[_models.Diagnostic] = []
        for link in context.policy_links:
            local = link.local
            if local is None or not local.absolute:
                continue
            if (
                local.root_relative
                and not local.windows_absolute
                and not local.protocol_relative
                and not local.file_uri
                and not local.home_relative
                and context.config.links.allow_root_relative
            ):
                continue

            if local.protocol_relative:
                message = "protocol-relative URL is neither fully qualified nor repository-relative"
            elif local.file_uri:
                message = "file:// destination is machine-local and not repository-portable"
            elif local.windows_absolute:
                message = "Windows absolute destination is machine-local and not portable"
            elif local.home_relative:
                message = "home-relative destination is machine-local and not portable"
            else:
                message = "repository-root-absolute destination should be relative to this document"
            replacement = local.suggested_target if local.root_relative and local.exists else None
            diagnostics.append(
                _link_diagnostic(
                    metadata=self.metadata,
                    link=link,
                    message=message,
                    replacement=replacement,
                    fix_description=(
                        "replace the repository-root path with a document-relative path"
                    ),
                )
            )
        return tuple(diagnostics)


class _RepositoryEscapeRule(_Rule):
    """MDR003 implementation."""

    metadata = RULES_BY_ID[_models.RuleId.REPOSITORY_ESCAPE]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:
        return tuple(
            _link_diagnostic(
                metadata=self.metadata,
                link=link,
                message="local destination resolves outside the repository root",
            )
            for link in context.policy_links
            if link.local is not None and link.local.outside_root
        )


class _MissingLocalTargetRule(_Rule):
    """MDR004 implementation, disabled by default because rumdl already covers this area."""

    metadata = RULES_BY_ID[_models.RuleId.MISSING_TARGET]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:

        diagnostics: list[_models.Diagnostic] = []
        for link in context.policy_links:
            local = link.local
            if local is None or local.candidate_path is None or local.outside_root:
                continue
            if local.absolute and not (
                local.root_relative and context.config.links.allow_root_relative
            ):
                continue
            if local.exists:
                continue
            noun = "image" if link.occurrence.kind is _models.LinkKind.IMAGE else "link"
            diagnostics.append(
                _link_diagnostic(
                    metadata=self.metadata,
                    link=link,
                    message=f"local {noun} target does not exist: {local.decoded_path}",
                )
            )
        return tuple(diagnostics)


class _LocalTargetCaseRule(_Rule):
    """MDR005 implementation."""

    metadata = RULES_BY_ID[_models.RuleId.TARGET_CASE]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:

        diagnostics: list[_models.Diagnostic] = []
        for link in context.policy_links:
            local = link.local
            if local is None or not local.case_mismatch or local.canonical_path is None:
                continue
            canonical = local.canonical_path.relative_to(context.root).as_posix()
            diagnostics.append(
                _link_diagnostic(
                    metadata=self.metadata,
                    link=link,
                    message=f"local target case differs from the filesystem: {canonical}",
                    replacement=local.suggested_target,
                    fix_description="rewrite the destination with exact on-disk path case",
                )
            )
        return tuple(diagnostics)


class _NonDurableLocalTargetRule(_Rule):
    """MDR006 implementation."""

    metadata = RULES_BY_ID[_models.RuleId.NON_DURABLE_TARGET]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:

        policy = _durability.TargetDurabilityPolicy.from_repository(
            root=context.root,
            exclude_patterns=context.config.exclude,
        )
        diagnostics: list[_models.Diagnostic] = []
        for link in context.policy_links:
            local = link.local
            if (
                local is None
                or not local.exists
                or local.outside_root
                or local.canonical_path is None
            ):
                continue
            durability = policy.classify(local.canonical_path)
            if not durability.excluded:
                continue

            reasons: list[str] = []
            if durability.gitignored:
                reasons.append("Git ignore policy")
            if durability.mdrepo_excluded:
                reasons.append("mdrepo exclude policy")
            diagnostics.append(
                _link_diagnostic(
                    metadata=self.metadata,
                    link=link,
                    message=(
                        "local target is not durable because it is excluded by "
                        f"{' and '.join(reasons)}"
                    ),
                )
            )
        return tuple(diagnostics)


class _DirectoryTrailingSlashRule(_Rule):
    """MDR007 implementation."""

    metadata = RULES_BY_ID[_models.RuleId.DIRECTORY_SLASH]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:
        return tuple(
            _link_diagnostic(
                metadata=self.metadata,
                link=link,
                message="local directory destination has a trailing slash",
                replacement=link.local.suggested_target,
                fix_description="remove the local directory destination's trailing slash",
            )
            for link in context.policy_links
            if link.local is not None and link.local.directory_trailing_slash
        )


class _MissingGraphRootRule(_Rule):
    """MDR100 implementation."""

    metadata = RULES_BY_ID[_models.RuleId.MISSING_ROOT]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:
        if context.graph is None or context.graph.roots:
            return ()
        roots = ", ".join(context.config.orphans.roots) or "(none)"
        return (
            _models.Diagnostic(
                rule_id=self.metadata.rule_id,
                message="orphan checking is enabled, but no configured documentation root exists",
                severity=self.metadata.default_severity,
                hint=(
                    "Reachability requires an eligible entry document. Check orphans.roots "
                    f"and exclusions. Configured roots: {roots}"
                ),
            ),
        )


class _OrphanDocumentRule(_Rule):
    """MDR101 implementation."""

    metadata = RULES_BY_ID[_models.RuleId.ORPHAN]

    def _evaluate(self, context: RuleContext) -> tuple[_models.Diagnostic, ...]:
        if context.graph is None or not context.graph.roots:
            return ()

        diagnostics: list[_models.Diagnostic] = []
        for document in sorted(
            context.selected_documents,
            key=lambda item: item.relative_path.as_posix(),
        ):
            if document.path not in context.graph.eligible:
                continue
            if document.path in context.graph.reachable:
                continue
            diagnostics.append(
                _models.Diagnostic(
                    rule_id=self.metadata.rule_id,
                    message="Markdown document is unreachable from every configured graph root",
                    severity=self.metadata.default_severity,
                    path=document.relative_path,
                    line=1,
                    column=1,
                    hint="Link the document into the graph or add a narrow structured exception.",
                )
            )
        return tuple(diagnostics)


BUILTIN_RULES: tuple[_Rule, ...] = (
    _NonPosixLocalLinkRule(),
    _AbsoluteLocalLinkRule(),
    _RepositoryEscapeRule(),
    _MissingLocalTargetRule(),
    _LocalTargetCaseRule(),
    _NonDurableLocalTargetRule(),
    _DirectoryTrailingSlashRule(),
    _MissingGraphRootRule(),
    _OrphanDocumentRule(),
)


def selection_reason(*, config: _config.ApplicationConfig, rule_id: _models.RuleId) -> str | None:
    """Explain selection separately because unused exceptions depend on selection alone."""

    if rule_id in config.rules.ignore:
        return "listed in rules.ignore"
    if config.rules.select and rule_id not in config.rules.select:
        return "absent from rules.select"
    return None


def disabled_reason(*, config: _config.ApplicationConfig, rule_id: _models.RuleId) -> str | None:
    """Return the first policy setting blocking a rule, independent of repository contents."""

    excluded = selection_reason(config=config, rule_id=rule_id)
    if excluded:
        return excluded
    blocker = RULES_BY_ID[rule_id].blocked_by
    return blocker(config) if blocker is not None else None


def configured_severity(
    *, config: _config.ApplicationConfig, rule_id: _models.RuleId
) -> _models.Severity:
    """Apply rule overrides after exception-policy severity and built-in defaults."""

    severity = RULES_BY_ID[rule_id].default_severity
    if rule_id is _models.RuleId.EXPIRED_EXCEPTION:
        severity = config.exception_policy.expired_severity
    elif rule_id is _models.RuleId.UNUSED_EXCEPTION:
        severity = config.exception_policy.unused_severity
    return config.rules.severity.get(rule_id, severity)


def _manual_hint(metadata: _RuleMetadata, link: PolicyLink) -> str:
    """Explain why this destination needs a decision from the author."""

    if not metadata.fixable:
        return metadata.repair
    local = link.local
    if local is not None:
        if local.protocol_relative:
            return "Choose an explicit URL scheme. The intended scheme cannot be inferred."
        if local.file_uri or local.windows_absolute or local.home_relative:
            return "Cannot infer a portable destination from this path. Link to a shared copy."
        if local.outside_root:
            return "The target resolves outside the repository. Choose a shared destination."
        if local.root_relative and not local.exists:
            return "The root-relative target does not exist. Verify its path before rewriting it."
    if not link.occurrence.can_edit:
        return "Cannot verify the exact source span. Edit the Markdown destination manually."
    return "No distinct safe replacement was found. Check the destination manually."


def _link_diagnostic(
    *,
    metadata: _RuleMetadata,
    link: PolicyLink,
    message: str,
    replacement: str | None = None,
    fix_description: str = "",
) -> _models.Diagnostic:
    fix: _models.Fix | None = None
    span = link.occurrence.span
    if replacement is not None and span is not None and replacement != link.occurrence.raw_target:
        fix = _models.Fix(
            path=link.document.path,
            span=span,
            expected=link.occurrence.raw_target,
            replacement=replacement,
            description=fix_description,
        )
    return _models.Diagnostic(
        rule_id=metadata.rule_id,
        message=message,
        severity=metadata.default_severity,
        path=link.document.relative_path,
        line=link.occurrence.line,
        column=link.occurrence.column,
        target=link.occurrence.target,
        hint=_manual_hint(metadata, link) if fix is None else None,
        fix=fix,
    )
