# Contributing to mdrepo

Read the [Python Engineering Policy](docs/python-engineering-policy.md) before making
or reviewing changes. The [specification](docs/sdc/README.md) defines supported behavior.
The [design notes](docs/design.md) explain implementation choices. For environment setup,
see [Development](README.md#development).

**Keep Python 3.10 as the minimum.** The [compatibility exception](docs/design.md#python-compatibility)
covers version-specific syntax and tooling. Use [`_compat`](src/mdrepo/_compat.py) for
TOML, string enums and typing backports. Keep the tested [`ignore-walk` version pinned](docs/gitignore.md)
between deliberate upgrades.

## Review the consumer contract

- Trace each [public type](docs/sdc/README.md#s7-python-api-and-visibility) to its
  [authoritative definition](docs/python-engineering-policy.md#public-api-integrity-and-type-ownership).
  Check the consumer import, the resolved annotation and the runtime result. For example,
  `mdrepo.gitignore.GitIgnoreWalkEntry` and `ignore_walk.IgnoreWalkEntry` must be
  the same class. Test re-exports with `is` and exercise them in the installed wheel.
- For each adapter, identify the supported behavior it preserves. The
  [Git-ignore adapters](docs/design.md#public-import-boundary) preserve mdrepo defaults,
  batch results and traversal options. They pass the dependency's records through directly.
- Follow the [record and collection rules](docs/python-engineering-policy.md#records-and-collection-semantics).
  A case lookup has distinct fields. A batch of ignore decisions has one repeated role.
  Preserve the [traversal protocol and snapshot guarantees](docs/design.md#records-and-ownership).
- Check [copying and identity](docs/python-engineering-policy.md#mutability-equality-and-copying).
  Reuse unchanged findings. When overriding severity, retain the edit and its original
  span. Suppression must remove any proposed edit.
- For validated configuration follow [`_ConfigModel`](src/mdrepo/_config.py). Exercise
  model construction and the CLI with valid input, malformed input and defaults.
- Review [environment inputs and shared state](docs/design.md#environment-and-shared-state).
  Test missing, empty and overridden values with synthetic data. Check that diagnostics
  omit secrets and child process overrides leave the parent environment unchanged.

## Review dependencies and types

- Import unambiguous symbols directly. For example, use `from mdrepo._models import Diagnostic`
  inside the package and `from mdrepo.gitignore import GitIgnorePolicy` in consumer code.
  Keep the [namespace](docs/design.md#public-import-boundary) when it clarifies which
  implementation is in use.
- Follow the [module boundaries](docs/design.md#module-dependencies). Check new imports
  in both directions. When a shared type needs a consumer, move the behavior to its owner
  or pass the dependency through an explicit contract.
- Keep imports eager and at module scope. Review any local, conditional, deferred or
  dynamic import against the [import policy](docs/python-engineering-policy.md#4-module-architecture-and-imports).
  Document the runtime need. Check that annotations resolve and schemas still build.
- Use `Self` when construction or replacement preserves a subclass. Test a subclass at
  runtime and let Pyright check the inferred return type. For a one-pass input, try an
  iterator. Check record equality and generated constructors before adding custom behavior.

## Changing a rule

1. Confirm the rule belongs to [mdrepo's scope](docs/responsibility-boundary.md).
   Add its ID to [`RuleId`](src/mdrepo/_models.py). Verify direct model construction,
   TOML and CLI overrides agree on accepted and rejected inputs.
2. Put the feature setting, default severity, repair guidance and fixability in the
   [rule catalog](src/mdrepo/_rules.py). Reuse the existing selection, disablement and
   severity functions. Check ignores first, then selection, then the feature setting.
   Avoid adding a parallel switch on rule IDs in a command or renderer.
3. Compare `rules --effective` and `doctor` with actual findings. For example,
   selecting MDR004 alone leaves it disabled until `links.check-missing-targets` is true.
   Test the disabled and enabled cases in [the same fixture](tests/src/test_effective_rules.py).
4. State whether a safe fix exists. Follow the [edit contract](docs/design.md#safe-fix-contract)
   and [file safety requirements](docs/design.md#filesystem-input-safety-invariant).
   Verify the preview preserves bytes, only selected files change and a second fix does nothing.
5. Update the [rule reference](docs/rules.md), [README](README.md) and affected
   [conformance cases](docs/sdc/cases.jsonl) with the behavior change.

## Walk through a CLI change

Use a fresh repository outside any configured project. Create `docs/index.md` and
`lost.md` with a heading each. Put these links in `README.md` and leave `gone.md` absent.

```markdown
[Guide/](docs/)

[Broken](gone.md)

[File](file:///tmp/report.md)
```

1. Run `mdrepo init --orphan-root README.md` and `mdrepo doctor`. Expect three documents.
   `mdrepo graph --explain docs/index.md` should show a route from the README to the guide.
2. Run `mdrepo check . --select MDR004`. Expect a skipped check and exit 0. Repeat with
   `--set links.check-missing-targets=true`. Expect a finding for `gone.md` and exit 1.
3. Run `mdrepo fix . --select MDR007 --dry-run`. Expect exit 1, a diff removing only the
   destination's trailing slash and unchanged files. Replace `--dry-run` with `--diff` to
   apply that edit. The selected check should now exit 0.
4. Run `mdrepo check . --summary`. Expect [MDR002](docs/rules.md#mdr002) for the file URI
   and [MDR101](docs/rules.md#mdr101) for the unreachable page. The guide remains reachable.

## Review and verification

Run the relevant focused checks while editing, then run `python -m scripts.ci` before
pushing. Use the supported minimum when checking compatibility.

| Change                                  | Focused check                                                                                 |
| --------------------------------------- | --------------------------------------------------------------------------------------------- |
| Python API                              | `python -m pytest -q tests/src/test_package_surface.py`                                       |
| Module dependencies and constants       | `python -m pytest -q tests/src/test_architecture.py`                                          |
| Tool environments and release tags      | `python -m pytest -q tests/scripts/test_ci.py tests/scripts/test_release.py`                  |
| Installed wheel consumer                | `python -m scripts.check_build`                                                               |
| Signatures and public type completeness | `python -m scripts.check_pyright`                                                             |
| Rule selection and configuration        | `python -m pytest -q tests/src/test_effective_rules.py tests/src/test_config_edges.py`        |
| Specification and examples              | `python -m pytest -q tests/scripts/test_sdc.py tests/scripts/test_documentation_contracts.py` |

Ruff checks annotations, public docstrings, export ordering, import groups and wildcard
imports. Run `python -m ruff check --select I --fix src scripts tests` to sort imports.
Review [symbol choices](docs/python-engineering-policy.md#import-style-and-symbol-references)
for clarity. Ruff 0.12 or newer
enforces [`PLC0415`](https://docs.astral.sh/ruff/rules/import-outside-top-level/) for local imports.
Pyright checks types. The dependency test includes imports inside conditional blocks.
The build check creates a temporary environment outside the checkout. It installs the
wheel and its dependencies, runs [a public consumer](scripts/wheel_consumer.py) and
type-checks that example using the temporary interpreter. Dependency installation needs
a package index or a populated local package source.

In the PR, identify the behavior or contract affected, the regression test or example
that proves it, and any remaining limitations. Report local results separately from
hosted checks on the pushed commit.

## Native workspace checks

Run these checks after changing workspace selection, discovery, graph eligibility,
MDR006 or the `ignore-walk` pin. Install the [development environment](README.md#development)
first. The second command runs only the native suite.

```bash
python -m scripts.ci
python -m scripts.ci --native
```

The regular suite covers portable selection, missing clients and fallback behavior.
The [native suite](tests/native/test_workspaces.py) requires `git`, `hg`, `svn`, `svnadmin`,
`brz`, `darcs`, `fossil`, `sl`, `jj`, `p4` and `p4d` on `PATH`. Install them with your
usual package manager or the vendor's installer. The local command installs nothing.
Missing tools fail their cases. To investigate one backend, run, for example,
`python -m pytest -v tests/native/test_workspaces.py -k mercurial`.

Each case runs the installed CLI outside the source tree with a temporary home and checkout.
It tracks a page before adding an ignore rule that matches that page and an untracked draft.
Check that `doctor` selects the right backend without fallback, the graph retains the
tracked page, and MDR006 flags the draft and a separate mdrepo exclusion. Perforce uses
a disposable server on `127.0.0.1` with temporary credentials. Only that fixture passes
`--allow-vcs-network` after checking the offline default.

The [Ubuntu job](.github/workflows/ci.yml) runs on pull requests, pushes to main and tags.
It installs mdrepo from this checkout and fetches the client installer from the pinned
`ignore-walk` revision. When updating the dependency, review that revision and the
matching `p4d` download and checksum together. Keep client-specific matching and
version comparisons in [ignore-walk's validation suite](https://github.com/sheepfling/ignore-walk/blob/v0.0.3/docs/validation.md).
