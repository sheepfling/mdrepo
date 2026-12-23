"""Diagnostic rendering safety coverage."""

from io import StringIO
from pathlib import Path

from mdrepo import _models, _reporting


def test_text_output_escapes_control_characters() -> None:
    stream = StringIO()
    _reporting.write_diagnostics(
        diagnostics=(
            _models.Diagnostic(
                rule_id=_models.RuleId.NON_POSIX_LINK,
                message="bad\nmessage",
                severity=_models.Severity.ERROR,
                path=Path("docs/line\nbreak.md"),
                line=1,
                column=1,
                hint="use\tportable paths",
            ),
        ),
        output_format=_models.OutputFormat.TEXT,
        stream=stream,
    )

    assert stream.getvalue() == (
        r"docs/line\n"
        r"break.md:1:1: error MDR001 bad\n"
        "message" + "\n"
        r"  hint: use\t"
        "portable paths" + "\n"
    )


def test_only_changed_diagnostics_are_reconstructed() -> None:
    class Finding(_models.Diagnostic):
        pass

    finding = Finding(
        rule_id=_models.RuleId.MISSING_TARGET,
        severity=_models.Severity.ERROR,
        message="missing file",
        path=Path("docs/index.md"),
    )
    assert finding.with_severity(finding.severity) is finding

    warning: Finding = finding.with_severity(_models.Severity.WARNING)
    assert type(warning) is Finding
    assert warning.severity is _models.Severity.WARNING
    assert warning.path is finding.path
    assert finding.severity is _models.Severity.ERROR

    suppressed: Finding = warning.suppressed("known")
    assert type(suppressed) is Finding
    assert suppressed.suppressed("known") is suppressed
    assert suppressed.suppressed_by == "known"
    assert warning.suppressed_by is None
