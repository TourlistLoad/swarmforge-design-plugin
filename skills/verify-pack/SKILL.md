---
name: verify-pack
description: Check that the design pack can run here — sf doctor, the selected project's resolved paths, the toolchain, the gate list, the spec and design checks, and the harness self-test — and report a table. Changes nothing. Use after installing or updating the pack.
argument-hint: "[project]"
disable-model-invocation: true
---

Verify from the pack (`cd "$PACK"`). Change nothing. Run each command once, one per Bash call, with
`PACK_PROJECT=<project>` in front when a project is given ($ARGUMENTS) or the config has more than one.

1. `python3 tools/sf.py doctor`: every row and the exit status. A `fail` row names its remedy; a missing
   config points to `/swarmforge-design:install`.
2. `python3 tools/sf.py arch env`: which config, project, class root, docs and design folder resolved.
3. Toolchain: `python3 --version` (3.11 or later), `python3 -m pytest --version`,
   `python3 -m coverage --version`, `ruff --version`, `python3 -c "import hypothesis"`.
4. `python3 tools/sf.py gate --list`, then `python3 tools/sf.py spec check` and
   `python3 tools/sf.py arch classes validate`, `… arch runtime validate`.
5. `python3 tools/sf.py selftest`: the harness's own suite. A failure that names a missing project tree is
   the workspace, not the harness: say which.

Report a table: check, command, exit status, and a one-line note. Name anything you could not run.
