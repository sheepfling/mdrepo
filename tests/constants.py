"""Test metadata derived from the package under test."""

from typing import Final

import mdrepo

_PACKAGE_NAME: Final[str] = mdrepo.__name__
_TOOL_NAMESPACE: Final[str] = f"tool.{_PACKAGE_NAME}"
TOOL_TABLE: Final[str] = f"[{_TOOL_NAMESPACE}]"
TOOL_LINKS_TABLE: Final[str] = f"[{_TOOL_NAMESPACE}.links]"
TOOL_ORPHANS_TABLE: Final[str] = f"[{_TOOL_NAMESPACE}.orphans]"
TOOL_RULES_TABLE: Final[str] = f"[{_TOOL_NAMESPACE}.rules]"
TOOL_EXCEPTIONS_TABLE: Final[str] = f"[[{_TOOL_NAMESPACE}.exceptions]]"
MODULE_COMMAND: Final[tuple[str, ...]] = ("-m", _PACKAGE_NAME)
PYTEST_COMMAND: Final[tuple[str, ...]] = ("-m", "pytest")
COVERAGE_ARGUMENT: Final[str] = f"--cov={_PACKAGE_NAME}"
