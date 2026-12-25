"""Contracts for the local CI runner and packaging validation script."""

import os
import sys
from collections.abc import Sequence
from pathlib import Path
from subprocess import CompletedProcess

import pytest

import mdrepo
from scripts import check_build, ci
from scripts._environment import (
    ROOT,
    SCM_VERSION_ENV,
    build_environment,
    ci_environment,
    probe_environment,
)
from tests.constants import COVERAGE_ARGUMENT, MODULE_COMMAND, PYTEST_COMMAND


def test_ci_command_sets_keep_read_only_and_fix_modes_distinct() -> None:
    readonly = ci.ci_commands("python", fix=False)
    fixing = ci.ci_commands("python", fix=True)

    assert (
        "python",
        *PYTEST_COMMAND,
        COVERAGE_ARGUMENT,
        "--cov-report=term-missing",
    ) in readonly
    assert all("--cov-fail-under" not in command for command in readonly)
    assert ("python", *MODULE_COMMAND, "fix", ".") not in readonly
    assert ("python", "-m", "scripts.check_format") in readonly
    assert ("python", "-m", "ruff", "check", "src", "scripts", "tests") in readonly
    assert ("python", *MODULE_COMMAND, "fix", ".") in fixing
    assert ("python", "-m", "scripts.check_rumdl", "--fix") in fixing
    assert len(fixing) > len(readonly)


def test_ci_runner_maps_unstartable_commands_to_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_os_error(*_args: object, **_kwargs: object) -> CompletedProcess[str]:
        raise OSError("missing executable")

    monkeypatch.setattr(ci.subprocess, "run", raise_os_error)

    assert ci.run_command(("missing-python", "-m", "pytest")) == 1


def test_native_gate_is_separate_and_propagates_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[Sequence[str]] = []

    def fail(command: Sequence[str]) -> int:
        commands.append(command)
        return 1

    monkeypatch.setattr(ci, "run_command", fail)
    assert ci.main(["--native"]) == 1
    assert commands == [
        (sys.executable, *PYTEST_COMMAND, "-v", "--tb=short", "tests/native/test_workspaces.py")
    ]
    with pytest.raises(SystemExit) as error:
        ci.main(["--fix", "--native"])
    assert error.value.code == 2


def test_ci_runner_executes_every_command_until_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands = [("python", "first"), ("python", "second"), ("python", "third")]
    executed: list[tuple[str, ...]] = []

    def fake_commands(*, fix: bool = False) -> list[tuple[str, ...]]:
        _ = fix
        return commands

    def fake_run_command(command: Sequence[str]) -> int:
        executed.append(tuple(command))
        return 0

    monkeypatch.setattr(ci, "ci_commands", fake_commands)
    monkeypatch.setattr(ci, "run_command", fake_run_command)

    assert ci.main(()) == 0
    assert executed == commands


@pytest.mark.parametrize("consumer_exit", [0, 1])
def test_build_check_installs_and_checks_the_wheel_outside_the_checkout(
    monkeypatch: pytest.MonkeyPatch,
    consumer_exit: int,
) -> None:
    commands: list[list[str]] = []
    versions: list[str] = []

    def fake_run(
        command: list[str],
        *,
        env: dict[str, str] | None = None,
        **kwargs: object,
    ) -> CompletedProcess[str]:
        commands.append(command)
        if "build" in command:
            output = Path(command[command.index("--outdir") + 1])
            output.mkdir()
            (output / "mdrepo-test.whl").touch()
        if command[1] == "-I":
            assert kwargs["cwd"] != ROOT
        if command[1] == "-I" and command[-1].endswith("wheel_consumer.py") and "-m" not in command:
            return CompletedProcess(command, consumer_exit)
        if env is not None:
            versions.append(env[SCM_VERSION_ENV])
        return CompletedProcess(command, 0)

    monkeypatch.setattr(check_build.subprocess, "run", fake_run)

    assert check_build.main() == consumer_exit
    assert commands[0][1:4] == ["-m", "build", "--sdist"]
    assert "--wheel" in commands[0]
    assert commands[1][1:4] == ["-m", "twine", "check"]
    assert versions == [check_build.package_version(mdrepo.__name__)]
    assert commands[2][1:4] == ["-I", "-m", "venv"]
    install = commands[3]
    assert "install" in install and install[-1].endswith("mdrepo-test.whl")
    assert install[0] != commands[0][0]
    assert commands[4][0:2] == [install[0], "-I"]
    if consumer_exit:
        assert len(commands) == 5
    else:
        assert commands[5][-3:] == ["--pythonpath", install[0], commands[4][-1]]


def test_child_environments_keep_overrides_local(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    parent = {
        "PATH": "system-tools",
        "PRE_COMMIT_HOME": "user-cache",
        "PYLAUNCHER_ALLOW_INSTALL": "1",
        "PYLAUNCHER_ALWAYS_INSTALL": "1",
        SCM_VERSION_ENV: "parent",
    }
    monkeypatch.setattr(os, "environ", parent.copy())
    ci_child = ci_environment(str(tmp_path / "python"))
    assert ci_child["PATH"] == os.pathsep.join((str(tmp_path), "system-tools"))
    assert ci_child["PRE_COMMIT_HOME"] == str(ROOT / ".pre-commit-cache")
    assert ci_environment("python")["PATH"] == "system-tools"
    probe = probe_environment()
    assert "PYLAUNCHER_ALLOW_INSTALL" not in probe
    assert "PYLAUNCHER_ALWAYS_INSTALL" not in probe
    assert probe["PATH"] == "system-tools"
    assert build_environment("1.2.3")[SCM_VERSION_ENV] == "1.2.3"
    assert build_environment(None) == parent
    assert os.environ == parent
