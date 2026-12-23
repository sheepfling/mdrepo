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
