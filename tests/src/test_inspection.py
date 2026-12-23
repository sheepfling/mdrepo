"""Onboarding, file scope, graph explanations and diagnostic summaries."""

import json

import pytest

from mdrepo import _cli
from tests.constants import TOOL_EXCEPTIONS_TABLE, TOOL_ORPHANS_TABLE, TOOL_TABLE
from tests.support import RepositoryBuilder


def test_doctor_discovers_only_and_honors_configuration_order(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = repository.configure(f'{TOOL_TABLE}\nfail-on = "info"')
    sidecar = repository.write_text("mdrepo.toml", 'fail-on = "warning"')
    overlay = repository.write_text("extra.toml", '[orphans]\nenabled=true\nroots=["readme.md"]')
    repository.markdown("README.md", "# Root")
    invalid = repository.write_bytes("docs/invalid.md", b"\xff")
    args = ("--config", str(overlay), "--set", "links.check-missing-targets=true")
    assert repository.run(monkeypatch, "doctor", "docs", *args, "--format", "json") == 0
    out, err = capsys.readouterr()
    assert not err
    data = json.loads(out)
    assert data["root"] == str(repository.root.resolve())
    assert data["sources"] == [str(project), str(sidecar), str(overlay)]
    assert data["fail_on"] == "warning"
    assert data["path"] == "docs"
    assert data["selected_documents"] == 1
    assert data["project_documents"] == data["eligible_documents"] == 2
    assert data["graph_roots"] == {"readme.md": None}
    assert data["disabled_rules"] == {}
    assert invalid.read_bytes() == b"\xff"
    assert repository.run(monkeypatch, "check", ".", *args) == 2
    assert "unable to read Markdown" in capsys.readouterr().err


def test_doctor_without_config_never_initializes_or_runs_policy(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.path("pyproject.toml").unlink()
    before = set(repository.root.iterdir())
    assert repository.run(monkeypatch, "doctor", "--root", ".") == 0
    out, err = capsys.readouterr()
    assert not err
    assert "no files loaded" in out
    assert "No documents selected" in out
    assert "No eligible graph root" in out
    assert "disabled (links.check-missing-targets=false)" in out
    assert "disabled (orphans.enabled=false)" in out
    assert set(repository.root.iterdir()) == before


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("private/draft.md", ".gitignore:2 (private/)"),
        ("build/report.md", "matches mdrepo exclude"),
        ("docs/index.txt", "does not match mdrepo include"),
    ],
)
def test_exclusion_reason_matches_doctor_check_and_graph(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    reason: str,
) -> None:
    repository.write_text(".gitignore", "# drafts\nprivate/\n")
    repository.markdown(name, "# Excluded")
    repository.configure(f'{TOOL_ORPHANS_TABLE}\nenabled = true\nroots = ["{name}"]')
    assert repository.run(monkeypatch, "doctor", name) == 0
    out, err = capsys.readouterr()
    assert not err and "Excluded from discovery" in out
    assert reason in out and "No eligible graph root" in out
    assert "Reachability (MDR101): enabled" in out
    for args in (("check", name), ("graph", "--explain", name)):
        assert repository.run(monkeypatch, *args) == 2
        out, err = capsys.readouterr()
        assert not out and reason in err


def test_ignored_file_can_be_checked_without_becoming_a_graph_node(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.write_text(".gitignore", "ignored.md\n")
    repository.markdown("ignored.md", "[Bad](file:///report.md)")
    repository.markdown("README.md", "# Home")
    args = ("--set", "respect-gitignore=false")
    assert repository.run(monkeypatch, "doctor", "ignored.md", *args) == 0
    out = capsys.readouterr().out
    assert "1 selected, 2 discovered" in out
    assert "Selected but excluded from graph: Git-ignored" in out
    assert "Graph: 1 eligible" in out
    assert repository.run(monkeypatch, "check", "ignored.md", *args) == 1
    assert "MDR002" in capsys.readouterr().out
    assert repository.run(monkeypatch, "graph", "--explain", "ignored.md", *args) == 2
    assert "Git-ignored" in capsys.readouterr().err


def test_graph_explains_one_shortest_route_and_all_incoming_documents(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.markdown("README.md", "[Z](z.md) [A][a]\n\n[a]: docs/\n")
    repository.markdown("docs/index.md", "[End](../end) [Back](../README.md)")
    repository.markdown("z.md", "[End](end.md) [End](end.md)")
    repository.markdown("end.md", "[Start](README.md)")
    repository.markdown("alone.md", "![No edge](end.md)\n\n[unused]: end.md")
    flags = ("--set", 'orphans.roots=["README.md"]')
    args = ("graph", "--explain", "end.md")
    assert repository.run(monkeypatch, *args, *flags, "--graph-format", "json") == 0
    out, err = capsys.readouterr()
    assert not err
    assert json.loads(out) == {
        "path": "end.md",
        "roots": ["README.md"],
        "status": "reachable",
        "route": ["README.md", "docs/index.md", "end.md"],
        "incoming": ["docs/index.md", "z.md"],
    }
    assert repository.run(monkeypatch, *args, *flags) == 0
    assert "Shortest route: README.md -> docs/index.md -> end.md" in capsys.readouterr().out

    # The shorter route from the second configured root wins, even with cycles.
    assert repository.run(monkeypatch, *args, "--set", 'orphans.roots=["README.md","z.md"]') == 0
    assert "Shortest route: z.md -> end.md" in capsys.readouterr().out
    assert repository.run(monkeypatch, "graph", "--explain", "README.md") == 0
    assert "Shortest route: README.md\n" in capsys.readouterr().out


def test_explanation_distinguishes_unknown_isolation_and_disconnected_cycle(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.markdown("one.md", "[Two](two.md)")
    repository.markdown("two.md", "[One](one.md)")
    repository.markdown("alone.md", "# Alone")
    args = ("graph", "--explain", "one.md")
    assert repository.run(monkeypatch, *args, "--graph-format", "json") == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "unknown" and result["route"] == result["roots"] == []
    assert repository.run(monkeypatch, *args) == 0
    assert "mdrepo doctor" in capsys.readouterr().out
    assert repository.run(monkeypatch, "graph") == 0
    out = capsys.readouterr().out
    assert "Reachability unknown" in out and "unreachable:" not in out
    repository.markdown("README.md", "# Home")
    assert repository.run(monkeypatch, *args) == 0
    out = capsys.readouterr().out
    assert "one.md: unreachable" in out and "Incoming links from: two.md" in out
    assert "Only unreachable pages link here" in out
    assert repository.run(monkeypatch, "graph", "--explain", "alone.md") == 0
    out = capsys.readouterr().out
    assert "Incoming links from: (none)" in out and "Add a link" in out


@pytest.mark.parametrize(
    ("args", "reason"),
    [
        (("graph", "--explain", ".", "--graph-format", "dot"), "text or json"),
        (("graph", "--explain", "."), "document file"),
        (("graph", "--explain", "missing.md"), "does not exist"),
        (("doctor", "--root", ".", ".."), "outside the project root"),
        (("doctor", "--set", "bogus=true"), "invalid mdrepo configuration"),
    ],
)
def test_invalid_inspection_reports_errors(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    args: tuple[str, ...],
    reason: str,
) -> None:
    assert repository.run(monkeypatch, *args) == 2
    out, err = capsys.readouterr()
    assert not out and reason in err


def test_summary_counts_visible_findings_and_scope_even_when_suppressed_are_shown(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.configure(f"""
{TOOL_TABLE}
{TOOL_EXCEPTIONS_TABLE}
id = "machine"
rule = "MDR002"
reason = "Local route"
""")
    repository.markdown("README.md", "[Machine](file:///tmp/guide.md)\n[Escape](../no.md)")
    repository.markdown("other.md", "[Escape](../other.md)")
    args = ("--summary", "--format", "json")
    assert repository.run(monkeypatch, "check", "README.md", "--show-suppressed", *args) == 1
    out, err = capsys.readouterr()
    assert len(json.loads(out)) == 2
    assert "1 of 2 documents selected" in err and "1 suppressed" in err
    assert "MDR003=1" in err and "MDR002" not in err
    repository.path("empty").mkdir()
    assert repository.run(monkeypatch, "check", "empty", *args) == 0
    out, err = capsys.readouterr()
    assert json.loads(out) == []
    assert "0 of 2 documents selected" in err and "mdrepo doctor" in err
    assert "findings by rule" not in err


def test_nested_commands_keep_the_explicit_file_and_directory_in_scope(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    outer = repository.markdown("README.md", "[Docs](/docs/README.md)\n")
    inner = repository.markdown("docs/README.md", "[Home](/README.md)\n")
    original = outer.read_bytes()
    monkeypatch.chdir(inner.parent)

    assert _cli.main(["doctor", "README.md", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["path"] == "docs/README.md"
    assert _cli.main(["graph", "--explain", "README.md"]) == 0
    assert "Shortest route: README.md -> docs/README.md" in capsys.readouterr().out
    assert _cli.main(["check", ".", "--summary"]) == 1
    out, err = capsys.readouterr()
    assert "1 of 2 documents selected" in err and out.startswith("docs/README.md:")
    assert _cli.main(["check", "--summary"]) == 1
    assert "2 of 2 documents selected" in capsys.readouterr().err
    assert _cli.main(["check", "README.md", "../README.md", "--summary"]) == 1
    assert "2 of 2 documents selected" in capsys.readouterr().err

    assert _cli.main(["fix", "README.md", "--dry-run"]) == 1
    assert capsys.readouterr().out.startswith("--- a/docs/README.md")
    assert _cli.main(["fix", "README.md"]) == 0
    assert outer.read_bytes() == original
    assert inner.read_text(encoding="utf-8") == "[Home](../README.md)\n"
    capsys.readouterr()
    assert _cli.main(["fix", "--root", "..", "README.md", "--dry-run"]) == 1
    assert capsys.readouterr().out.startswith("--- a/README.md")


def test_missing_local_file_never_falls_back_to_a_file_at_the_project_root(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    outer = repository.markdown("README.md", "[Docs](/docs/index.md)\n")
    original = outer.read_bytes()
    inner = repository.markdown("docs/index.md", "# Docs\n")
    monkeypatch.chdir(inner.parent)
    assert _cli.main(["fix", "README.md"]) == 2
    assert "does not exist" in capsys.readouterr().err
    assert outer.read_bytes() == original


def test_nested_project_prefix_is_not_applied_twice(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.write_text("project/mdrepo.toml", 'include = ["*.md"]')
    inner = repository.markdown("project/README.md", "# Root")
    assert repository.run(monkeypatch, "doctor", "project/README.md", "--format", "json") == 0
    data = json.loads(capsys.readouterr().out)
    assert data["path"] == "README.md" and data["root"] == str(inner.parent)
    assert repository.run(monkeypatch, "check", "project", "--summary") == 0
    assert "1 of 1 document selected" in capsys.readouterr().err
