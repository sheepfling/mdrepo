"""Structured exception matching and exception-health diagnostics."""

from __future__ import annotations

import fnmatch
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from gitignore_walk import matches_gitignore, parse_gitignore

from mdrepo import _config, _models, _rules


@dataclass(frozen=True, slots=True, kw_only=True)
class _ExceptionResult:
    """Visible, suppressed, and exception-health findings."""

    visible: tuple[_models.Diagnostic, ...]
    suppressed: tuple[_models.Diagnostic, ...]
    health: tuple[_models.Diagnostic, ...]


def apply_exceptions(
    *,
    diagnostics: Iterable[_models.Diagnostic],
    config: _config.ApplicationConfig,
    today: date | None = None,
    report_unused: bool = True,
) -> _ExceptionResult:
    """Suppress matching diagnostics and report expired or stale exception records."""

    current_date = today or date.today()
    active: list[_config.ExceptionConfig] = []
    health: list[_models.Diagnostic] = []
    expired = _models.RuleId.EXPIRED_EXCEPTION
    unused = _models.RuleId.UNUSED_EXCEPTION
    report_expired = _rules.disabled_reason(config=config, rule_id=expired) is None
    for exception in config.exceptions:
        if exception.expires is None or exception.expires >= current_date:
            active.append(exception)
        elif report_expired:
            health.append(
                _models.Diagnostic(
                    rule_id=expired,
                    message=f"exception {exception.id!r} expired on {exception.expires}",
                    severity=_rules.configured_severity(config=config, rule_id=expired),
                    target=exception.id,
                    hint=f"Remove or renew it deliberately. Recorded reason: {exception.reason}",
                )
            )

    used: set[str] = set()
    visible: list[_models.Diagnostic] = []
    suppressed: list[_models.Diagnostic] = []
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

    if report_unused and _rules.disabled_reason(config=config, rule_id=unused) is None:
        for exception in active:
            if exception.id in used:
                continue
            if _rules.selection_reason(config=config, rule_id=exception.rule) is not None:
                continue
            health.append(
                _models.Diagnostic(
                    rule_id=unused,
                    message=f"exception {exception.id!r} did not suppress any finding",
                    severity=_rules.configured_severity(config=config, rule_id=unused),
                    target=exception.id,
                    hint=f"Remove the stale exception. Recorded reason: {exception.reason}",
                )
            )

    return _ExceptionResult(
        visible=tuple(visible),
        suppressed=tuple(suppressed),
        health=tuple(health),
    )


def _matches(*, exception: _config.ExceptionConfig, diagnostic: _models.Diagnostic) -> bool:
    if exception.rule != diagnostic.rule_id:
        return False

    path_value = diagnostic.path.as_posix() if diagnostic.path is not None else "<project>"
    path_spec = parse_gitignore([exception.path], source=f"exception {exception.id!r}")
    if not matches_gitignore(path_spec, path_value, is_directory=False):
        return False

    if exception.target is not None:
        if diagnostic.target is None:
            return False
        if not fnmatch.fnmatchcase(diagnostic.target, exception.target):
            return False
    return True
