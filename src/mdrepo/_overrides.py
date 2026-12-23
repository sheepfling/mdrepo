"""Merge configuration tables and apply typed command-line overrides."""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from typing import cast

from mdrepo import _compat


@dataclass(frozen=True, slots=True, kw_only=True)
class Override:
    """One dotted setting and its decoded TOML value or string fallback."""

    key: str
    value: object


def merge_into(target: MutableMapping[str, object], overlay: Mapping[str, object]) -> None:
    """Merge freshly parsed TOML into the loader's private table.

    The loader takes ownership of nested tables and arrays from each source.
    """

    for key, value in overlay.items():
        current = target.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            merge_into(cast(dict[str, object], current), cast(dict[str, object], value))
        else:
            target[key] = value


def parse_override(expression: str) -> Override:
    """Parse ``dotted.key=TOML_VALUE`` with a string fallback."""

    key, separator, raw_value = expression.partition("=")
    if not separator or not key.strip():
        raise ValueError(f"configuration override must have the form KEY=VALUE: {expression!r}")

    normalized_key = key.strip()
    normalized_value = raw_value.strip()
    if not normalized_value:
        return Override(key=normalized_key, value="")

    try:
        value = _compat.tomllib.loads(f"value = {normalized_value}\n")["value"]
    except _compat.tomllib.TOMLDecodeError:
        value = normalized_value
    return Override(key=normalized_key, value=value)


def set_dotted_value(target: MutableMapping[str, object], dotted_key: str, value: object) -> None:
    """Set a nested mapping value, creating intermediate tables as needed."""

    parts = [part.strip().replace("_", "-") for part in dotted_key.split(".")]
    if any(not part for part in parts):
        raise ValueError(f"invalid dotted configuration key: {dotted_key!r}")

    current = target
    for part in parts[:-1]:
        child = current.setdefault(part, {})
        if not isinstance(child, dict):
            raise ValueError(f"cannot set {dotted_key!r}: {part!r} is not a configuration table")
        current = cast(dict[str, object], child)
    current[parts[-1]] = value
