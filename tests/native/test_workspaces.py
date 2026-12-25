"""Exercise the installed mdrepo CLI in disposable, client-backed workspaces."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import get_args

import pytest
from ignore_walk.discovery import WorkspaceScheme
from ignore_walk.selection import AutoPolicyConfig, load_policy_config


def _environment(home: Path) -> dict[str, str]:
    # Avoid inherited credentials, workspace overrides, user ignore files and Git hooks.
    home.mkdir()
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "USERPROFILE": str(home),
        "USER": "mdrepo-test",
        "XDG_CONFIG_HOME": str(home / "config"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "HGRCPATH": "",
        "HGPLAIN": "1",
        "LC_ALL": "C",
        "TZ": "UTC",
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class _Checkout:
    root: Path
    env: dict[str, str] = field(repr=False)

    def run(self, *command: str, stdin: str | None = None, status: int = 0) -> str:
        result = subprocess.run(
            command,
            cwd=self.root,
            env=self.env,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != status:
            pytest.fail(
                f"{' '.join(command)} exited {result.returncode}, expected {status}\n"
                f"{result.stdout}{result.stderr}"
            )
        return result.stdout

    def mdrepo(self, *args: str, status: int = 0) -> str:
        return self.run(
            sys.executable, "-I", "-m", "mdrepo", *args, "--format", "json", status=status
        )


@contextmanager
def _perforce(checkout: _Checkout) -> Generator[None, None, None]:
    """Keep the depot, credentials and every connected query on the test machine."""
    directory = checkout.root.parent / "server"
    directory.mkdir()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    address = f"127.0.0.1:{port}"
    checkout.env.update(
        P4PORT=address,
        P4USER="super",
        P4CLIENT="docs",
        P4CONFIG="",
        P4IGNORE=".p4ignore",
        P4TICKETS=str(directory / "tickets"),
        P4TRUST=str(directory / "trust"),
    )
    server = subprocess.Popen(
        ["p4d", "-r", str(directory), "-p", address],
        cwd=directory,
        env=checkout.env,
        stdin=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 30
        while server.poll() is None and time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail(f"Temporary p4d did not start (exit code {server.poll()})")

        password = secrets.token_hex(16) + "Z!"
        checkout.run("p4", "passwd", stdin=f"{password}\n{password}\n")
        checkout.run("p4", "login", stdin=f"{password}\n")
        checkout.run("p4", "depot", "-i", stdin="Depot: depot\nType: local\nMap: depot/...\n")
        checkout.run(
            "p4",
            "client",
            "-i",
            stdin=f"Client: docs\nRoot: {checkout.root}\nView:\n\t//depot/... //docs/...\n",
        )
        yield
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def _populate(checkout: _Checkout, scheme: WorkspaceScheme, client: str) -> None:
    """Track one page before adding a rule that also matches its untracked sibling."""
    root = checkout.root
    run = checkout.run
    if scheme == "subversion":
        repo = root.parent / "repo"
        run("svnadmin", "create", str(repo))
        run(client, "checkout", repo.as_uri(), ".")
    elif scheme == "fossil":
        database = str(root.parent / "repo.fossil")
        run(client, "init", database)
        run(client, "open", database)
    elif scheme == "git":
        run(client, "init", "-b", "master")
    elif scheme == "jujutsu":
        run(client, "git", "init", "--colocate")
    elif scheme != "perforce":
        run(client, "init")

    (root / "mdrepo.toml").write_text('exclude = ["excluded.md"]\n', encoding="utf-8")
    (root / "README.md").write_text(
        "[Tracked](tracked.local.md)\n[Draft](draft.local.md)\n[Excluded](excluded.md)\n",
        encoding="utf-8",
    )
    (root / "tracked.local.md").write_text("# Tracked\n", encoding="utf-8")
    (root / "excluded.md").write_text("# Excluded\n", encoding="utf-8")
    if scheme == "jujutsu":
        run(client, "status")
    else:
        run(client, "add", "README.md", "tracked.local.md", "excluded.md")
        if scheme == "perforce":
            run(client, "submit", "-d", "Track the Markdown fixtures")

    if scheme == "subversion":
        run(client, "propset", "svn:ignore", "*.local.md", ".")
    else:
        rule = root / {
            "mercurial": ".hgignore",
            "breezy": ".bzrignore",
            "darcs": "_darcs/prefs/boring",
            "fossil": ".fossil-settings/ignore-glob",
            "perforce": ".p4ignore",
        }.get(scheme, ".gitignore")
        rule.parent.mkdir(parents=True, exist_ok=True)
        pattern = {"mercurial": "glob:*.local.md", "darcs": r"\.local\.md$"}.get(
            scheme, "*.local.md"
        )
        rule.write_text(pattern + "\n", encoding="utf-8")
    (root / "draft.local.md").write_text("# Draft\n", encoding="utf-8")


@pytest.mark.parametrize("scheme", get_args(WorkspaceScheme))
def test_workspace_policy(scheme: WorkspaceScheme) -> None:
    mode = f"{scheme}-native"
    settings = load_policy_config({"mode": mode})
    assert not isinstance(settings, AutoPolicyConfig)
    client = settings.capabilities.client
    assert client is not None
    helpers = {"subversion": ["svnadmin"], "perforce": ["p4d"]}.get(scheme, [])
    for program in [client.command, *helpers]:
        assert shutil.which(program), f"{scheme} needs {program} on PATH"

    # Perforce marker discovery must run outside mdrepo's own Git tree.
    with TemporaryDirectory(prefix="mdrepo-native-") as temp, ExitStack() as stack:
        base = Path(temp).resolve()
        checkout = _Checkout(root=base / "workspace", env=_environment(base / "home"))
        checkout.root.mkdir()
        flags: list[str] = []
        if scheme == "perforce":
            stack.enter_context(_perforce(checkout))
            flags.append("--allow-vcs-network")
        _populate(checkout, scheme, client.command)
        mdrepo = checkout.mdrepo
        if scheme == "perforce":
            offline = json.loads(mdrepo("doctor", "tracked.local.md"))
            assert offline["ignore"]["fallback_reason"] == "network-disabled"
            assert offline["selected_documents"] == 0

        report = json.loads(mdrepo("doctor", "draft.local.md", *flags))
        assert report["ignore"]["scheme"] == scheme
        assert report["ignore"]["fallback_reason"] is None
        assert report["selected_documents"] == 0
        assert report["project_documents"] == 2
        assert report["graph_exclusion"]

        native = json.loads(mdrepo("doctor", "draft.local.md", "--set", f"ignore.mode={mode}"))
        assert native["ignore"]["backend"] == mode
        assert native["selected_documents"] == 0

        inspect_all = [*flags, "--set", "respect-gitignore=false"]
        graph = json.loads(mdrepo("graph", *inspect_all))
        assert graph["edges"] == {"README.md": ["tracked.local.md"], "tracked.local.md": []}
        findings = json.loads(mdrepo("check", ".", *inspect_all, status=1))
        assert [item["rule_id"] for item in findings] == ["MDR006", "MDR006"]
        assert [item["line"] for item in findings] == [2, 3]
        assert scheme in findings[0]["message"].lower()
        assert "mdrepo exclude" in findings[1]["message"]
