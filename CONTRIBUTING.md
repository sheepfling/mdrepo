# Python engineering policy for mdrepo

Use this guide when writing or reviewing Python in this repository. The
[specification](docs/sdc/README.md) defines supported behavior. The
[design notes](docs/design.md) explain the implementation choices. For environment setup,
see [Development](README.md#development).

**Python 3.10 is the intentional minimum.** The
[compatibility exception](docs/design.md#python-compatibility) applies to language
features, typing syntax and tooling. Keep metadata, Ruff, Pyright and CI aligned.
Use [`_compat`](src/mdrepo/_compat.py) for TOML and string enums. Defer Python 3.12
`type` statements and native type parameters until the minimum changes explicitly.

## Review the consumer contract

- Follow the [public API contract](docs/sdc/README.md#s7-python-api-and-visibility).
  Declare a static, alphabetically sorted `__all__` immediately after imports in each
  public module. Include intentional re-exports. Empty initializers are fine.
- Keep internal modules and private definitions underscored. Use conventional import
  names. Avoid aliases added solely to hide imports and re-exports added for convenience.
  Use dependencies through their public APIs. Keep the tested
  [`gitignore-walk` version pinned](docs/gitignore.md) between deliberate upgrades.
- Trace every type a caller needs through constructors, callbacks, nested collections,
  attributes, properties, aliases and results. Each must have a supported import path.
  An intentional re-export can supply that path. For example, callers can import
  `GitIgnoreDecision` from [`mdrepo.gitignore`](docs/gitignore.md#python-api).
- Fully annotate signatures, attributes and model fields. Require only the operations
  used on inputs. For example, accept `Iterable[str]` for one pass over patterns and
  guarantee `tuple[bool, ...]` for ordered results from `is_ignored_many`.
  Reserve `object` for arbitrary values. Prefer precise types over `Any`. Use a
  `Protocol` when no existing interface expresses what a caller must provide.
- Introduce a PascalCase type alias only for a meaningful concept or repeated structure.
  Export public aliases and keep private aliases underscored. Use `NewType` for a
  static distinction when no runtime validation is needed.
- Write Google-style docstrings for public modules, classes, functions, methods and
  properties. Document construction, constraints, side effects and errors where relevant.
  Document public exception attributes and keep diagnostics logically immutable.
  Preserve exception chaining, tracebacks and notes.
- Treat incompatible changes to imports, signatures, exposed types, defaults,
  validation, exception contracts and serialized data as breaking changes.
  Identify them before implementation and document any intentional migration.

## Establish invariants at construction

- Parse external values once. Use a `Literal` for a small fixed choice, an enum for
  a reusable closed set and a validated value object for a constrained identifier.
  Reject unknown members at the boundary. Carry the validated type through processing.
- Prefer generated constructors and named alternatives for specialized input.
  Keep static and runtime signatures aligned. Avoid custom argument binding and
  replacement signatures under `TYPE_CHECKING`.
- Prefer frozen, slotted dataclasses for values and keyword-only fields when positional
  arguments are ambiguous. Enforce remaining invariants in `__post_init__`. A frozen
  dataclass can still contain mutable members. Use immutable members when that matters.
- Use Pydantic v2 for validated configuration. Follow [`_ConfigModel`](src/mdrepo/_config.py)
  for `ConfigDict`, extra keys and default validation. Prefer declarative constraints.
  Use field validators for individual fields and model validators for relationships.
  Validate external data with `model_validate` and serialize with `model_dump` at the boundary.
- Describe public model fields with `Annotated[T, Field(description=...)]`. Omit
  assignments for required fields. `T | None` allows null. Assign a default to permit
  omission. Use ordinary assignment for static defaults and assignment-form `Field`
  for aliases or generated defaults.
- Keep distinct outcomes explicit. A suppressed diagnostic cannot carry an edit.
  Retain structured diagnostics through filtering and sorting. Use `TypedDict` for
  fixed dictionary schemas and keep presentation in the renderers.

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

## Review and verification

Run the relevant focused checks while editing, then run `python -m scripts.ci` before
pushing. Use the supported minimum when checking compatibility.

| Change                                  | Focused check                                                                                 |
| --------------------------------------- | --------------------------------------------------------------------------------------------- |
| Python API                              | `python -m pytest -q tests/src/test_package_surface.py`                                       |
| Signatures and public type completeness | `python -m scripts.check_pyright`                                                             |
| Rule selection and configuration        | `python -m pytest -q tests/src/test_effective_rules.py tests/src/test_config_edges.py`        |
| Specification and examples              | `python -m pytest -q tests/scripts/test_sdc.py tests/scripts/test_documentation_contracts.py` |

Ruff checks annotations, public docstrings and export ordering. Pyright checks types.
Review the diff from a caller's perspective. For packaging or public API changes,
exercise the installed wheel using public imports outside the checkout. Fix legitimate
type errors. Scope unavoidable suppressions narrowly and explain why. Document policy
exceptions with their reason and the condition for removing them.

In the PR, identify the behavior or contract affected, the regression test or example
that proves it, and any remaining limitations. Report local results separately from
hosted checks on the pushed commit.
