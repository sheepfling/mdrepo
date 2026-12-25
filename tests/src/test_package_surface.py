"""Guard the supported Python API and imports used by the installed package."""

import ast
import inspect
from collections.abc import Iterator
from pathlib import Path
from pkgutil import iter_modules
from typing import Final, cast, get_args, get_origin, get_type_hints
from unittest.mock import patch

import ignore_walk
import ignore_walk.git

import mdrepo
from mdrepo import gitignore
from mdrepo._models import OutputFormat, Severity

_PACKAGE: Final[Path] = Path(mdrepo.__file__).parent


def test_only_gitignore_is_a_public_submodule() -> None:
    modules = iter_modules(mdrepo.__path__)
    assert {item.name for item in modules if not item.name.startswith("_")} == {"gitignore"}
    assert mdrepo.__all__ == ["__version__"]
    assert mdrepo.__version__
    assert get_type_hints(mdrepo)["__version__"] is str


def test_gitignore_exports_only_the_supported_api() -> None:
    assert gitignore.__all__ == [
        "GitIgnoreDecision",
        "GitIgnoreError",
        "GitIgnorePolicy",
        "GitIgnoreWalkEntry",
        "GitIgnoreWalker",
        "is_gitignored",
    ]
    assert gitignore.GitIgnoreDecision is ignore_walk.IgnoreDecision
    assert gitignore.GitIgnoreError is ignore_walk.git.GitIgnoreError
    assert gitignore.GitIgnoreWalkEntry is ignore_walk.IgnoreWalkEntry
    assert issubclass(gitignore.GitIgnoreError, RuntimeError)


def test_public_exports_are_static_and_follow_imports() -> None:
    for module in (mdrepo, gitignore):
        tree = ast.parse(inspect.getsource(module))
        assert ast.get_docstring(tree), module.__name__
        exports = next(
            node for node in tree.body[1:] if not isinstance(node, ast.Import | ast.ImportFrom)
        )
        assert isinstance(exports, ast.Assign) and len(exports.targets) == 1, module.__name__
        assert isinstance(exports.targets[0], ast.Name) and exports.targets[0].id == "__all__"
        assert ast.literal_eval(exports.value) == sorted(module.__all__)


def test_public_attributes_and_reexported_results() -> None:
    assert get_type_hints(gitignore.GitIgnorePolicy)["root"] is Path
    walker = get_type_hints(gitignore.GitIgnoreWalker)
    assert walker["root"] is Path
    assert walker["policy"] is gitignore.GitIgnorePolicy
    assert (
        get_type_hints(gitignore.GitIgnorePolicy.explain)["return"] is gitignore.GitIgnoreDecision
    )
    assert (
        get_type_hints(gitignore.GitIgnoreWalker.walk)["return"]
        == Iterator[gitignore.GitIgnoreWalkEntry]
    )


def test_gitignore_results_pass_through_without_reconstruction(tmp_path: Path) -> None:
    policy = gitignore.GitIgnorePolicy(tmp_path)
    walker = gitignore.GitIgnoreWalker(tmp_path, policy=policy)
    decision = gitignore.GitIgnoreDecision(
        path=tmp_path / "README.md", ignored=False, scheme="git", discovery_complete=True
    )
    entry = ignore_walk.IgnoreWalkEntry(
        directory=tmp_path, dir_names=["docs"], file_names=["README.md"]
    )
    with patch.object(ignore_walk.git.GitPortablePolicy, "explain", return_value=decision):
        assert policy.explain("README.md") is decision
    with patch.object(ignore_walk.IgnoreWalker, "walk", return_value=iter([entry])):
        assert next(walker.walk()) is entry


def test_public_annotations_only_require_exported_mdrepo_types() -> None:
    modules = (mdrepo, gitignore)
    exports = [getattr(module, name) for module in modules for name in module.__all__]

    def check_type(annotation: object) -> None:
        # An intentional re-export can be defined in any implementation module.
        origin = get_origin(annotation) or annotation
        if inspect.isclass(origin) and origin.__module__.partition(".")[0] == "mdrepo":
            assert origin in exports, f"No supported import for {origin}"
        # get_args represents Callable's parameter types as a list.
        args = (
            cast(list[object], annotation) if isinstance(annotation, list) else get_args(annotation)
        )
        for argument in args:
            check_type(argument)

    def check_annotations(obj: object) -> None:
        for name, annotation in get_type_hints(obj).items():
            if not inspect.isclass(obj) or not name.startswith("_"):
                check_type(annotation)

    for module in modules:
        for name, annotation in get_type_hints(module).items():
            if name in module.__all__:
                check_type(annotation)

    for symbol in exports:
        if inspect.isfunction(symbol) or inspect.isclass(symbol):
            check_annotations(symbol)
        if inspect.isclass(symbol):
            for name, member in vars(symbol).items():
                if name.startswith("_") and name != "__init__":
                    continue
                if isinstance(member, property):
                    for accessor in (member.fget, member.fset, member.fdel):
                        if accessor is not None:
                            check_annotations(accessor)
                elif inspect.isfunction(member) or isinstance(member, classmethod | staticmethod):
                    check_annotations(getattr(symbol, name))
        elif get_origin(symbol) is not None:
            check_type(symbol)


def test_dependency_imports_respect_private_module_boundaries() -> None:
    for path in _PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue
            location = f"{path.name}:{node.lineno}"
            for alias in node.names:
                assert alias.name != "*", location
                if isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    if node.level or module.partition(".")[0] in {"__future__", "mdrepo"}:
                        continue
                    assert not alias.name.startswith("_"), location
                else:
                    module = alias.name
                    if module.startswith("mdrepo."):
                        continue
                assert not any(part.startswith("_") for part in module.split(".")), location


def test_string_enum_values_format_as_strings() -> None:
    assert Severity.ERROR == "error"
    assert str(Severity.ERROR) == "error"
    assert f"{OutputFormat.JSON}" == "json"


def test_records_use_named_fields() -> None:
    for path in _PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Subscript) or not isinstance(node.slice, ast.Tuple):
                continue
            if not isinstance(node.value, ast.Name) or node.value.id != "tuple":
                continue
            elements = node.slice.elts
            assert (
                len(elements) == 2
                and isinstance(elements[1], ast.Constant)
                and (elements[1].value is Ellipsis)
            ), f"{path.name}:{node.lineno} use named fields for {ast.unparse(node)}"
