# mdrepo

[![Python 3.10+][python-badge]][python]
[![License: MIT][license-badge]][license]
[![Typing: strict Pyright][typing-badge]][typing]
[![Lint: Ruff][ruff-badge]][ruff]
[![pre-commit][pre-commit-badge]][pre-commit]

`mdrepo` checks Markdown links against the files in your repository. It catches
machine-local paths, incorrect capitalization and links into ignored directories.
It can also find pages readers cannot reach from your README and flag stale exceptions.
It works offline by default and runs alongside [rumdl][rumdl].

**Use your existing ignore rules.** With [ignore-walk](https://pypi.org/project/ignore-walk/),
mdrepo detects Git, Mercurial, Subversion, Perforce, Breezy, Darcs, Fossil, Sapling
and Jujutsu workspaces. When it can tell which files are tracked, a tracked guide
stays in the scan even if it matches the same ignore rule as an untracked draft.
Most checkouts need no setup. You can also [choose a backend](docs/workspaces.md).

**Adding both tools to a repository?** Start with the [local setup](docs/adopting.md),
then [test a clean clone](docs/ci-integration.md#reproduce-ci-locally) and
[add the CI steps](docs/ci-integration.md#github-actions). This also works for
repositories without a Python package.

## Quick start

Use an active virtual environment. Choose one installation method.

- **Published release** — Run `python -m pip install --upgrade mdrepo`.
- **Downloaded wheel** — Run `python -m pip install` followed by the path to the `.whl` file.
- **Source checkout** — Run `python -m pip install .` in the mdrepo checkout.

This checkout supports Python 3.10 and newer. Older releases require Python 3.11
and may lack newer commands. If `mdrepo --help` does not list `doctor`, use a
current wheel or install from this checkout.

### Check without writing

From the root of the repository you want to check, run these commands.
No configuration file is required.

```bash
mdrepo doctor
mdrepo check . --summary
```

Check the root, ignore policy and document count first. In a Git checkout with
Git and its index available, look for these lines in the `doctor` output.

```text
Workspace root: /projects/example
Ignore policy: git (git-hybrid, mode=auto)
```

If the [backend differs in CI](docs/workspaces.md#explain-a-fallback), compare
the fallback reason on both machines. If a file is missing from the scan,
run `mdrepo doctor path/to/file.md` to see why. To trace how readers can reach a page,
run `mdrepo graph --explain path/to/file.md`. See the
[troubleshooting examples](docs/rules.md#which-files-did-mdrepo-check).

### Preview one repair

Try the [two-file example](docs/quickstart.md#try-one-repair) in a fresh directory
or use the file and rule ID from your own check. For example, if `docs/guide.md`
exists, `MDR002` can turn a root-relative link in `README.md` into a portable one.

```bash
mdrepo rules MDR002
mdrepo fix README.md --dry-run
```

```diff
-[Guide](/docs/guide.md)
+[Guide](docs/guide.md)
```

The preview sends the diff to stdout and manual findings to stderr. Exit `1` is
expected when an edit is available. With no diff, check stderr for the finding.
To **write** the reviewed edits to that file, run `mdrepo fix README.md --diff`.
Then run `mdrepo check . --summary` again.
If your project defaults to JSON or GitHub output, add `--format text` to the
rule lookup and both fix commands.

Missing-file and orphan checks default to off. See [how to enable them](docs/quickstart.md#choose-what-to-check)
or [pair mdrepo with rumdl](docs/adopting.md).

## Where `mdrepo` fits

> `rumdl` validates Markdown **as documents**. `mdrepo` validates Markdown references **as
> relationships inside a repository**.

| Question                                                                       | Authority                   |
| ------------------------------------------------------------------------------ | --------------------------- |
| Is the Markdown valid, consistently formatted, and flavor-aware?               | `rumdl`                     |
| Does a relative target or heading fragment exist?                              | `rumdl` `MD057` and `MD051` |
| Are local paths portable, root-bounded, and cased exactly like the filesystem? | `mdrepo`                    |
| Is each page reachable from a configured documentation root?                   | `mdrepo`                    |
| Are policy exceptions justified, current, and still necessary?                 | `mdrepo`                    |
| Does a generated documentation site build and route correctly?                 | The site build              |
| Does an external URL currently respond?                                        | A dedicated network checker |

The tools are independent. `mdrepo` does not invoke rumdl, consume its diagnostics, interpret its
inline suppressions, or forward its configuration. Each tool owns its own rules, configuration,
output, and exit status.

See the [complete responsibility boundary](docs/responsibility-boundary.md) for overlap policy,
MkDocs guidance, guarantees, and non-goals.

## What the focused tool adds

| Capability            | What it protects against                                                 |
| --------------------- | ------------------------------------------------------------------------ |
| Portable destinations | Backslashes, local absolute paths, and disallowed root-relative paths    |
| Repository boundaries | Local destinations that resolve outside the configured root              |
| Exact path case       | Links that pass on case-insensitive filesystems and fail on Linux        |
| Durable local targets | Existing links to ignored or mdrepo-excluded files                       |
| Rooted document graph | Pages disconnected from configured roots                                 |
| Structured exceptions | Anonymous ignores, expired waivers, and stale policy debt                |
| Conservative fixing   | Ambiguous edits, overlapping replacements, and changed CRLF line endings |

Safe fixes are applied only when the source span is verified and the replacement is unambiguous.
Writes are atomic, and existing CRLF line endings are preserved.

Orphan analysis is generic Markdown graph reachability. It is *not* the same as membership in an
MkDocs `nav` tree. An optional `mkdocs.yml` file configures an MkDocs documentation site, and its
`nav` section is the publication membership/order authority; rumdl `MD074` owns that
site-generator-specific check. Use `MDR101` for repository-link reachability, or disable it when
MkDocs navigation is the only discoverability policy.

## Configuration

`mdrepo` searches upward as far as the [workspace root](docs/configuration.md#workspace-ignore-policy).
In the nearest configured directory it loads
`[tool.mdrepo]` from `pyproject.toml`, then `mdrepo.toml`, then `.mdrepo.toml`.
Run `mdrepo config` to see the root, effective settings and files in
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
Virtual environments, tool caches, `build/` and `dist/` remain excluded. Use `exclude`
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
the changes and rerun both checks. Leave missing files and heading fragments
to rumdl. Enable `MDR004` only for standalone missing-file checks.

A green run means the Markdown layer and repository-policy layer are clean. It does not claim that
remote websites respond or that a documentation generator can build the published site.

## CI integration

Commit the tool versions and settings with the workflow. Run the two checks as
separate steps after formatting, tests and generation. Copy the example for
[GitHub Actions](docs/ci-integration.md#github-actions),
[GitLab CI](docs/ci-integration.md#gitlab-ci) or
[Azure Pipelines](docs/ci-integration.md#azure-pipelines).

## Commands

| Command                              | Purpose                                                         |
| ------------------------------------ | --------------------------------------------------------------- |
| `mdrepo init`                        | Create a starter mdrepo.toml without overwriting configuration. |
| `mdrepo doctor [PATH]`               | Show the workspace, ignore backend, file scope and graph roots. |
| `mdrepo check [PATH ...]`            | Check repository policy without modifying files.                |
| `mdrepo fix [PATH ...]`              | Apply only source-verified safe fixes.                          |
| `mdrepo fix --dry-run`               | Preview diffs and list findings that need manual review.        |
| `mdrepo fix --diff`                  | Apply fixes and also print unified diffs.                       |
| `mdrepo graph --graph-format FORMAT` | Render the graph as `text`, `json`, or `dot`.                   |
| `mdrepo graph --explain FILE`        | Show a shortest route and pages linking to this document.       |
| `mdrepo rules [ID]`                  | List defaults or get a repair example and command for one ID.   |
| `mdrepo rules [ID] --effective`      | Show configured severity and why a rule is disabled.            |
| `mdrepo config`                      | Print the fully resolved configuration as JSON.                 |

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

Choose an ID for examples, default settings and repair steps. A fix requires a verified
destination. Selecting a rule leaves its feature settings unchanged.
If a check stays quiet, try [`mdrepo rules --effective`](docs/rules.md#why-did-a-check-stay-quiet).

| Rule                             | Purpose                                                      |           Safe fix |
| -------------------------------- | ------------------------------------------------------------ | -----------------: |
| [`MDR001`](docs/rules.md#mdr001) | Backslash in a local destination                             |                Yes |
| [`MDR002`](docs/rules.md#mdr002) | Machine-, protocol-, or repository-root-absolute destination | Root-relative only |
| [`MDR003`](docs/rules.md#mdr003) | Local destination escapes the repository root                |                 No |
| [`MDR004`](docs/rules.md#mdr004) | Standalone missing-target check, off by default              |                 No |
| [`MDR005`](docs/rules.md#mdr005) | Path spelling differs from exact on-disk case                |                Yes |
| [`MDR006`](docs/rules.md#mdr006) | Existing local target is ignored or mdrepo-excluded          |                 No |
| [`MDR007`](docs/rules.md#mdr007) | Existing local directory destination has a trailing slash    |                Yes |
| [`MDR100`](docs/rules.md#mdr100) | No configured orphan-graph root exists                       |                 No |
| [`MDR101`](docs/rules.md#mdr101) | Markdown document is unreachable from all roots              |                 No |
| [`MDR201`](docs/rules.md#mdr201) | Structured exception is expired                              |                 No |
| [`MDR202`](docs/rules.md#mdr202) | Structured exception is unused                               |                 No |

Rule IDs use the `MDR` namespace so they remain distinct from rumdl's `MD` rules.

## Deliberate boundaries

`mdrepo` does not format Markdown, validate heading anchors, crawl external URLs, parse
arbitrary raw HTML links or build documentation sites. It can run a version control
client to check ignore rules and tracked files. The
[built-in rule catalog](docs/design.md#extension-seam) is internal. There is no public
plugin API.

## Development

Read the [Python Engineering Policy](docs/python-engineering-policy.md) and
[contributor guide](CONTRIBUTING.md) before changing mdrepo.
The [specification](docs/sdc/README.md) defines supported behavior.

Create a Python 3.10 or newer environment, install the development dependencies, and run the same
read-only gate used by hosted CI:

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
- [Specification, design and conformance](docs/sdc/README.md)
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
