"""Compare rule status with the policy used by check."""

import json

import pytest

from tests.constants import TOOL_TABLE
from tests.support import RepositoryBuilder


def test_effective_defaults_do_not_scan_or_change_the_catalog(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.write_bytes("unreadable.md", b"\xff")
    assert repository.run(monkeypatch, "rules", "--effective", "--format", "json") == 0
    rows = json.loads(capsys.readouterr().out)
    assert {row["rule_id"]: row["disabled_reason"] for row in rows if not row["enabled"]} == {
        "MDR004": "links.check-missing-targets=false",
        "MDR100": "orphans.enabled=false",
        "MDR101": "orphans.enabled=false",
    }
    assert repository.run(monkeypatch, "rules", "--format", "json") == 0
    catalog = json.loads(capsys.readouterr().out)
    assert [row["rule_id"] for row in rows] == [entry["rule_id"] for entry in catalog]
    for entry, row in zip(catalog, rows, strict=True):
        assert "enabled" not in entry
        assert row["severity"] == entry["default_severity"]
        assert row["enabled"] == (row["disabled_reason"] is None)


@pytest.mark.parametrize(
    ("rule_id", "setting"),
    [
        ("MDR001", "links.require-posix=false"),
        ("MDR003", "links.allow-outside-root=true"),
        ("MDR004", "links.check-missing-targets=false"),
        ("MDR005", "links.check-case=false"),
        ("MDR006", "links.check-durable-targets=false"),
        ("MDR100", "orphans.enabled=false"),
        ("MDR101", "orphans.enabled=false"),
        ("MDR201", "exception-policy.report-expired=false"),
        ("MDR202", "exception-policy.report-unused=false"),
    ],
)
def test_effective_rule_explains_feature_switches(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    rule_id: str,
    setting: str,
) -> None:
    args = ("rules", "--effective", rule_id.lower(), "--set", setting)
    assert repository.run(monkeypatch, *args) == 0
    output = capsys.readouterr().out
    assert output.split()[:2] == [rule_id, "disabled"]
    assert setting in output
    assert len(output.splitlines()) == 1


def test_lookup_does_not_change_selection_or_hide_ignored_rules(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.configure(f'{TOOL_TABLE}\n[tool.mdrepo.rules]\nselect = ["MDR001"]')
    assert repository.run(monkeypatch, "rules", "MDR007", "--effective") == 0
    assert "absent from rules.select" in capsys.readouterr().out

    args = ("--select", "MDR004,MDR007", "--ignore", "MDR007", "--format", "json")
    assert repository.run(monkeypatch, "rules", "--effective", *args) == 0
    rows = {row["rule_id"]: row for row in json.loads(capsys.readouterr().out)}
    assert rows["MDR001"]["disabled_reason"] == "absent from rules.select"
    assert rows["MDR004"]["disabled_reason"] == "links.check-missing-targets=false"
    assert rows["MDR007"]["disabled_reason"] == "listed in rules.ignore"

    repository.markdown("README.md", "[Missing](missing.md) [Folder](docs/)\n")
    repository.markdown("docs/index.md", "# Docs\n")
    assert repository.run(monkeypatch, "check", ".", *args) == 0
    assert json.loads(capsys.readouterr().out) == []
    enable = ("--set", "links.check-missing-targets=true")
    assert repository.run(monkeypatch, "rules", "MDR004", "--effective", *args, *enable) == 0
    (rule,) = json.loads(capsys.readouterr().out)
    assert rule["enabled"] and rule["disabled_reason"] is None
    assert repository.run(monkeypatch, "check", ".", *args, *enable) == 1
    (finding,) = json.loads(capsys.readouterr().out)
    assert finding["rule_id"] == rule["rule_id"] == "MDR004"


def test_effective_severities_match_findings_after_overlays(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.markdown("README.md", "[Root](/README.md) [Machine](file:///tmp/page.md)\n")
    repository.write_text(
        "policy.toml",
        """
[links]
allow-root-relative = true
[exception-policy]
expired-severity = "info"
unused-severity = "error"
[[exceptions]]
id = "past"
rule = "MDR003"
reason = "Expired exception"
expires = 2000-01-01
[[exceptions]]
id = "unused"
rule = "MDR005"
reason = "No longer needed"
""",
    )
    args = (
        "--config",
        "policy.toml",
        "--set",
        'rules.severity.MDR202="warning"',
        "--format",
        "json",
    )
    assert repository.run(monkeypatch, "rules", "--effective", *args) == 0
    rows = {row["rule_id"]: row for row in json.loads(capsys.readouterr().out)}
    assert repository.run(monkeypatch, "check", ".", *args) == 1
    findings = json.loads(capsys.readouterr().out)
    assert len(findings) == 3
    assert {item["rule_id"]: item["severity"] for item in findings} == {
        "MDR002": "error",
        "MDR201": "info",
        "MDR202": "warning",
    }
    for finding in findings:
        row = rows[finding["rule_id"]]
        assert row["enabled"]
        assert row["severity"] == finding["severity"]

    # Ignore the expiry rule and the rule covered by the unused exception.
    assert repository.run(monkeypatch, "check", ".", *args, "--ignore", "mdr201, MDR005") == 1
    assert [item["rule_id"] for item in json.loads(capsys.readouterr().out)] == ["MDR002"]
