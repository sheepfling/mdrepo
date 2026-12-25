# mdrepo

**mdrepo is a repository-wide Markdown linter.** Run it locally or in CI to catch
links that break on another machine, find pages readers can't reach from your
README, and flag expired or unused policy exceptions.

**Already using rumdl?** Keep it for Markdown formatting, missing files, and
heading fragments. A link to `coverage.html` can pass rumdl's file check on your
machine. If Git ignores the report, mdrepo [flags the link](docs/rules.md#mdr006)
before it breaks in a fresh clone. [Try both checks](docs/adopting.md#verify-the-setup).

[![Python 3.10+][python-badge]][python]
[![License: MIT][license-badge]][license]

Of the [11 built-in rules](#built-in-rules), 8 run by default and 4 offer safe repairs.

- **Links and assets.** Check links, images, and reference definitions for incorrect
  capitalization, machine-specific paths, and targets outside the repository.
- **Documentation structure.** Enable [reachability checks](docs/rules.md#mdr101)
  to find pages with no path from your chosen entry points. Two guides can link
  to each other and still be unreachable from the README.
- **Policy exceptions.** Get a warning when a [rule exception](#structured-exceptions)
  expires. A full check also flags exceptions that no longer suppress a finding.

mdrepo recognizes [nine version control systems](#check-which-files-are-included).
Run it on its own or [pair it with rumdl locally and in CI](docs/adopting.md).

## Quick start

Install [mdrepo from PyPI](https://pypi.org/project/mdrepo/) in a Python 3.10+
virtual environment and run the check at your repository root. The project can
use any language. No configuration file is required.

```bash
python -m pip install --upgrade mdrepo
mdrepo check . --summary
```

The check runs offline by default and leaves your files unchanged.
Run `mdrepo rules --effective` to see what your project enables.

### Preview one repair

Suppose the first line of `README.md` is `[Setup](docs/Setup.md)` and the file is
named `docs/setup.md`. The link may open on your laptop and fail on Linux.
mdrepo reports the exact location and the spelling it found on disk.

```text
README.md:1:9: error MDR005 local target case differs from the filesystem: docs/setup.md
```

Look up the rule and preview its edits to the README.

```bash
mdrepo rules MDR005
mdrepo fix README.md --select MDR005 --dry-run
```

```diff
-[Setup](docs/Setup.md)
+[Setup](docs/setup.md)
```

The preview exits with `1` when it proposes an edit. To write the changes, replace
`--dry-run` with `--diff`, then rerun the check. mdrepo only edits destinations
it can repair unambiguously. Try the [two-file walkthrough](docs/quickstart.md#try-one-repair)
to follow a repair from detection to verification.

### Choose what to check

Missing-file and reachability checks are opt-in. To try either for a single run,
choose the command that fits your project.

```bash
# Find pages unreachable from the default roots (README.md and docs/index.md).
mdrepo check . --set orphans.enabled=true

# Check for missing files when running without rumdl.
mdrepo check . --set links.check-missing-targets=true
```

Run `mdrepo graph --explain docs/guide.md` with an existing page to see a shortest
route from a root or learn why the page is unreachable. You can also
[choose your own starting pages](docs/quickstart.md#choose-what-to-check).

### Check which files are included

Run `mdrepo doctor` to see the project root, workspace, ignore policy, and document
counts. Use `mdrepo doctor path/to/file.md` to
[explain a missing page](docs/rules.md#which-files-did-mdrepo-check).

With [ignore-walk](https://pypi.org/project/ignore-walk/), mdrepo detects Git,
Mercurial, Subversion, Perforce, Breezy, Darcs, Fossil, Sapling, and Jujutsu.
When tracking information is available, a tracked guide stays in the scan even
if it matches the same ignore rule as an untracked draft. Most checkouts need no
setup. See how to [choose a backend](docs/workspaces.md) or
[explain a fallback in CI](docs/workspaces.md#explain-a-fallback).

## Where `mdrepo` fits

mdrepo and [rumdl][rumdl] run independently. Each tool reads its own settings
and reports its own findings. [Test a clean clone](docs/ci-integration.md#reproduce-ci-locally)
or [add CI checks](docs/ci-integration.md#github-actions).

| Question                                                            | Authority                   |
| ------------------------------------------------------------------- | --------------------------- |
| Is the Markdown valid, consistently formatted, and flavor-aware?    | `rumdl`                     |
| Does a relative target or heading fragment exist?                   | `rumdl` `MD057` and `MD051` |
| Do paths stay inside the repository and match the spelling on disk? | `mdrepo`                    |
| Does a link point to an existing file that is ignored or excluded?  | `mdrepo`                    |
| Can readers follow links from an entry page to every guide?         | `mdrepo` (opt-in)           |
| Are policy exceptions justified, current, and still necessary?      | `mdrepo`                    |
| Does a generated documentation site build and route correctly?      | The site build              |
| Does an external URL currently respond?                             | A dedicated network checker |

See the [responsibility guide](docs/responsibility-boundary.md) for details,
including how MkDocs navigation differs from following links between pages.

## Configuration

`mdrepo` searches upward as far as the [workspace root](docs/configuration.md#workspace-ignore-policy).
In the nearest configured directory it loads
`[tool.mdrepo]` from `pyproject.toml`, then `mdrepo.toml`, then `.mdrepo.toml`.
Run `mdrepo config` to see the root, effective settings, and files in
[load order](docs/configuration.md#configuration-files-and-precedence).

A small paired configuration is often enough:

```toml
# mdrepo-doc-example
[tool.rumdl]
flavor = "gfm"
line-length = 100
extend-enable = ["MD029", "MD060"]

[tool.rumdl.MD029]
style = "ordered"

[tool.rumdl.MD060]
style = "aligned"

[tool.rumdl.MD013]
line-length = 100
tables = false

[tool.mdrepo.orphans]
enabled = true
roots = ["README.md", "docs/index.md"]
```

The link-policy defaults are strict and portable. In the normal paired workflow,
`links.check-missing-targets` remains `false` so rumdl `MD057` is the sole authority for ordinary
missing targets. `links.check-durable-targets` remains enabled so existing links cannot silently
point at transient or excluded files.

### Structured exceptions

Exceptions are explicit policy records rather than casual ignore globs:

```toml
[tool.mdrepo.exception-policy]
report-expired = true
report-unused = true
expired-severity = "warning"
unused-severity = "warning"

[[tool.mdrepo.exceptions]]
id = "standalone-changelog"
rule = "MDR101"
path = "CHANGELOG.md"
reason = "Package metadata exposes this file independently of the documentation graph."
expires = 2027-01-01
```

`MDR201` reports expired exceptions. `MDR202` reports exceptions that no longer suppress a finding.
Unknown configuration keys are errors. Repeated `--config` overlays and typed
`--set dotted.key=value` overrides are applied last.

See the [configuration reference](docs/configuration.md) for discovery patterns, link policy, graph
resolution, rule selection, severity overrides, and configuration layering.

This repository is also a complete integration example: see its [`pyproject.toml`](pyproject.toml)
for independent rumdl and mdrepo configuration, and the [CI integration guide](docs/ci-integration.md)
for dependency, hook, and CI setup patterns.

Run mdrepo separately in [nested checkouts](docs/workspaces.md#check-a-nested-workspace).
Virtual environments, tool caches, `build/`, and `dist/` remain excluded. Use `exclude`
for project-specific output. To inspect ignored Markdown, set `respect-gitignore = false`.
Those files stay outside the orphan graph and links to them can still trigger `MDR006`.

## Recommended workflow with rumdl

With [both tools installed](docs/adopting.md#2-install-both-tools), run the same
two read-only checks from the repository root on your machine and in CI.

```bash
rumdl check .
python -m mdrepo check .
```

If either fails, [repair locally](docs/adopting.md#repair-locally), review
the changes, and rerun both checks. Leave missing files and heading fragments
to rumdl. Enable `MDR004` only for standalone missing-file checks.

A green run means the Markdown layer and repository-policy layer are clean. It does not claim that
remote websites respond or that a documentation generator can build the published site.

## CI integration

Commit the tool versions and settings with the workflow. Run the two checks as
separate steps after formatting, tests, and generation. Copy the example for
[GitHub Actions](docs/ci-integration.md#github-actions),
[GitLab CI](docs/ci-integration.md#gitlab-ci), or
[Azure Pipelines](docs/ci-integration.md#azure-pipelines).

## Commands

| Command                              | Purpose                                                          |
| ------------------------------------ | ---------------------------------------------------------------- |
| `mdrepo init`                        | Create a starter mdrepo.toml without overwriting configuration.  |
| `mdrepo doctor [PATH]`               | Show the workspace, ignore backend, file scope, and graph roots. |
| `mdrepo check [PATH ...]`            | Check repository policy without modifying files.                 |
| `mdrepo fix [PATH ...]`              | Apply only source-verified safe fixes.                           |
| `mdrepo fix --dry-run`               | Preview diffs and list findings that need manual review.         |
| `mdrepo fix --diff`                  | Apply fixes and also print unified diffs.                        |
| `mdrepo graph --graph-format FORMAT` | Render the graph as `text`, `json`, or `dot`.                    |
| `mdrepo graph --explain FILE`        | Show a shortest route and pages linking to this document.        |
| `mdrepo rules [ID]`                  | List defaults or get a repair example and command for one ID.    |
| `mdrepo rules [ID] --effective`      | Show configured severity and why a rule is disabled.             |
| `mdrepo config`                      | Print the fully resolved configuration as JSON.                  |

Useful invocation overrides:

```bash
mdrepo check . --select MDR001,MDR005
mdrepo check . --ignore MDR101
mdrepo check . --format github
mdrepo check . --fail-on warning
mdrepo check . --set links.check-missing-targets=true
```

Exit statuses are stable:

- `0`: no visible finding meets `fail-on`;
- `1`: a visible finding meets `fail-on`, or `fix --dry-run` found applicable edits;
- `2`: configuration, invocation, discovery, parsing, or safe-fix failure.

## Built-in rules

Choose an ID for examples and repair steps. The default column shows which rules
run in an unconfigured project and their severity. Selecting a rule leaves its
feature settings unchanged.
If a check stays quiet, try [`mdrepo rules --effective`](docs/rules.md#why-did-a-check-stay-quiet).

| Rule                             | What it flags                                             | Default | Safe fix           |
| -------------------------------- | --------------------------------------------------------- | ------- | ------------------ |
| [`MDR001`](docs/rules.md#mdr001) | Backslashes in a local path                               | Error   | Yes                |
| [`MDR002`](docs/rules.md#mdr002) | Absolute or home-relative paths, file URIs, and `//` URLs | Error   | Root-relative only |
| [`MDR003`](docs/rules.md#mdr003) | A path that leaves the repository                         | Error   | No                 |
| [`MDR004`](docs/rules.md#mdr004) | A missing local file or directory                         | Off     | No                 |
| [`MDR005`](docs/rules.md#mdr005) | Capitalization that differs from the path on disk         | Error   | Yes                |
| [`MDR006`](docs/rules.md#mdr006) | An existing target that is ignored or excluded            | Error   | No                 |
| [`MDR007`](docs/rules.md#mdr007) | A trailing slash on a link to an existing directory       | Error   | Yes                |
| [`MDR100`](docs/rules.md#mdr100) | No eligible documentation entry point                     | Off     | No                 |
| [`MDR101`](docs/rules.md#mdr101) | A page unreachable from any entry point                   | Off     | No                 |
| [`MDR201`](docs/rules.md#mdr201) | An expired exception                                      | Warning | No                 |
| [`MDR202`](docs/rules.md#mdr202) | An unused exception on a full check                       | Warning | No                 |

Rule IDs use the `MDR` namespace so they remain distinct from rumdl's `MD` rules.

## Deliberate boundaries

`mdrepo` does not format Markdown, validate heading anchors, crawl external URLs, parse
arbitrary raw HTML links, or build documentation sites. It can run a version control
client to check ignore rules and tracked files. The
[built-in rule catalog](docs/design.md#extension-seam) is internal. There is no public
plugin API.

## Development

[![Typing: strict Pyright][typing-badge]][typing]
[![Lint: Ruff][ruff-badge]][ruff]
[![pre-commit][pre-commit-badge]][pre-commit]

Read the [Python Engineering Policy](docs/python-engineering-policy.md) and
[contributor guide](CONTRIBUTING.md) before changing mdrepo.
The [specification](docs/sdc/README.md) defines supported behavior.

For a downloaded wheel, pass its path to `python -m pip install`. To install from
source, run `python -m pip install .` in the mdrepo checkout.

To contribute, create a Python 3.10+ environment, install the development
dependencies, and run the same checks as hosted CI.

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m scripts.ci
```

On PowerShell, use `.venv\Scripts\Activate.ps1` to activate the environment. Development versions
are inferred from Git tags; exact release tags retain their tagged version.

`python -m scripts.ci --fix` can rewrite source files and Markdown. When using it,
review the diff and rerun `python -m scripts.ci` to verify the result.

For a broader local compatibility sweep, run `python -m scripts.ci_matrix`. It discovers installed
Python versions from 3.10 through 3.15, creates or refreshes an isolated `.venv-ci-<version>` for
each, installs the development dependencies, and runs the full gate. Missing interpreters are
reported as skipped; install the missing version when you need the complete local sweep.

Hosted CI runs the supported operating-system and Python-version matrix defined in
[`.github/workflows/ci.yml`](.github/workflows/ci.yml). The gate includes compilation, linting,
tests, isolated package validation, type checking, documentation checks, pre-commit validation,
and an `mdrepo` self-check.

For changes to workspace detection or ignore handling, also run
`python -m scripts.ci --native`. This separate [integration suite](CONTRIBUTING.md#native-workspace-checks)
uses real version control clients in disposable checkouts. It runs on Ubuntu for every PR.

## Documentation

- [Quick start and two-file example](docs/quickstart.md)
- [Specification, design, and conformance](docs/sdc/README.md)
- [Rule reference and troubleshooting](docs/rules.md)
- [Responsibility boundary](docs/responsibility-boundary.md)
- [Configuration reference](docs/configuration.md)
- [Workspace detection and backend selection](docs/workspaces.md)
- [Git-ignore semantics and Python API](docs/gitignore.md)
- [Adopting rumdl and mdrepo](docs/adopting.md)
- [CI integration](docs/ci-integration.md)
- [Agent contribution guidance](AGENTS.md)
- [Design notes](docs/design.md)
- [Changelog](CHANGELOG.md)

[license-badge]: https://img.shields.io/badge/license-MIT-blue.svg

[license]: LICENSE

[pre-commit-badge]: https://img.shields.io/badge/pre--commit-enabled-FAB040?logo=pre-commit

[pre-commit]: .pre-commit-config.yaml

[python-badge]: https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white

[python]: https://www.python.org/downloads/

[ruff-badge]: https://img.shields.io/badge/lint-Ruff-D7FF64?logo=ruff&logoColor=261230

[ruff]: https://docs.astral.sh/ruff/

[rumdl]: https://rumdl.dev/

[typing-badge]: https://img.shields.io/badge/typing-strict%20Pyright-3178C6

[typing]: pyproject.toml
