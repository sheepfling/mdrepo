# Rule reference

Start with the ID in your diagnostic. For example, if you see
`README.md:1:10: error MDR007`, the destination starts at line 1, column 10.
Run these commands from the repository root.

```bash
mdrepo rules MDR007
mdrepo check README.md --select MDR007 --summary
mdrepo fix README.md --select MDR007 --dry-run
```

If your project uses JSON or GitHub output, add `--format text` for diffs.
Read the diff before applying it. A preview exits with `1` when it proposes edits.
To apply the preview, replace `--dry-run` with `--diff`. Then run `mdrepo check .`
to see what remains across the repository. A fix can write files and still exit with
`1` if another finding meets your failure threshold. Exit `2` means the command failed.

## Why did a check stay quiet?

- `mdrepo rules` shows built-in defaults. `mdrepo rules --select MDR004,MDR007` narrows
  that list. Use `mdrepo config` to see the actual root, configuration files and settings.
- `--select` limits checks without turning on optional features. For example, a missing
  file needs [MDR004](#mdr004) enabled. An ignored rule stays ignored even when selected.
- Check the source against [discovery settings](configuration.md#top-level-keys).
  Explicit file paths still respect exclusions. Use `mdrepo check . --show-suppressed`
  to see findings covered by exceptions.
- A warning is visible but passes the default error threshold. Use
  `mdrepo check . --fail-on warning` to make warnings fail CI.

The entries below give built-in defaults. A fix requires an unambiguous, verified
destination span. Look for the `fix` line in text output or a non-null `fix` in JSON.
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
Read the diagnostic to distinguish Git ignore policy from mdrepo's `exclude` list.
Check [ignore sources](gitignore.md#semantics), including global excludes and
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
Run `mdrepo graph` to inspect roots. With no eligible root, mdrepo reports one
project finding and skips [MDR101](#mdr101).

## MDR101

**Connect an orphan page** · Error · Off by default · Manual repair

If `docs/setup.md` is unreachable, add `[Setup](docs/setup.md)` to a root README
or link to it from another reachable page. Two pages linking only to each other
remain unreachable. Images and unused definitions create no navigation edges.

```bash
mdrepo graph
mdrepo check . --select MDR100,MDR101 --set orphans.enabled=true
```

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
