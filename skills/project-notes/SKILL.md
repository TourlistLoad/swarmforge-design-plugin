---
name: project-notes
description: Write or refresh one project's section in the pack's PROJECT.md — where its code lives, its environment and commands, what not to touch, and which heavy trees to search only on purpose — plus the shared workspace rules once. Every role reads PROJECT.md. Use after installing a project, or when the operator asks to update the project notes.
argument-hint: "[project name]"
disable-model-invocation: true
---

Keep `$PACK/PROJECT.md` true for one project: $ARGUMENTS (else the project this session works on, as the
session start says). `PROJECT.md` is the environment record every role gets at its start; it is gitignored
and shared by every project of this pack. Change only what this skill names; keep everything else verbatim.

1. Gather facts, never guesses. From the pack: `cd "$PACK" && PACK_PROJECT=<p> python3 tools/sf.py arch env`
   and `python3 tools/sf.py doctor --project <p>`. From the project (Glob, then Read on named files only):
   `pyproject.toml` / `uv.lock` / `requirements*.txt` / `.python-version` (Python, uv or venv, test and lint
   settings), the README's run instructions, `.env.example` (variable names only; never open `.env`),
   deploy or service files, and the top-level folders with their sizes (`du -sh <root>/*/ 2>/dev/null`).
2. Draft the section, in this shape, with only what step 1 verified (write `unknown` rather than guess):

   ```markdown
   ## Project: <name>

   - Code: `<project_root>/<source_roots>` (work here). Tests: `<unit_paths>`, `<features>`.
   - Environment: <python version, uv/venv>; run tools as <`uv run …` or the venv's python>.
   - Lint/format: <config file> — <exact command>.
   - Run/deploy: <how the app runs; which copy is live and only moves on an explicit request>.
   - External services: <names>; secrets in `.env` (never read or print it); tests use fakes.
   - Do not touch: <folders that are not product code, live copies, generated data>.
   - Heavy trees, search on purpose only (name the file): <large data or reference folders>.
   ```

3. The shared rules go once, above every project section, only if `PROJECT.md` has no `## Workspace rules`:

   ```markdown
   ## Workspace rules

   - Name the path before you search; widen only on a miss. Never sweep the home folder.
   - Skip caches and generated trees: `.git`, `.venv`, `node_modules`, `.pytest_cache`, `.ruff_cache`,
     `.hypothesis`, `.codegraph`, `.metrics/`, `dump/`, `target/`.
   - Code index: if a project has `.codegraph/`, use `codegraph explore "<symbol or question>"` first.
   - The operator owns git history and every live or protected target.
   ```

   Also add the project's row to the `## Projects` table if it is missing.
4. Show the operator the new or changed text and ask once with `AskUserQuestion` (write / change / skip).
   On "write", edit `$PACK/PROJECT.md` with Edit, replacing only this project's section (between its
   `## Project: <name>` heading and the next `## ` heading), or appending it. Leave placeholders of other
   projects alone. Report what changed.
