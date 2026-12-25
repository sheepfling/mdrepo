# Choose a workspace backend

**Start with automatic detection.** Run these read-only commands at your checkout root.
You can leave the ignore settings out of your configuration in most projects.

```bash
mdrepo doctor
mdrepo check . --summary
```

Look for two lines like these in the first command's output.

```text
Workspace root: /projects/example
Ignore policy: git (git-hybrid, mode=auto)
```

`git` identifies the version control system. `auto` is the requested policy.
`git-hybrid` is the backend that [ignore-walk](https://pypi.org/project/ignore-walk/0.0.3/)
selected. It evaluates ignore rules locally and asks Git which files are in the index.
Use `mdrepo config` to see what the project requested and `mdrepo doctor` to see
what actually ran.

- [Try an override](#try-a-different-policy-once) or [save a team policy](#save-a-policy-for-the-team)
- [Explain a fallback](#explain-a-fallback) or [check a nested workspace](#check-a-nested-workspace)
- [Look up a client](configuration.md#workspace-ignore-policy) or [configure Perforce](#perforce)

## Why a tracked page matters

Suppose Git already tracks `tracked.local.md`. Then you add `*.local.md` to
`.gitignore` and create an untracked `draft.local.md`. Your README links to both.

```markdown
[Guide](tracked.local.md)
[Draft](draft.local.md)
```

```bash
mdrepo doctor tracked.local.md
mdrepo doctor draft.local.md
mdrepo check README.md --select MDR006
```

With `git-hybrid`, the tracked page stays in the scan and link graph. The draft
is skipped. Both inspections exit with 0. The check exits with 1 because only
the link to the draft triggers [MDR006](rules.md#mdr006).
With portable Git rules alone, both files match and both links trigger MDR006.
An explicit mdrepo `exclude` still applies even to tracked files.

To inspect an ignored draft, run `mdrepo doctor draft.local.md --set respect-gitignore=false`.
This setting works across all backends. It admits ignored sources for inspection
while keeping them outside the graph and subject to MDR006 as link targets.

## Try a different policy once

Use a quoted TOML table with `--set` to replace the entire `ignore` table for one
command. A dotted override like `--set ignore.mode=git-native` keeps other keys
that may conflict with the new mode. `--ignore` skips rule IDs.

In the Git example, compare portable matching, mandatory tracking information
and Git's own rule evaluator with tracking enabled.

```bash
mdrepo doctor tracked.local.md --set 'ignore={mode="auto",execution="portable"}'
mdrepo doctor tracked.local.md --set 'ignore={mode="auto",membership="require-membership"}'
mdrepo doctor tracked.local.md --set 'ignore={mode="git-native",membership-aware=true}'
```

Expect `git-portable` to skip the page and both `git-hybrid` and `git-native` with
tracking enabled to select it. By itself, `git-native` asks Git to match rules
without consulting the index.
To try the default again, use `mdrepo doctor --set 'ignore={mode="auto"}'`.

## Save a policy for the team

For CI that must know which files are tracked, put this in `pyproject.toml`.
Use `[ignore]` as the heading in a standalone `mdrepo.toml`. Keep checkout
metadata and install the [matching client](configuration.md#workspace-ignore-policy)
on both machines. Unknown tracking status or a missing client fails the scan with exit 2.

```toml
# mdrepo-doc-example
[tool.mdrepo.ignore]
mode = "auto"
membership = "require-membership"
```

With `mode = "auto"`, choose either `membership` (which files to keep) or
`execution` (who evaluates the rules). You can omit both to get the default.

| Goal                                                           | Setting                                                 |
| -------------------------------------------------------------- | ------------------------------------------------------- |
| Keep known tracked pages and allow portable fallback (default) | `membership = "prefer-membership"`                      |
| Fail if tracking information is unavailable                    | `membership = "require-membership"`                     |
| Match local rules without starting a client                    | `execution = "portable"` or `membership = "rules-only"` |
| Require the client's rule evaluator                            | `execution = "native"`                                  |
| Use portable rules only when the client is missing             | `execution = "prefer-native"`                           |

Portable matching can miss client settings such as Subversion properties.
Native matching alone gives no general guarantee that tracked pages stay eligible.
Client failures such as a timeout can still stop the scan.

### Choose a specific version control system

For a source export or conflicting checkout markers, combine a
[scheme name](configuration.md#workspace-ignore-policy) with `-portable`, `-native`
or `-prefer-native`. For example, to read `.hgignore` without Mercurial installed,
replace the whole table with this one.

```toml
# mdrepo-doc-example
[tool.mdrepo.ignore]
mode = "mercurial-portable"
```

See ignore-walk's [backend settings][settings] and [tracking options][tracking]
for per-system details. The pinned release treats non-Git backends as experimental.

## Explain a fallback

Compare `mdrepo doctor --format json` locally and in CI. Check `ignore.workspace_root`,
`ignore.scheme`, `ignore.backend` and `ignore.fallback_reason`. A null reason means
no fallback. Under the default policy, look for these reasons.

| Reason             | What to check                                                                    |
| ------------------ | -------------------------------------------------------------------------------- |
| `no-workspace`     | A plain directory uses portable Git rules. Pick a mode for another export.       |
| `no-index`         | A fresh Git directory may have no index yet. Check the checkout or stage a file. |
| `client-missing`   | Put the detected system's client on `PATH` before running mdrepo.                |
| `network-disabled` | Perforce uses local rules until you allow connected queries.                     |

For a specific file, compare `selected_documents` and `graph_exclusion` in
[`mdrepo doctor PATH --format json`](configuration.md#inspect-discovery).
An excluded page is a successful inspection. A configuration or client error exits with 2.

## Check a nested workspace

A subproject can have its own mdrepo configuration and share the parent Git
checkout. In this case `doctor` shows different project and workspace roots.
Automatic mode handles this. If you set `mode = "git-native"` explicitly, add
`allow-subdirectory = true` to the same table.

A parent scan skips independent checkouts. From a Git root containing a Mercurial
checkout in `child/`, the first command uses the child's settings even if only
the parent has configuration. The second shows why the parent skips the page.
The last command checks the child separately.

```bash
mdrepo doctor child/README.md
mdrepo doctor --root . child/README.md
mdrepo check --root child .
```

## Perforce

A Perforce ignore file alone does not create a nested checkout boundary.
To check such a directory inside Git with local Perforce rules, run
`mdrepo check --root child . --set 'ignore={mode="perforce-portable"}'`.

In a trusted, detected Perforce workspace, use the following command to require
connected tracking information. Pass the flag again on each check that needs it.

```bash
mdrepo doctor --allow-vcs-network --set 'ignore={mode="auto",membership="require-membership"}'
```

Project settings cannot grant permission. Native clients still read their own
configuration. The flag does not sandbox those programs.

[settings]: https://github.com/sheepfling/ignore-walk/blob/v0.0.3/docs/configuration.md#choose-an-execution-mode

[tracking]: https://github.com/sheepfling/ignore-walk/blob/v0.0.3/docs/policies.md#tracked-files-and-ignore-rules
