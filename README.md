# mdrepo

[Specification, design and conformance](docs/sdc/README.md)

> **Portable links. Reachable docs. Exceptions that do not quietly live forever.**

[![Python 3.10+][python-badge]][python]
[![License: MIT][license-badge]][license]
[![Typing: strict Pyright][typing-badge]][typing]
[![Lint: Ruff][ruff-badge]][ruff]
[![pre-commit][pre-commit-badge]][pre-commit]

Most Markdown linters stop at the file boundary. `mdrepo` starts at the repository boundary.

`mdrepo` is a focused Python 3.10+ CLI for policies that require cross-platform filesystem
semantics or a view of the complete documentation set. It complements [rumdl][rumdl] rather than
replacing it.

It catches repository-level problems such as:

- backslash links and machine-local absolute paths;
- links that escape the repository root;
- path spelling that differs from exact on-disk case;
- Markdown pages unreachable from configured entry documents;
- expired exceptions and exceptions that no longer suppress anything.

`mdrepo` is deterministic and offline. It performs no HTTP crawl, documentation-site build,
Node.js or npm orchestration, subprocess wrapping, or public plugin discovery.

## Quick start

From the mdrepo checkout, install the command. Switch to the repository you want
to check. Both inspection commands below leave your files unchanged.

```bash
uv tool install .
cd /path/to/repository
mdrepo doctor
mdrepo check . --summary
```

Check the project root and document count first. If a file is missing from the scan,
run `mdrepo doctor path/to/file.md` to see why. To trace how readers can reach a page,
run `mdrepo graph --explain path/to/file.md`. See the
[troubleshooting examples](docs/rules.md#which-files-did-mdrepo-check).

Use the ID from a finding to get a repair example and a read-only command in the terminal.
The [rule reference](docs/rules.md) covers settings and edge cases.
Preview edits before applying them.

```bash
mdrepo rules MDR007
mdrepo fix . --dry-run
```

The preview sends diffs to stdout and findings that need manual review to stderr.
It exits with `1` if it proposes edits or a finding meets the failure threshold.
An empty diff with exit `1` means you need to review the reported finding.
After reviewing the diff, run `mdrepo fix .` and then `mdrepo check .` in the same directory.
For a new project, `mdrepo init` creates an optional starter configuration.
See [adoption](docs/adopting.md) for choosing entry pages and pairing with rumdl.

To check the mdrepo checkout itself during development, run `uv sync --extra dev`
and `uv run python -m mdrepo check .` there.

Diagnostics are stable and source-located:

```text
docs/setup.md:24:15: error MDR001 local destination uses backslashes instead of POSIX '/' separators
  fix: normalize the local destination to a POSIX relative path
notes.md:1:1: error MDR101 Markdown document is unreachable from every configured graph root
  hint: Link the document into the graph or add a narrow structured exception.
```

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
| Durable local targets | Existing links to Git-ignored or mdrepo-excluded files                   |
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

`mdrepo` searches upward for the nearest configured directory. There it loads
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

Discovery skips Markdown matched by the [portable Git-ignore policy](docs/gitignore.md)
and common transient locations such as virtual environments, tool caches, `build/` and `dist/`. Use
top-level `exclude` patterns for project-specific generated or legacy trees. Set
`respect-gitignore = false` only when ignored Markdown should be inspected explicitly; those files
remain outside the orphan graph, and links to them can still receive `MDR006`.

## Recommended workflow with rumdl

Run rumdl's configured document formatting first, then repository-policy fixes, and finish with
read-only checks:

```bash
uvx rumdl check --fix .
mdrepo fix .
uvx rumdl check .
python -m mdrepo check .
```

In CI, keep the two authorities visible and independent:

```bash
rumdl check .
python -m mdrepo check . --format github
```

A green run means the Markdown layer and repository-policy layer are clean. It does not claim that
remote websites respond or that a documentation generator can build the published site.

## CI integration

See the [CI integration guide](docs/ci-integration.md) for `mdrepo`'s standalone installation,
root and configuration contract, mutation ordering, exclusions, platform commands, exit codes,
and a minimal GitHub Actions job.

`MDR004` is available as a standalone missing-target fallback, but it remains disabled in the normal
rumdl workflow to avoid duplicate ownership and duplicate diagnostics.

## Commands

| Command                              | Purpose                                                         |
| ------------------------------------ | --------------------------------------------------------------- |
| `mdrepo init`                        | Create a starter mdrepo.toml without overwriting configuration. |
| `mdrepo doctor [PATH]`               | Show configuration sources, file scope and eligible roots.      |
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
| [`MDR006`](docs/rules.md#mdr006) | Existing local target is Git-ignored or mdrepo-excluded      |                 No |
| [`MDR007`](docs/rules.md#mdr007) | Existing local directory destination has a trailing slash    |                Yes |
| [`MDR100`](docs/rules.md#mdr100) | No configured orphan-graph root exists                       |                 No |
| [`MDR101`](docs/rules.md#mdr101) | Markdown document is unreachable from all roots              |                 No |
| [`MDR201`](docs/rules.md#mdr201) | Structured exception is expired                              |                 No |
| [`MDR202`](docs/rules.md#mdr202) | Structured exception is unused                               |                 No |

Rule IDs use the `MDR` namespace so they remain distinct from rumdl's `MD` rules.

## Integration

See the [adoption guide](docs/adopting.md) for adding rumdl and mdrepo to an existing repository.
The [CI integration guide](docs/ci-integration.md) covers repository-root requirements,
configuration discovery, exclusions, mutation ordering, provider examples, exit codes, and
pre-commit setup.

## Deliberate boundaries

`mdrepo` does not format Markdown, validate heading anchors, crawl external URLs, parse
arbitrary raw HTML links, build documentation sites, or invoke other tools. The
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

## Documentation

- [Rule reference and troubleshooting](docs/rules.md)
- [Responsibility boundary](docs/responsibility-boundary.md)
- [Configuration reference](docs/configuration.md)
- [Git-ignore integration](docs/gitignore.md)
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
