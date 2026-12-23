# Agent guidance

## Working on mdrepo

Before implementing or reviewing a change, read the
[Python Engineering Policy](docs/python-engineering-policy.md), the
[contributor guide](CONTRIBUTING.md) and the relevant
[specification](docs/sdc/README.md). Apply them without waiting for a review comment.

- **Keep Python 3.10.** This minimum is intentional. Use `mdrepo._compat` for
  version differences. Revisit the minimum only as an explicit compatibility change.
- Check [type ownership](docs/python-engineering-policy.md#public-api-integrity-and-type-ownership).
  Expose the existing domain type by fixing its location or export. Reserve compatibility
  adapters for established behavior.
- Follow the [import style](docs/python-engineering-policy.md#import-style-and-symbol-references).
  Import unambiguous symbols directly. Keep meaningful namespaces and use `__all__`
  to declare exports.
- Keep [dependencies](docs/design.md#module-dependencies) acyclic. Import at module
  scope. Fix dependency direction before considering a local import or a
  `TYPE_CHECKING` guard. Document any permitted exception.
- Resolve [environment settings](docs/python-engineering-policy.md#environment-variables-and-configuration)
  at the boundary. Keep secrets out of output and review
  [module state](docs/python-engineering-policy.md#module-level-constants-and-state)
  for accidental sharing across runs.
- Use named construction and attribute access for records. Keep collections in
  their natural form. Justify conversions and copies by a contract or ownership need.
- Parse rule IDs once. Keep feature settings with rule metadata and use the same
  decisions for execution, inspection and reporting.
- Follow the [review and verification steps](CONTRIBUTING.md#review-and-verification).
  When a review identifies a recurring problem, add a focused regression test or
  lint check where practical. Keep general rules in the policy, project steps in
  `CONTRIBUTING.md` and implementation rationale in the [design notes](docs/design.md).

## Adopting the tools elsewhere

When asked to help adopt `rumdl` and `mdrepo` in another repository:

- Read [the adoption guide](docs/adopting.md) and [the CI integration guide](docs/ci-integration.md).
- Inspect the target repository's Markdown scope, existing tool configuration, dependencies, and CI
  before proposing edits. Preserve existing settings and CI structure.
- Use `mdrepo init` only when no mdrepo configuration exists. It creates a sidecar and refuses to
  overwrite discovered configuration. Ask the user to review its scope and choose real graph roots.
- When rumdl is installed, leave ordinary missing-file and heading-fragment checks to rumdl; enable
  mdrepo missing-target checks only for standalone use or an explicit policy decision.
- Keep both CI checks separate and run them after formatting, tests, and generated-file steps.
- Validate with the target repository's selected Python and installed tool versions. Report the
  exact commands and results, and distinguish local validation from hosted CI results.
