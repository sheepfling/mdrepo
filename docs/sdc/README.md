# mdrepo

Repository policy specification · Draft 1

Given a repository, its effective policy and today's date, report nonportable Markdown
links, unreachable pages and expired or unused exceptions.
Run offline by default. Leave formatting, heading validation, site navigation and HTTP checks to
[other tools](../responsibility-boundary.md).

For an existing local directory, `mdrepo check .` reports `MDR007`.
`mdrepo fix .` changes only the destination. Readers still reach the same index.

```diff
-[Guide/](docs/?lang=en#start "Read me")
+[Guide/](docs?lang=en#start "Read me")
```

## S · Specification

These requirements define intended behavior. If an example or implementation disagrees,
resolve the discrepancy against this section.

### S1. Establish scope

Use the explicit root if provided. Otherwise start discovery at the working directory.
For `check`, `fix` and `doctor` with an existing first input, start at that directory
or the file's parent. Search upward for mdrepo configuration up to and including
the nearest workspace root. Fall back to that root, then the starting directory.
At the root, apply `[tool.mdrepo]` in `pyproject.toml`, then `mdrepo.toml`, then
`.mdrepo.toml`. Apply explicit overlays in order, then dotted overrides. Merge tables,
replace lists and scalars, and prepend the built-in exclusions to the final exclusion list.
Preserve pattern order and repeats. Reject unknown keys and rule IDs.

Discover regular, non-symlink Markdown files matching the [configured scope](../configuration.md).
Skip metadata and nested checkouts. Use one [workspace policy](../configuration.md#workspace-ignore-policy)
for discovery, graph membership and MDR006. Skip ignored sources by default but keep
known tracked files eligible under automatic membership selection. Require an explicit
mode for ambiguous workspaces and CLI permission for connected Perforce queries.
Explicit mdrepo exclusions still apply. Explicit paths narrow the files diagnosed or edited.
They cannot admit excluded files or shrink the graph used to determine reachability.
Resolve relative document arguments from the working directory or explicit `--root`.
Discovery must never redirect an explicit file to a namesake at the project root.
Omitting paths selects the full project.

### S2. Resolve destinations

Check parsed links, images and reference definitions. Check a shared definition once.
Leave code, raw HTML, external URLs and fragment-only or query-only references alone.
Separate query and fragment before decoding the path. Resolve relative to the source
document and check the resolved path against the repository boundary.

- **MDR001** flags backslashes. **MDR005** flags incorrect on-disk case.
- **MDR002** flags drive, UNC, home, file URI, protocol-relative and root-relative paths.
  Policy may allow repository-root paths. **MDR003** flags escapes unless explicitly allowed.
- **MDR004** reports missing local targets only when enabled. It defaults off.
- **MDR006** flags existing targets excluded by mdrepo or the
  [workspace policy](../configuration.md#workspace-ignore-policy), even when inspecting ignored sources.
- **MDR007** flags trailing separators on existing in-repository relative directories.
  Leave files, missing paths, absolute paths and escapes out of this rule.

### S3. Determine reachability

Build a directed graph over discovered documents eligible under the
[workspace policy](../configuration.md#workspace-ignore-policy). Follow link uses, including references.
Images and unused definitions add no edges. Try the document itself, then configured
directory indexes, then enabled extensionless candidates in configured order.

Orphan checks default off. When enabled, walk from every eligible configured root.
If none exists, report **MDR100** once and omit **MDR101**. Otherwise report **MDR101**
for each selected eligible page outside the walk. A disconnected cycle remains unreachable.

### S4. Decide which findings count

An empty selection enables all rules subject to their feature settings. Apply ignores last.
Use the first active exception matching rule, source path and optional target.
Require a unique ID and a reason. An exception remains active through its expiry date.
Suppressed findings neither fail the run nor authorize edits.

Report expired exceptions as **MDR201**. Report unused active exceptions as **MDR202**
only with full source coverage and their rule selected. Both default to warnings and
cannot themselves be excepted. Other rules default to errors. Honor severity overrides.

### S5. Edit conservatively

Only MDR001, existing root-relative MDR002, MDR005 and MDR007 may offer edits.
Require an unambiguous replacement and verify the original destination span.
Combine compatible corrections into one edit. Reject stale or conflicting edits.
Preserve labels, titles, reference syntax, query, fragment, line endings and file mode.
Replace each changed file atomically. Recheck after writing. With unchanged inputs,
a second fix must leave every file byte-identical.

### S6. Expose results

Emit deterministic diagnostics with rule, severity, message and available source location
in text, JSON or GitHub format. In text and JSON, give a reason or repair hint for
each link finding without an edit. `check` and `fix --dry-run` never write.
Preview sends only diffs to stdout. On stderr, count distinct edits and list visible
findings without edits. Explain a failing threshold when no edit is proposed.
`fix --diff` writes and shows the diff.

For checks and fixes, explain explicitly selected but disabled rules on stderr.
When MDR101 is enabled without an eligible root, explain the skipped check there
unless a visible MDR100 already reports the problem. These notices do not count as
findings. Warn on empty selections. With `--summary`, include selected and discovered
document counts, visible counts by severity and rule, and the suppressed count on stderr.
Use the following exit statuses.

- **2** for invocation, configuration, discovery, parsing or safe-edit failure.
- **1** for any visible finding meeting the threshold (default error), or any proposed
  dry-run edit. After writing, judge the remaining findings.
- **0** otherwise.

Expose the graph as text, JSON or DOT. For `graph --explain FILE`, show incoming
pages and one shortest route from any eligible root, or distinguish an unreachable
page from unknown reachability with no roots. Keep the full graph for this query.
Break ties by configured root order, then sorted paths. Support text and JSON.
For both views, honor `--graph-format` first, then an explicit `--format json`.
Otherwise use text regardless of the configured diagnostic output.

`doctor [PATH]` reports configuration sources, workspace, ignore backend, fallback reason,
discovery scope and graph eligibility without parsing Markdown. It can explain a file
excluded from discovery or the graph.
Inspection succeeds even for an excluded file in `doctor` or an unreachable page in
`graph`. Invalid inputs and configuration errors return **2**.

Expose the effective configuration via `config` and the rule catalog via `rules`.
List all built-in defaults regardless of project selection.
An explicit ID or `--select` narrows the catalog. Apply explicit `--ignore` last.
For a positional ID in the text catalog, include a repair example and a read-only
command. Print the command without executing it. Keep catalog JSON unchanged.
With `rules --effective`, resolve policy without reading Markdown. Apply selection and
ignore options as for `check`. Show all rules unless a positional ID limits the display.
Report configured severity and the first reason for disabling a rule (ignore, selection,
then feature switch). Keep the JSON array format even for one rule in either view.
See the [rule reference](../rules.md).
`init` creates a sidecar and refuses to overwrite existing policy.

### S7. Python API and visibility

Keep the [Python 3.10 compatibility exception](../design.md#python-compatibility)
while supporting existing installations. Use Google-style public docstrings.

The package exports `mdrepo.__version__`. Import Git-ignore operations directly from
`mdrepo.gitignore`. It exports `GitIgnorePolicy`, `GitIgnoreWalker` and `is_gitignored`,
and re-exports `ignore_walk.IgnoreDecision` as `GitIgnoreDecision`,
`ignore_walk.git.GitIgnoreError` as `GitIgnoreError` and `ignore_walk.IgnoreWalkEntry`
as `GitIgnoreWalkEntry`. The [query and traversal contract](../gitignore.md)
preserves named fields, entry unpacking and top-down directory pruning.

Public modules declare supported names and intentional re-exports in a static,
alphabetically sorted `__all__` immediately after imports.
Package initializers do the same when they provide an API. Other names may be
accessible at runtime and carry no support commitment.

The contract includes parameter and return types, public attributes and type aliases.
Every type a consumer needs to name, construct or implement must have a supported
import path to its authoritative definition. A public re-export can provide that path.
Use existing public paths for standard library, dependency and project types.
Referencing a type does not require another re-export. Incompatible changes to
these contracts or their supported import paths are breaking changes.

Prefix internal modules, packages and module-private helpers with `_` where appropriate.
Internal modules may omit `__all__`. Package code may import symbols directly from
its own internal modules and must use dependencies' public APIs. Import style leaves
the supported export list unchanged.

## D · Design notes

Keep three sets distinct. A selected page can be reachable through an unselected page.
An ignored page can be inspected but cannot connect two durable pages. A target can be
a valid directory without being a graph node. Keep source spans beside resolved paths
so several link uses can share one edit. See [implementation notes](../design.md).

## C · Conformance

Run `python -m pytest -q tests/scripts/test_sdc.py` from a development checkout.
Each line of [cases.jsonl](cases.jsonl) describes an independent repository.
Write `files` as exact UTF-8 under a fresh root with empty Git and global ignore state.
Run `check --format json` with `args` (default `.`). Compare `exit` and every
`[rule, path]` pair in `findings`, including duplicates. A null path means repository scope.
For exit 2 require a reported error. Checks must preserve all bytes.

When `edits` is present, preview without writing, apply, then repeat. Only the listed
files may change, to the exact contents given. Both real fixes must exit cleanly.
These cases sample the requirements. Passing them alone does not establish full conformance.
