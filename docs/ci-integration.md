# CI integration

This guide documents `mdrepo` as a standalone repository-policy check. It does not require,
invoke, or configure another formatter or repository tool.

This repository is itself a working integration example: its `pyproject.toml` contains independent
`[tool.rumdl]` and `[tool.mdrepo]` tables, its pre-commit files show both hook modes, and its
GitHub Actions workflow runs the same provider-neutral validation runner used locally.

For a step-by-step workflow that preserves an existing repository's settings, see
[Adopting rumdl and mdrepo](adopting.md). This page provides reusable CI commands and examples.

The important integration rule is sequencing: run formatters, tests, and generated-artifact steps
first, then run the final read-only checks from the repository root:

This repository enables rumdl `MD029` with `style = "ordered"` and rumdl `MD060` with
`style = "aligned"` in `pyproject.toml`. The local pre-commit hook runs rumdl with `--fix`, and
the CI runner's `--fix` mode applies the same step before its read-only checks.

```bash
rumdl check --fix .
python -m mdrepo fix .
python -m pytest
# build and validate generated artifacts, if applicable
rumdl check .
python -m mdrepo check .
```

`python -m mdrepo check .` is repository-root and configuration sensitive. Running it from a
subdirectory, before generated files are produced, or before formatters finish can validate a
different tree or configuration than the one CI ultimately publishes.

## Installation

Pin `mdrepo` in the consuming project's development dependencies:

```toml
[project.optional-dependencies]
dev = [
    "mdrepo==0.0.1",
    "rumdl>=0.2.49,<0.3",
]
```

The version pin in this guide is a released consumer baseline, not a source-tree or development
version. Update the pin when selecting a different release, and update the matching pre-commit pin
below at the same time.

Install it into the interpreter used by CI:

```bash
python -m pip install -e ".[dev]"
```

## Invocation contract

Run from the repository root. The reliable cross-platform command is:

```bash
python -m mdrepo check .
```

The check is read-only. `mdrepo fix .` may modify Markdown files. Use
`mdrepo fix . --dry-run --format text` to preview changes without writing. Only diffs go
to stdout. The preview sends counts and manual findings to stderr. With `check` or
`fix`, skipped-check notices go to stderr even when you request JSON diagnostics.
Diffs require text output.

Use the exit status to decide whether to fail the job.

- `0` when no visible finding meets `fail-on` and a preview proposes no edits.
- `1` when a visible finding meets `fail-on` or a preview proposes any edit.
- `2` for configuration, invocation, discovery, parsing, or safe-fix failures.

The module command works identically in Windows PowerShell, macOS shells, and Linux shells. Using
`python -m` selects the interpreter that owns the installed package and avoids dependence on a
globally discoverable executable:

```powershell
# Windows PowerShell
python -m mdrepo check .
```

```bash
# macOS or Linux
python3 -m mdrepo check .
```

## Configuration and discovery

Run CI at the checkout root. Discovery searches upward from the working directory.
For `check`, `fix` and `doctor` with an existing first input, it starts at that directory
or the file's parent. These markers identify the project.

1. `pyproject.toml` containing `[tool.mdrepo]`;
2. `mdrepo.toml`;
3. `.mdrepo.toml`;
4. a `.git` entry as a root fallback.

An explicit `--config` file is an additional overlay and does not change the discovered project
root. Use `--root` when intentionally selecting another repository.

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

For a notes repository, make the scope explicit. The rumdl and mdrepo tables can live together in
the same `pyproject.toml`, but each tool reads only its own table:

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
Enable orphan detection after choosing deliberate entry documents:

```toml
[tool.mdrepo.orphans]
enabled = true
roots = ["README.md", "docs/index.md"]
```

Markdown discovery respects the [portable Git-ignore policy](gitignore.md) by default in addition to
`include` and `exclude`. Set `respect-gitignore = false` only when generated, scratch, vendor, or
legacy Markdown must be inspected explicitly. With durable-target checking enabled, `MDR006` applies
the same policy, including conventional global ignores and repository `info/exclude`, to existing
linked targets. When orphan analysis is enabled, Git-ignored Markdown documents are omitted from the
graph so they cannot create reachability or orphan noise. Explicit file and directory selections
remain constrained by the resolved `include`/`exclude` policy. Symlinks are not admitted to the
discovered document set.

## Pre-commit integration

For a published release, use a local hook with a pinned PyPI dependency. `pre-commit` creates an
isolated environment and installs `mdrepo` into it:

```yaml
repos:
  - repo: local
    hooks:
      - id: mdrepo
        name: mdrepo repository policy
        entry: mdrepo check .
        language: python
        additional_dependencies:
          - mdrepo==0.0.1
        pass_filenames: false
        always_run: true
```

For an editable checkout or a repository that already installs its development tools, use a local
system hook instead:

```yaml
repos:
  - repo: local
    hooks:
      - id: mdrepo
        name: mdrepo repository policy
        entry: python -m mdrepo check .
        language: system
        types: [markdown]
        pass_filenames: false
        always_run: true
```

Both forms are read-only. They run from the repository root, check the complete configured
document set, and return a nonzero status for policy findings or configuration failures. Use one
form per consuming repository; the PyPI-backed form is the reproducible choice for released
versions. The system form is convenient during local development, but its `python` command must
resolve to the environment where `mdrepo` is installed; activate that environment before running
pre-commit.

## GitHub Actions

The examples below install the published `mdrepo==0.0.1` baseline, which requires Python 3.11 or
newer. Keep the interpreter compatible with the version pinned by your project.

This minimal job runs from the checkout root and uses the same interpreter for installation and
validation:

```yaml
name: Markdown repository policy

on:
  push:
  pull_request:

jobs:
  mdrepo:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: python -m pip install --upgrade pip
      - run: python -m pip install -e ".[dev]"
      - run: rumdl check .
      - run: python -m mdrepo check .
```

Keep the working directory at the checkout root unless `--root` intentionally selects another
repository. Add the project's own formatter, test, and documentation-linter steps before the final
`mdrepo` command; `mdrepo` neither invokes nor depends on them.

## GitLab CI

Add the check commands to an existing Python job where possible. This standalone example uses the
same released development dependencies as the GitHub Actions example:

```yaml
stages:
  - quality

markdown-policy:
  stage: quality
  image: python:3.11-slim
  before_script:
    - python -m pip install --upgrade pip
    - python -m pip install -e ".[dev]"
  script:
    - rumdl check .
    - python -m mdrepo check .
```

GitLab runs scripts from the checked-out project directory by default. Keep generated-file,
formatter, and test commands before these read-only checks.

## Azure Pipelines

This job also uses Python 3.11 for the released `mdrepo==0.0.1` baseline:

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
      addToPath: true
  - script: |
      python -m pip install --upgrade pip
      python -m pip install -e ".[dev]"
    displayName: Install Markdown tools
  - script: rumdl check .
    displayName: Check Markdown style
  - script: python -m mdrepo check .
    displayName: Check repository Markdown policy
```

Add project-specific build, formatter, and test steps before the two policy checks. In an existing
pipeline, reuse its setup and dependency steps instead of duplicating them.
