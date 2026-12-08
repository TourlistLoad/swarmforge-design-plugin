---
name: update
description: Update the installed design pack the way README › Update says — sf update check, diff, trial, then apply or pick only on the operator's explicit yes (rollback if needed) — then rebuild the role agents. Only when the operator asks to update the harness.
disable-model-invocation: true
---

Update the design pack, never by a blind pull ($PACK/README.md › Update). Run from the pack:
`cd "$PACK" && python3 tools/sf.py update …`.

1. `update check`: what is available, grouped by risk. A dirty harness or a diverged branch is refused;
   report the files and stop.
2. `update diff` (add `--risk <level>` or `--path <p>` to narrow it): the upstream changes, read-only.
3. `update trial`: the upstream harness against this project in a disposable copy. Report the gates it ran
   and their exit status.
4. Ask the operator with `AskUserQuestion`: apply everything (`update apply --yes`), pick some paths
   (`update pick <paths…> --yes`, backups under `local/backups/`), or stop. Run only what they chose; the
   guard asks once more. If the result is wrong, `update rollback` (again only on their yes).
5. After an apply or pick, run `/swarmforge-design:sync-agents` so each agent carries the new role cards,
   constitution and tool guides, then tell the operator to run `/reload-plugins`. A release that changes the
   role set (as 0.3 did) may need a new plugin version: say so if sync-agents reports a missing card. Do not commit.
