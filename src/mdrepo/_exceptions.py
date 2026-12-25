"""Structured exception matching and exception-health diagnostics."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from fnmatch import fnmatchcase

from ignore_walk.git import matches_gitignore, parse_gitignore

from mdrepo._config import ApplicationConfig, ExceptionConfig
from mdrepo._models import Diagnostic, RuleId
from mdrepo._rules import configured_severity, disabled_reason, selection_reason


@dataclass(frozen=True, slots=True, kw_only=True)
class _ExceptionResult:
    """Visible, suppressed, and exception-health findings."""

    visible: tuple[Diagnostic, ...]
    suppressed: tuple[Diagnostic, ...]
    health: tuple[Diagnostic, ...]


def apply_exceptions(
    *,
    diagnostics: Iterable[Diagnostic],
    config: ApplicationConfig,
    today: date | None = None,
    report_unused: bool = True,
) -> _ExceptionResult:
    """Suppress matching diagnostics and report expired or stale exception records."""

    current_date = today or date.today()
    active: list[ExceptionConfig] = []
    health: list[Diagnostic] = []
    expired = RuleId.EXPIRED_EXCEPTION
    unused = RuleId.UNUSED_EXCEPTION
    report_expired = disabled_reason(config=config, rule_id=expired) is None
    for exception in config.exceptions:
        if exception.expires is None or exception.expires >= current_date:
            active.append(exception)
        elif report_expired:
            health.append(
                Diagnostic(
                    rule_id=expired,
                    message=f"exception {exception.id!r} expired on {exception.expires}",
                    severity=configured_severity(config=config, rule_id=expired),
                    target=exception.id,
                    hint=f"Remove or renew it deliberately. Recorded reason: {exception.reason}",
                )
            )

    used: set[str] = set()
    visible: list[Diagnostic] = []
    suppressed: list[Diagnostic] = []
    for diagnostic in diagnostics:
        matched = next(
            (
                exception
                for exception in active
                if _matches(exception=exception, diagnostic=diagnostic)
            ),
            None,
        )
        if matched is None:
            visible.append(diagnostic)
            continue
        used.add(matched.id)
        suppressed.append(diagnostic.suppressed(matched.id))

    if report_unused and disabled_reason(config=config, rule_id=unused) is None:
        for exception in active:
            if exception.id in used:
                continue
            if selection_reason(config=config, rule_id=exception.rule) is not None:
                continue
            health.append(
                Diagnostic(
                    rule_id=unused,
                    message=f"exception {exception.id!r} did not suppress any finding",
                    severity=configured_severity(config=config, rule_id=unused),
                    target=exception.id,
                    hint=f"Remove the stale exception. Recorded reason: {exception.reason}",
                )
            )

    return _ExceptionResult(
        visible=tuple(visible),
        suppressed=tuple(suppressed),
        health=tuple(health),
    )


def _matches(*, exception: ExceptionConfig, diagnostic: Diagnostic) -> bool:
    if exception.rule != diagnostic.rule_id:
        return False

    path_value = diagnostic.path.as_posix() if diagnostic.path is not None else "<project>"
    path_spec = parse_gitignore([exception.path], source=f"exception {exception.id!r}")
    if not matches_gitignore(path_spec, path_value, is_directory=False):
        return False

    if exception.target is not None:
        if diagnostic.target is None:
            return False
        if not fnmatchcase(diagnostic.target, exception.target):
            return False
    return True
