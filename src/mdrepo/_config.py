"""Typed configuration loading for the focused repository policy tool."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from mdrepo import _compat, _models, _overrides

_CONFIG_FILENAMES = ("pyproject.toml", "mdrepo.toml", ".mdrepo.toml")
_EXCEPTION_HEALTH_RULES = {"MDR201", "MDR202"}
_DEFAULT_EXCLUDE_PATTERNS = (
    "**/.git/**",
    "**/.venv*/**",
    "**/__pycache__/**",
    "**/.pytest_cache/**",
    "**/.ruff_cache/**",
    "**/.mypy_cache/**",
    "**/build/**",
    "**/dist/**",
)


class ConfigurationError(RuntimeError):
    """Raised when configuration cannot be discovered, decoded, or validated."""


def _to_kebab(value: str) -> str:
    return value.replace("_", "-")


class _ConfigModel(BaseModel):
    """Strict base model with human-friendly kebab-case TOML aliases."""

    model_config = ConfigDict(
        alias_generator=_to_kebab,
        extra="forbid",
        populate_by_name=True,
        validate_assignment=True,
    )


class _RuleSelectionConfig(_ConfigModel):
    """Rule selection and severity overrides."""

    select: list[str] = Field(default_factory=list)
    ignore: list[str] = Field(default_factory=list)
    severity: dict[str, _models.Severity] = Field(default_factory=dict)

    @field_validator("select", "ignore")
    @classmethod
    def _normalize_rule_lists(cls, values: list[str]) -> list[str]:
        return _normalize_rule_ids(values)

    @field_validator("severity")
    @classmethod
    def _normalize_severity_keys(
        cls, values: dict[str, _models.Severity]
    ) -> dict[str, _models.Severity]:
        return {key.strip().upper(): value for key, value in values.items()}


class _LinkConfig(_ConfigModel):
    """Portable local-link behavior not owned by a formatter."""

    require_posix: bool = True
    allow_root_relative: bool = False
    allow_outside_root: bool = False
    check_missing_targets: bool = False
    check_case: bool = True
    check_durable_targets: bool = True


class OrphanConfig(_ConfigModel):
    """Rooted documentation-graph behavior."""

    enabled: bool = False
    roots: list[str] = Field(default_factory=lambda: ["README.md", "docs/index.md"])
    markdown_extensions: list[str] = Field(default_factory=lambda: [".md", ".markdown"])
    extensionless_links: bool = True
    directory_indexes: list[str] = Field(default_factory=lambda: ["README.md", "index.md"])

    @field_validator("markdown_extensions")
    @classmethod
    def _normalize_extensions(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for value in values:
            item = value.strip().lower()
            if not item:
                continue
            if not item.startswith("."):
                item = f".{item}"
            if item not in normalized:
                normalized.append(item)
        if not normalized:
            raise ValueError("at least one Markdown extension is required")
        return normalized


class _ExceptionPolicyConfig(_ConfigModel):
    """Health reporting for structured exceptions."""

    report_expired: bool = True
    report_unused: bool = True
    expired_severity: _models.Severity = _models.Severity.WARNING
    unused_severity: _models.Severity = _models.Severity.WARNING


class ExceptionConfig(_ConfigModel):
    """One documented, narrow policy exception."""

    id: str = Field(min_length=1)
    rule: str = Field(pattern=r"^MDR\d{3}$")
    path: str = "**"
    target: str | None = None
    reason: str = Field(min_length=8)
    expires: date | None = None

    @field_validator("id", "path", "reason", mode="before")
    @classmethod
    def _strip_required_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("value must not be blank")
        return normalized

    @field_validator("rule", mode="before")
    @classmethod
    def _normalize_rule(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip().upper()
        if normalized in _EXCEPTION_HEALTH_RULES:
            raise ValueError("exception-health diagnostics cannot themselves be excepted")
        return normalized

    @field_validator("target")
    @classmethod
    def _strip_optional_target(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ApplicationConfig(_ConfigModel):
    """Complete configuration for one repository run."""

    include: list[str] = Field(default_factory=lambda: ["*.md", "**/*.md"])
    respect_gitignore: bool = True
    exclude: list[str] = Field(default_factory=lambda: list(_DEFAULT_EXCLUDE_PATTERNS))
    encoding: str = "utf-8"
    output: _models.OutputFormat = _models.OutputFormat.TEXT
    fail_on: _models.Severity = _models.Severity.ERROR
    rules: _RuleSelectionConfig = Field(default_factory=_RuleSelectionConfig)
    links: _LinkConfig = Field(default_factory=_LinkConfig)
    orphans: OrphanConfig = Field(default_factory=OrphanConfig)
    exception_policy: _ExceptionPolicyConfig = Field(default_factory=_ExceptionPolicyConfig)
    exceptions: list[ExceptionConfig] = Field(default_factory=lambda: list[ExceptionConfig]())

    @model_validator(mode="before")
    @classmethod
    def _retain_default_excludes(cls, values: object) -> object:
        if not isinstance(values, dict):
            return values

        raw = cast(dict[str, Any], values)
        configured_value = raw.get("exclude")
        if not isinstance(configured_value, list):
            return raw

        configured = cast(list[Any], configured_value)
        normalized = copy.deepcopy(raw)
        normalized["exclude"] = [*_DEFAULT_EXCLUDE_PATTERNS, *configured]
        return normalized

    @model_validator(mode="after")
    def _validate_exception_ids(self) -> ApplicationConfig:
        seen: set[str] = set()
        duplicates: set[str] = set()
        for exception in self.exceptions:
            if exception.id in seen:
                duplicates.add(exception.id)
            seen.add(exception.id)
        if duplicates:
            joined = ", ".join(sorted(duplicates))
            raise ValueError(f"exception IDs must be unique; duplicates: {joined}")
        return self


@dataclass(frozen=True, slots=True)
class LoadedConfig:
    """Validated configuration plus discovery provenance."""

    root: Path
    model: ApplicationConfig
    raw: dict[str, Any]
    sources: tuple[Path, ...]


def load_configuration(
    *,
    cwd: Path,
    root_override: Path | None,
    config_paths: list[Path],
    overrides: list[str],
) -> LoadedConfig:
    """Discover, merge, override, and validate repository configuration."""

    explicit_paths = tuple(path.expanduser().resolve() for path in config_paths)
    root = _resolve_root(
        cwd=cwd.resolve(),
        root_override=root_override,
    )
    discovered_paths = _config_paths_at_root(root)

    ordered_paths: list[Path] = []
    for path in (*discovered_paths, *explicit_paths):
        if path not in ordered_paths:
            ordered_paths.append(path)

    merged: dict[str, Any] = {}
    loaded_sources: list[Path] = []
    for path in ordered_paths:
        if not path.exists():
            raise ConfigurationError(f"configuration file does not exist: {path}")
        if not path.is_file():
            raise ConfigurationError(f"configuration path is not a regular file: {path}")
        section = _read_config_section(path)
        if section is None:
            continue
        merged = _overrides.deep_merge(merged, section)
        loaded_sources.append(path)

    try:
        for expression in overrides:
            key, value = _overrides.parse_override(expression)
            _overrides.set_dotted_value(merged, key, value)
    except ValueError as error:
        raise ConfigurationError(str(error)) from error

    try:
        model = ApplicationConfig.model_validate(merged)
    except ValidationError as error:
        raise ConfigurationError(f"invalid mdrepo configuration:\n{error}") from error
    _validate_known_rule_ids(model)

    return LoadedConfig(
        root=root,
        model=model,
        raw=copy.deepcopy(merged),
        sources=tuple(loaded_sources),
    )


def _validate_known_rule_ids(config: ApplicationConfig) -> None:
    from mdrepo import _rules

    known = set(_rules.RULES_BY_ID)
    configured = {
        *config.rules.select,
        *config.rules.ignore,
        *config.rules.severity,
        *(exception.rule for exception in config.exceptions),
    }
    unknown = sorted(configured - known)
    if unknown:
        raise ConfigurationError(f"unknown mdrepo rule ID(s): {', '.join(unknown)}")


def _normalize_rule_ids(values: list[str]) -> list[str]:
    normalized: list[str] = []
    for value in values:
        for item in value.split(","):
            rule_id = item.strip().upper()
            if rule_id and rule_id not in normalized:
                normalized.append(rule_id)
    return normalized


def _resolve_root(
    *,
    cwd: Path,
    root_override: Path | None,
) -> Path:
    if root_override is not None:
        root = root_override.expanduser().resolve()
        if not root.is_dir():
            raise ConfigurationError(f"project root is not a directory: {root}")
        return root

    discovered = _discover_root(cwd)
    return discovered or cwd


def _discover_root(start: Path) -> Path | None:
    git_fallback: Path | None = None
    for directory in (start, *start.parents):
        if git_fallback is None and (directory / ".git").exists():
            git_fallback = directory

        if (directory / "mdrepo.toml").is_file() or (directory / ".mdrepo.toml").is_file():
            return directory

        pyproject = directory / "pyproject.toml"
        if pyproject.is_file() and _pyproject_has_section(pyproject):
            return directory
    return git_fallback


def _config_paths_at_root(root: Path) -> tuple[Path, ...]:
    paths: list[Path] = []
    for filename in _CONFIG_FILENAMES:
        path = root / filename
        if not path.is_file():
            continue
        if filename == "pyproject.toml" and not _pyproject_has_section(path):
            continue
        paths.append(path)
    return tuple(paths)


def _pyproject_has_section(path: Path) -> bool:
    try:
        parsed = _compat.tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, _compat.tomllib.TOMLDecodeError):
        return False
    tool = parsed.get("tool")
    return isinstance(tool, dict) and isinstance(cast(dict[str, Any], tool).get("mdrepo"), dict)


def _read_config_section(path: Path) -> dict[str, Any] | None:
    try:
        parsed = _compat.tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ConfigurationError(f"unable to read configuration {path}: {error}") from error
    except UnicodeError as error:
        raise ConfigurationError(f"configuration is not UTF-8 text: {path}: {error}") from error
    except _compat.tomllib.TOMLDecodeError as error:
        raise ConfigurationError(f"invalid TOML in {path}: {error}") from error

    tool = parsed.get("tool")
    if isinstance(tool, dict) and "mdrepo" in tool:
        section = cast(dict[str, Any], tool)["mdrepo"]
        if not isinstance(section, dict):
            raise ConfigurationError(f"[tool.mdrepo] must be a table in {path}")
        return copy.deepcopy(cast(dict[str, Any], section))

    if "mdrepo" in parsed:
        section = parsed["mdrepo"]
        if not isinstance(section, dict):
            raise ConfigurationError(f"[mdrepo] must be a table in {path}")
        return copy.deepcopy(cast(dict[str, Any], section))

    if path.name == "pyproject.toml":
        return None
    return copy.deepcopy(parsed)
