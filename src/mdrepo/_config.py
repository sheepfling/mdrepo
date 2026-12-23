"""Typed configuration loading for the focused repository policy tool."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from mdrepo import _compat, _models, _overrides

_CONFIG_FILENAMES = ("pyproject.toml", "mdrepo.toml", ".mdrepo.toml")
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
        frozen=True,
        validate_default=True,
    )


def rule_tokens(value: str) -> list[str]:
    """Split a selector, discarding empty entries before applying overrides."""

    return [item for item in value.split(",") if item.strip()]


class _RuleSelectionConfig(_ConfigModel):
    """Rule selection and severity overrides."""

    select: tuple[_models.RuleId, ...] = ()
    ignore: tuple[_models.RuleId, ...] = ()
    severity: Mapping[_models.RuleId, _models.Severity] = {}

    @field_validator("select", "ignore", mode="before")
    @classmethod
    def _split_selectors(cls, values: object) -> object:
        if not isinstance(values, (list, tuple)):
            return values
        tokens: list[str] = []
        for value in cast(Iterable[object], values):
            if not isinstance(value, str):
                raise ValueError("rule selectors must be strings")
            tokens.extend(rule_tokens(value))
        return tokens

    @field_validator("select", "ignore")
    @classmethod
    def _unique_ids(cls, values: tuple[_models.RuleId, ...]) -> tuple[_models.RuleId, ...]:
        return tuple(dict.fromkeys(values))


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
    roots: tuple[str, ...] = ("README.md", "docs/index.md")
    markdown_extensions: tuple[str, ...] = (".md", ".markdown")
    extensionless_links: bool = True
    directory_indexes: tuple[str, ...] = ("README.md", "index.md")

    @field_validator("markdown_extensions")
    @classmethod
    def _normalize_extensions(cls, values: tuple[str, ...]) -> tuple[str, ...]:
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
        return tuple(normalized)


class _ExceptionPolicyConfig(_ConfigModel):
    """Health reporting for structured exceptions."""

    report_expired: bool = True
    report_unused: bool = True
    expired_severity: _models.Severity = _models.Severity.WARNING
    unused_severity: _models.Severity = _models.Severity.WARNING


class ExceptionConfig(_ConfigModel):
    """One documented, narrow policy exception."""

    id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    rule: _models.RuleId
    path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = "**"
    target: str | None = None
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8)]
    expires: date | None = None

    @field_validator("rule")
    @classmethod
    def _require_exceptable_rule(cls, rule: _models.RuleId) -> _models.RuleId:
        if rule in {_models.RuleId.EXPIRED_EXCEPTION, _models.RuleId.UNUSED_EXCEPTION}:
            raise ValueError("exception-health diagnostics cannot themselves be excepted")
        return rule

    @field_validator("target")
    @classmethod
    def _strip_optional_target(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ApplicationConfig(_ConfigModel):
    """Complete configuration for one repository run."""

    include: tuple[str, ...] = ("*.md", "**/*.md")
    respect_gitignore: bool = True
    exclude: tuple[str, ...] = ()
    encoding: str = "utf-8"
    output: _models.OutputFormat = _models.OutputFormat.TEXT
    fail_on: _models.Severity = _models.Severity.ERROR
    rules: _RuleSelectionConfig = Field(default_factory=_RuleSelectionConfig)
    links: _LinkConfig = Field(default_factory=_LinkConfig)
    orphans: OrphanConfig = Field(default_factory=OrphanConfig)
    exception_policy: _ExceptionPolicyConfig = Field(default_factory=_ExceptionPolicyConfig)
    exceptions: tuple[ExceptionConfig, ...] = ()

    @field_validator("exclude")
    @classmethod
    def _retain_default_excludes(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return (*_DEFAULT_EXCLUDE_PATTERNS, *values)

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
    sources: tuple[Path, ...]


def load_configuration(
    *,
    cwd: Path,
    root_override: Path | None,
    config_paths: Iterable[Path],
    overrides: Iterable[str],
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

    merged: dict[str, object] = {}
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

    return LoadedConfig(
        root=root,
        model=model,
        sources=tuple(loaded_sources),
    )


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
    return isinstance(tool, dict) and isinstance(cast(dict[str, object], tool).get("mdrepo"), dict)


def _read_config_section(path: Path) -> dict[str, object] | None:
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
        section = cast(dict[str, object], tool)["mdrepo"]
        if not isinstance(section, dict):
            raise ConfigurationError(f"[tool.mdrepo] must be a table in {path}")
        return cast(dict[str, object], section)

    if "mdrepo" in parsed:
        section = parsed["mdrepo"]
        if not isinstance(section, dict):
            raise ConfigurationError(f"[mdrepo] must be a table in {path}")
        return cast(dict[str, object], section)

    if path.name == "pyproject.toml":
        return None
    return parsed
