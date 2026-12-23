"""Check first-party import direction, including conditional and annotation-only imports."""

import ast
from collections.abc import Container, Iterator
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _imports(tree: ast.Module, *, package: str, modules: Container[str]) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            for alias in node.names:
                # Distinguish "from mdrepo import _models" from an imported attribute.
                candidate = f"{base}.{alias.name}"
                yield candidate if candidate in modules else base


def test_imports_include_guarded_relative_and_aliased_dependencies() -> None:
    tree = ast.parse(
        """
import mdrepo.gitignore as ignore
from mdrepo import __version__
from mdrepo._reporting import TextWriter
from . import _config
if TYPE_CHECKING:
    from .._models import Document
"""
    )
    modules = {
        "mdrepo",
        "mdrepo.gitignore",
        "mdrepo._feature._config",
        "mdrepo._models",
        "mdrepo._reporting",
    }
    assert set(_imports(tree, package="mdrepo._feature", modules=modules)) == modules


def test_first_party_dependencies_are_acyclic_and_point_inward() -> None:
    modules: dict[str, Path] = {}
    for folder in (_ROOT / "src/mdrepo", _ROOT / "scripts"):
        for path in folder.rglob("*.py"):
            name = ".".join(path.relative_to(folder.parent).with_suffix("").parts)
            modules[name.removesuffix(".__init__")] = path

    graph: dict[str, set[str]] = {}
    for name, path in modules.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        tree = ast.parse(path.read_bytes(), filename=str(path))
        imports = set(_imports(tree, package=package, modules=modules))
        if name.partition(".")[0] == "mdrepo":
            tools = {dep for dep in imports if dep.partition(".")[0] in {"scripts", "tests"}}
            assert not tools, f"{name} depends on development tools: {tools}"
        graph[name] = imports.intersection(modules)

    # prepare() checks the whole graph and reports the path of any cycle.
    TopologicalSorter(graph).prepare()
    shared = {
        "mdrepo",
        "mdrepo._metadata",
        "mdrepo._compat",
        "mdrepo._models",
        "mdrepo._overrides",
        "mdrepo._config",
    }
    presentation = {"mdrepo.__main__", "mdrepo._cli", "mdrepo._inspection", "mdrepo._reporting"}
    for name in shared:
        assert graph[name] <= shared, f"{name} depends on a consumer: {graph[name] - shared}"
    for name, deps in graph.items():
        if name not in presentation:
            assert not deps & presentation, f"{name} depends on presentation: {deps & presentation}"
