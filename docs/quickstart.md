# mdrepo

**mdrepo is a repository-wide Markdown linter.** Run it locally or in CI to catch
links that break on another machine, find pages readers can't reach from your
README, and flag expired or unused policy exceptions.

**Already using rumdl?** Keep it for Markdown formatting, missing files, and
heading fragments. A link to `coverage.html` can pass rumdl's file check on your
machine. If Git ignores the report, mdrepo flags the link before it breaks in a
fresh clone. [Try both checks][verify].

- **Links and assets.** Check paths in links, images, and reference definitions.
  Catch mismatched capitalization, machine-specific paths, and links outside
  the repository. Preview safe repairs before writing them.
- **Documentation structure.** Turn on reachability checks to find pages with
  no path from your README or other starting pages. Two guides can link to
  each other and still be unreachable from the README.
- **Policy exceptions.** See which exceptions have expired or no longer suppress
  a finding during a full check.

mdrepo recognizes [nine version control systems][workspaces].
Run it on its own or [pair it with rumdl locally and in CI][adopting].

## Check a project

In a Python 3.10+ virtual environment, run these commands from your repository
root. The project can use any language. No configuration file is required.

```bash
python -m pip install --upgrade mdrepo
mdrepo check . --summary
```

The check runs offline by default and leaves your files unchanged. Review the
document count in the summary. Use `mdrepo rules` to list all built-in checks
and `mdrepo rules --effective` to see which ones your project enables.
Run `mdrepo doctor` with a file's path to see why it was included or skipped.

## Try one repair

In a fresh directory outside any configured project, create two files.
Put `# Guide` in `docs/guide.md` and this one line in `README.md`.

```markdown
[Guide](/docs/guide.md)
```

From that directory, check the README, look up the reported rule, and preview its fix.
The check and preview both exit with `1` in this example.

```bash
mdrepo check README.md
mdrepo rules MDR002
mdrepo fix README.md --dry-run
```

The leading slash points to the site root. A relative link works when reading the
repository locally. The preview leaves the file unchanged and shows this edit.

```diff
-[Guide](/docs/guide.md)
+[Guide](docs/guide.md)
```

To write the edit, run the first command below. Then recheck the project and trace
the path a reader can follow.

```bash
mdrepo fix README.md --diff
mdrepo check . --summary
mdrepo graph --explain docs/guide.md
```

Expect two documents, zero errors, and `Shortest route: README.md -> docs/guide.md`.
All three commands now exit with `0`. Exit `2` means the command could not complete.

## Choose what to check

Missing-file and reachability checks are off by default.

- **Missing files.** When using rumdl, leave missing files and heading fragments to
  rumdl. For a standalone missing-file check, run
  `mdrepo check . --set links.check-missing-targets=true`.
- **Unreachable pages.** In a project without mdrepo configuration, run
  `mdrepo init --orphan-root README.md` to create `mdrepo.toml`, then run
  `mdrepo check . --summary`. If configuration exists, inspect it with `mdrepo config`
  and edit the existing settings.

## How mdrepo selects files

mdrepo uses [ignore-walk](https://pypi.org/project/ignore-walk/) to detect Git,
Mercurial, Subversion, Perforce, Breezy, Darcs, Fossil, Sapling, and Jujutsu.
It skips ignored drafts and keeps tracked pages when tracking information is
available. Run `mdrepo doctor` to see the active backend. You can also
[choose a backend][workspaces] or require tracked-file information in CI.

See the [rule reference](https://github.com/sheepfling/mdrepo/blob/main/docs/rules.md),
[configuration guide](https://github.com/sheepfling/mdrepo/blob/main/docs/configuration.md),
and [CI examples](https://github.com/sheepfling/mdrepo/blob/main/docs/ci-integration.md).

[adopting]: https://github.com/sheepfling/mdrepo/blob/main/docs/adopting.md

[verify]: https://github.com/sheepfling/mdrepo/blob/main/docs/adopting.md#verify-the-setup

[workspaces]: https://github.com/sheepfling/mdrepo/blob/main/docs/workspaces.md
