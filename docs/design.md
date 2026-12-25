# Design

For implementation and review, follow the [Python Engineering Policy](python-engineering-policy.md).
The [specification](sdc/README.md) defines the behavior these decisions support.

## Purpose

The tool owns only policy that requires repository context. Rumdl remains the Markdown linter,
formatter, ordinary local-target checker, and heading-fragment validator. Live HTTP status and
rendered-site correctness are explicitly outside the scope.

The durable boundary is:

```text
Document semantics and presentation  -> rumdl
Repository filesystem and topology   -> mdrepo
Network and generated-site behavior  -> other tools
```

See [the responsibility boundary](responsibility-boundary.md) for the authority matrix and canonical
paired workflow.

## Independence from rumdl

`mdrepo` deliberately does not:

- execute or wrap rumdl;
- parse rumdl output;
- import rumdl as a library;
- translate rumdl configuration;
- honor rumdl inline disable comments;
- duplicate rumdl formatting or fragment-generation behavior.

The tools can share a `pyproject.toml`, but their tables and rule namespaces remain independent. This
keeps upgrades isolated and makes every failure attributable to one layer.

The only intentional overlap is optional `MDR004`, a standalone missing-target fallback. It is
disabled by default and should stay disabled when rumdl `MD057` runs.

## Data flow

1. Discover the repository root and merge typed TOML configuration.
2. Collect the complete configured Markdown document set.
3. Parse each document with `markdown-it-py`.
4. Record direct destinations, `autolinks`, reference uses, and reference definitions separately.
5. Resolve selected documents' policy destinations against the repository filesystem.
6. Batch existing local targets by path for the selected workspace policy and mdrepo
   exclusions. Retain each link occurrence for diagnostics.
7. Build the graph of eligible documents when orphan analysis or graph output is requested.
8. Run the fixed built-in rule registry.
9. Apply structured exceptions and produce exception-health diagnostics.
10. Render text, JSON, or GitHub Actions diagnostics.

mdrepo runs no other Markdown checker. Connected Perforce queries require explicit
permission on the command line.

## Module dependencies

- `_compat` isolates interpreter differences. `_models` owns shared domain records,
  `_overrides` handles TOML overrides and `_config` builds validated models. Keep these
  contracts and package metadata independent of the code that consumes them.
- `_workspace` uses `ignore_walk` discovery and the public `PolicyConfig` schema.
  The first scan binds one policy per command. Configuration inspection and rule
  lookup do not start version control clients.
- `_engine` coordinates discovery, parsing, resolution, graph analysis, rules and
  exceptions. The public `gitignore` adapter can be used independently of the engine.
- `__main__` invokes `_cli`. The CLI coordinates the engine, fixes, `_inspection` and
  `_reporting`. Discovery raises errors with the original path. The CLI escapes control
  characters when displaying them. Keep presentation imports out of the engine and its
  dependencies. Development scripts may consume the package. The package must run
  without the scripts or tests.

The [dependency test](../tests/src/test_architecture.py) builds a graph from source imports
in the package and development scripts. It checks for cycles and reversed dependencies
even inside conditional blocks. Runtime-selected modules require separate review.
Use eager module imports here. No current feature requires deferred loading.

## Environment and shared state

The CLI resolves [project settings](configuration.md) from defaults, TOML and command-line
options. It has no environment override layer. The selected backend discovers any user-level
exclusions. Only the CLI can grant network permission to the walker.

Development commands share [tool environment declarations](../scripts/_environment.py).
This module uses only the standard library so the CI matrix can start before installation.
Each command prepares a fresh child environment. CI sets `PRE_COMMIT_HOME` to the local
cache and prepends the selected interpreter's directory to `PATH` for absolute commands.
Interpreter probes remove `PYLAUNCHER_ALLOW_INSTALL` and `PYLAUNCHER_ALWAYS_INSTALL` to
avoid triggering downloads. Builds pass the resolved version to setuptools-scm through
`SETUPTOOLS_SCM_PRETEND_VERSION_FOR_MDREPO`. Keep inherited credentials out of diagnostics.

The rule catalog and severity order are fixed for the process. Read-only indexes refer to
frozen catalog entries and integer ranks. Each run supplies its own configuration, documents
and graph. The public `__version__` metadata retains its supported `str` annotation.

## Rule configuration

Configuration parsing turns selectors, severity keys and exception rules into
validated rule IDs. The catalog pairs each ID with its default severity and any
feature setting that can disable it. Checks, `doctor` and `rules --effective`
use the same selection and feature checks. An unused exception is reported only
on a full run when its covered rule is selected.

Diagnostics retain typed IDs and severities until rendering. Suppression removes
the proposed edit. JSON consumers continue to receive string IDs and severities.

## Records and ownership

Case lookup, parsed overrides, link semantics and deduplication keys use named fields.
A source range is a `TextSpan`. Changes are indexed by path so callers cannot pair a file
with another file's diff by mistake. Positional data stays at protocol boundaries such as
Markdown token maps, URL parts, lexicographic sort keys and the documented
[`os.walk`-style traversal](gitignore.md#python-api). Callers can unpack a
`GitIgnoreWalkEntry` and prune its directory list. Batch ignore decisions remain an ordered tuple
snapshot even though the dependency returns a list.

A configuration load owns its freshly decoded TOML trees. Merging transfers nested
tables into that load's working data. Separate loads never share mutable input.
Documents and run results retain stable membership for repeated rule passes and reporting.
Temporary parser and rule results can stream or remain lists. Severity changes use
`dataclasses.replace` only when the value changes. The replacement shares unchanged
immutable data. Suppression clears the edit.

## Filesystem input-safety invariant

Filesystem discovery is a trust boundary. A path is eligible for parsing, graph construction, safe
fixes, or artifact validation only when it is a regular file; repository Markdown candidates and
release artifacts must also be non-symlinks. Recursive directory scans can report named pipes,
sockets, devices, and other filesystem entries whose names match an include pattern; those entries
must be rejected before any code calls `read_bytes()` or otherwise opens them. Explicit path
selection must continue to select from the same validated project-file set, and configuration paths
must be checked before TOML is read.

Every change to file discovery or path selection must preserve this invariant with a regression
test for non-regular entries. Use a real FIFO test on platforms that support `os.mkfifo` and a
cross-platform simulated candidate test elsewhere.

## Why reference definitions are checked once

A reference destination belongs to its definition rather than each use site. Reporting and fixing
that definition once prevents duplicate findings and makes the source edit exact:

```markdown
[First][guide]
[Second][guide]

[guide]: docs/guide.md
```

The graph still follows both semantic uses.

## Safe-fix contract

A fix includes:

- an absolute file path;
- a half-open character span;
- the exact source text expected at that span;
- the replacement text;
- a short description.

Fixes are de-duplicated, checked for overlap, applied from the end of each file toward the beginning,
and rejected if the source no longer matches. Each modified file is written atomically in its own
directory while preserving its permission mode and original line-ending bytes.

`mdrepo fix` changes only destination spans for rules with a semantically equivalent replacement. It
does not reflow, restyle, or otherwise format Markdown; that remains rumdl's responsibility.

## Graph scope

The document graph is repository-wide even when `check` receives path filters. File-level
diagnostics and fixes are limited to selected files: link rules consume `selected_documents` via
`policy_links`, and orphan diagnostics consume `selected_documents` while testing reachability
against the complete graph. Configuration-level diagnostics may still apply to the repository as
a whole. Unused exceptions are reported only during a full, unfiltered check so partial runs do
not create false staleness findings.

This is the scope invariant for built-in rules:

- `documents` is the complete parsed repository and is reserved for graph-wide context;
- `selected_documents` is the invocation's diagnostic scope;
- `policy_links` contains only destinations from selected documents;
- `graph` is built from all documents so links crossing a path filter remain resolvable.

The graph is generic Markdown reachability. It is not a replacement for a documentation generator's
navigation model. In a MkDocs project, rumdl `MD074` can validate `mkdocs.yml` membership while
`MDR101` independently checks prose-link reachability; enable both only when both properties matter.

## Python compatibility

This project retains Python 3.10 support as a compatibility exception to the
Python 3.12 baseline. Raising the minimum would break installation for existing
3.10 and 3.11 consumers. Keep package metadata, Ruff, Pyright and the CI matrix
aligned with the supported minimum.

Keep syntax parseable on 3.10. Use `TypeAlias` and `get_args(Alias)` for direct literal
aliases such as the CLI's graph formats. Defer native `type` statements, type parameters
and `Alias.__value__` until the minimum reaches 3.12.

[`mdrepo._compat`](../src/mdrepo/_compat.py) selects the TOML reader, string enum and
typing support at module scope. Python 3.10 uses `tomli` and `typing_extensions` for
`Self` and the matching `TypedDict` and `NotRequired` implementations. These dependencies
are required on 3.10. From 3.11 the standard library supplies them. Reassess the fallbacks
only when explicitly raising the minimum as a breaking change.

## Public import boundary

Use the `mdrepo` command or `python -m mdrepo` for repository checks.
The [Python API contract](sdc/README.md#s7-python-api-and-visibility) covers version metadata
and the [Git-ignore API](gitignore.md). Only `mdrepo.gitignore` is a public submodule.

Inside mdrepo, use `from mdrepo._config import ApplicationConfig` and annotate parameters
with `ApplicationConfig` directly. The Git-ignore adapter imports `GitPortablePolicy`
from `ignore_walk.git` to implement mdrepo's own `GitIgnorePolicy`.
Both choices follow the [import policy](python-engineering-policy.md#import-style-and-symbol-references).
Only names listed in a public module's `__all__` are supported there.

`ignore_walk` owns the decision, error and walk entry classes. Re-exporting them
preserves type identity, exception handling and the live directory list used for pruning.
mdrepo owns the empty baseline exclusions, tuple batch results, `ignored` selector and
rejection of `follow_links=True`. Those established contracts require the policy and
walker adapters. Revisit the adapters if the dependency can provide the same contracts.

`tests/src/test_package_surface.py` checks import paths and types in public
annotations, including nested types. `python -m scripts.check_pyright` runs strict
checking and verifies type completeness for the package marked by `py.typed`.

## Extension seam

The built-in tuple fixes evaluation order. Each frozen `_Rule` binds a stateless check to
one catalog entry. There are no entry-point loading or lifecycle hooks. Add a plugin system
only after two independently distributed rule packages establish the required API through use.

## Versioning and release artifacts

The package version is derived by `setuptools-scm` from Git tags. `pyproject.toml` deliberately does
not contain a manually maintained `project.version`, and runtime `mdrepo.__version__` reads the
installed distribution metadata. Release tags use the `vX.Y.Z` form. Commits after a tag use the
next development version, which lets editable installs work from an ordinary checkout; an exact
release tag still resolves to its tagged version.

Before building a release, install the development environment and verify the tag through the
provider-neutral release helper:

```bash
RELEASE_TAG=vX.Y.Z python -m scripts.release build
python -m twine upload dist/*
```

On PowerShell, use `$env:RELEASE_TAG = "vX.Y.Z"`. Each build reads `RELEASE_TAG` unless
the caller supplies a nonempty `tag` argument. The value must match the installed project
version, with an optional leading `v`. A missing, empty or mismatched tag stops the build
before it changes any files. The helper then clears stale wheel and sdist artifacts,
builds both products through the PEP 517 backend, validates them with `twine` and returns
only the artifacts produced by the current build.

A proposed rule belongs here only when it requires repository context. A rule about Markdown style,
syntax, flavor behavior, headings, fragments, or ordinary target existence should be proposed to
rumdl or handled through rumdl configuration instead.

## Capability retirement

When rumdl or a documentation generator fully assumes one of the `mdrepo` tool's responsibilities,
the corresponding `mdrepo` rule should be deprecated rather than maintained as a competing
implementation.
The package remains valuable by staying narrow, not by accumulating every Markdown-related check.
