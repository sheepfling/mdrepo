# CI integration

Use the same committed settings, tool versions and checkout root on a workstation
and on a runner. Start with [one-time repository setup](adopting.md) if you
haven't configured the tools yet.

- [Test a clean checkout locally](#reproduce-ci-locally)
- [Choose a workspace policy for CI](#choose-a-workspace-policy-for-ci)
- [GitHub Actions](#github-actions) · [GitLab CI](#gitlab-ci) · [Azure Pipelines](#azure-pipelines)
- [Local pre-commit hooks](#pre-commit-integration) · [Different results in CI](#different-results-in-ci)

## Installation

The jobs below use Python 3.11 and the
[committed requirements-markdown.txt](adopting.md#2-install-both-tools).
They work in a repository with no Python package. If you already manage tools in a
locked development group, use its install command everywhere instead.

1. Check out the revision under test, including the Markdown, linked assets and
   configuration. Start in **your repository root**. If the job checks out several
   repositories, set the working directory to the one being checked.
2. Install the committed dependencies on the runner. A local virtual environment,
   a wheel on a developer's machine and uncommitted files won't travel with Git.
3. Finish your normal formatting, tests and generation. If another job creates
   required files, restore its artifacts at the expected paths before checking.
4. Run the two [read-only checks](#invocation-contract) as separate steps. Keep
   initialization and repairs local. The runner should fail on either tool's errors.

## Reproduce CI locally

After committing your changes, run this from your repository root on macOS or
Linux. Choose an unused sibling directory. The clone contains the checked-out
commit and leaves local edits and untracked files behind.

```bash
git clone --no-local . ../markdown-ci-check
cd ../markdown-ci-check
git rev-parse HEAD
python3.11 -m venv .venv-markdown
. .venv-markdown/bin/activate
python -m pip install -r requirements-markdown.txt
# Run the project's normal formatting, tests and generation here.
rumdl check .
python -m mdrepo check .
```

On Windows use the [PowerShell environment commands](adopting.md#set-up-a-local-environment)
in place of the two virtual environment lines. For a hosted failure, compare
`git rev-parse HEAD` with the runner's revision. Fetch and check out that exact
revision before installing if it differs, including a pull request's test merge
when applicable. A clean clone still uses your local OS and Git settings.

## Choose a workspace policy for CI

The [example pin](adopting.md#2-install-both-tools) predates automatic workspace
detection. On builds with this feature, run `python -m mdrepo doctor --format json`
in both checkouts. Compare the [backend and fallback reason](workspaces.md#explain-a-fallback).

**Full checkout.** Keep the version control metadata and put the
[matching client](configuration.md#workspace-ignore-policy) on the runner's `PATH`.
To fail the job if tracking information is unavailable, use the
[shared policy](workspaces.md#save-a-policy-for-the-team) or change just the
mdrepo check step.

```bash
python -m mdrepo check . --set 'ignore={mode="auto",membership="require-membership"}'
```

**Source export or runner without a client.** Use portable rules in both places
if losing tracked-file information is acceptable. For a non-Git export without
checkout markers, [name the scheme explicitly](workspaces.md#choose-a-specific-version-control-system).

## GitHub Actions

For a new workflow, save this as **`.github/workflows/markdown.yml`**. If your
existing job already checks out the repository and installs the tools, append
just the two named check steps after any generation.

```yaml
name: Markdown

on: [push, pull_request]

permissions:
  contents: read

jobs:
  markdown:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.11"
      - name: Install Markdown tools
        run: python -m pip install -r requirements-markdown.txt
      - name: Check Markdown with rumdl
        id: rumdl
        run: rumdl check .
      - name: Check repository links with mdrepo
        if: success() || (failure() && steps.rumdl.outcome == 'failure')
        run: python -m mdrepo check .
```

The [step condition](https://docs.github.com/en/actions/reference/workflows-and-actions/expressions#failure-with-conditions)
lets mdrepo report findings even when rumdl fails. A failed install skips the checks.
After pushing, open **Actions → Markdown** for the revision and inspect both steps.
For inline annotations, append `--format github` to the mdrepo command.

## GitLab CI

In **`.gitlab-ci.yml`**, these two jobs share installation steps through
[`extends`](https://docs.gitlab.com/ci/yaml/#extends). Each runs in its own
checkout. In an existing pipeline, select a stage after the required build and
test jobs and make any generated inputs available to both.

```yaml
.markdown:
  stage: test
  image: python:3.11-slim
  before_script:
    - python -m pip install -r requirements-markdown.txt

rumdl:
  extends: .markdown
  script:
    - rumdl check .

mdrepo:
  extends: .markdown
  script:
    - python -m mdrepo check .
```

## Azure Pipelines

Save this as **`azure-pipelines.yml`** or reuse the relevant steps in your
pipeline. Set the trigger to your branch. The
[step condition](https://learn.microsoft.com/en-us/azure/devops/pipelines/process/conditions)
runs the second check even if the first fails.

```yaml
trigger:
  - main

pool:
  vmImage: ubuntu-latest

steps:
  - checkout: self
  - task: UsePythonVersion@0
    inputs:
      versionSpec: "3.11"
  - script: python -m pip install -r requirements-markdown.txt
    displayName: Install Markdown tools
  - script: rumdl check .
    displayName: Check Markdown with rumdl
  - script: python -m mdrepo check .
    displayName: Check repository links with mdrepo
    condition: succeededOrFailed()
```

## Different results in CI

Run these commands in the failing job and in the local clone. Compare the
revision, working directory, versions and loaded configuration.

```bash
git rev-parse HEAD
git rev-parse --show-toplevel
python --version
rumdl --version
python -m mdrepo --version
python -m mdrepo config
```

- **A target exists only locally.** Use `git ls-files -- path/to/file` to check
  the committed spelling. Check for an untracked file, a sparse checkout, a
  missing submodule or a skipped generation step. A case-sensitive runner can
  expose a spelling mismatch hidden by a local filesystem.
- **Different pages are checked.** Verify the job's working directory, both tools'
  exclusions and any machine-specific ignores. On builds with
  [workspace detection](configuration.md#workspace-ignore-policy), compare the root,
  backend and fallback reason from `mdrepo doctor path/to/page.md` in both environments.
  Check out each nested project and run its checks from its own root.
- **A command is missing.** Check the install log and active environment. Use
  `rumdl` from that environment and the same `python` for pip and mdrepo.

## Pre-commit integration

For optional local checks, add these hooks to **`.pre-commit-config.yaml`**.
Activate the environment containing both tools, install pre-commit using your
project's normal process and run `pre-commit install` once per clone. Test with
`pre-commit run --all-files`.

```yaml
repos:
  - repo: local
    hooks:
      - id: rumdl
        name: Check Markdown with rumdl
        entry: rumdl check .
        language: system
        pass_filenames: false
        always_run: true
      - id: mdrepo
        name: Check repository links with mdrepo
        entry: python -m mdrepo check .
        language: system
        pass_filenames: false
        always_run: true
```

Both hooks check the whole configured tree, even when the only change deletes
a linked asset. They rely on the active environment. Keep the remote checks
in CI so a skipped local hook cannot bypass them.

## Invocation contract

`rumdl check .` checks document formatting, ordinary missing files and heading
fragments. `python -m mdrepo check .` checks repository policy independently.
Neither invokes the other. Leave `links.check-missing-targets` off when using both.

Use each command's exit status. For mdrepo, the meanings are as follows.

- `0` when no visible finding meets `fail-on` and a preview proposes no edits.
- `1` when a visible finding meets `fail-on` or a preview proposes any edit.
- `2` for configuration, invocation, discovery, parsing or safe-fix failures.

For [local repairs](adopting.md#repair-locally), `mdrepo fix . --dry-run --format text`
previews edits without writing. Diffs go to stdout. Counts and manual findings go
to stderr. With `check` or `fix`, skipped-check notices go to stderr even when
requesting JSON diagnostics.

## Configuration and discovery

Run CI at the checkout root. Use `mdrepo config` to verify the root and
[configuration load order](configuration.md#configuration-files-and-precedence).
For `check`, `fix` and `doctor`, an existing first input can start discovery in a
nested project. Set `--root` to pin the project. An explicit `--config` adds an
overlay without changing the root.

Explicit document paths are relative to the working directory unless you set `--root`.
From `docs/`, `mdrepo check .` selects that subtree. Use `mdrepo check` without a
path to check the entire discovered project. The same scope rules apply to `fix`.

`mdrepo` performs four distinct operations:

1. **Markdown discovery** selects regular, non-symlink Markdown files using `include` and `exclude`.
2. **Link-target validation** checks local destinations for portability, repository boundaries, and
   optionally missing targets.
3. **Case-sensitivity checks** compare local path spelling with the exact on-disk spelling.
4. **Orphan detection** optionally builds a document graph from configured `orphans.roots` and
   reports documents unreachable from those entry points.

For a notes repository, you can keep both tools in **one `pyproject.toml`** as an
alternative to the separate `mdrepo.toml` in the adoption guide. Each tool reads
its own table. This example excludes scratch directories from mdrepo.

```toml
# mdrepo-doc-example
[tool.rumdl]
line-length = 100
extend-enable = ["MD060"]

[tool.rumdl.MD060]
style = "aligned"

[tool.rumdl.MD013]
line-length = 100
tables = false

[tool.mdrepo]
include = ["*.md", "**/*.md"]
respect-gitignore = true
exclude = [
    "inbox/**",
    "artifacts/**",
    "build/**",
    "dist/**",
    ".venv*/**",
    ".pytest_cache/**",
    ".ruff_cache/**",
]

[tool.mdrepo.links]
check-missing-targets = false
check-case = true

[tool.mdrepo.orphans]
enabled = false
```

This keeps link and case policy enabled while deferring orphan cleanup for historical content.
To enable orphan detection, replace the existing `[tool.mdrepo.orphans]` table
with one that names your actual entry documents.

```toml
[tool.mdrepo.orphans]
enabled = true
roots = ["README.md", "docs/index.md"]
```

Discovery applies [workspace ignore rules](workspaces.md) alongside `include` and
`exclude`. In Git, check [global ignores and repository excludes](gitignore.md#semantics)
when results vary across machines. Set `respect-gitignore = false` to inspect ignored
sources. They stay outside the graph and links to them can still trigger
[MDR006](rules.md#mdr006). Explicit paths still respect `include` and `exclude`.
Symlinks stay outside the document set.
