# Changelog

Release versions are derived from Git tags by `setuptools-scm`. Version `0.0.1` is the first
non-prerelease release; the entries below document it and its preceding alpha sequence.

## Unreleased

- Preserve link positions in multiline paragraphs with CRLF line endings. Repeated
  links to the same target now get separate diagnostics and edits on Windows.
- Detect the [workspace ignore policy](docs/configuration.md#workspace-ignore-policy)
  for Git, Mercurial, Subversion, Perforce, Breezy, Darcs, Fossil, Sapling and Jujutsu.
  `mdrepo doctor` shows the active backend and fallback reason. See how to
  [choose a backend](docs/workspaces.md) and run separate checks in nested checkouts.
- Keep indexed files eligible for discovery, orphan checks and link durability checks
  when Git is available, including files inside ignored directories.
- Replaced `gitignore-walk` with `ignore-walk==0.0.3`. The new dependency requires
  Pydantic 2.10 or newer. Python 3.10 remains supported.
- **Breaking change for direct callers of `GitIgnoreDecision`.** Construction now
  requires the keywords `scheme` and `discovery_complete`. Use `policy.explain(path)`
  for a [decision from Git rules](docs/gitignore.md#python-api). Existing
  `mdrepo.gitignore` import paths and empty baseline exclusions are unchanged.
- Added a two-file quick start to the package description and examples to CLI help.
  Running `mdrepo` without a command shows help on stderr and still exits with `2`.
- Fixed `mdrepo graph --format json` and `graph --explain FILE --format json`
  returning text. An explicit `--graph-format` still takes precedence.
- Marked the package as typed and declared the Git-ignore adapters' public attribute
  types. Baseline exclusions now accept any iterable of patterns.
- Exposed `ignore_walk.IgnoreWalkEntry` through `mdrepo.gitignore`. The
  `GitIgnoreWalker.walk()` annotation now names the existing entry type. Tuple
  unpacking still works. Subclass overrides typed to yield plain tuples should
  yield and declare `GitIgnoreWalkEntry` for static compatibility.
- Unified rule ID validation across configuration files, overrides and exceptions.
  Empty `--select` and `--ignore` arguments preserve the configured filters.
- Fixed relative document arguments from subdirectories. An explicit `.` now selects
  that subtree. Omitting paths still selects the whole project. An explicit `--root`
  remains the base for relative inputs.
- Added `mdrepo doctor [PATH]` to explain discovery, configuration and graph roots.
- Added `mdrepo graph --explain FILE` for shortest routes and incoming links.
- Added selection and per-rule counts to summaries, skipped-check notices and manual
  repair hints. Dry runs keep stdout available for patches.
- Added single-rule examples and `rules --effective` to inspect project settings.
- Added Python 3.10 support with the `tomli` parser backport and consistent string-enum formatting.
- Added Python 3.10 to package metadata, static-analysis targets, and the hosted CI matrix.

## 0.0.1.post0

- Clarified provider-neutral CI and pre-commit integration guidance.
- Aligned released-version examples and documented configuration defaults.
- Added mechanical checks to keep documentation contracts consistent with the implementation.
- Kept consumer version examples independent of source-tree and post-release build versions while
  requiring the examples to remain internally consistent.

## 0.0.1

- Published the first non-prerelease package after validating the `0.0.1` alpha series.
- Consolidated the Git-ignore policy, portable-link, exact-case, document-reachability, and
  governed-exception checks into the released `mdrepo` package.
- Added provider-neutral CI and pre-commit integration guidance.

## 0.0.1a3

- Completed the repository Git-ignore policy integration, including nested rules, negations,
  contents-only patterns, safe traversal, explanations, and durable-target checks.
- Made Git-ignored Markdown respect discovery and orphan analysis by default while retaining an
  explicit opt-out.
- Split the public Git-ignore submodule into `GitIgnorePolicy` and `GitIgnoreWalker` and kept the
  package root limited to version metadata.
- Clarified the Git-ignore specification boundary and the division of responsibility between
  `mdrepo`, rumdl, and site generators.
- Refined default exclusions, CI integration documentation, test organization, and release
  validation.

## 0.0.1a2

- Added Git-ignore-aware Markdown discovery and orphan-graph eligibility filtering.
- Added configuration for respecting Git-ignore policy during discovery.
- Added coverage for nested ignore files, negations, malformed patterns, and transient targets.

## 0.0.1a1

- Corrected release metadata to use SPDX-compatible MIT license configuration.
- Improved wheel and source-distribution validation for dynamic setuptools-scm versions.

## 0.0.1a0

- Published the initial alpha of the repository-aware Markdown policy checker.
- Established the `mdrepo` distribution, import package, command, and configuration namespace.
- Added portable-link, exact-case, document-reachability, and governed-exception checks.
