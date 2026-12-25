"""Mechanical checks for the documentation's version and configuration contracts."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Final, cast, get_args

import pytest
from ignore_walk.discovery import WorkspaceScheme
from ignore_walk.selection import AutoPolicyConfig, load_policy_config
from pydantic import ValidationError

from mdrepo._compat import tomllib
from mdrepo._config import ApplicationConfig, load_configuration
from mdrepo._rules import RULE_METADATA, disabled_reason
from scripts._environment import ROOT
from tests.support import RepositoryBuilder

_DOCUMENTATION_FILES: Final[tuple[Path, ...]] = (
    ROOT / "README.md",
    *sorted((ROOT / "docs").glob("*.md")),
)
_VERSION_PIN: Final[re.Pattern[str]] = re.compile(r"mdrepo==([0-9][^\s\"'`,)]*)")
TOML_FENCE: Final[re.Pattern[str]] = re.compile(r"```toml\n(?P<body>.*?)```", re.DOTALL)
_EXAMPLE_MARKER: Final[str] = "# mdrepo-doc-example"


def _documentation_text() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in _DOCUMENTATION_FILES)


def test_documented_release_pins_are_consistent() -> None:
    pins = _VERSION_PIN.findall(_documentation_text())

    assert pins
    assert len(set(pins)) == 1


def test_documented_workspace_clients_match_ignore_walk() -> None:
    reference = (ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    section = reference.split("## Workspace ignore policy\n", 1)[1].split("\n## ", 1)[0]
    clients = dict(re.findall(r"^\| [^|]+\| `(\w+)` +\| `(\w+)`", section, re.MULTILINE))
    assert clients.keys() == set(get_args(WorkspaceScheme))
    for scheme, command in clients.items():
        config = load_policy_config({"mode": f"{scheme}-native"})
        assert not isinstance(config, AutoPolicyConfig)
        client = config.capabilities.client
        assert client is not None and client.command == command


def test_workspace_guide_distinguishes_tracking_from_rule_evaluation(
    git_repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    guide = (ROOT / "docs" / "workspaces.md").read_text(encoding="utf-8")
    example = guide.split("## Why a tracked page matters\n", 1)[1].split("## Save a policy", 1)[0]
    readme = example.split("```markdown\n", 1)[1].split("```", 1)[0]
    git_repository.markdown("README.md", readme)
    git_repository.markdown("tracked.local.md", "# Guide\n")
    subprocess.run(["git", "add", "README.md", "tracked.local.md"], check=True)
    git_repository.write_text(".gitignore", "*.local.md\n")
    git_repository.markdown("draft.local.md", "# Draft\n")

    def run(command: str, *, status: int = 0) -> str:
        args = shlex.split(command)
        assert git_repository.run(monkeypatch, *args, "--format", "json") == status
        return capsys.readouterr().out

    def inspect(command: str, *, backend: str, selected: int) -> None:
        report = json.loads(run(command))
        assert report["ignore"]["backend"] == backend
        assert report["selected_documents"] == selected

    tracked, draft, check, portable, required, native = re.findall(
        r"^mdrepo (.+)$", example, re.MULTILINE
    )
    inspect(tracked, backend="git-hybrid", selected=1)
    inspect(draft, backend="git-hybrid", selected=0)
    findings = json.loads(run(check, status=1))
    assert [item["target"] for item in findings] == ["draft.local.md"]

    # A whole-table override must also work when the existing keys are incompatible.
    git_repository.configure('[tool.mdrepo.ignore]\nmode = "auto"\nexecution = "portable"')
    inspect(portable, backend="git-portable", selected=0)
    inspect(required, backend="git-hybrid", selected=1)
    inspect(native, backend="git-native", selected=1)
    inspect(tracked, backend="git-portable", selected=0)
    monkeypatch.setenv("PATH", "")
    run(required, status=2)


def test_adoption_example_separates_rumdl_and_mdrepo_findings(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    guide = (ROOT / "docs" / "adopting.md").read_text(encoding="utf-8")
    for filename in ("mdrepo.toml", "pyproject.toml"):
        config = guide.split(f"```toml\n# {filename}\n", 1)[1].split("```", 1)[0]
        repository.write_text(filename, config)

    rumdl = shutil.which("rumdl")
    assert rumdl is not None, "Install the rumdl development dependency before running tests"

    def check_documents() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [rumdl, "check", "."], cwd=repository.root, capture_output=True, text=True
        )

    readme, page = re.findall(r"```markdown\n(.*?)```", guide, re.DOTALL)
    repository.markdown("docs/guide.md", page)
    repository.markdown("README.md", readme + "\n[Missing](missing.md)\n")
    missing = check_documents()
    assert missing.returncode == 1 and "MD057" in missing.stdout
    assert repository.run(monkeypatch, "check", ".") == 0

    repository.write_text(".gitignore", "coverage.html\n")
    repository.write_text("coverage.html", "<h1>Coverage</h1>\n")
    repository.markdown("README.md", readme + "\n[Coverage](coverage.html)\n")
    assert check_documents().returncode == 0
    assert repository.run(monkeypatch, "check", ".") == 1
    assert "MDR006" in capsys.readouterr().out

    repository.markdown("README.md", readme)
    repository.markdown("unlinked.md", "# Unlinked\n")
    assert check_documents().returncode == 0
    assert repository.run(monkeypatch, "check", ".") == 1
    assert "MDR101" in capsys.readouterr().out

    repository.markdown("README.md", readme + "\n[Unlinked](unlinked.md)\n")
    assert check_documents().returncode == 0
    assert repository.run(monkeypatch, "check", ".") == 0


def test_readme_previews_a_path_case_repair(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    example = readme.split("## Quick start\n", 1)[1].split("### Choose what to check", 1)[0]
    diagnostic = example.split("```text\n", 1)[1].split("```", 1)[0]
    edit = example.split("```diff\n", 1)[1].split("```", 1)[0]
    original = edit.splitlines()[0].removeprefix("-")
    assert f"`{original}`" in example
    source = repository.write_bytes("README.md", f"{original}\n".encode())
    before = source.read_bytes()
    repository.markdown("docs/setup.md", "# Setup\n")
    commands = re.findall(r"^mdrepo ((?:check|rules|fix) .+)$", example, re.MULTILINE)
    check, lookup, preview = map(shlex.split, commands)
    assert repository.run(monkeypatch, *check) == 1
    assert diagnostic in capsys.readouterr().out
    assert repository.run(monkeypatch, *lookup) == 0
    assert "MDR005" in capsys.readouterr().out
    assert repository.run(monkeypatch, *preview) == 1
    assert edit in capsys.readouterr().out
    assert source.read_bytes() == before


def test_package_quickstart_repairs_the_documented_link(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        readme = tomllib.load(stream)["project"]["readme"]
    guide = (ROOT / readme).read_text(encoding="utf-8")
    example = guide.split("## Try one repair\n", 1)[1].split("\n## ", 1)[0]
    original = example.split("```markdown\n", 1)[1].split("```", 1)[0]
    edit = example.split("```diff\n", 1)[1].split("```", 1)[0]
    source = repository.write_bytes("README.md", original.encode())
    repository.markdown("docs/guide.md", "# Guide\n")

    # Pass the printed arguments directly to mdrepo, without invoking a shell.
    commands = re.findall(r"^mdrepo (.+)$", example, re.MULTILINE)
    check, lookup, preview, apply, recheck, explain = map(shlex.split, commands)
    assert repository.run(monkeypatch, *check) == 1
    assert "MDR002" in capsys.readouterr().out
    assert repository.run(monkeypatch, *lookup) == 0
    assert "MDR002" in capsys.readouterr().out
    assert repository.run(monkeypatch, *preview) == 1
    patch = capsys.readouterr().out
    assert edit in patch
    assert source.read_bytes() == original.encode()
    assert repository.run(monkeypatch, *apply) == 0
    assert capsys.readouterr().out == patch
    assert source.read_bytes() == b"[Guide](docs/guide.md)\n"
    assert repository.run(monkeypatch, *recheck) == 0
    assert "2 of 2 documents selected" in capsys.readouterr().err
    assert repository.run(monkeypatch, *explain) == 0
    assert "Shortest route: README.md -> docs/guide.md" in capsys.readouterr().out


def test_documented_file_order_and_exclude_example_match_discovery(
    repository: RepositoryBuilder,
) -> None:
    reference = (ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    documented = re.findall(r"^\d+\. `([^`]+\.toml)`", reference, re.MULTILINE)
    repository.write_text("mdrepo.toml", 'exclude = ["drafts/**"]')
    repository.write_text(".mdrepo.toml", 'exclude = ["generated/**"]')
    nested = repository.write_text("docs/pyproject.toml", '[project]\nname = "docs"')

    loaded = load_configuration(
        cwd=nested.parent, root_override=None, config_paths=(), overrides=()
    )

    assert loaded.root == repository.root.resolve()
    assert [path.name for path in loaded.sources] == documented
    assert loaded.model.exclude == (*ApplicationConfig().exclude, "generated/**")


def test_documented_defaults_match_configuration_models() -> None:
    application = ApplicationConfig()
    documentation = (ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")

    respect_gitignore = str(application.respect_gitignore).lower()
    assert f"| `respect-gitignore` | `{respect_gitignore}`" in documentation
    assert (
        f"`check-missing-targets = {str(application.links.check_missing_targets).lower()}`"
        in documentation
    )
    durable_default = "enabled" if application.links.check_durable_targets else "disabled"
    assert "`check-durable-targets` enables `MDR006`" in documentation
    assert f"{durable_default} by default" in documentation
    orphan_default = "enabled" if application.orphans.enabled else "disabled"
    assert f"Orphan analysis is {orphan_default} by default." in documentation

    match = re.search(r"```toml\n(?P<body>exclude = \[.*?\])\n```", documentation, re.DOTALL)
    assert match
    documented_exclude = tomllib.loads(match.group("body"))["exclude"]
    assert documented_exclude == list(application.exclude)


def test_marked_toml_examples_validate_as_mdrepo_configuration() -> None:
    found = False
    for path in _DOCUMENTATION_FILES:
        text = path.read_text(encoding="utf-8")
        for match in TOML_FENCE.finditer(text):
            body = match.group("body")
            if _EXAMPLE_MARKER not in body:
                continue
            parsed = tomllib.loads(body)
            tool_table = parsed.get("tool")
            assert isinstance(tool_table, dict), path
            mdrepo_table = cast(dict[str, object], tool_table).get("mdrepo")
            assert isinstance(mdrepo_table, dict), path
            try:
                ApplicationConfig.model_validate(mdrepo_table)
            except ValidationError as error:
                raise AssertionError(f"invalid mdrepo TOML example in {path}") from error
            found = True
    assert found


def test_rule_reference_matches_catalog_and_readme() -> None:
    reference = (ROOT / "docs" / "rules.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sections = re.split(r"^## (MDR\d{3})$", reference, flags=re.MULTILINE)
    assert sections[1::2] == [rule.rule_id for rule in RULE_METADATA]
    defaults = ApplicationConfig()
    rows = [line for line in readme.splitlines() if line.startswith("| [`MDR")]
    enabled = 0
    for rule, section, row in zip(RULE_METADATA, sections[2::2], rows, strict=True):
        heading = section.strip().splitlines()[0]
        assert rule.default_severity.value.capitalize() in heading
        assert ("Manual repair" in heading) == (not rule.fixable)
        link, _, default, fix = (cell.strip() for cell in row.strip("|").split("|"))
        assert link == f"[`{rule.rule_id}`](docs/rules.md#{rule.rule_id.lower()})"
        active = disabled_reason(config=defaults, rule_id=rule.rule_id) is None
        assert default == (rule.default_severity.value.capitalize() if active else "Off")
        assert (fix != "No") == rule.fixable
        enabled += active

    assert f"[{len(RULE_METADATA)} built-in rules]" in readme
    assert f"{enabled} run by default" in readme
    assert f"{sum(rule.fixable for rule in RULE_METADATA)} offer safe repairs" in readme
