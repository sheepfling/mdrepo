"""CLI placement, formats, and exit behavior."""

import json
import os
from pathlib import Path

import pytest

from mdrepo import _cli


def test_global_options_work_before_or_after_subcommand(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path.parent)

    assert _cli.main(["--root", str(tmp_path), "check"]) == 0
    assert _cli.main(["check", "--root", str(tmp_path)]) == 0


def test_json_diagnostic_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "README.md").write_text("[Root](/README.md)\n", encoding="utf-8")

    assert _cli.main(["check", ".", "--format", "json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload[0]["rule_id"] == "MDR002"
    assert payload[0]["fix"]["replacement"] == "README.md"


def test_text_diagnostic_output_includes_location_and_fix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "README.md").write_text("[Root](/README.md)\n", encoding="utf-8")

    assert _cli.main(["check", "."]) == 1
    output = capsys.readouterr().out
    assert "README.md:1:8: error MDR002" in output
    assert "fix: replace the repository-root path with a document-relative path" in output


def test_select_and_ignore_rules(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "README.md").write_text("[Root](/README.md)\n", encoding="utf-8")

    assert _cli.main(["check", ".", "--ignore", "MDR002"]) == 0
    assert capsys.readouterr().out == ""

    assert _cli.main(["check", ".", "--select", "MDR002"]) == 1
    assert "MDR002" in capsys.readouterr().out


def test_shared_options_survive_dispatch_and_do_not_leak_between_calls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "README.md").write_text("[Root](/README.md)\n", encoding="utf-8")
    assert _cli.main(["--format", "json", "--select", "MDR002", "check", "--ignore", "MDR002"]) == 0
    assert json.loads(capsys.readouterr().out) == []
    assert _cli.main(["check"]) == 1
    assert "error MDR002" in capsys.readouterr().out


@pytest.mark.skipif(os.name == "nt", reason="Windows filenames cannot contain newlines")
def test_discovery_error_keeps_an_excluded_path_on_one_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    name = "notes\nextra.txt"
    (tmp_path / name).touch()
    assert _cli.main(["check", name]) == 2
    error = capsys.readouterr().err
    assert len(error.splitlines()) == 1
    assert r"notes\nextra.txt" in error
    assert "does not match mdrepo include patterns" in error
