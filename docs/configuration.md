# Configuration reference

All models are strict: unknown keys are errors. TOML uses kebab-case names, while repeated
`--set` overrides accept either kebab-case or underscore spelling in dotted keys.

## Configuration files and precedence

Run `mdrepo config` to see the project root, the ordered list of source files and the
effective settings. Use `--root DIR` to choose the project explicitly.

By default, discovery starts in the working directory. If the first input to `check`,
`fix` or `doctor` is an existing directory, discovery starts there. For an existing file,
it starts in the file's parent. mdrepo walks upward to the nearest configured directory,
stopping at the [workspace root](#workspace-ignore-policy). If it finds no configuration,
it uses the workspace root or, without workspace metadata, the starting directory.

At that root, mdrepo loads **all applicable files** in this order. It skips missing
files and does not merge in configuration from parent directories.

1. `pyproject.toml` contributes only its `[tool.mdrepo]` table. Without that table,
   the file is ignored during discovery.
2. `mdrepo.toml` is the standalone file created by `mdrepo init`.
3. `.mdrepo.toml` is a second standalone file. Its settings take precedence over both
   earlier files.

Standalone files can put settings at the top level and use tables such as `[links]`.
If a file wraps settings in `[tool.mdrepo]` or `[mdrepo]`, mdrepo reads that table
instead, preferring `[tool.mdrepo]` when both exist.

Repeated `--config FILE` options add overlays in command-line order without changing
the root. Relative overlay paths start at the working directory. Each path is loaded
once, at its first occurrence. Dotted `--set` overrides follow the files. Dedicated
options such as `--fail-on` take precedence over `--set`.

Tables merge by key. A later scalar or list replaces the earlier value. For example,
if `mdrepo.toml` sets `exclude = ["drafts/**"]` and `.mdrepo.toml` sets
`exclude = ["generated/**"]`, the result is the [built-in exclusions](#top-level-keys)
followed by `generated/**`. List both patterns in the later file to keep both.

### Layering example

With both overlay files present, inspect the result before running a check.

```bash
mdrepo config \
  --config team-policy.toml \
  --config workstation-policy.toml \
  --set rules.severity.MDR101='"warning"' \
  --set links.check-missing-targets=true
```

## Inspect discovery

`mdrepo doctor [PATH]` uses the same discovery settings as `check`. Pass a directory
to count its selected documents or an existing file to diagnose its inclusion.
Repeat any `--root`, `--config`, `--set` and rule options used for the check.

With `--format json`, the report includes the resolved `root`, ordered `sources`,
the requested `path` relative to that root, `selected_documents`, `project_documents`
and the repository-wide count of graph nodes in `eligible_documents`. A file can be
selected yet excluded from the graph when `respect-gitignore = false`.

- `graph_exclusion` explains a file's absence from the graph. It is null for an
  eligible file or a directory.
- `graph_roots` maps each configured spelling to a reason or null for an eligible root.
- `disabled_rules` maps disabled IDs to their first blocking setting. The report
  also includes `include`, `exclude`, `respect_gitignore` and `fail_on`.
- `ignore` gives the configured `mode`, detected or chosen `scheme`, active `backend`,
  `workspace_root` and `fallback_reason`. The last two can be null.

To inspect routes in JSON, use `mdrepo graph --explain FILE --format json`.
The result gives `path`, eligible `roots`, `status`, `route` and distinct `incoming`
pages. A route includes both endpoints. An empty route means `unreachable` with
eligible roots or `unknown` without them. In the full graph JSON, check `roots`
before interpreting `unreachable`, which lists all unvisited nodes.

Use `mdrepo graph --format json` for the whole graph or `mdrepo graph --graph-format dot`
for Graphviz. An explicit `--graph-format` takes precedence over `--format json`.
Graph output defaults to text even if the project's diagnostic `output` is JSON.

## Paired configuration with rumdl

Rumdl and mdrepo may use the same `pyproject.toml`, but neither reads the other's table:

```toml
# mdrepo-doc-example
[tool.rumdl]
flavor = "standard"
line-length = 100
extend-enable = ["MD029", "MD060"]

[tool.rumdl.MD029]
style = "ordered"

[tool.rumdl.MD060]
style = "aligned"

[tool.rumdl.MD013]
line-length = 100
tables = false

[tool.rumdl.MD057]
absolute-links = "ignore"

[tool.mdrepo.links]
require-posix = true
allow-root-relative = false
allow-outside-root = false
check-missing-targets = false
check-case = true
check-durable-targets = true
```

Keep `check-missing-targets = false` when rumdl runs. Rumdl `MD057` owns ordinary local-target
existence, and rumdl `MD051` owns heading fragments. `MDR004` exists only as a standalone fallback.

Rumdl inline suppression comments have no effect on mdrepo. Repository-policy exceptions must be
recorded through `[[tool.mdrepo.exceptions]]` with an ID and reason. See
[the responsibility boundary](responsibility-boundary.md) for the complete ownership matrix.

## Workspace ignore policy

Start with `mdrepo doctor`. No extra configuration is needed for most checkouts.
mdrepo asks [ignore-walk](https://pypi.org/project/ignore-walk/0.0.3/) to select the
nearest workspace and uses the same policy for discovery, graph eligibility and
[MDR006](rules.md#mdr006). The standalone [Python API](gitignore.md#python-api)
continues to evaluate Git rules.

| Workspace  | Local evidence                                               |
| ---------- | ------------------------------------------------------------ |
| Git        | `.git` directory or worktree file                            |
| Mercurial  | `.hg`                                                        |
| Subversion | `.svn`                                                       |
| Breezy     | `.bzr`                                                       |
| Darcs      | `_darcs`                                                     |
| Fossil     | `.fslckout` or `_FOSSIL_`                                    |
| Sapling    | `.sl`                                                        |
| Jujutsu    | `.jj`                                                        |
| Perforce   | `.p4ignore` or `p4ignore.txt` if no checkout marker is found |

**Nested checkouts.** A parent scan skips metadata and directories with their own
workspace markers. For a Mercurial checkout inside a Git tree, run these from the
Git root to inspect each scope. The first command uses the child's settings even
if only the parent has an mdrepo configuration.

```bash
mdrepo doctor child/README.md
mdrepo doctor --root . child/README.md
mdrepo check --root child .
```

Jujutsu and Sapling take precedence over a colocated Git marker. For other ties,
choose a mode explicitly. A Perforce ignore file alone does not create a nested
checkout boundary. To scan such a directory inside Git, use
`mdrepo check --root child --set ignore.mode=perforce-portable .`.

**Choosing a backend.** The default `mode = "auto"` prefers tracked-file information.
Missing clients or disabled Perforce connectivity can cause a fallback to portable
rules. A plain source directory or a Git directory without an index uses portable
Git rules by default. Check `mdrepo doctor --format json` for the fallback reason.
A broken client or an invalid ignore file can fail the scan with exit code 2.

For a client-free check on both developer machines and CI, add this to `pyproject.toml`.
Use `[ignore]` in `mdrepo.toml`. Portable matching can omit tracked-file information
and settings stored by the client, such as Subversion properties.

```toml
# mdrepo-doc-example
[tool.mdrepo.ignore]
mode = "auto"
execution = "portable"
```

Use either `execution` (`portable`, `native`, `prefer-native`) or `membership`
(`rules-only`, `prefer-membership`, `require-membership`) with `auto`. To fail when
membership is unavailable, replace the `execution` line with
`membership = "require-membership"`. For an explicit mode, supply its own settings.
mdrepo validates the table with `ignore_walk.selection.PolicyConfig` and requires a
`mode` when the table is present. To try an explicit mode with default settings, run
`mdrepo doctor --set ignore.mode=mercurial-portable` in a project without that table.

**Perforce.** By default mdrepo can read local ignore rules offline. Connected
workspace and membership queries require `--allow-vcs-network` on each invocation.
Only grant it in a trusted checkout. Project configuration cannot grant permission,
supply executables or set the process environment. Native clients still use their
own configuration. The flag does not sandbox those programs.

## Programmatic Git-ignore checks

The Git-ignore evaluator uses `ignore-walk` and is available from `mdrepo.gitignore`:

```python
from mdrepo.gitignore import GitIgnorePolicy, GitIgnoreWalker, is_gitignored

if is_gitignored("/path/to/repository", "artifacts/release.md"):
    print("target is excluded by the active ignore policy")

policy = GitIgnorePolicy("/path/to/repository", initial_excludes=("build/**",))
walker = GitIgnoreWalker("/path/to/repository", policy=policy)
for entry in walker.walk(ignored=False):
    print(entry.directory, entry.file_names)
```

The target may be a string, `Path`, or other path-like object. Relative targets are interpreted
relative to the repository root; targets outside that root raise `ValueError`. Invalid or unreadable
ignore files raise `mdrepo.gitignore.GitIgnoreError`, allowing callers to distinguish a policy
failure from a normal non-ignored result. Use `GitIgnorePolicy` when checking multiple paths and
`GitIgnoreWalker` when walking the tree;
its `initial_excludes` argument accepts caller-owned baseline patterns. Other `mdrepo` modules
remain internal and are not part of the stable import surface.

Use `GitIgnorePolicy.explain()` for policy provenance and `GitIgnoreWalker.iter_files()`
when only file paths are needed. For directory names and pruning, `walk()` yields
[`GitIgnoreWalkEntry` records](gitignore.md#python-api) that support `os.walk`-style unpacking.
The portable policy includes conventional global ignores,
repository `info/exclude`, and applicable ancestor `.gitignore` files. See
[Git-ignore semantics](gitignore.md#semantics) for scope and compatibility details.

## Top-level keys

| Key                 | Default                                                   | Meaning                                     |
| ------------------- | --------------------------------------------------------- | ------------------------------------------- |
| `include`           | `*.md`, `**/*.md`                                         | Gitignore-style inclusion patterns          |
| `respect-gitignore` | `true`                                                    | Skip workspace-ignored Markdown by default  |
| `exclude`           | transient build, VCS, cache, and distribution directories | Gitignore-style exclusion patterns          |
| `encoding`          | `utf-8`                                                   | Markdown source encoding                    |
| `output`            | `text`                                                    | `text`, `json`, or `github`                 |
| `fail-on`           | `error`                                                   | `info`, `warning`, or `error`               |

The default `exclude` patterns are:

```toml
exclude = [
    "**/.git/**",
    "**/.venv*/**",
    "**/__pycache__/**",
    "**/.pytest_cache/**",
    "**/.ruff_cache/**",
    "**/.mypy_cache/**",
    "**/build/**",
    "**/dist/**",
]
```

mdrepo prepends these defaults once to the [final configured list](#configuration-files-and-precedence).
Setting `exclude = []` clears earlier project patterns and keeps the defaults.
mdrepo preserves pattern order and repetitions because later negations can change a match.
The `include` and `exclude` lists use Gitignore-style patterns for every backend.
The existing `respect-gitignore` key controls discovery for all workspaces.
By default, mdrepo skips ignored Markdown
during discovery and reports `MDR006` when a durable document links to an ignored target.
When Git and its index are available, tracked files remain eligible even under an ignored
directory. The mdrepo exclusion list still applies. See [Git-ignore integration](gitignore.md).

Set `respect-gitignore = false` only when generated or scratch Markdown must be inspected as part
of the source set. Those files still remain outside the orphan graph, while links from durable
documents to ignored targets receive `MDR006`.

## `[links]`

`require-posix` enables `MDR001`. `allow-root-relative` permits `/docs/file.md` links.
`allow-outside-root` permits links whose resolved path leaves the repository. Both allowances are
false by default. `check-case` enables portable exact-case checks.

`check-missing-targets` enables `MDR004`. Leave it false in the normal rumdl pairing. Enable it only
when mdrepo is intentionally being used without rumdl and the reduced standalone check is preferable
to no target validation. `check-durable-targets` enables `MDR006`, which reports existing local
targets excluded by the [workspace policy](#workspace-ignore-policy) or mdrepo's `exclude`. It is
enabled by default because an existing transient target is not a durable repository link. Use a
narrow exception or explicitly disable it when generated or local-only targets are intentional.

## `[orphans]`

Orphan analysis is disabled by default. `roots` identifies entry documents. `extensionless-links`
allows `docs/guide` to resolve to `docs/guide.md`. `directory-indexes` allows a directory link to
resolve to a configured index file.

The default discovery exclusions cover `.git`, virtual environments, Python and tool caches, and
build and distribution directories. Project-specific generated sites, artifact directories, and
legacy trees should be excluded through workspace rules or top-level `exclude` patterns.
Ignored Markdown files are also excluded from discovery by default and remain subject to
`MDR006` when another document links to them.

This is generic Markdown graph reachability. It is not a site-generator navigation validator. For
MkDocs, `mkdocs.yml` is the site configuration file and its `nav` section is the publication
membership/order authority. Rumdl `MD074` can check that navigation and omitted files. If that is
the only discoverability policy, disable mdrepo orphan analysis; enable both only when both
properties matter.

Do not place casual ignore globs here. Use documented `[[exceptions]]` records for intentionally
standalone documents.

## `[rules]`

Use the [rule reference](rules.md) for examples and individual feature switches.
`mdrepo rules MDR004` shows the built-in default. Add `--effective` to see the project's
decision and severity. Run `mdrepo config` to locate the configuration files behind it.

`select` is an allowlist. An empty list selects all built-in rules. `ignore` is applied after
selection. `severity` maps exact rule IDs to `info`, `warning`, or `error`.

Rule IDs use the `MDR` namespace so they cannot be confused with rumdl's `MD` namespace.

## `[[exceptions]]`

Each exception requires:

- a unique `id`;
- one exact `rule` ID;
- a Gitignore-style `path` pattern, defaulting to `**`;
- a durable `reason` of at least eight characters.

`target` optionally narrows link findings with a shell-style glob. `expires` is an optional TOML date.
Expired exceptions do not suppress their matching issue. `MDR201` and `MDR202` cannot themselves be
excepted.

These records govern mdrepo only. Use rumdl's own configuration or inline controls for rumdl rules.

## Directory destinations

`MDR007` reports trailing slashes on existing repository-local relative directory destinations.
For example, `mdrepo fix .` changes `[Docs](docs/)` to `[Docs](docs)`, preserving link labels,
titles, queries, fragments, and reference-definition syntax. Directory links still resolve to
configured index documents for orphan analysis. Missing paths, files, external URLs, absolute
paths, and paths escaping the repository are not changed by this rule. Case and backslash
corrections combine with slash removal in a single safe edit. Use `--ignore MDR007` or
`rules.ignore` to disable this check.

`mdrepo check .` never edits files. Preview this rule alone with
`mdrepo fix . --select MDR007 --dry-run`, then apply it with
`mdrepo fix . --select MDR007`. The regular `mdrepo fix .` command includes it automatically.
