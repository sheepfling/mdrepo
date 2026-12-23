"""Run the portable repository examples from the mdrepo specification."""

import json
from pathlib import Path
from typing import Final

import pytest

from mdrepo._cli import main
from mdrepo._compat import NotRequired, TypedDict
from scripts._environment import ROOT

_CASES: Final[Path] = ROOT / "docs/sdc/cases.jsonl"


class Case(TypedDict):
    id: str
    files: dict[str, str]
    exit: int
    findings: list[list[str | None]]
    args: NotRequired[list[str]]
    edits: NotRequired[dict[str, str]]


def _cases() -> list[Case]:
    lines = _CASES.read_text(encoding="utf-8").splitlines()
    cases: list[Case] = [json.loads(line) for line in lines]
    assert cases and len({case["id"] for case in cases}) == len(cases)
    return cases


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def _write_case(case: Case, tmp_path: Path) -> None:
    for name, content in case["files"].items():
        path = tmp_path / name
        assert path.resolve().is_relative_to(tmp_path.resolve())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())


@pytest.mark.parametrize("case", _cases(), ids=lambda case: case["id"])
def test_sdc(
    case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_case(case, tmp_path)
    args = case.get("args", ["."])
    before = _snapshot(tmp_path)
    status = main(["check", "--format", "json", *args])
    output = capsys.readouterr()
    assert _snapshot(tmp_path) == before
    assert status == case["exit"]
    if case["exit"] == 2:
        assert "error:" in output.err
        return
    actual = [[item["rule_id"], item["path"]] for item in json.loads(output.out)]
    assert sorted(actual, key=str) == sorted(case["findings"], key=str)
    if "edits" in case:
        assert main(["fix", "--dry-run", *args]) == 1
        assert "@@" in capsys.readouterr().out
        assert _snapshot(tmp_path) == before
        expected = before | {key: value.encode() for key, value in case["edits"].items()}
        for _ in range(2):
            assert main(["fix", *args]) == 0
            assert _snapshot(tmp_path) == expected


@pytest.mark.parametrize(
    ("rule_id", "case_id", "marker", "status"),
    [
        ("MDR001", "combined-edit", "Docs/Guide", 1),
        ("MDR002", "root-relative", "[Page](guide.md)", 1),
        ("MDR003", "encoded-escape", "MDR003", 1),
        ("MDR004", "missing-enabled", "MDR004", 1),
        ("MDR005", "combined-edit", "Docs/Guide", 1),
        ("MDR006", "ignored-target", "MDR006", 1),
        ("MDR007", "shared-directory", "<docs?lang=en#start>", 1),
        ("MDR100", "no-root", "roots: (none)", 0),
        ("MDR101", "isolated-cycle", "unreachable: a.md, b.md", 0),
        ("MDR201", "expired", "MDR201", 1),
        ("MDR202", "unused", "MDR202", 0),
    ],
)
def test_terminal_guidance_on_reference_cases(
    rule_id: str,
    case_id: str,
    marker: str,
    status: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    case = next(item for item in _cases() if item["id"] == case_id)
    _write_case(case, tmp_path)
    before = _snapshot(tmp_path)
    assert main(["rules", rule_id]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any(line.strip().startswith("Example ") for line in lines)
    assert any(line.strip().startswith("Repair ") for line in lines)
    (command,) = [line.split()[1:] for line in lines if line.strip().startswith("Try ")]
    assert command[0] == "mdrepo"
    assert command[1] in {"fix", "check", "graph"}
    if command[1] == "fix":
        assert "--dry-run" in command
    assert main(command[1:]) == status
    assert marker in capsys.readouterr().out
    assert _snapshot(tmp_path) == before
