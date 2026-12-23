"""Diagnostic rendering safety coverage."""

from io import StringIO
from pathlib import Path

from mdrepo._models import Diagnostic, OutputFormat, RuleId, Severity
from mdrepo._reporting import write_diagnostics


def test_text_output_escapes_control_characters() -> None:
    stream = StringIO()
    write_diagnostics(
        diagnostics=(
            Diagnostic(
                rule_id=RuleId.NON_POSIX_LINK,
                message="bad\nmessage",
                severity=Severity.ERROR,
                path=Path("docs/line\nbreak.md"),
                line=1,
                column=1,
                hint="use\tportable paths",
            ),
        ),
        output_format=OutputFormat.TEXT,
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
    class Finding(Diagnostic):
        pass

    finding = Finding(
        rule_id=RuleId.MISSING_TARGET,
        severity=Severity.ERROR,
        message="missing file",
        path=Path("docs/index.md"),
    )
    assert finding.with_severity(finding.severity) is finding

    warning: Finding = finding.with_severity(Severity.WARNING)
    assert type(warning) is Finding
    assert warning.severity is Severity.WARNING
    assert warning.path is finding.path
    assert finding.severity is Severity.ERROR

    suppressed: Finding = warning.suppressed("known")
    assert type(suppressed) is Finding
    assert suppressed.suppressed("known") is suppressed
    assert suppressed.suppressed_by == "known"
    assert warning.suppressed_by is None
