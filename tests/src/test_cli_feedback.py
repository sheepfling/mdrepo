"""Explain silent checks and manual repairs without changing the diagnostic stream."""

import json

import pytest

from tests.constants import TOOL_EXCEPTIONS_TABLE, TOOL_RULES_TABLE, TOOL_TABLE
from tests.support import RepositoryBuilder


@pytest.mark.parametrize(("option", "value"), [("select", "MDR004"), ("ignore", "MDR002")])
def test_empty_cli_filters_preserve_configured_fix_scope(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    option: str,
    value: str,
) -> None:
    repository.configure(f'{TOOL_RULES_TABLE}\n{option} = ["{value}"]\n')
    page = repository.markdown("README.md", "[Root](/README.md)\n")
    before = page.read_bytes()
    assert repository.run(monkeypatch, "fix", ".", f"--{option}", " , ") == 0
    assert page.read_bytes() == before


def test_preview_explains_failure_without_a_diff(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = repository.markdown("page.md", "[File](file:///tmp/report.md)\n")
    before = path.read_bytes()
    assert repository.run(monkeypatch, "fix", ".", "--dry-run") == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "0 automatic edits" in err
    assert "1 finding for manual review" in err
    assert "page.md:1:8: error MDR002" in err
    assert "shared" in err
    assert "mdrepo rules MDR002" in err
    assert "exit 1 because a finding meets --fail-on error" in err
    assert path.read_bytes() == before


def test_preview_counts_shared_edit_once_and_reports_manual_findings_separately(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.markdown("Docs/Guide/index.md", "# Guide\n")
    path = repository.markdown("README.md", "[Guide](docs\\guide/)\n")
    repository.markdown("other.md", "[Outside](../outside.md)\n")
    before = path.read_bytes()
    assert repository.run(monkeypatch, "fix", ".", "--dry-run", "--summary") == 1
    out, err = capsys.readouterr()
    assert out.startswith("--- a/README.md")
    assert "+[Guide](Docs/Guide)" in out
    assert "MDR003" not in out
    assert "1 automatic edit in 1 file" in err and "1 finding for manual review" in err
    assert err.count("other.md:1:11: error MDR003") == 1
    assert "4 error(s)" in err
    assert "MDR001=1, MDR003=1, MDR005=1, MDR007=1" in err
    assert "README.md:" not in err
    assert path.read_bytes() == before
    assert repository.run(monkeypatch, "fix", ".") == 1
    out, err = capsys.readouterr()
    assert "other.md:1:11: error MDR003" in out
    assert "applied 1 edit in 1 file" in err
    assert repository.read_text("README.md") == "[Guide](Docs/Guide)\n"


def test_suppressed_findings_are_never_counted_as_manual_repairs(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.markdown("README.md", "[Root](/README.md)\n")
    repository.configure(f"""
{TOOL_TABLE}
{TOOL_EXCEPTIONS_TABLE}
id = "site-route"
rule = "MDR002"
reason = "Published route"
""")
    assert repository.run(monkeypatch, "fix", ".", "--dry-run", "--summary") == 0
    out, err = capsys.readouterr()
    assert out == ""
    assert "1 suppressed" in err
    assert "MDR002" not in err and "1 finding for manual review" not in err


def test_manual_review_respects_threshold(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.markdown("README.md", "[Local](~/guide.md)\n")
    args = ("fix", ".", "--dry-run", "--set", 'rules.severity.MDR002="warning"')
    assert repository.run(monkeypatch, *args) == 0
    err = capsys.readouterr().err
    assert "warning MDR002" in err and "exit 1" not in err
    assert repository.run(monkeypatch, *args, "--fail-on", "warning") == 1
    assert "exit 1 because a finding meets --fail-on warning" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["check", "fix"])
@pytest.mark.parametrize("output_format", ["text", "json", "github"])
def test_selected_but_disabled_rule_is_explained_only_on_stderr(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    output_format: str,
) -> None:
    repository.markdown("README.md", "[Missing](gone.md)\n")
    args = (command, ".", "--select", "mdr004,MDR004", "--format", output_format)
    assert repository.run(monkeypatch, *args, "--summary") == 0
    out, err = capsys.readouterr()
    assert out.strip() == ("[]" if output_format == "json" else "")
    assert err.count("skipped MDR004") == 1
    assert "links.check-missing-targets=false" in err
    assert "0 error(s)" in err
    assert repository.run(monkeypatch, *args, "--set", "links.check-missing-targets=true") == 1
    out, err = capsys.readouterr()
    assert "MDR004" in out and "skipped" not in err


def test_disabled_notes_follow_resolved_selection_and_ignore_precedence(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.markdown("README.md", "# Home\n")
    assert repository.run(monkeypatch, "check", ".") == 0
    assert capsys.readouterr().err == ""
    assert repository.run(monkeypatch, "fix", ".", "--dry-run", "--select", "MDR004") == 0
    out, err = capsys.readouterr()
    assert not out and "skipped MDR004" in err
    repository.configure(f'{TOOL_TABLE}\n[tool.mdrepo.rules]\nselect = ["MDR004", "MDR005"]')
    assert repository.run(monkeypatch, "check", ".", "--ignore", "MDR004") == 0
    err = capsys.readouterr().err
    assert "skipped MDR004" in err and "rules.ignore" in err
    assert "links.check-missing-targets" not in err and "MDR005" not in err


@pytest.mark.parametrize("args", [("check",), ("fix", "--dry-run"), ("fix",)])
def test_missing_graph_roots_explain_unavailable_reachability_once(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    args: tuple[str, ...],
) -> None:
    repository.markdown("alone.md", "# Alone\n")
    flags = ("--set", "orphans.enabled=true")
    assert repository.run(monkeypatch, *args, *flags, "--select", "MDR101") == 0
    out, err = capsys.readouterr()
    assert out == ""
    assert err.count("skipped MDR101") == 1
    assert "orphans.roots" in err
    assert repository.run(monkeypatch, *args, *flags, "--ignore", "MDR100") == 0
    assert capsys.readouterr().err.count("skipped MDR101") == 1
    assert repository.run(monkeypatch, *args, *flags) == 1
    out, err = capsys.readouterr()
    assert "error MDR100" in out + err
    assert "Configured roots: README.md, docs/index.md" in out + err
    assert "skipped MDR101" not in err
    repository.markdown("README.md", "# Root\n")
    assert repository.run(monkeypatch, *args, *flags, "--select", "MDR101") == 1
    out, err = capsys.readouterr()
    assert "error MDR101" in out + err
    assert "skipped" not in err


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("file:///tmp/report.md", "shared"),
        ("C:/tmp/report.md", "shared"),
        ("~/report.md", "shared"),
        ("//example.org/help", "scheme"),
        ("/missing.md", "does not exist"),
        ("/../outside.md", "outside"),
    ],
)
def test_conditional_fix_explains_each_unavailable_edit(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    target: str,
    reason: str,
) -> None:
    repository.markdown("README.md", f"[Link]({target})\n")
    assert repository.run(monkeypatch, "check", ".", "--select", "MDR002", "--format", "json") == 1
    (finding,) = json.loads(capsys.readouterr().out)
    assert finding["fix"] is None
    assert reason in finding["hint"]


def test_fix_requires_verified_source_location(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The parsed multiline quote drops the line prefixes, so no exact span is available.
    path = repository.markdown("README.md", "> See this page\n> [Page](/README.md)\n")
    before = path.read_bytes()
    assert repository.run(monkeypatch, "fix", ".") == 1
    out, _ = capsys.readouterr()
    assert "MDR002" in out and "exact source" in out
    assert path.read_bytes() == before
