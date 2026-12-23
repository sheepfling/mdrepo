"""Provider-neutral release metadata and artifact command coverage."""

from pathlib import Path
from subprocess import CompletedProcess

import pytest

import mdrepo
from mdrepo._compat import tomllib
from scripts import release
from scripts._environment import RELEASE_TAG_ENV, ROOT


def test_project_version_is_scm_dynamic() -> None:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]

    assert project["dynamic"] == ["version"]
    assert "version" not in project


def test_release_version_and_tag_validation() -> None:
    version = release.project_version()
    assert version
    release.verify_tag(f"v{version}")
    release.verify_tag(version)

    with pytest.raises(release.ReleaseError, match="does not match"):
        release.verify_tag("v9.9.9")


@pytest.mark.parametrize("tag", [None, "", "unexpected-input"])
def test_invalid_release_tag_fails_without_writing_or_echoing_environment_values(
    tag: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    if tag is None:
        monkeypatch.delenv(RELEASE_TAG_ENV, raising=False)
    else:
        monkeypatch.setenv(RELEASE_TAG_ENV, tag)
    monkeypatch.setenv("TWINE_PASSWORD", "private-sentinel")
    output = tmp_path / "dist"
    assert release.main(["build", "--output", str(output)]) == 1
    captured = capsys.readouterr()
    reason = "does not match" if tag else "is required"
    assert f"RELEASE_TAG {reason}" in captured.err
    assert "unexpected-input" not in captured.out + captured.err
    assert "private-sentinel" not in captured.out + captured.err
    assert not output.exists()


@pytest.mark.parametrize("explicit", [True, False])
def test_release_build_runs_build_and_twine_checks(
    explicit: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    version = release.project_version()
    monkeypatch.setenv(RELEASE_TAG_ENV, "v0.invalid" if explicit else f"v{version}")
    stale = tmp_path / f"{mdrepo.__name__}-0.1.0-py3-none-any.whl"
    stale.write_bytes(b"stale wheel")
    unrelated = tmp_path / "release-notes.txt"
    unrelated.write_text("keep", encoding="utf-8")
    commands: list[list[str]] = []

    def fake_run(
        command: list[str], *, env: dict[str, str] | None = None, **_kwargs: object
    ) -> CompletedProcess[str]:
        commands.append(command)
        if "build" in command:
            assert env is not None
            assert env["SETUPTOOLS_SCM_PRETEND_VERSION_FOR_MDREPO"] == version
            (tmp_path / f"{mdrepo.__name__}-{version}.tar.gz").write_bytes(b"sdist")
            (tmp_path / f"{mdrepo.__name__}-{version}-py3-none-any.whl").write_bytes(b"wheel")
        return CompletedProcess(command, 0)

    monkeypatch.setattr(release.subprocess, "run", fake_run)

    distributions = release.build_release(output=tmp_path, tag=f"v{version}" if explicit else None)

    assert [path.suffix for path in distributions] == [".whl", ".gz"]
    assert not stale.exists()
    assert unrelated.exists()
    assert all("0.1.0" not in argument for argument in commands[1])
    assert commands[0][1:5] == ["-m", "build", "--sdist", "--wheel"]
    assert commands[1][1:4] == ["-m", "twine", "check"]
