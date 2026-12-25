# mdrepo

Check Markdown links across a repository. Find paths that only work on one machine,
links into ignored directories and pages readers cannot reach from your README.
Preview safe edits before changing any files.

**Works with nine version control systems.** mdrepo uses
[ignore-walk](https://pypi.org/project/ignore-walk/) to detect Git, Mercurial,
Subversion, Perforce, Breezy, Darcs, Fossil, Sapling and Jujutsu workspaces.
It skips ignored drafts and keeps tracked pages when tracking information is available.

To use both tools in your own repository, follow the
[rumdl and mdrepo setup](https://github.com/sheepfling/mdrepo/blob/main/docs/adopting.md).
It covers the first install, a teammate's fresh clone and the checks to run in CI.

## Check a project

This version supports Python 3.10 and newer. If you already installed the wheel,
skip the installation step. Otherwise, use an active virtual environment.

```bash
python -m pip install --upgrade mdrepo
```

Check `mdrepo --help` for `doctor`. If your release lacks it, install the wheel
you are evaluating or run `python -m pip install .` from the mdrepo source checkout.

From the root of the repository you want to check, run these read-only commands.
No configuration file is required.

```bash
mdrepo doctor
mdrepo check . --summary
```

`doctor` shows the workspace, ignore backend and document counts. For example,
`git-hybrid` combines Git ignore rules with the index. If a page is missing, run
`mdrepo doctor` with its path. See how to [choose a backend][workspaces] to
run without a client or require tracked-file information in CI.

## Try one repair

In a fresh directory outside any configured project, create two files.
Put `# Guide` in `docs/guide.md` and this one line in `README.md`.

```markdown
[Guide](/docs/guide.md)
```

From that directory, check the README, look up the reported rule and preview its fix.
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

Expect two documents, zero errors and `Shortest route: README.md -> docs/guide.md`.
All three commands now exit with `0`. Exit `2` means the command could not complete.

## Choose what to check

- **Missing files.** When using rumdl, leave missing files and heading fragments to
  rumdl. For a standalone missing-file check, run
  `mdrepo check . --set links.check-missing-targets=true`.
- **Unreachable pages.** In a project without mdrepo configuration, run
  `mdrepo init --orphan-root README.md` to create `mdrepo.toml`, then run
  `mdrepo check . --summary`. If configuration exists, inspect it with `mdrepo config`
  and edit the existing settings.

See the [rule reference](https://github.com/sheepfling/mdrepo/blob/main/docs/rules.md),
[configuration guide](https://github.com/sheepfling/mdrepo/blob/main/docs/configuration.md)
and [CI examples](https://github.com/sheepfling/mdrepo/blob/main/docs/ci-integration.md).

[workspaces]: https://github.com/sheepfling/mdrepo/blob/main/docs/workspaces.md
