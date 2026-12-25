"""Exercise workspace selection through real configuration and CLI entry points."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import get_args

import pytest
from ignore_walk.discovery import WorkspaceScheme

from mdrepo._cli import main
from tests.support import RepositoryBuilder


@pytest.mark.parametrize("scheme", get_args(WorkspaceScheme))
def test_every_portable_mode_can_scan_without_clients(
    scheme: WorkspaceScheme,
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PATH", "")
    repository.markdown("README.md", "# Start\n")
    if scheme == "jujutsu":
        repository.path(".jj").mkdir()
    mode = f"{scheme}-portable"
    repository.configure(f'[tool.mdrepo.ignore]\nmode = "{mode}"')
    assert repository.run(monkeypatch, "doctor", "--format", "json") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ignore"]["scheme"] == scheme
    assert report["ignore"]["mode"] == mode
    assert report["eligible_documents"] == 1


@pytest.mark.parametrize(
    ("marker", "scheme"),
    [
        (".git", "git"),
        (".hg", "mercurial"),
        (".svn", "subversion"),
        (".bzr", "breezy"),
        ("_darcs", "darcs"),
        (".fslckout", "fossil"),
        ("_FOSSIL_", "fossil"),
        (".sl", "sapling"),
        (".jj", "jujutsu"),
    ],
)
def test_auto_detects_nested_checkout_from_parent(
    marker: str,
    scheme: WorkspaceScheme,
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PATH", "")
    checkout = repository.path("child")
    repository.markdown("child/README.md", "# Entry\n")
    if scheme == "fossil":
        (checkout / marker).touch()
    else:
        (checkout / marker).mkdir()
    if scheme in {"jujutsu", "sapling"}:
        (checkout / ".git").mkdir()
    assert repository.run(monkeypatch, "doctor", "child/README.md", "--format", "json") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["root"] == str(checkout)
    assert report["ignore"]["scheme"] == scheme
    assert report["ignore"]["fallback_reason"] == (
        "no-index" if scheme == "git" else "client-missing"
    )
    assert report["selected_documents"] == 1


def test_nested_workspace_bounds_configuration_selection_and_durability(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PATH", "")
    repository.configure('[tool.mdrepo]\nexclude = ["/README.md"]')
    repository.write_text(".gitignore", "child/\n")
    repository.markdown("docs/index.md", "[Entry](../child/README.md)\n")
    repository.write_text("docs/.svn", "ordinary file\n")
    child = repository.path("child")
    repository.markdown("child/.hg/internal.md", "# Private\n")
    repository.write_bytes("child/README.md", b"[Scratch](docs/tmp.md)\r\n[Again](docs/tmp.md)\r\n")
    repository.markdown("child/docs/tmp.md", "# Scratch\n")
    repository.write_text("child/.hgignore", "syntax: glob\ntmp.md\n")
    include_all = ["--set", "respect-gitignore=false"]
    assert (
        repository.run(
            monkeypatch,
            "doctor",
            "child/README.md",
            "--root",
            ".",
            *include_all,
            "--format",
            "json",
        )
        == 0
    )
    parent = json.loads(capsys.readouterr().out)
    assert parent["project_documents"] == 1
    assert "nested workspace" in parent["graph_exclusion"]
    assert main(["check", ".", *include_all]) == 0
    capsys.readouterr()

    monkeypatch.chdir(child / "docs")
    assert main(["doctor", "tmp.md", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["root"] == report["ignore"]["workspace_root"] == str(child)
    assert report["sources"] == []
    assert report["ignore"]["scheme"] == "mercurial"
    assert report["ignore"]["fallback_reason"] == "client-missing"
    assert report["selected_documents"] == 0
    assert ".hgignore" in report["graph_exclusion"]
    assert main(["doctor", *include_all, "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["project_documents"] == 2
    assert report["eligible_documents"] == 1
    monkeypatch.chdir(child)
    assert main(["graph", "--explain", "docs/tmp.md", *include_all]) == 2
    assert "Mercurial-ignored" in capsys.readouterr().err
    assert main(["check", ".", *include_all, "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)
    assert [item["line"] for item in findings] == [1, 2]
    assert all("Mercurial ignore policy" in item["message"] for item in findings)


def test_ambiguous_workspace_requires_an_explicit_policy(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.path(".hg").mkdir()
    repository.write_text(".hgignore", "syntax: glob\nscratch.md\n")
    repository.markdown("scratch.md", "# Draft\n")
    assert repository.run(monkeypatch, "doctor") == 2
    assert "ignore.mode" in capsys.readouterr().err
    repository.write_text("mdrepo.toml", '[ignore]\nmode = "mercurial-portable"\n')
    assert main(["doctor", "scratch.md"]) == 0
    assert "Mercurial-ignored" in capsys.readouterr().out
    assert main(["doctor", "--set", "ignore.mode=git-portable", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["selected_documents"] == 1


def test_validate_policy_without_starting_clients(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("PATH", "")
    repository.configure('[tool.mdrepo.ignore]\nmode = "mercurial-native"')
    assert repository.run(monkeypatch, "config") == 0
    assert "mercurial-native" in capsys.readouterr().out
    assert main(["rules", "--effective"]) == 0
    capsys.readouterr()
    assert main(["check", "."]) == 2
    assert "hg" in capsys.readouterr().err
    repository.configure('[tool.mdrepo.ignore]\nmode = "auto"\nexecution = "portable"')
    assert main(["config", "--set", "ignore.membership=require-membership"]) == 2
    assert "either membership or execution" in capsys.readouterr().err
    assert main(["config", "--set", "ignore.environment=secret-value"]) == 2
    error = capsys.readouterr().err
    assert "environment" in error and "secret-value" not in error


def test_plain_directory_and_perforce_hint_without_enclosing_metadata(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The normal tmp_path fixture lives inside mdrepo's own Git checkout.
    monkeypatch.setenv("PATH", "")
    monkeypatch.delenv("P4IGNORE", raising=False)
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        repository = RepositoryBuilder(root=root)
        repository.markdown("draft.md", "# Draft\n")
        repository.write_text(".gitignore", "draft.md\n")
        args = ["doctor", "--root", str(root), "--format", "json"]
        assert main(args) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["ignore"]["workspace_root"] is None
        assert report["ignore"]["fallback_reason"] == "no-workspace"
        assert report["selected_documents"] == 0
        repository.write_text(".p4ignore", "temp.md\n")
        assert main(args) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["ignore"]["scheme"] == "perforce"
        assert report["ignore"]["fallback_reason"] == "network-disabled"
        assert report["selected_documents"] == 1
        assert main([*args, "--allow-vcs-network"]) == 0
        assert json.loads(capsys.readouterr().out)["ignore"]["fallback_reason"] == "client-missing"
        repository.configure(
            '[tool.mdrepo.ignore]\nmode = "auto"\nmembership = "require-membership"'
        )
        assert main(args) == 2
        assert "--allow-vcs-network" in capsys.readouterr().err
        repository.configure('[tool.mdrepo.ignore]\nmode = "perforce"\nmembership-aware = true')
        assert main(args) == 2
        assert "--allow-vcs-network" in capsys.readouterr().err
