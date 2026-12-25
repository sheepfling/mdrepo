# Rule reference

Start with the ID in your diagnostic. For example, if you see
`README.md:1:10: error MDR007`, the destination starts at line 1, column 10.
Run these commands from the repository root.

```bash
mdrepo rules MDR007
```

```text
MDR007  error    fixable     directory-trailing-slash
  Existing local directory destinations must omit trailing slashes.
  Example  [Guide/](docs/?q=1#start) -> [Guide/](docs?q=1#start)
  Repair   Trim trailing slashes from the path. Keep the label and suffix.
  Try      mdrepo fix . --select MDR007 --dry-run --format text
```

The lookup prints a command you can run separately. Each suggestion checks files,
shows the graph or previews edits. Use `--format text` on the lookup if your project
defaults to JSON. To limit a preview to the file named in the diagnostic, replace
`.` with that file.

```bash
mdrepo check README.md --select MDR007 --summary
mdrepo fix README.md --select MDR007 --dry-run
```

If your project uses JSON or GitHub output, add `--format text` for diffs.
Read the diff before applying it. A preview exits with `1` when it proposes edits
or a visible finding meets `fail-on`.
To apply the preview, replace `--dry-run` with `--diff`. Then run `mdrepo check .`
to see what remains across the repository. A fix can write files and still exit with
`1` if another finding meets your failure threshold. Exit `2` means the command failed.

## Why did the preview exit 1 with no diff?

For example, put `[Local](file:///tmp/report.md)` on the first line of `page.md`.
Run `mdrepo fix page.md --select MDR002 --dry-run`. There is no patch on stdout.
Read stderr for the location, reason and next step.

```text
mdrepo: 1 document selected, 0 automatic edits, 1 finding for manual review
page.md:1:9: error MDR002 file:// destination is machine-local and not repository-portable
  hint: Cannot infer a portable destination from this path. Link to a shared copy.
For a repair example, run mdrepo rules MDR002 --format text
mdrepo: exit 1 because a finding meets --fail-on error
```

Both the preview and the write command count distinct edits. Several findings can
share one edit. The preview lists visible findings without their own safe edit
for manual review. Add `--summary` for counts by severity and rule before any
changes. After a real fix, the summary counts the results of the recheck.

## Which files did mdrepo check?

Run these commands at the project root. Substitute an existing page for `docs/setup.md`.

```bash
mdrepo doctor
mdrepo doctor docs/setup.md
mdrepo check docs --summary
```

From a subdirectory, `mdrepo check .` selects that directory and its descendants.
Omit the path for the entire project. The same applies to `fix`. For example,
from `docs/`, `mdrepo fix README.md --dry-run` previews a change to `docs/README.md`.
With `--root ..`, the same filename refers to the top-level README.

1. Confirm the project root and configuration files in load order. If the root is
   wrong, repeat with `--root /path/to/project`. Use `mdrepo config` for every setting.
2. Check the file's scope. The ignore backend can name the exact pattern, source and line.
   For a pattern exclusion, inspect `include` and `exclude`. An explicitly named file
   still has to match the discovery policy.
3. Compare the selected count with the repository total. A directory can select
   zero files and exit successfully. The summary groups visible findings by rule
   and counts suppressed findings separately, even with `--show-suppressed`.

`doctor` inspects file names and settings without parsing Markdown. Its exit status
is zero when it can explain the scope, including an excluded file. Use `check`
to enforce policy. For machine-readable scope, see the
[doctor report](configuration.md#inspect-discovery).

## Why did a check stay quiet?

Inspect the project's settings before changing files. For example, with the default
configuration, selecting [MDR004](#mdr004) still leaves missing-file checks off.
When a selected rule is disabled, `check` and `fix` explain the setting on stderr.
This notice adds no finding and leaves the exit status unchanged.

```bash
mdrepo check . --select MDR004
```

```text
mdrepo: skipped MDR004 (links.check-missing-targets=false). Run mdrepo rules MDR004 --format text
```

To inspect the same policy without scanning files, use the effective rule listing.

```bash
mdrepo rules MDR004 --effective --select MDR004
```

```text
MDR004  disabled  error    missing-local-target  (links.check-missing-targets=false)
```

Here `error` is the severity a finding would have. To try the switch for one invocation,
run `mdrepo rules MDR004 --effective --set links.check-missing-targets=true`. Repeat the
same override on `check` to actually inspect files. No setting is saved.

- `mdrepo rules` lists built-in defaults. In that view, `--select` and `--ignore` filter
  the list. In `mdrepo rules --effective` they simulate the same options on `check`.
  Disabled rules stay visible. Pass a positional ID to inspect just that rule.
- The first blocking reason wins. Check `rules.ignore`, then `rules.select`, then the
  feature switch. Use `mdrepo config` to find the root and configuration sources.
- Enabled means the policy allows a check. File scope, graph roots and exceptions still
  determine what gets reported. Run `mdrepo doctor` to see which configured roots
  are eligible for [MDR101](#mdr101).
- Check the source against [discovery settings](configuration.md#top-level-keys).
  Explicit file paths still respect exclusions. Use `mdrepo check . --show-suppressed`
  to see findings covered by exceptions.
- A warning is visible but passes the default error threshold. Use
  `mdrepo check . --fail-on warning` to make warnings fail CI.

For automation, `mdrepo rules --effective --format json` returns an array with
`rule_id`, `name`, `enabled`, `severity` and `disabled_reason` per rule. The reason
is `null` when enabled. Use plain `rules --format json` for descriptions and fix support.

The entries below give built-in defaults. A fix requires an unambiguous, verified
destination span. Look for the `fix` line in text output or a non-null `fix` in JSON.
When a link has no automatic edit, read its `hint` for the reason or repair.
A shared reference definition receives one edit, even if many links use it.

## MDR001

**Use forward slashes** · Error · On by default · Fix available

`[Guide](docs\guide.md)` uses a Windows separator. Change it to
`[Guide](docs/guide.md)`. Check image paths and reference definitions too.
A backslash that escapes Markdown punctuation can have a different meaning.
Preview the parsed destination with `mdrepo fix . --select MDR001 --dry-run`.

The default is `links.require-posix = true`.

## MDR002

**Use portable destinations** · Error · On by default · Conditional fix

From `docs/start.md`, a link to an existing `/README.md` can become `../README.md`.
The leading slash here refers to the repository root. Sites that rely on that convention
can set `links.allow-root-relative = true`.

Replace `file:///tmp/report.md`, drive paths, UNC paths and home-relative paths manually
with a shared destination. Give a protocol-relative URL such as `//example.org/help`
an explicit scheme. The root-relative setting does not permit these forms.

## MDR003

**Keep targets inside the repository** · Error · On by default · Manual repair

In the root README, `[Plan](../plan.md)` points outside the checkout. From
`docs/index.md`, the same path stays inside. Check where the source lives and
where symlinks resolve. Move the shared document inside the repository or link to
its published URL. Use `links.allow-outside-root = true` only for an intentional
cross-repository layout.

## MDR004

**Find missing local targets** · Error · Off by default · Manual repair

If `[Guide](docs/old.md)` names a missing file, restore the file or update its path.
For a standalone check, enable the feature and select the rule together.

```bash
mdrepo check . --select MDR004 --set links.check-missing-targets=true
```

Keep `links.check-missing-targets = false` when rumdl MD057 handles missing files.
This check uses filesystem paths. An extensionless graph route can reach a document
even when its literal path is absent. Heading fragments belong to rumdl MD051.

## MDR005

**Match the case on disk** · Error · On by default · Fix available

If Git contains `docs/Guide.md`, change `[Guide](docs/guide.md)` to
`[Guide](docs/Guide.md)`. Check every directory component. This catches links that
work on a case-insensitive laptop and break on Linux. A destination with both
case and separator errors can receive one combined edit.

The default is `links.check-case = true`.

## MDR006

**Link to a durable target** · Error · On by default · Manual repair

`[Results](build/report.md)` can work locally while the report is excluded.
Run `mdrepo doctor` to see the active backend. Check
[how tracked files affect this rule](workspaces.md#why-a-tracked-page-matters).
The diagnostic names the workspace policy, mdrepo's `exclude` list or both.
For Git, check [ignore sources](gitignore.md#semantics), including global excludes and
`info/exclude`, before changing a shared policy. Prefer a tracked source page or
published report. An absent report falls under [MDR004](#mdr004).

`links.check-durable-targets = true` is independent of `respect-gitignore`.
Inspecting ignored sources still leaves ignored targets subject to this rule.

## MDR007

**Remove a directory's trailing slash** · Error · On by default · Fix available

For an existing local directory, only the destination path changes.

```diff
-[Guide/](docs/?lang=en#start "Read me")
+[Guide/](docs?lang=en#start "Read me")
```

The label, query, fragment and title survive. The directory still resolves to the
same graph index. Missing paths, file targets, absolute paths, escapes and external
URLs fall outside this rule. Use `--ignore MDR007` for a run that allows trailing slashes.

## MDR100

**Choose a valid starting point** · Error · Off by default · Manual repair

With `orphans.enabled = true`, at least one entry in `orphans.roots` must be an
eligible Markdown document. If your only root is `docs/index.md` and it moved to
`docs/start.md`, update the root list. Check exclusions if the file exists.
Run `mdrepo doctor` to see why a configured root is absent. With no eligible root,
mdrepo reports one project finding and skips [MDR101](#mdr101).
If you filter out MDR100 while keeping MDR101 enabled, a notice on stderr explains
why reachability could not be checked. Select both rules in CI to fail on missing roots.

## MDR101

**Connect an orphan page** · Error · Off by default · Manual repair

If `docs/setup.md` is unreachable, add `[Setup](docs/setup.md)` to a root README
or link to it from another reachable page. Two pages linking only to each other
remain unreachable. Images and unused definitions create no navigation edges.

```bash
mdrepo graph --explain docs/setup.md
mdrepo check . --select MDR100,MDR101 --set orphans.enabled=true
```

For example, if the README links to a guide that links to the setup page, with
`README.md` as the only root, the explanation reads as follows.

```text
docs/setup.md: reachable
Roots: README.md
Shortest route: README.md -> docs/guide.md -> docs/setup.md
Incoming links from: docs/guide.md
```

An unreachable page may still have incoming links. Follow them back until you find
where to connect the group to a reachable page. If the status is `unknown`, resolve
the missing roots first. The graph command works even when orphan checks are off.
It returns zero for all three statuses. Use the check command above to enforce reachability.

The default roots are `README.md` and `docs/index.md`. Choose real entry points.
A file-scoped check still considers routes through other pages. For an intentionally
standalone page, document a [narrow exception](configuration.md#exceptions).

## MDR201

**Review an expired exception** · Warning · On by default · Manual repair

An exception with `expires = 2025-12-31` covers that day. From 2026-01-01 the
underlying finding is visible again and may fail the check even when warnings pass.
Find the exception by ID, fix the cause and remove the record. Renew it only if its
reason still applies. `exception-policy.report-expired` controls the warning.
Disabling the warning never restores suppression.

## MDR202

**Remove an unused exception** · Warning · On by default · Manual repair

After linking a formerly standalone page, its MDR101 exception may suppress nothing.
Run a full check with the covered rule enabled before removing the record.

```bash
mdrepo check . --show-suppressed --summary
```

Look for the exception ID. Check the source pattern, optional target and earlier
matching records. The first active match wins. A partial source selection or
`--select MDR202` alone can hide unused records. The setting is
`exception-policy.report-unused`. Neither exception warning can itself be excepted.
