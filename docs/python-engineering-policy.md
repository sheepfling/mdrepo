# Python Engineering Policy

## 1. Scope and principles

This policy governs Python API design, typing, architecture, domain modeling, documentation
and implementation. **Must** denotes a requirement, **should** an expected practice unless
justified otherwise, and **may** a permitted choice. Document exceptions to requirements.

Prefer explicit contracts, broad inputs, precise outputs, validated domain types and named
records. Give each invariant one owner. Favor native language and framework mechanisms.
Make invalid states unrepresentable where practical. Avoid accidental complexity, redundant
validation and speculative abstractions.

## 2. Python baseline and tooling

- Declare a minimum of Python 3.12 or newer. Align package metadata, Ruff, Pyright, CI
  and development tools with that minimum.
- Prefer modern supported syntax and APIs. Never introduce syntax that the minimum
  interpreter cannot parse.
- Enforce mechanical requirements with linting and strict static analysis. Test and review
  semantic contracts, invariants and dependency direction. Tool visibility heuristics can
  differ from the supported API declared in `__all__`.
- Resolve legitimate findings. Scope and justify necessary suppressions. Avoid blanket
  activation of Ruff's `TC` rules and fixes that introduce unnecessary typing guards.

**mdrepo intentionally supports Python 3.10.** The [compatibility exception](design.md#python-compatibility)
covers the baseline, tooling and version-specific features in this policy. Keep `>=3.10`,
`py310` and `3.10` in [pyproject.toml](../pyproject.toml) until an explicit compatibility
change. The following reference configuration applies to projects starting at 3.12.

```toml
[project]
requires-python = ">=3.12"

[tool.ruff]
target-version = "py312"

[tool.ruff.lint]
extend-select = ["D", "UP", "RUF022", "PLC0415", "I"]

[tool.ruff.lint.pydocstyle]
convention = "google"

[tool.pyright]
pythonVersion = "3.12"
typeCheckingMode = "strict"
```

## 3. Public API and visibility

- Public modules must declare an explicit, static, alphabetically ordered `__all__`
  immediately after imports. Include all intentional exports and re-exports. Other names
  are unsupported.
- Prefix internal modules and packages with `_`, and module-private definitions where
  appropriate. Internal modules may omit `__all__`.
- Public signature types, attributes and aliases form part of the API. Every type consumers
  must reference, construct or implement needs a supported public import path. Check nested
  types, callbacks, constructors and properties. Opaque implementation types may stay private.
- A public re-export may expose a private implementation. A reference alone requires no
  re-export. Existing standard library and third-party public paths suffice.
- Prefer supported public import paths without creating cycles. Internal code may import
  directly from its own implementation modules. Exposed types still need supported paths.
- Package-level re-exports are optional. Initializers providing an API must define
  `__all__`. Empty initializers are acceptable.
- Use only other packages' supported APIs. A package may access its own internals.
  Visibility conventions define support commitments without restricting runtime access.

### Public API integrity and type ownership

- Keep one authoritative definition of each domain concept. Public APIs must expose
  the existing domain type through a supported public import path.
- Correct visibility and ownership at the source. Reorganize modules, relocate the
  definition or intentionally re-export the same type where callers need it.
- Never create duplicate types, wrappers, protocols, compatibility aliases or conversion
  layers solely to work around an incorrect API boundary.
- Introduce a compatibility mechanism only when needed to preserve an established
  public contract. Document the guarantee it protects.

When a type is hard to import, fix the dependency direction or the export. Consumers
should be able to use the same type that the domain code produces.

## 4. Module architecture and imports

- Keep modules cohesive and first-party dependencies explicit, directional and acyclic.
  Shared contracts must never depend on their consumers. Resolve cycles by moving
  responsibilities, extracting shared domain definitions or inverting dependencies.
  Avoid catch-all modules and unnecessary fragmentation.
- Declare imports unconditionally at module scope by default. Imports inside functions,
  methods, constructors and properties are prohibited unless a concrete integration or
  runtime requirement is documented.
- Select dependencies conditionally only at application entry points, in CLI layers,
  at composition roots or at integration boundaries. Keep imports at module scope where
  possible. Pass selected implementations through explicit contracts. Handle unavailable
  optional features explicitly. Never suppress missing required dependencies.
- Prefer eager imports. Defer loading only for a concrete operational benefit. Never
  defer imports to hide cycles or make required dependencies optional. Avoid custom proxies,
  hooks and local-import workarounds.
- Prefer runtime imports. Review every `TYPE_CHECKING` guard. Permit one only for a
  justified optional dependency, third-party constraint or specialized typing integration.
  Lint preferences and annotation-only use are insufficient reasons.
- Reserve dynamic imports for modules selected at runtime, such as plugins. Isolate them
  behind typed contracts at integration boundaries.
- Forward references and deferred annotations must preserve dependency visibility,
  runtime annotation resolution, framework introspection, validation and schema generation.

### Import style and symbol references

- Prefer direct imports (`from module import Symbol`) when the name conveys enough meaning.
  This applies to classes, functions, constants, enums, protocols and type aliases. Prefer
  concise, unqualified annotations.
- Retain a module name when it adds context, groups related operations, distinguishes
  conflicting names or follows library conventions such as `import math` or
  `import numpy as np`. Choose meaningful aliases when disambiguation is necessary.
- Prefer importing public symbols directly from supported public modules. Within a package,
  you may import internal symbols directly from their defining modules. Avoid new re-exports,
  intermediate modules or dependency cycles solely to shorten a reference.
- Use `__all__` to declare supported exports regardless of import style. Never introduce
  underscore aliases or private module qualification solely to hide imports. Do not use
  wildcard imports.
- Group standard library, third-party and first-party imports separately, in that order.
  Use automated sorting consistently.

For example, inside the package prefer `from ._models import Diagnostic, Severity`
and `Iterable[Diagnostic]` when the qualification in `Iterable[_models.Diagnostic]`
adds no information. If callers need these types in a public signature, provide
supported public import paths for them.

### Forward-compatible lazy imports

When deferred loading is justified and the project supports Python before 3.15, use
[PEP 810](https://peps.python.org/pep-0810/). Place `__lazy_modules__` after future imports
and before ordinary imports. Use an explicit, static, alphabetically ordered list of fully
qualified module names.

```python
__lazy_modules__ = ["numpy", "scipy.optimize"]

import numpy as np
from scipy.optimize import minimize
```

Earlier interpreters import eagerly. Python 3.15 can defer the listed imports. Prefer
native syntax once the project's minimum reaches 3.15.

```python
lazy import numpy as np
lazy from scipy.optimize import minimize
```

Verify correctness with both eager and deferred loading, including initialization side
effects and the timing of import failures.

### Environment variables and configuration

- Declare environment inputs together in a discoverable configuration module or schema.
  Give names, defaults, parsing, validation and precedence one authoritative definition.
  A Pydantic Settings model can serve as that declaration without parallel constants.
- When callers need a variable name, expose it as a typed symbolic constant through a
  supported import path. Keep the name separate from the value it selects.
- Resolve and validate settings at application boundaries. Pass typed configuration or
  individual validated values to consumers. Avoid import-time snapshots and scattered
  `os.getenv()` or `os.environ` reads.
- Protect resolved secrets. Limit access to consumers that need them. Keep them out of
  logs, representations, validation errors, diagnostics and serialized configuration.

### Module-level constants and state

- Keep module-level values private and immutable by default. Use `_UPPER_CASE` for private
  constants and `UPPER_CASE` for intentional exports. Include public constants in `__all__`.
- Annotate constants with `Final` and a meaningful type. For example, use
  `_DEFAULT_PORT: Final[int] = 8080`. `Final` checks reassignment statically. Use immutable
  collections when contents must stay stable and check for mutable elements or backing stores.
- Prefer state owned by a call or application instance. Mutable globals, caches, registries
  and singletons require a concrete justification. Document ownership, lifetime and how
  mutation is kept safe across calls, tests and concurrent use.

## 5. Static typing

- Fully annotate parameters, return values, model fields and public attributes. Infer
  `self`, `cls` and obvious locals. Keep annotations accurate at runtime.
- Avoid `Any`, `object`, casts and suppressions when a meaningful type or a correct
  implementation is available. Use `object` for genuinely arbitrary inputs.
- Use built-in generics such as `list[T]`, `dict[K, V]`, `set[T]` and `tuple[T, ...]`,
  `collections.abc` interfaces and `T | None` or `A | B`. Avoid deprecated `typing`
  collection aliases, `Optional` and `Union`.
- Declare aliases with `type` and generics with native type parameters where supported.
  Use PascalCase and prefix private aliases with `_`. Export public aliases through
  `__all__`. Introduce aliases for domain meaning or meaningful repetition. Never use
  modern aliases as constructors, base classes or runtime type-checking targets.
- Use `Self` when an instance or class method preserves the receiver's dynamic type,
  including construction via `cls`. Ensure supported subclass constructors are compatible.
  Use a concrete return type when that is the actual guarantee.
- Prefer `Literal` for a small closed set. For a direct modern literal alias, derive runtime
  choices with `get_args(Alias.__value__)`. Introspection neither validates inputs nor
  independently verifies the result statically. Prefer enums when identity or behavior matters.

### Input and output contracts

Accept the least restrictive interface that satisfies the operation and preserves domain
invariants. Require mutation, ordering, sizing, indexing, repeatable iteration, hashability
or a concrete representation only when needed. Normalize only when necessary. Use `Protocol`
for structural requirements that existing interfaces cannot express.

| Required input capability        | Preferred type                                                |
| -------------------------------- | ------------------------------------------------------------- |
| Iteration                        | `Iterable[T]`                                                 |
| Iterator consumption             | `Iterator[T]`                                                 |
| Membership                       | `Container[T]`                                                |
| Length                           | `Sized`                                                       |
| Iteration, length and membership | `Collection[T]`                                               |
| Ordered indexing and slicing     | `Sequence[T]`                                                 |
| Key-value access                 | `Mapping[K, V]`                                               |
| Set semantics                    | `collections.abc.Set[T]`, optionally aliased as `AbstractSet` |
| Mutation                         | `MutableSequence`, `MutableMapping` or `MutableSet`           |

Return the most precise intentional guarantee. Use concrete types for supported
representations and abstract interfaces when the representation is incidental. Use
`Iterator[T]` for lazy single-pass results and `Generator` only when generator-specific
behavior is exposed. A read-only interface can still refer to a mutable object.

## 6. Domain modeling and validation

- Use domain types for meaningful identifiers, constraints and invariants. Keep primitives
  where sufficient. Use enums for closed domains and validated types for extensible
  identifiers. Reject unknown identifiers when membership is required.
- Parse external data into validated domain values at boundaries. Centralize invariant
  enforcement in construction and retain the refined types downstream. Avoid repeated checks.
- `NewType` supplies static distinction only. Use dedicated value objects for runtime
  guarantees. Validation alone is appropriate for relationships between values or when
  type refinement adds no benefit.
- Prefer unions of valid outcomes to combinations of optional fields that allow conflicting
  or incomplete states. Use discriminated unions when runtime discrimination is needed.
- Preserve domain objects until serialization. Keep transport representations separate
  and use native serializers or explicit boundary adapters.

### Records and collection semantics

- Give distinct values named fields, including nested records and collection elements.
  Do not use anonymous fixed-length tuples for records or multiple return values.
- Prefer keyword-only dataclasses for lightweight records and Pydantic models for
  validated or serialized schemas. Construct by name and use attribute access.
- Reserve `NamedTuple` and fixed-length positional forms for intentional interoperability,
  external protocols or mathematical representations. Keep these at boundaries where
  practical. Field order is contractual when positional behavior is supported.
- Reserve `TypedDict` for intentional dictionary contracts such as external APIs,
  serialization, framework integration or typed `**kwargs` forwarding with `Unpack`.
  Prefer explicit keyword parameters in owned signatures. Use `Required` and `NotRequired`
  to distinguish key presence from nullability. Avoid duplicating authoritative schemas.
  `TypedDict` performs no runtime validation.
- Use unrestricted mappings only for genuinely dynamic keys. Avoid making a domain object
  mimic a mapping or sequence just for serialization.
- Use `tuple[T, ...]` for homogeneous immutable collections whose elements share one role.
  Preserve natural collection representations. Convert lists to tuples or sets to frozensets
  only when the contract calls for it. Return existing collections when ownership allows.

### Mutability, equality, and copying

- Distinguish mutable entities from immutable values. Prefer immutability when needed to
  protect invariants. Neither frozen objects nor tuples guarantee recursive immutability
  or hashability. `Final` prevents reassignment statically.
- Prefer generated value equality. Disable it only for intentional alternative semantics.
  Equality, hashing, indexing, iteration, length and truthiness must reflect domain meaning.
  Avoid unintended cross-type equality.
- Reuse stable immutable objects. Copy only for independent identity, state isolation or
  snapshots. Document meaningful snapshot guarantees. Avoid unnecessary allocation and
  materialization.
- Prefer native copying mechanisms. `dataclasses.replace` runs initialization and shares
  unchanged fields. Pydantic `model_copy(update=...)` does not validate updates. Deep-copy
  only when recursive isolation is necessary.
- Preserve dynamic type identity unless conversion is intentional. Never use `asdict`,
  `model_dump` or serialization round trips as general-purpose copying mechanisms.
  Avoid redundant reconstruction, repeated validation and helpers that merely hide them.

## 7. Implementation and domain behavior

- Give rules, configuration dependencies, identifiers and metadata one authoritative
  representation. Keep behavior with its owner where practical.
- Prefer registries or mappings for repetitive identifier-driven dispatch when clearer.
  Preserve evaluation order and handle unsupported identifiers explicitly. Keep simple
  conditionals when they are clearer.
- Return structured diagnostics for programmatic use. Separate data from presentation.
  Never require consumers to parse messages to recover structure.
- Prefer native or generated constructors and explicit typed signatures. Use keyword-only
  parameters for numerous or ambiguous arguments and named constructors for specialized inputs.
- Avoid custom argument binding, divergent static and runtime signatures, and framework
  constructor overrides for convenience. Isolate and document required compatibility adapters.
- Access known fields directly through typed attributes. Reserve reflection for genuinely
  generic behavior. Avoid duplicating validation through both reflection and explicit code.
- Introduce abstractions for demonstrable gains in correctness, clarity, reuse or
  maintainability. Avoid speculative infrastructure, redundant declarations and mechanisms
  that merely relocate complexity.

## 8. Dataclasses and Pydantic v2

### Dataclasses

Prefer dataclasses for lightweight records and values. Use `kw_only=True` for named
construction, `slots=True` where compatible and `frozen=True` for immutable values.
Prefer generated constructors. Use `default_factory` for mutable defaults. Check aggregate
invariants in `__post_init__` and centralize reusable constraints in domain types.

### Pydantic v2

- Use v2 APIs, fully annotated fields, `ConfigDict` and native constructors. Avoid legacy
  nested `Config` classes and deprecated APIs.
- Prefer `Annotated[T, Field(...)]` for constraints and metadata. Give public fields
  meaningful descriptions. Omit assignments and ellipses for required fields. Assign
  static defaults normally. Nullability and omittability are independent.
- Use assignment-form `Field` for constructor metadata such as `default_factory` and
  `alias` when needed for static inference.
- Ordinary mutable defaults are acceptable where Pydantic guarantees independent values.
  Use factories for generated or independently constructed values. Enable default
  validation unless there is a documented reason to opt out.
- Prefer `extra="forbid"` for controlled schemas and `frozen=True` for immutable values.
  Use `validate_assignment=True` where mutation must preserve invariants and strict
  validation where coercion is undesirable.
- Prefer declarative constraints. Use `field_validator` for individual fields and
  `model_validator` for aggregate invariants. Fully annotate validators and avoid
  side effects and redundant validation.
- Use `model_validate` or `model_validate_json` for inputs, `model_dump` or
  `model_dump_json` for serialization and `model_json_schema` for schemas. Reserve
  `model_construct` for trusted, already validated data. Preserve serialization
  semantics and keep internal fields out of public schemas.

These independent declarations illustrate required, nullable, omittable and generated values.

```python
name: Annotated[str, Field(description="Application name.")]
enabled: Annotated[bool, Field(description="Enable processing.")] = True
label: Annotated[str | None, Field(description="Display label.")]
optional_label: Annotated[str | None, Field(description="Display label.")] = None
tags: Annotated[list[str], Field(description="Assigned tags.")] = []
id: UUID = Field(default_factory=uuid4, description="Unique identifier.")
```

## 9. Exceptions

Public exception types, inheritance and documented diagnostic attributes are API contracts.
Prefer meaningful categories and structured diagnostic data separate from human-readable
messages. Keep diagnostic payloads logically immutable using `Final`, read-only properties,
defensive copies or immutable collections according to the enforcement required.

Never freeze exception instances or interfere with tracebacks, chaining or notes. Preserve
causes when translating exceptions and avoid unnecessary wrappers.

## 10. Documentation and compatibility

- Public modules, classes, functions, methods and properties must have Google-style
  docstrings. Document package-level APIs, public models and constructors. The class
  docstring can cover construction. Unchanged overrides may inherit documentation.
  Empty initializers and private definitions need docstrings only where useful.
- Use concise single-line docstrings when sufficient. Explain relevant behavior,
  constraints, exceptions, side effects and guarantees. Avoid repeating annotations
  and adding empty sections. Public Pydantic field descriptions must explain meaning.
- Treat incompatible changes to supported import paths, signatures, types, input acceptance,
  output guarantees, record fields, positional order, dictionary keys, validation, defaults,
  requiredness, exception contracts and serialization as breaking changes.
- Document supported environment names, accepted values, missing and empty value behavior,
  defaults and precedence. Incompatible changes to these contracts, public constants or
  observable state guarantees such as lifetime and mutability are breaking changes.
- Preserve supported contracts. Incidental implementation details may change. Isolate and
  document required compatibility mechanisms and policy exceptions. Reassess them when
  their original constraints disappear.

## 11. Review checklist

Before accepting an implementation, verify that the following statements hold.

- Public APIs are explicit, documented and independently usable. Each exposed domain
  type has one owner and a supported import path to that definition.
- Dependencies are directional and visible. Imports are concise, retained namespaces
  add meaning and import workarounds do not conceal architectural defects.
- Environment inputs have one discoverable declaration. Typed settings are resolved at
  boundaries, secrets stay protected and tests cover precedence and missing values.
- Constants have intentional visibility and precise `Final` types. Stable collections resist
  mutation. Any shared state has a justified owner, lifetime and isolation strategy.
- Inputs require only necessary capabilities. Outputs preserve intentional guarantees.
- Domain invariants, named records and valid outcomes survive processing until serialization.
- Collection conversions, copying, immutability, reflection and abstractions have a concrete purpose.
- Static and runtime contracts agree. Native mechanisms are preferred and supported
  compatibility is preserved.
