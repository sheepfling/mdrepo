# Adopting rumdl and mdrepo

Run both tools in **the repository whose Markdown you want to check**. A docs-only
repository works too. The examples use Git and Python. For another version control
system, use its checkout command and review [workspace detection](workspaces.md).

- **Setting up a repository?** Start below and commit the setup once.
- **Just cloned a configured repository?** [Install the tools](#2-install-both-tools)
  from the committed dependencies and [run both checks](#4-run-both-checks).
- **Matching a CI failure?** [Reproduce a clean checkout](ci-integration.md#reproduce-ci-locally)
  of the revision the runner checked.

## 1. Inspect the repository

Open a terminal at the top of your checkout. If you need a clone, replace `REPO_URL`
with your repository's Git URL and choose a new directory.

```bash
git clone REPO_URL my-project
cd my-project
```

Run `git rev-parse --show-toplevel` to confirm the root and `git ls-files '*.md'` to
see tracked pages. Decide which generated, archived, or vendored trees belong in scope.
Identify the pages readers start from, such as `README.md` or `docs/index.md`.

Check existing dependency files, lockfiles, `pyproject.toml`, rumdl and mdrepo settings,
pre-commit hooks, and CI jobs. Keep existing settings and add only what is missing.
Check which Python versions are available locally and on the runner.

## 2. Install both tools

If your clone already has `requirements-markdown.txt`, keep its pins and skip to
[environment setup](#set-up-a-local-environment). For a new setup without a
development dependency group, create
**`requirements-markdown.txt`** at the root with these two lines.

```text
mdrepo==0.0.2
rumdl==0.2.79
```

mdrepo supports Python 3.10 and newer. These examples use Python 3.11 locally
and in CI. Keep one set of pins in version control.

**Already using a dependency manager?** Add both tools to the existing development
group, update the lockfile, and use the project's usual sync command locally and in
CI. For a Python package with a `dev` extra that can be `python -m pip install -e ".[dev]"`.
Skip the separate requirements file and replace the install step in the CI examples.

### Set up a local environment

For the requirements file approach, create an environment once per clone.
On macOS or Linux, run the following from the root.

```bash
python3.11 -m venv .venv-markdown
. .venv-markdown/bin/activate
```

On Windows, use PowerShell instead.

```powershell
py -3.11 -m venv .venv-markdown
.\.venv-markdown\Scripts\Activate.ps1
```

With the environment active, install and verify both tools.

```bash
python -m pip install -r requirements-markdown.txt
rumdl --version
python -m mdrepo --version
```

In a new terminal, repeat just the activation step. Reinstall when the pins change.
Add `.venv-markdown/` and `.rumdl_cache/` to `.gitignore` if needed.

Run `python -m mdrepo doctor` locally and in CI to compare the workspace and
document counts. For tracked-file information, install the
[client for your workspace](configuration.md#workspace-ignore-policy).
You can also [choose portable rules or require tracking](workspaces.md#save-a-policy-for-the-team).

## 3. Configure the repository once

Run `python -m mdrepo config` and check `root` and `sources`. If mdrepo already has
configuration, edit it in place. Use [the configuration guide](configuration.md)
for the corresponding `[tool.mdrepo]` tables in an existing `pyproject.toml`.

For a new setup where readers start at `README.md`, create **`mdrepo.toml`**
in the root.

```toml
# mdrepo.toml
include = ["*.md", "**/*.md"]
respect-gitignore = true

[links]
check-missing-targets = false

[orphans]
enabled = true
roots = ["README.md"]
```

Review the file patterns and choose real entry pages. If you have a second
independent entry page, add it to `roots`. To defer reachability checks, omit
the entire `[orphans]` table. Use `exclude` above `[links]` to narrow discovery.

If no configuration exists, you can generate `mdrepo.toml` with
`python -m mdrepo init --orphan-root README.md` instead of writing it by hand.
Review the generated scope and roots before committing it.

Keep ordinary missing files and heading fragments with rumdl (`MD057` and `MD051`).
Leave mdrepo's `MDR004` off in this workflow. Each tool reads its own settings,
so review exclusions in both.

If rumdl has no configuration, these tables can be the entire **`pyproject.toml`**
at the root, even in a non-Python repository.

```toml
# pyproject.toml
[tool.rumdl]
line-length = 100
extend-enable = ["MD060"]

[tool.rumdl.MD060]
style = "aligned"

[tool.rumdl.MD013]
line-length = 100
tables = false
```

This aligns table pipes in the source while keeping the 100-character prose limit.
If rumdl is already configured, merge any desired rules into the existing settings.

## 4. Run both checks

From the checkout root, finish formatting, tests, and documentation generation first.
Run each command separately so you can see both results.

```bash
rumdl check .
python -m mdrepo check .
```

Both commands are read-only. Both should exit `0`. A successful mdrepo check
can be silent. Run `python -m mdrepo check . --summary` for counts.

### Verify the setup

In a scratch Git repository, [install both tools](#2-install-both-tools) and
[use the example settings](#3-configure-the-repository-once). Create two files.

**`README.md`**

```markdown
# Start

[Guide](docs/guide.md)
```

**`docs/guide.md`**

```markdown
# Guide
```

Run `rumdl check .` and `python -m mdrepo check .`. Both should pass.
Try each change separately and rerun both checks after each one.

1. **Missing file.** Append a blank line and `[Missing](missing.md)` to the README.
   Only rumdl reports the missing file (`MD057`). Remove the added lines.
2. **Ignored report.** Create `coverage.html` in the root and add its name to
   `.gitignore`. Append a blank line and `[Coverage](coverage.html)` to the README.
   Locally, rumdl finds the file and only mdrepo flags the link ([MDR006](rules.md#mdr006)).
   In a fresh clone without the report, rumdl catches the missing file (`MD057`).
   Remove the added lines from the README.
3. **Unreachable page.** Add `unlinked.md` containing `# Unlinked`. Only mdrepo
   reports the unreachable page ([MDR101](rules.md#mdr101)). Link it from the
   README and rerun both checks. Both should pass again.

### Repair locally

For formatting, run `rumdl check --fix .` and inspect `git diff`. Then preview
repository edits with `python -m mdrepo fix . --dry-run --format text`. Exit `1`
can mean a proposed edit or a finding that needs attention. Apply only reviewed
edits, for example `python -m mdrepo fix README.md --diff`. Review the diff again
and rerun both read-only checks. See [troubleshooting](rules.md#which-files-did-mdrepo-check)
if a page is missing from the scan.

## 5. Share the workflow

Add the [GitHub Actions](ci-integration.md#github-actions),
[GitLab CI](ci-integration.md#gitlab-ci), or [Azure Pipelines](ci-integration.md#azure-pipelines)
steps to your repository. Review `git status --short`. Commit the dependency file
or lockfile, both tools' settings, relevant ignore rules, CI changes, and intended
Markdown edits. Leave the virtual environment and caches out of Git.

[Check the committed tree locally](ci-integration.md#reproduce-ci-locally), then push
your branch and open the CI run for that revision. Verify that both checks ran and
passed. Subsequent clones only need the install and check steps.
