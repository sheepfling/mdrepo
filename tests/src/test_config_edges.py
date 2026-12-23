"""Configuration normalization and override edge cases."""

from datetime import date
from pathlib import Path
from typing import get_type_hints

import pytest
from pydantic import ValidationError

from mdrepo import _config, _models, _overrides


@pytest.mark.parametrize(
    ("expression", "key", "value"),
    [
        ("links.check_case=false", "links.check_case", False),
        ('rules.select=["MDR001", "MDR002"]', "rules.select", ["MDR001", "MDR002"]),
        ("message=raw value", "message", "raw value"),
        ("empty=", "empty", ""),
    ],
)
def test_parse_override_accepts_typed_and_fallback_values(
    expression: str,
    key: str,
    value: object,
) -> None:
    override = _overrides.parse_override(expression)
    assert override.key == key
    assert override.value == value


@pytest.mark.parametrize("expression", ("missing", "=value", "   =value"))
def test_parse_override_rejects_missing_or_blank_keys(expression: str) -> None:
    with pytest.raises(ValueError, match="KEY=VALUE"):
        _overrides.parse_override(expression)


def test_set_dotted_value_normalizes_underscores_and_rejects_scalar_parents() -> None:
    target: dict[str, object] = {}
    _overrides.set_dotted_value(target, "rules.select", ["MDR001"])
    assert target == {"rules": {"select": ["MDR001"]}}

    with pytest.raises(ValueError, match="configuration table"):
        _overrides.set_dotted_value({"rules": "not-a-table"}, "rules.select", [])

    with pytest.raises(ValueError, match="invalid dotted"):
        _overrides.set_dotted_value({}, "rules..select", [])


def test_merge_combines_nested_tables_and_replaces_lists() -> None:
    merged: dict[str, object] = {"links": {"check-case": True, "extensions": ["md"]}}
    overlay = {"links": {"require-posix": False, "extensions": ["markdown"]}}

    _overrides.merge_into(merged, overlay)
    assert merged == {
        "links": {
            "check-case": True,
            "require-posix": False,
            "extensions": ["markdown"],
        }
    }


def test_overrides_are_isolated_between_loads(tmp_path: Path) -> None:
    (tmp_path / "mdrepo.toml").write_text('[rules]\nselect = ["MDR004"]\n', encoding="utf-8")
    first = _config.load_configuration(
        cwd=tmp_path,
        root_override=tmp_path,
        config_paths=(),
        overrides=['rules.select=["MDR005"]'],
    )
    second = _config.load_configuration(
        cwd=tmp_path,
        root_override=tmp_path,
        config_paths=(),
        overrides=(),
    )
    assert first.model.rules.select == (_models.RuleId.TARGET_CASE,)
    assert second.model.rules.select == (_models.RuleId.MISSING_TARGET,)


def test_configuration_resolves_runtime_annotations_and_rule_schema() -> None:
    hints = get_type_hints(_config.ApplicationConfig)
    assert hints["output"] is _models.OutputFormat
    schema = _config.ApplicationConfig.model_json_schema()
    assert schema["$defs"]["RuleId"]["enum"] == [rule.value for rule in _models.RuleId]


def test_application_config_normalizes_rules_extensions_and_exceptions() -> None:
    config = _config.ApplicationConfig.model_validate(
        {
            "rules": {
                "select": ["mdr001, MDR002", "MDR001"],
                "severity": {" mdr001 ": "warning"},
            },
            "orphans": {"markdown_extensions": ["md", ".MARKDOWN", ""]},
            "exceptions": [
                {
                    "id": " temporary ",
                    "rule": " mdr101 ",
                    "reason": "Documented temporary exception.",
                    "expires": date(2027, 1, 1),
                }
            ],
        }
    )

    assert config.rules.select == (_models.RuleId.NON_POSIX_LINK, _models.RuleId.ABSOLUTE_LINK)
    assert config.rules.select[0] is _models.RuleId.NON_POSIX_LINK
    assert next(iter(config.rules.severity)) is _models.RuleId.NON_POSIX_LINK
    assert config.rules.severity == {"MDR001": _models.Severity.WARNING}
    assert config.orphans.markdown_extensions == (".md", ".markdown")
    assert config.exceptions[0].id == "temporary"
    assert config.exceptions[0].rule is _models.RuleId.ORPHAN
    dumped = config.model_dump(mode="json", by_alias=True)
    assert dumped["rules"] == {
        "select": ["MDR001", "MDR002"],
        "ignore": [],
        "severity": {"MDR001": "warning"},
    }
    assert dumped["exceptions"][0]["rule"] == "MDR101"


@pytest.mark.parametrize(
    "payload",
    [
        {"rules": {"select": ["MDR001,MDR999"]}},
        {"rules": {"ignore": ["MDR999"]}},
        {"rules": {"severity": {"MDR999": "warning"}}},
        {"exceptions": [{"id": "bad", "rule": "MDR999", "reason": "Unknown rule."}]},
    ],
)
def test_configuration_rejects_unknown_rules_at_construction(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="MDR999"):
        _config.ApplicationConfig.model_validate(payload)


def test_application_config_preserves_exclude_order_and_repetitions() -> None:
    config = _config.ApplicationConfig.model_validate(
        {"exclude": ["**/dist/**", "notes/**", "notes/**"]}
    )

    assert config.exclude.count("**/dist/**") == 2
    assert config.exclude.count("notes/**") == 2
    assert "**/__pycache__/**" in config.exclude
    assert config.exclude[-3:] == ("**/dist/**", "notes/**", "notes/**")


@pytest.mark.parametrize(
    "payload",
    [
        {"orphans": {"markdown_extensions": []}},
        {"exceptions": [{"id": "bad", "rule": "MDR201", "reason": "Not allowed."}]},
        {"exceptions": [{"id": "bad", "rule": "MDR101", "reason": "short"}]},
        {"exceptions": [{"id": "bad", "rule": "MDR101", "reason": "       a"}]},
    ],
)
def test_application_config_rejects_invalid_policy_values(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _config.ApplicationConfig.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [("id", 123), ("rule", 101), ("path", ["**"]), ("reason", None)],
)
def test_exception_fields_preserve_type_validation(
    field: str,
    value: object,
) -> None:
    payload: dict[str, object] = {
        "id": "exception",
        "rule": "MDR101",
        "path": "**",
        "reason": "A sufficiently documented reason.",
        field: value,
    }
    with pytest.raises(ValidationError):
        _config.ApplicationConfig.model_validate({"exceptions": [payload]})


@pytest.mark.parametrize(
    "payload",
    [
        {"rules": {"select": [123]}},
        {"rules": {"ignore": [None]}},
        {"rules": {"severity": {123: "warning"}}},
        {"orphans": {"markdown_extensions": [123]}},
        {"exceptions": [{"id": "id", "rule": "MDR101", "path": 123}]},
        {"exceptions": [{"id": "id", "rule": "MDR101", "target": ["path"]}]},
    ],
)
def test_all_normalizers_preserve_non_string_type_validation(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        _config.ApplicationConfig.model_validate(payload)
