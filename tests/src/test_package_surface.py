"""Guard the supported Python API and imports used by the installed package."""

import ast
import pkgutil
from pathlib import Path

import gitignore_walk

import mdrepo
from mdrepo import _models, gitignore

_PACKAGE = Path(mdrepo.__file__).parent


def test_only_gitignore_is_a_public_submodule() -> None:
    modules = pkgutil.iter_modules(mdrepo.__path__)
    assert {item.name for item in modules if not item.name.startswith("_")} == {"gitignore"}
    assert mdrepo.__all__ == ["__version__"]
    assert mdrepo.__version__
    assert {name for name in vars(mdrepo) if not name.startswith("_")} == {"gitignore"}


def test_gitignore_exports_only_the_supported_api() -> None:
    expected = {
        "GitIgnoreDecision",
        "GitIgnoreError",
        "GitIgnorePolicy",
        "GitIgnoreWalker",
        "is_gitignored",
    }
    assert set(gitignore.__all__) == expected
    assert {name for name in vars(gitignore) if not name.startswith("_")} == expected
    assert gitignore.GitIgnoreDecision is gitignore_walk.GitIgnoreDecision
    assert gitignore.GitIgnoreError is gitignore_walk.GitIgnoreError
    assert issubclass(gitignore.GitIgnoreError, RuntimeError)


def test_imports_respect_private_module_boundaries() -> None:
    for path in _PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            location = f"{path.name}:{node.lineno}"
            for alias in node.names:
                assert alias.name != "*", location
                if isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    if module == "__future__":
                        continue
                    if node.level or module == "mdrepo" or module.startswith("mdrepo."):
                        if module.split(".")[-1].startswith("_"):
                            assert (alias.asname or alias.name).startswith("_"), location
                        continue
                    assert not alias.name.startswith("_"), location
                else:
                    module = alias.name
                    if module.startswith("mdrepo."):
                        continue
                assert not any(part.startswith("_") for part in module.split(".")), location


def test_string_enum_values_format_as_strings() -> None:
    assert _models.Severity.ERROR == "error"
    assert str(_models.Severity.ERROR) == "error"
    assert f"{_models.OutputFormat.JSON}" == "json"
