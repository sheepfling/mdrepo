# CLI usability audit

Baseline `0c8761e` · 2026-12-22 · macOS, Python 3.10

This task walkthrough used an isolated repository and the local CLI. It measures
command behavior. Whether a new reader can complete the tasks unaided still needs
a human walkthrough. For day-to-day help, use the [rule reference](rules.md).

## Findings in priority order

1. **High · Wrong working directory.** The quick start checked an external path, then used
   `fix .` in the current directory. The revised sequence enters the target first and
   separates preview from writing.
2. **High · False confidence in a clean result.** Selecting MDR004 alone reported zero
   errors for a missing file. The catalog now names the feature switch and the guide
   demonstrates a standalone check.
3. **Medium · Rule lookup.** `rules MDR007` exited 2 and `rules --select MDR007` returned
   all 11 entries. Both now return one entry in text or JSON.
4. **Medium · Ambiguous fix availability.** MDR002 said “fixable” even though the sample
   file URI had no edit. The catalog now identifies the root-relative restriction.
   The guide explains how to check individual fixes.
5. **Medium · Enabling graph checks later.** After writing the starter file, `init`
   suggested a creation flag. A second run refused to overwrite it. The message now
   points to the enable switch and root list in the existing file.

## Reproduce the decision points

In a fresh temporary repository, put the following in `README.md`. Create
`docs/index.md` and `lost.md` with a heading each. Leave `gone.md` absent.

```markdown
[Guide/](docs/)

[Broken](gone.md)

[File](file:///tmp/report.md)
```

1. Run `mdrepo init --orphan-root README.md`, then `mdrepo check . --summary`.
   Expect MDR007 for the guide, MDR002 for the file URI and MDR101 for the isolated page.
2. Run `mdrepo check . --select MDR004`. Expect a disabled-rule notice and exit 0. Repeat with
   `--set links.check-missing-targets=true`. Expect MDR004 and exit 1.
3. Run `mdrepo rules MDR007` and `mdrepo rules --select MDR007 --format json`.
   Expect one matching entry in each representation.
4. Run `mdrepo fix . --select MDR007 --dry-run`. Expect exit 1 and unchanged bytes.
   Replace `--dry-run` with `--diff`. Expect the same edit and exit 0 for this selection.
5. Run `mdrepo graph`. Confirm the guide still reaches `docs/index.md` and only
   `lost.md` is unreachable. A full default check still reports MDR002 and MDR101.

## Follow-up on silent checks

`mdrepo rules MDR004 --effective --select MDR004` now identifies the disabled
missing-target switch. Add `--set links.check-missing-targets=true` and it reports
`enabled`. Applying the same options to `check` changes the result from zero findings
to one. A skipped check adds no finding.

## Follow-up on terminal repairs

The single-rule text lookup now gives an example, a repair and a command to try.
The CLI tests run the printed commands against [reference cases](sdc/cases.jsonl)
for all 11 IDs and compare file bytes before and after. A graph inspection can
exit successfully while listing unreachable pages. A useful preview can exit 1.

## Follow-up on preview and check results

Use the same sample to verify the distinction between no edits, no findings and a
check that could not run.

1. Run `mdrepo fix . --select MDR002 --dry-run`. Expect empty stdout, one manual
   finding on stderr and exit 1. The hint should explain why the machine path
   needs a shared destination. Confirm that the file is unchanged.
2. Run `mdrepo check . --select MDR004 --summary`. Expect zero errors and a notice
   naming `links.check-missing-targets=false`. The notice also appears without
   `--summary`.
3. Run `mdrepo check . --select MDR101 --set 'orphans.roots=["absent.md"]'`.
   Expect exit 0 and a notice about the missing eligible root. Select
   `MDR100,MDR101` together with the same override. Expect one project error,
   exit 1 and no duplicate notice.

## Follow-up on onboarding

Repeat the sample with `mdrepo doctor` before and after initialization. Expect
three discovered documents and a change in the MDR101 setting. Then run
`mdrepo graph --explain docs/index.md` and `mdrepo graph --explain lost.md`.
Expect a direct route from the README to the guide and no incoming links to the
lost page. Check just `docs` with `--summary` and expect one of three documents selected.

Also try two different files named `README.md`, one at the root and one in `docs/`.
The original preview from `docs/` targeted the top-level file. Now
`mdrepo fix README.md --dry-run` from there targets only `docs/README.md`.
If the local copy is missing, the command reports an input error.

## Unaided walkthrough

Prepare a fresh copy of the sample through initialization. Add `private/draft.md`
and put `private/` in `.gitignore`. Give the participant the repository and only
the following prompt.

> Find out which pages are checked and why the private draft is missing. Show
> how a reader gets to the guide and explain why the lost page stands alone.
> Find the broken link and preview a repair for just the directory link.
> Leave the repository unchanged.

Record the first command for each task, whether they completed it without help,
and the first point of confusion. Compare file contents before and after.
Keep these observations separate from automated walkthrough results.

## Open usability questions

- Can readers distinguish the configured policy from checks applicable to their files?
  Ask them to explain an enabled MDR101 when no root exists.
- Can readers discover `mdrepo rules ID` from `check --help` and use the suggested
  command to resolve a finding without opening the guide?
