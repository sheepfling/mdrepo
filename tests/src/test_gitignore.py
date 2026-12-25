"""Git-ignore hierarchy and durable-target policy coverage."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from ignore_walk.git import matches_gitignore, parse_gitignore

from mdrepo._cli import main
from mdrepo._config import ApplicationConfig
from mdrepo._durability import TargetDurabilityPolicy
from mdrepo._exceptions import apply_exceptions
from mdrepo._files import collect_project_markdown
from mdrepo._graph import eligible_paths
from mdrepo._models import Diagnostic, RuleId, Severity
from mdrepo._workspace import ProjectIgnore
from mdrepo.gitignore import (
    GitIgnoreDecision,
    GitIgnoreError,
    GitIgnorePolicy,
    GitIgnoreWalker,
    is_gitignored,
)
from tests.support import RepositoryBuilder


def test_baseline_patterns_accept_one_pass_iterables(repository: RepositoryBuilder) -> None:
    page = repository.markdown("draft.md", "# Draft")
    policy = GitIgnorePolicy(repository.root, initial_excludes=iter(["draft.md"]))
    assert policy.is_ignored(page)
    walker = GitIgnoreWalker(repository.root, initial_excludes=iter(["draft.md"]))
    assert page in walker.iter_files(ignored=True)


def test_durability_factory_preserves_subclass_and_accepts_one_pass_patterns(
    repository: RepositoryBuilder,
) -> None:
    class Policy(TargetDurabilityPolicy):
        pass

    page = repository.markdown("draft.md", "# Draft")
    policy: Policy = Policy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=iter(["draft.md"]),
    )
    assert type(policy) is Policy
    assert policy.classify([page])[page].mdrepo_excluded


@pytest.mark.parametrize(
    ("pattern", "relative"),
    [
        ("secret.md", "secret.md"),
        ("artifacts/", "artifacts/release.txt"),
        ("*.tmp", "logs/cache.tmp"),
        ("**/generated/*.md", "docs/archive/generated/guide.md"),
        ("docs/**/draft.md", "docs/archive/2026/draft.md"),
    ],
)
def test_durability_policy_matches_gitignore_pattern_forms(
    repository: RepositoryBuilder,
    pattern: str,
    relative: str,
) -> None:
    repository.write_text(".gitignore", f"{pattern}\n")
    target = repository.write_text(relative, "target\n")
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=(),
    )

    assert policy.classify([target])[target].ignored is True


def test_is_gitignored_is_a_pathlike_programmatic_endpoint(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "scratch/\n!scratch/\n!scratch/keep.md\nscratch/drop.md\n")
    ignored = repository.write_text("scratch/drop.md", "drop\n")
    kept = repository.write_text("scratch/keep.md", "keep\n")

    assert is_gitignored(repository.root, "scratch/drop.md") is True
    assert is_gitignored(str(repository.root), str(kept)) is False
    assert is_gitignored(repository.root, kept) is False
    assert is_gitignored(repository.root, ignored) is True


def test_policy_and_walker_can_be_composed(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "generated/\n")
    kept = repository.write_text("docs/guide.md", "guide\n")
    repository.write_text("generated/output.md", "output\n")
    policy = GitIgnorePolicy(repository.root)
    walker = GitIgnoreWalker(repository.root, policy=policy)

    assert policy.is_ignored(kept) is False
    assert kept in tuple(walker.iter_files(ignored=False))


def test_is_gitignored_rejects_targets_outside_the_root(
    repository: RepositoryBuilder,
) -> None:
    outside = repository.root.parent / "outside.md"

    with pytest.raises(ValueError, match="inside repository root"):
        is_gitignored(repository.root, outside)


def test_durability_policy_honors_gitignore_and_mdrepo_overrides(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(
        ".gitignore",
        "*.md\n!README.md\n!docs/keep.md\n",
    )
    readme = repository.write_text("README.md", "# Root\n")
    keep = repository.write_text("docs/keep.md", "# Keep\n")
    drop = repository.write_text("docs/drop.md", "# Drop\n")
    artifact = repository.write_text("artifacts/keep.txt", "artifact\n")
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=("artifacts/**", "!artifacts/keep.txt"),
    )

    decisions = policy.classify([readme, keep, drop, artifact])
    assert decisions[readme].excluded is False
    assert decisions[keep].excluded is False
    assert decisions[drop].ignored is True
    assert decisions[artifact].mdrepo_excluded is False


def test_directory_only_pattern_does_not_ignore_regular_file(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "build/\n")
    target = repository.write_text("build", "regular file\n")
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=(),
    )

    assert policy.classify([target])[target].ignored is False


def test_directory_only_pattern_matches_descendant_files() -> None:
    spec = parse_gitignore(["build/"], source="test policy")

    assert matches_gitignore(spec, "build", is_directory=False) is False
    assert matches_gitignore(spec, "build", is_directory=True) is True
    assert matches_gitignore(spec, "build/artifact.md", is_directory=False) is True


def test_gitignore_cannot_reinclude_descendant_without_reincluding_parent(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "ignored/\n!ignored/keep.md\n")
    target = repository.write_text("ignored/keep.md", "target\n")
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=(),
    )

    assert policy.classify([target])[target].ignored is True


def test_gitignore_can_reinclude_parent_before_descendant(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(
        ".gitignore",
        "ignored/\n!ignored/\n!ignored/keep.md\n",
    )
    target = repository.write_text("ignored/keep.md", "target\n")
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=(),
    )

    assert policy.classify([target])[target].ignored is False


def test_nested_gitignore_is_applied_to_target(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text("docs/.gitignore", "drafts/\n")
    target = repository.write_text("docs/drafts/guide.md", "target\n")
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=(),
    )

    assert policy.classify([target])[target].ignored is True


def test_nested_gitignore_can_override_a_root_rule(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "*.md\n")
    repository.write_text("docs/.gitignore", "!keep.md\n")
    kept = repository.write_text("docs/keep.md", "# Keep\n")
    dropped = repository.write_text("docs/drop.md", "# Drop\n")

    assert is_gitignored(repository.root, kept) is False
    assert is_gitignored(repository.root, dropped) is True


def test_is_gitignored_rejects_a_non_directory_root(tmp_path: Path) -> None:
    root_file = tmp_path / "root.txt"
    root_file.write_text("not a repository root\n", encoding="utf-8")

    with pytest.raises(ValueError, match="must be a directory"):
        is_gitignored(root_file, "target.md")


def test_gitignore_engine_applies_initial_excludes_and_walk_filters(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "ignored/\n")
    repository.write_text("README.md", "# Root\n")
    repository.write_text("ignored/by-gitignore.md", "ignored\n")
    repository.write_text("generated/by-initial-policy.md", "generated\n")
    repository.write_text("docs/guide.md", "# Guide\n")
    policy = GitIgnorePolicy(repository.root, initial_excludes=("generated/**",))
    walker = GitIgnoreWalker(repository.root, policy=policy)

    def walked_files(ignored: bool | None) -> set[str]:
        return {
            (directory / name).relative_to(repository.root).as_posix()
            for directory, _, filenames in walker.walk(ignored=ignored)
            for name in filenames
        }

    assert walked_files(None) == {
        ".gitignore",
        "README.md",
        "docs/guide.md",
        "generated/by-initial-policy.md",
        "ignored/by-gitignore.md",
        "pyproject.toml",
    }
    assert walked_files(True) == {
        "generated/by-initial-policy.md",
        "ignored/by-gitignore.md",
    }
    assert walked_files(False) == {
        ".gitignore",
        "README.md",
        "docs/guide.md",
        "pyproject.toml",
    }
    assert policy.is_ignored("generated/by-initial-policy.md") is True


def test_gitignore_engine_batch_checks_share_a_fresh_snapshot(
    monkeypatch: pytest.MonkeyPatch,
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "docs/ignored/\n")
    ignored = repository.write_text("docs/ignored/guide.md", "ignored\n")
    kept = repository.write_text("docs/guide.md", "kept\n")
    engine = GitIgnorePolicy(repository.root)
    loaded: list[Path] = []
    original_read_text = Path.read_text

    def recording_read_text(
        path: Path,
        encoding: str | None = None,
        errors: str | None = None,
    ) -> str:
        if path.name == ".gitignore":
            loaded.append(path)
        return original_read_text(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", recording_read_text)

    assert engine.is_ignored_many((ignored, kept)) == (True, False)
    assert loaded.count(repository.root / ".gitignore") == 1

    (repository.root / ".gitignore").write_text("docs/\n", encoding="utf-8")
    assert engine.is_ignored_many((kept,)) == (True,)


def test_gitignore_engine_explains_matching_source_and_line(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "# generated files\n\nignored/\n")
    target = repository.write_text("ignored/guide.md", "ignored\n")
    engine = GitIgnorePolicy(repository.root)

    decision = engine.explain(target)

    assert isinstance(decision, GitIgnoreDecision)
    assert decision.path == target.resolve()
    assert decision.scheme == "git"
    assert decision.discovery_complete
    assert decision.ignored
    assert decision.source is not None and decision.source.endswith(
        str(repository.root / ".gitignore")
    )
    assert decision.pattern == "ignored/"
    assert decision.line == 3


def test_gitignore_engine_explains_initial_exclusions_and_unmatched_paths(
    repository: RepositoryBuilder,
) -> None:
    kept = repository.write_text("docs/guide.md", "guide\n")
    generated = repository.write_text("generated/guide.md", "generated\n")
    engine = GitIgnorePolicy(repository.root, initial_excludes=("generated/**",))

    excluded = engine.explain(generated)
    assert excluded.path == generated.resolve()
    assert excluded.ignored
    assert excluded.source == "initial Git-ignore exclusions"
    assert excluded.pattern == "generated/**"
    assert excluded.line == 1
    included = engine.explain(kept)
    assert included.path == kept.resolve()
    assert not included.ignored
    assert included.source is included.pattern is included.line is None


def test_gitignore_engine_explains_parent_ignore_when_descendant_is_not_reincluded(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "ignored/\n!ignored/keep.md\n")
    target = repository.write_text("ignored/keep.md", "keep\n")

    decision = GitIgnorePolicy(repository.root).explain(target)

    assert decision.ignored is True
    assert decision.pattern == "ignored/"
    assert decision.line == 1


def test_gitignore_engine_iter_files_yields_only_files(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "ignored/\n")
    repository.write_text("README.md", "root\n")
    repository.write_text("docs/guide.md", "guide\n")
    repository.write_text("ignored/generated.md", "generated\n")
    engine = GitIgnoreWalker(repository.root)

    ignored_files = {
        path.relative_to(repository.root).as_posix() for path in engine.iter_files(ignored=True)
    }
    unignored_files = {
        path.relative_to(repository.root).as_posix() for path in engine.iter_files(ignored=False)
    }

    assert ignored_files == {"ignored/generated.md"}
    assert "README.md" in unignored_files
    assert "docs/guide.md" in unignored_files
    assert all(path not in {"ignored", "docs"} for path in unignored_files)


def test_gitignore_engine_prunes_ignored_directories_and_supports_topdown_pruning(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "ignored/\n")
    repository.write_text("ignored/nested/hidden.md", "hidden\n")
    repository.write_text("kept/nested/visible.md", "visible\n")
    engine = GitIgnoreWalker(repository.root)

    unignored_directories = {
        directory.relative_to(repository.root).as_posix()
        for directory, _, _ in engine.walk(ignored=False)
    }
    assert all(not path.startswith("ignored") for path in unignored_directories)

    visited: set[str] = set()
    for entry in engine.walk():
        relative = entry.directory.relative_to(repository.root).as_posix()
        visited.add(relative)
        if entry.directory == repository.root:
            entry.dir_names.remove("kept")

    assert "ignored" in visited
    assert "ignored/nested" in visited
    assert "kept" not in visited
    assert "kept/nested" not in visited


def test_gitignore_engine_does_not_prune_contents_only_ignored_directories(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "docs/**\n!docs/keep.md\n")
    repository.write_text("docs/keep.md", "keep\n")
    repository.write_text("docs/drop.md", "drop\n")
    engine = GitIgnoreWalker(repository.root)

    unignored_files = {
        (directory / name).relative_to(repository.root).as_posix()
        for directory, _, filenames in engine.walk(ignored=False)
        for name in filenames
    }

    assert "docs/keep.md" in unignored_files
    assert "docs/drop.md" not in unignored_files


def test_gitignore_engine_ignored_walk_descends_through_unignored_directories(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "docs/drafts/\n")
    repository.write_text("docs/guide.md", "guide\n")
    repository.write_text("docs/drafts/hidden.md", "hidden\n")
    engine = GitIgnoreWalker(repository.root)

    ignored_files = {
        (directory / name).relative_to(repository.root).as_posix()
        for directory, _, filenames in engine.walk(ignored=True)
        for name in filenames
    }

    assert ignored_files == {"docs/drafts/hidden.md"}


def test_gitignore_engine_walk_can_start_at_a_subdirectory(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text("docs/guide.md", "guide\n")
    repository.write_text("docs/nested/reference.md", "reference\n")
    engine = GitIgnoreWalker(repository.root)

    directories = {
        directory.relative_to(repository.root).as_posix() for directory, _, _ in engine.walk("docs")
    }

    assert directories == {"docs", "docs/nested"}


def test_gitignore_engine_walk_skips_symlinked_entries(
    repository: RepositoryBuilder,
) -> None:
    target = repository.write_text("docs/guide.md", "guide\n")
    link = repository.root / "docs" / "link.md"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks are not supported in this environment")

    filenames = {
        (directory / name).relative_to(repository.root).as_posix()
        for directory, _, names in GitIgnoreWalker(repository.root).walk()
        for name in names
    }

    assert "docs/guide.md" in filenames
    assert "docs/link.md" not in filenames


def test_gitignore_engine_rejects_following_symlinks(
    repository: RepositoryBuilder,
) -> None:
    engine = GitIgnoreWalker(repository.root)

    with pytest.raises(ValueError, match="does not follow symlinks"):
        tuple(engine.walk(follow_links=True))


def test_durability_handles_spaces_newlines_and_long_names(
    repository: RepositoryBuilder,
) -> None:
    repository.write_text(".gitignore", "ignored/\n")
    relative_paths = (
        "ignored/with spaces.md",
        f"ignored/{'x' * 160}.md",
    )
    targets = [repository.write_text(relative, "target\n") for relative in relative_paths]
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=(),
    )

    assert all(result.ignored for result in policy.classify(targets).values())


@pytest.mark.skipif(os.name == "nt", reason="Windows filenames cannot contain newlines")
def test_durability_handles_newline_names(repository: RepositoryBuilder) -> None:
    repository.write_text(".gitignore", "ignored/\n")
    target = repository.write_text("ignored/with\nnewline.md", "target\n")
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=(),
    )

    assert policy.classify([target])[target].ignored is True


def test_repeated_classification_uses_current_gitignore_contents(
    repository: RepositoryBuilder,
) -> None:
    ignore = repository.root / ".gitignore"
    target = repository.write_text("scratch/guide.md", "target\n")
    ignore.write_text("scratch/\n", encoding="utf-8")
    policy = TargetDurabilityPolicy.from_repository(
        ignore=repository.ignore,
        exclude_patterns=(),
    )

    assert policy.classify([target])[target].ignored is True

    ignore.write_text("other-directory/\n", encoding="utf-8")

    assert policy.classify([target])[target].ignored is False


def test_durability_policy_does_not_require_git_executable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    (tmp_path / ".gitignore").write_text("scratch/\n", encoding="utf-8")
    (tmp_path / "scratch").mkdir()
    (tmp_path / "scratch" / "guide.md").write_text("# Scratch\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("[Scratch](scratch/guide.md)\n", encoding="utf-8")

    assert main(["check", "."]) == 1
    assert "MDR006" in capsys.readouterr().out


def test_unreadable_gitignore_is_a_reported_cli_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".gitignore").write_bytes(b"\xff\xfe")
    (tmp_path / "target.txt").write_text("target\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("[Target](target.txt)\n", encoding="utf-8")

    assert main(["check", "."]) == 2
    assert "unable to read Git-ignore source" in capsys.readouterr().err


def test_malformed_gitignore_is_a_reported_cli_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".gitignore").write_text("[z-a]\n", encoding="utf-8")
    (tmp_path / "target.txt").write_text("target\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("[Target](target.txt)\n", encoding="utf-8")

    assert main(["check", "."]) == 2
    error = capsys.readouterr().err
    assert "invalid Git-ignore pattern" in error
    assert "bad character range z-a" in error


def test_malformed_discovery_pattern_is_a_reported_policy_error(
    repository: RepositoryBuilder,
) -> None:
    config = ApplicationConfig.model_validate({"include": ["[z-a]"]})

    with pytest.raises(GitIgnoreError, match="mdrepo include policy"):
        collect_project_markdown(root=repository.root, config=config)


def test_malformed_exception_pattern_is_a_reported_policy_error(
    repository: RepositoryBuilder,
) -> None:
    config = ApplicationConfig.model_validate(
        {
            "exceptions": [
                {
                    "id": "bad-path",
                    "rule": "MDR001",
                    "path": "[z-a]",
                    "reason": "test malformed path",
                }
            ]
        }
    )

    with pytest.raises(GitIgnoreError, match="exception 'bad-path'"):
        apply_exceptions(
            diagnostics=(
                Diagnostic(
                    rule_id=RuleId.NON_POSIX_LINK,
                    message="finding",
                    severity=Severity.ERROR,
                ),
            ),
            config=config,
        )


def test_library_parser_accepts_trailing_backslash() -> None:
    spec = parse_gitignore(["bad\\"], source="test policy")

    assert len(spec.patterns) == 1
    assert not matches_gitignore(spec, "bad", is_directory=False)


def test_portable_scope_reads_global_and_repository_excludes(
    repository: RepositoryBuilder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_home = repository.root / ".git" / "test-config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))
    repository.write_text(".git/test-config/git/ignore", "global.md\n")
    repository.write_text(".git/info/exclude", "local.md\n")
    global_target = repository.write_text("global.md", "global\n")
    local_target = repository.write_text("local.md", "local\n")
    kept = repository.write_text("README.md", "root\n")
    policy = GitIgnorePolicy(repository.root)

    assert policy.is_ignored_many((global_target, local_target, kept)) == (True, True, False)
    assert policy.explain(global_target).source is not None
    assert policy.explain(local_target).source is not None
    assert collect_project_markdown(root=repository.root, config=ApplicationConfig()) == (kept,)
    assert set(
        collect_project_markdown(
            root=repository.root,
            config=ApplicationConfig.model_validate({"respect-gitignore": False}),
        )
    ) == {global_target, local_target, kept}

    repository.write_text(".gitignore", "!global.md\n!local.md\n")
    assert policy.is_ignored_many((global_target, local_target)) == (False, False)


def test_adapter_preserves_empty_initial_exclusions(repository: RepositoryBuilder) -> None:
    metadata = repository.write_text(".git/metadata.txt", "metadata\n")
    policy = GitIgnorePolicy(repository.root)

    assert not policy.is_ignored(metadata)
    assert metadata in tuple(GitIgnoreWalker(repository.root).iter_files(ignored=False))
    assert GitIgnorePolicy(repository.root, initial_excludes=(".git",)).is_ignored(metadata)


def test_portable_scope_includes_repository_ancestors(repository: RepositoryBuilder) -> None:
    repository.write_text(".gitignore", "docs/ignored.md\n")
    target = repository.write_text("docs/ignored.md", "ignored\n")

    assert GitIgnorePolicy(repository.root / "docs").is_ignored(target)


def test_bottom_up_walk_prunes_ignored_subtrees(repository: RepositoryBuilder) -> None:
    repository.write_text(".gitignore", "ignored/\n")
    repository.write_text("ignored/nested/hidden.md", "hidden\n")
    kept = repository.write_text("docs/visible.md", "visible\n")
    walker = GitIgnoreWalker(repository.root)

    entries = list(walker.walk(topdown=False, ignored=False))
    assert entries[-1].directory == repository.root
    assert all(not row.directory.is_relative_to(repository.root / "ignored") for row in entries)
    assert kept in tuple(walker.iter_files(topdown=False, ignored=False))
    assert not tuple(walker.iter_files("ignored", ignored=False))


def test_walker_rejects_a_policy_for_another_root(tmp_path: Path) -> None:
    child = tmp_path / "child"
    child.mkdir()
    with pytest.raises(ValueError):
        GitIgnoreWalker(child, policy=GitIgnorePolicy(tmp_path))


@pytest.mark.skipif(not shutil.which("git"), reason="Git needed to populate the index")
def test_tracked_ignored_file_remains_discoverable_and_durable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    subprocess.run(["git", "init", "-q", "-b", "master"], check=True)
    (tmp_path / "manuals").mkdir()
    guide = tmp_path / "manuals" / "guide.md"
    guide.write_text("# Guide\n", encoding="utf-8")
    subprocess.run(["git", "add", "manuals/guide.md"], check=True)
    scratch = tmp_path / "manuals" / "scratch.md"
    scratch.write_text("# Scratch\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("manuals/\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("[Guide](manuals/guide.md)\n", encoding="utf-8")
    assert is_gitignored(tmp_path, guide)
    files = collect_project_markdown(root=tmp_path, config=ApplicationConfig())
    assert guide in files and scratch not in files
    ignore = ProjectIgnore.select(tmp_path, ApplicationConfig().ignore)
    assert eligible_paths(ignore=ignore, paths=[guide, scratch]) == {guide}
    assert main(["check", "."]) == 0
    capsys.readouterr()
    excluded = TargetDurabilityPolicy.from_repository(
        ignore=ignore, exclude_patterns=["manuals/**"]
    )
    assert excluded.classify([guide])[guide].mdrepo_excluded
    config = ApplicationConfig.model_validate({"exclude": ["manuals/**"]})
    assert guide not in collect_project_markdown(root=tmp_path, config=config)
    subprocess.run(["git", "rm", "--cached", "--quiet", "manuals/guide.md"], check=True)
    assert main(["check", "."]) == 1
    assert "MDR006" in capsys.readouterr().out

    subprocess.run(["git", "add", "-f", "manuals/guide.md"], check=True)
    monkeypatch.setenv("PATH", "")
    assert guide not in collect_project_markdown(root=tmp_path, config=ApplicationConfig())
