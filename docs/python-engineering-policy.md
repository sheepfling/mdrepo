# Python Engineering Policy

## 1. Purpose and scope

Apply this policy to Python code, tests, tooling and reviews. Aim for explicit, stable,
statically analyzable contracts. Preserve domain meaning, prevent invalid states where practical
and give each invariant one owner. Prefer straightforward solutions with minimal duplication.

**Must** means mandatory. **Should** means expected unless there is a concrete reason to deviate.
**May** permits a choice. Direct requirements and prohibitions are mandatory. Preferences
describe expected practices. See [compatibility and exceptions](#13-compatibility-and-policy-exceptions).

## 2. Python version and language features

Projects must declare their minimum Python version. The standard baseline is 3.12 or newer.
Metadata, linting, static analysis, CI and development tools must agree. All syntax must work
on the declared minimum. Prefer current, native language features over legacy or custom equivalents.

**mdrepo intentionally supports Python 3.10.** The [compatibility exception](design.md#python-compatibility)
covers the baseline and version-dependent syntax in sections 4 and 12. Keep the minimum in
place unless an explicit breaking change revises it.

## 3. Public API and visibility

### 3.1 Public API declaration

Every public module must declare a static, explicit, alphabetically ordered `__all__` immediately
after imports and before other definitions. Include all intentional exports and re-exports.
Do not compute the list at runtime. Names outside it carry no support commitment.

### 3.2 Public API types

Parameters, results, public attributes and aliases are part of the supported contract.
Every type consumers need to name, construct or implement must have a public import path.
Check nested types, callbacks, constructors and properties too. An intentional re-export
may expose an internal definition. Prefer the supported path in annotations unless it would
create a cycle or unnecessary coupling. Existing public paths suffice, including standard
library and third-party paths. Avoid re-exporting a type everywhere it appears.

### 3.3 Internal implementation

Prefix internal modules and packages with `_` and mark module-private definitions similarly
where appropriate. Internal modules may omit `__all__`. Internal sharing alone never warrants
promotion to the public API. Implementation types may stay private when callers need no direct
access. Visibility defines support commitments without restricting runtime access.

### 3.4 Imports

Use conventional import names and standard aliases, including for internal dependencies.
Do not add underscore aliases solely to hide imports. Prefer direct imports from supported
modules and avoid needless indirection.

### 3.5 Package initializers

An initializer providing a package API must define `__all__`. Empty initializers are acceptable.
Add package-level re-exports only when they improve the API.

### 3.6 Consumption and compatibility

Use other packages through their supported public APIs. A package may access its own internals.
Incompatible changes to supported import paths, signatures and exposed types are breaking.
Private implementation details may change while supported behavior remains intact.

## 4. Static typing

### 4.1 General requirements

Fully annotate parameters, return values, model fields and public attributes. Conventional
`self` and `cls` may be inferred. Use precise annotations consistent with runtime behavior.
Prefer inference for obvious local variables. Avoid `Any` and reserve `object` for genuinely
arbitrary values. Never add a cast, suppression or artificial typing construct solely to
silence a legitimate type error.

### 4.2 Type aliases and generics

Where the supported minimum permits, use the Python 3.12 `type` statement and native type
parameters for aliases, functions and classes. Avoid legacy `typing.TypeAlias` and implicit
aliases where that syntax is available. In mdrepo, keep declarations parseable on 3.10.

Use PascalCase and prefix private aliases with `_`. Export supported aliases through
`__all__`. Use aliases to capture concepts or remove meaningful repetition. Avoid merely
renaming a simple type. Never use modern aliases as constructors, base classes or runtime
type-checking targets. Choose `NewType` or a dedicated class for nominal distinctions.
Incompatible public alias changes are breaking.

### 4.3 Input type generality

Accept the broadest input that supplies the required behavior. Prefer read-only
`collections.abc` interfaces. Require mutation or a specific representation only when the
operation depends on it. Normalize once when needed. Avoid abstractions and conversions that
add no useful flexibility.

| Capability                                             | Interface                                 |
| ------------------------------------------------------ | ----------------------------------------- |
| Iterate or consume an iterator                         | `Iterable[T]` or `Iterator[T]`            |
| Length alone                                           | `Sized`                                   |
| Iteration, membership and length                       | `Collection[T]`                           |
| Ordered indexing or sequence mutation                  | `Sequence[T]` or `MutableSequence[T]`     |
| Key lookup or mapping mutation                         | `Mapping[K, V]` or `MutableMapping[K, V]` |
| Set operations                                         | `collections.abc.Set[T]`                  |
| A structural contract missing from existing interfaces | `typing.Protocol`                         |

### 4.4 Return type precision

Preserve domain types and all intended guarantees. Prefer a concrete result when its
representation and capabilities are guaranteed. Use an abstract interface when representation
is incidental or supported capabilities are deliberately limited. Narrowing inputs or
weakening outputs can break consumers.

## 5. Domain modeling and invariant enforcement

### 5.1 Semantic types

Use domain types for identifiers and meaningful constraints. Prefer `Literal` for small fixed
choices, enums for reusable closed sets and validated types for extensible identifiers.
Reject unknown members of closed domains. Keep ordinary primitives where they suffice.

### 5.2 Parsing and validation

Accept general input at boundaries and parse it into validated domain values. Establish
invariants at construction, centralize them and retain the refined type downstream.
Avoid duplicate checks. Validation alone is appropriate for relationships between existing
values or when no refinement is useful. `NewType` provides static distinction only. Use a
value object for runtime constraints, encapsulation or domain behavior.

### 5.3 Structured data

Use `TypedDict` for fixed dictionary shapes needing static checks, dataclasses for lightweight
records and Pydantic for runtime validation, parsing, serialization or schemas. Unrestricted
mappings are appropriate only for genuinely dynamic data.

### 5.4 State and outcomes

Prefer explicit variants for mutually exclusive outcomes and discriminated unions when
runtime discrimination matters. Avoid unrelated optional fields that allow contradictory or
incomplete states. Keep results structured until serialization or presentation.

### 5.5 Mutability

Separate mutable entities from immutable values. Prefer immutable values when changes could
invalidate an invariant. Avoid unintended sharing. Read-only interfaces constrain supported
operations. Runtime immutability requires immutable contents too. Frozen objects are shallow,
and `Final` checks reassignment statically.

### 5.6 Named records and collection semantics

Distinct roles must have named fields, including multiple return values, nested records and
collection elements. Do not encode records in anonymous fixed-length tuples or rely on
comments or unpacking to explain positions. Prefer dataclasses, Pydantic for validated
schemas, or at least a `NamedTuple` when callers need tuple behavior. Positional forms may
remain at boundaries for external APIs, established protocols, mathematical representations
or intentional interoperability.

Use `tuple[T, ...]` for an immutable collection of values sharing a role. Identical element
types alone do not make a record homogeneous. Tuple contents may be mutable or unhashable.

Preserve the natural representation when it satisfies the output contract. Return an existing
list when ownership and encapsulation allow it. Convert collections only for a concrete need
such as stable membership, snapshots, normalization, interoperability or hashability.
Avoid needless allocation and materialization. Distinguish ownership from read-only access
and immutability. Incompatible changes to public records and collection representations
are breaking.

### 5.7 Object copying, identity and reconstruction

Reuse stable immutable values. Copy only for independent identity, isolation of mutable state
or a snapshot. Document supported snapshot semantics. Preserve dynamic types unless conversion
is intentional. Avoid helpers that merely hide unnecessary copies.

Prefer native copying mechanisms. `dataclasses.replace` runs initialization and shares unchanged
fields. Use it for actual changes or intentional reconstruction. Pydantic `model_copy` may be
used for trusted data. Updates passed to `model_copy(update=...)` bypass validation.
Avoid redundant construction checks on already valid values.

Choose shallow or deep copying deliberately. Deep copying requires a need for recursive
isolation. Copying alone guarantees neither validation nor deep immutability. Keep serialization
separate. Never use `asdict`, `model_dump` or a round trip through an unrestricted mapping
just to clone a typed value.

## 6. Domain behavior and declarative dispatch

### 6.1 Domain ownership

Keep behavior, settings and metadata close to their owning definitions. Maintain one
authoritative declaration of relationships and configuration dependencies. Adding a rule
should not require synchronizing unrelated conditionals, registries and messages.

### 6.2 Dispatch

Prefer mappings, registries or metadata for behavior chosen by identifier. Preserve evaluation
order and explicitly handle unsupported identifiers when required. Use a simple conditional
when it communicates the decision better. Avoid abstractions that merely relocate branches.

### 6.3 Diagnostics

Keep diagnostics structured and typed through processing. Separate data from presentation.
Consumers must be able to obtain machine-readable details without parsing human messages.

## 7. Constructor and implementation design

### 7.1 Constructor contracts

Prefer native argument binding and generated constructors. Use explicit fully typed signatures
when parameters are known. Favor keywords for numerous or easily confused arguments and
named constructors for specialized workflows. Avoid reimplementing positional, keyword,
duplicate and missing argument handling. Convenience alone does not justify overriding a
generated constructor.

### 7.2 Static and runtime consistency

Keep one implementation when it can satisfy both static and runtime requirements.
`TYPE_CHECKING` imports may break cycles or avoid runtime dependencies. Do not substitute
a signature under `TYPE_CHECKING` that misrepresents runtime construction or method behavior.

### 7.3 Framework integration

Prefer native framework construction, validation and serialization. Bypasses need concrete
justification. Avoid metaprogramming, workarounds and duplicate signatures. Isolate and
document any compatibility mechanism needed to preserve public behavior.

### 7.4 Simplicity

Prefer idiomatic, explicit code. Add abstractions only for demonstrated benefits in
correctness, clarity, reuse or maintenance. Avoid speculative infrastructure, synchronized
copies of a contract and information already expressed by the language or framework.

## 8. Dataclasses and value objects

Prefer dataclasses for lightweight records, `frozen=True` for values, `slots=True` where
compatible and `kw_only=True` when positional construction could be ambiguous. Use generated
constructors where adequate, `default_factory` for mutable defaults and `__post_init__` for
invariants beyond field types. Put shared constraints in reusable domain types. A frozen
dataclass can still contain mutable members.

## 9. Pydantic v2 models

### 9.1 Model definitions

Use Pydantic v2 APIs, fully annotated fields and `ConfigDict`. Avoid deprecated v1 APIs
and nested `Config` classes. Prefer native construction. All public API, typing and
documentation requirements apply to public models.

### 9.2 Field declarations

Prefer `Annotated[T, Field(...)]` for metadata and constraints. Public fields must have a
meaningful `Field(description=...)`. Required fields must omit default assignments and must
never use ellipsis to mark requiredness. Nullability and omission are independent. Assign
static defaults outside `Annotated`. Use assignment-form `Field` when constructor arguments
such as aliases or factories need static checker support. Avoid redundant declarations.

```python
name: Annotated[str, Field(description="Application name.")]
enabled: Annotated[bool, Field(description="Enable processing.")] = True
label: Annotated[str | None, Field(description="Display label.")]
subtitle: Annotated[str | None, Field(description="Secondary display text.")] = None
id: UUID = Field(default_factory=uuid4, description="Unique identifier.")
```

### 9.3 Defaults

Defaults must satisfy field constraints. Enable default validation unless a documented
reason prevents it. Ordinary mutable collection defaults may use Pydantic's per-instance
copying guarantee. Use a factory for generated, computed or independently constructed
values. Never evaluate dynamic defaults at class definition time.

### 9.4 Configuration

Prefer `extra="forbid"` for controlled schemas and `frozen=True` for configuration and values.
Use `validate_assignment=True` where mutation must preserve validation. Choose strictness
according to the model's responsibilities and where coercion would be inappropriate.

### 9.5 Validation

Prefer declarative constraints. Use fully typed `field_validator` methods for individual
fields and `model_validator` for relationships. Avoid redundant checks and unintended side
effects. Use shared validated types for recurring invariants.

### 9.6 Serialization

Validate external data with `model_validate` or `model_validate_json`. Keep typed models
until serialization. Use `model_dump` or `model_dump_json` for output and `model_json_schema`
for schemas. Use `model_construct` only with trusted, already validated data. Preserve
supported serialization behavior when replacing mechanisms.

### 9.7 Compatibility

Incompatible changes to supported field types, requiredness, defaults, constraints,
aliases, schemas or serialization are breaking changes. Keep internal implementation
fields out of public schemas.

## 10. Exceptions and error contracts

### 10.1 Design

Public exceptions are supported API. Prefer meaningful exception classes for distinct
failure categories. Provide structured diagnostic attributes and keep them logically
immutable after construction. Use read-only interfaces, immutable contents, defensive
copies, `Final` or properties as the required isolation and enforcement warrant.

### 10.2 Runtime behavior

Never freeze exceptions or restrict standard traceback handling, chaining or notes.
Chain the underlying cause explicitly when translating a failure where appropriate.
Avoid wrappers that simply rename an adequate exception.

### 10.3 Compatibility

Document public exceptions and diagnostic attributes. Incompatible changes to types,
inheritance or documented diagnostics are breaking. Keep presentation separate from
machine-readable data.

## 11. Documentation

### 11.1 Coverage

Supported public modules, classes, functions, methods, properties and packages offering
an API must have docstrings. Document constructors on the class or constructor. Overrides
may inherit unchanged contracts. Empty initializers need no docstring. Internal documentation
may be omitted where decisions and constraints are obvious.

### 11.2 Style

Use Google-style docstrings. A single line may suffice. Cover behavior, arguments,
results, exceptions, side effects and constraints where relevant. Describe supported
behavior accurately. Avoid boilerplate, empty sections and restating obvious annotations.

### 11.3 Models and schemas

Public models must have class docstrings. Describe each public Pydantic field's meaning
and explain domain invariants that types and constraints cannot express.

## 12. Tooling and enforcement

### 12.1 Project configuration

Keep `requires-python`, Ruff's target, Pyright's version and development tools aligned.
The standard reference is `>=3.12`, `py312` and `3.12`. For this repository use `>=3.10`,
`py310` and `3.10` as declared in [pyproject.toml](../pyproject.toml). Use strict Pyright
and Ruff's Google docstring, modernization and sorted export checks.

### 12.2 Automated enforcement

Automate mechanical rules with linting, static analysis and focused tests. Account for
differences between tool visibility heuristics and declared exports. Resolve legitimate
errors and justify any narrowly scoped suppression. Review semantic contracts, domain
invariants and architecture directly. See the [verification commands](../CONTRIBUTING.md#review-and-verification).

## 13. Compatibility and policy exceptions

Preserve supported imports, signatures, types, validation, exceptions, record shapes,
collection contracts and serialization unless a breaking change is intentional. Remove
complexity that serves only unsupported internals. Document concrete justification for
every mandatory deviation. Isolate exceptions where practical and revisit them when
their constraints change. Departures from recommended practices need an actual requirement.

## 14. Engineering review criteria

- Can a consumer use the entire declared API through supported imports?
- Do inputs require only necessary capabilities and do results retain their guarantees?
- Are distinct roles named, invariants enforced once, invalid states excluded where practical
  and domain types preserved?
- Does each collection conversion or copy serve a specific ownership, identity, isolation,
  interoperability or snapshot need?
- Does one definition own each validation rule, dependency and dispatch decision?
- Do annotations and documentation match runtime behavior and supported compatibility?
- Does the implementation use native mechanisms and the simplest design that meets the need?

## 15. Governing principles

Declare public contracts explicitly. Accept broad inputs and promise precise outputs.
Parse into meaningful types and keep them through processing. Exclude invalid states
where practical. Give each decision one owner. Prefer convention and simplicity.
Protect supported contracts while keeping implementation choices private. Name distinct
values, group repeated values by role and copy only when the contract calls for it.
