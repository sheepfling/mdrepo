"""Merge configuration tables and apply typed command-line overrides."""

from __future__ import annotations

import copy
from collections.abc import Mapping, MutableMapping
from typing import cast

from mdrepo import _compat


def deep_merge(base: Mapping[str, object], overlay: Mapping[str, object]) -> dict[str, object]:
    """Recursively merge tables; lists and scalar values replace earlier values."""

    merged = copy.deepcopy(dict(base))
    for key, value in overlay.items():
        current = merged.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            merged[key] = deep_merge(
                cast(dict[str, object], current),
                cast(dict[str, object], value),
            )
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def parse_override(expression: str) -> tuple[str, object]:
    """Parse ``dotted.key=TOML_VALUE`` with a string fallback."""

    key, separator, raw_value = expression.partition("=")
    if not separator or not key.strip():
        raise ValueError(f"configuration override must have the form KEY=VALUE: {expression!r}")

    normalized_key = key.strip()
    normalized_value = raw_value.strip()
    if not normalized_value:
        return normalized_key, ""

    try:
        value = _compat.tomllib.loads(f"value = {normalized_value}\n")["value"]
    except _compat.tomllib.TOMLDecodeError:
        value = normalized_value
    return normalized_key, value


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
