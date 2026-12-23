"""Safe fix application and line-ending preservation."""

from pathlib import Path

import pytest

from mdrepo import _fixes, _models


def test_crlf_is_preserved_by_fix(tmp_path: Path) -> None:
    path = tmp_path / "README.md"
    original = "# Demo\r\n\r\n[Guide](docs\\guide.md)\r\n"
    path.write_bytes(original.encode())
    start = original.index("docs\\guide.md")
    fix = _models.Fix(
        path=path,
        span=_models.TextSpan(start=start, end=start + len("docs\\guide.md"), line=3, column=9),
        expected="docs\\guide.md",
        replacement="docs/guide.md",
        description="normalize separators",
    )

    result = _fixes.apply_fixes(
        fixes=(fix,),
        root=tmp_path,
        encoding="utf-8",
        dry_run=False,
    )

    assert result.applied_count == 1
    assert path.read_bytes() == original.replace("docs\\guide.md", "docs/guide.md").encode()
    assert b"\r\n" in path.read_bytes()


def test_stale_source_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "README.md"
    path.write_text("changed", encoding="utf-8")
    fix = _models.Fix(
        path=path,
        span=_models.TextSpan(start=0, end=4, line=1, column=1),
        expected="old!",
        replacement="new!",
        description="test",
    )

    with pytest.raises(_fixes.FixError, match="source changed after analysis"):
        _fixes.apply_fixes(
            fixes=(fix,),
            root=tmp_path,
            encoding="utf-8",
            dry_run=False,
        )


def test_suppressed_diagnostics_cannot_supply_edits(tmp_path: Path) -> None:
    fix = _models.Fix(
        path=tmp_path / "README.md",
        span=_models.TextSpan(start=0, end=5, line=1, column=1),
        expected="docs/",
        replacement="docs",
        description="trim trailing slash",
    )
    with pytest.raises(ValueError, match="suppressed diagnostic"):
        _models.Diagnostic(
            rule_id=_models.RuleId.DIRECTORY_SLASH,
            message="directory link",
            severity=_models.Severity.ERROR,
            fix=fix,
            suppressed_by="approved",
        )


def test_collect_fixes_deduplicates_identical_spans_and_rejects_conflicts(
    tmp_path: Path,
) -> None:
    path = tmp_path / "README.md"
    span = _models.TextSpan(start=0, end=4, line=1, column=1)
    fix = _models.Fix(
        path=path,
        span=span,
        expected="old!",
        replacement="new!",
        description="replace",
    )
    diagnostic = _models.Diagnostic(
        rule_id=_models.RuleId.NON_POSIX_LINK,
        message="one",
        severity=_models.Severity.ERROR,
        fix=fix,
    )
    duplicate = _models.Diagnostic(
        rule_id=_models.RuleId.TARGET_CASE,
        message="two",
        severity=_models.Severity.ERROR,
        fix=fix,
    )

    assert _fixes.collect_fixes((diagnostic, duplicate)) == [fix]

    conflicting = _models.Fix(
        path=path,
        span=span,
        expected="old!",
        replacement="other",
        description="conflict",
    )
    with pytest.raises(_fixes.FixError, match="conflicting fixes"):
        _fixes.collect_fixes(
            (
                diagnostic,
                _models.Diagnostic(
                    rule_id=_models.RuleId.ABSOLUTE_LINK,
                    message="conflict",
                    severity=_models.Severity.ERROR,
                    fix=conflicting,
                ),
            )
        )


def test_collect_fixes_rejects_overlapping_spans(tmp_path: Path) -> None:
    path = tmp_path / "README.md"
    first = _models.Fix(
        path=path,
        span=_models.TextSpan(start=0, end=5, line=1, column=1),
        expected="first",
        replacement="one",
        description="first",
    )
    second = _models.Fix(
        path=path,
        span=_models.TextSpan(start=4, end=8, line=1, column=5),
        expected="second",
        replacement="two",
        description="second",
    )

    with pytest.raises(_fixes.FixError, match="overlapping fixes"):
        _fixes.collect_fixes(
            (
                _models.Diagnostic(
                    rule_id=_models.RuleId.NON_POSIX_LINK,
                    message="first",
                    severity=_models.Severity.ERROR,
                    fix=first,
                ),
                _models.Diagnostic(
                    rule_id=_models.RuleId.ABSOLUTE_LINK,
                    message="second",
                    severity=_models.Severity.ERROR,
                    fix=second,
                ),
            )
        )


def test_dry_run_returns_diff_without_writing(tmp_path: Path) -> None:
    path = tmp_path / "README.md"
    path.write_text("[Guide](docs\\guide.md)\n", encoding="utf-8")
    fix = _models.Fix(
        path=path,
        span=_models.TextSpan(start=8, end=21, line=1, column=9),
        expected="docs\\guide.md",
        replacement="docs/guide.md",
        description="normalize separators",
    )

    result = _fixes.apply_fixes(fixes=(fix,), root=tmp_path, encoding="utf-8", dry_run=True)

    assert result.applied_count == 1
    assert list(result.diffs) == [path]
    assert "docs\\guide.md" in result.diffs[path]
    assert "docs/guide.md" in result.diffs[path]
    assert path.read_text(encoding="utf-8") == "[Guide](docs\\guide.md)\n"
