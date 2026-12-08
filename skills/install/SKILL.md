---
name: install
description: Install the design pack for one project the way INSTALL.md says — sf install inspect, one round of questions, an answers file, a dry run, apply (optionally with a greenfield scaffold), doctor — then refresh this folder's settings. Only when the operator asks to install or wire the pack.
argument-hint: "[project folder]"
disable-model-invocation: true
---

Install the design pack for one project, following `$PACK/INSTALL.md`. Project folder, if given: $ARGUMENTS.
The session start names PACK and the config that resolved. Run every `sf` command from the pack:
`cd "$PACK" && python3 tools/sf.py …`.

1. If no folder is given, ask for it with `AskUserQuestion`. Then run
   `python3 tools/sf.py install inspect --root <folder>` and read the brief it writes
   (`$PACK/tmp/install-brief.md`): every key is `fact`, `guess` or `missing`, plus the detected
   `workspace_mode` (greenfield, existing, multi_project), the Python environment and missing dev packages.
2. Ask once: one `AskUserQuestion` call with the detected root, your recommendation for each `guess`, and only
   the `missing` keys, each with its recommendation first. For an empty project offer the brief's
   "Recommended greenfield scaffold answers" (with `"scaffold": true`). Keep `design_root` only if the project
   repository accepts a new folder. Never invent a value for a key nobody can answer.
3. Write the answers file to `$PACK/tmp/install.json` (scratch, gitignored).
4. `python3 tools/sf.py install apply --answers tmp/install.json --dry-run`, show the plan, then run it without
   `--dry-run` (the guard asks you to confirm: it is the operator's install). Never edit the tracked
   `config/pack.json`; `apply` writes `config/pack.local.json` and renders `PROJECT.md` without clobbering it.
5. `python3 tools/sf.py doctor --project <name>`: report every `fail` row with its remedy and the exit status.
   Missing dev packages (coverage, ruff, hypothesis) are the operator's to install in the project's environment.
6. Write this project's section in `$PACK/PROJECT.md` (one file for every project: `sf install` creates it
   only for the first one). Follow `/swarmforge-design:project-notes` for the content and the confirmation.
7. Run `/swarmforge-design:setup` from the project's own folder so that folder works on that project. Do not
   commit.
