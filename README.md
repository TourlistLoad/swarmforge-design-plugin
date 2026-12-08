# swarmforge-design 2.0.1: the SwarmForge Lite design pack (0.3+) for Claude Code

A Claude Code plugin that runs the [dsh-swarmforge-design-boosted](https://github.com/bananaback/swarm-forge-lite-design-boosted/tree/dsh-swarmforge-design-boosted)
pack, **version 0.4.0** (built against `f3c6d1f`; any 0.3+ pack with `protocol/planner-lead.md` loads). For a
0.1/0.2 pack (seven roles, `protocol/orchestrator.md`) keep plugin 1.2: this one names the old pack and stays
silent.

Five roles plus an optional consultant: **planner-lead** (plans on the Swarm Board, owns specs, design views
and `.feature` files, dispatches waves), **coder → test-reviewer → refactorer → architect** per task, and the
**consultant** (optional high-reasoning planner, read-only on code). The plugin **changes no file in the
pack's repository**; `agents/` is built from the pack's own role cards.

## Install

Unzip somewhere you keep (e.g. `~/claude-plugins/swarmforge-design`), then in a terminal:

```
claude plugin marketplace add ~/claude-plugins/swarmforge-design
claude plugin install swarmforge-design@swarmforge-design --scope user
```

Open Claude Code in your project's folder (the pack sits beside it as `../swarm-forge-lite`):

```
/swarmforge-design:install <project folder>     # INSTALL.md: inspect, ask once, dry run, apply, doctor
/swarmforge-design:setup                        # PACK, allow rules, status line; this folder = this project
```

Then start: `claude --agent swarmforge-design:planner-lead`. For the optional consultant, open a second
terminal: `claude --agent swarmforge-design:consultant`, give it the goal, and tell the planner-lead
"The plan is ready, execute." when the board is drafted.

**Needs:** Claude Code 2.1+, Python 3.11+, the project's `pytest`, `coverage`, `ruff`, `hypothesis` (the pack
is pure Python since 0.3: no Babashka, no tree-sitter). `python3 $PACK/tools/sf.py doctor` says what is missing.

## Entry points

| Entry point | What it does |
|---|---|
| `claude --agent swarmforge-design:planner-lead` | The pipeline: warm-up, doctor, plan (or the consultant's plan), the one "go", waves, cleanup on "clean" |
| `claude --agent swarmforge-design:consultant` | Optional Frontier Consultant in its own session: drafts `PLAN.md` + `tasks/*.json` |
| `/swarmforge-design:swarm <task>` | The planner-lead's procedure in a normal session |
| `/swarmforge-design:install [dir]` | `sf install inspect` → questions → `apply --dry-run` → `apply` (optionally `--scaffold` for an empty project) → `doctor` → the project's `PROJECT.md` section |
| `/swarmforge-design:update` | `sf update check`, `diff`, `trial`, then `apply` / `pick` / `rollback` only on your yes, then `sync-agents` |
| `/swarmforge-design:project-notes [project]` | Write or refresh that project's section of `PROJECT.md` (code, environment, commands, do-not-touch, heavy trees) and the shared workspace rules; every role reads it |
| `/swarmforge-design:verify-pack [project]` | `sf doctor`, `arch env`, toolchain, `gate --list`, `spec check`, `selftest` |
| `/swarmforge-design:setup` | Local settings a plugin cannot ship |
| `/swarmforge-design:sync-agents` | Rebuild `agents/` after a pack update (or to change models) |

## How the pack maps to Claude Code

| The pack | Claude Code (this plugin) |
|---|---|
| `protocol/<role>.md` + constitution + 3 articles + tool guides | `agents/<role>.md`, built verbatim; the leads also carry `protocol/research.md` |
| "first I read … PROJECT.md" | in every worker's start context, with the resolved config and its board task |
| config: `SWARM_CONFIG` → `pack.local.json` → `pack.json`, `<PACK>`, `.swarmforge.json` layering; project = `PACK_PROJECT` → folder → `default_project` | the same rules; the session is told which project it works on |
| `sf brief <role> --board <g> --task <t>` | the planner-lead pastes it as the worker's prompt; the guard reads its `board=<g>, task=<t>` line |
| strictly disjoint `write_scope` per task in a wave | **enforced**: each worker is bound to its task when it starts and the guard refuses any write outside that task's `write_scope` + `test_scope` (Edit/Write and shell redirects) |
| a wave of parallel tasks | several `Agent` calls in one message, each forced to the foreground |
| planner-lead writes board, specs, `design/*.json`, `.feature`; overlay via `sf arch classes …` | the guard, per role; the overlay and generated views (`*.html`) are tool-written only |
| consultant writes the board only; specs/features only if asked | board edits pass; a spec, design or feature edit asks you first |
| `sf update pick/apply/rollback`, `sf install apply`, `migrate` only on operator approval | a worker is refused; the leads and you are asked |
| `sf clean`, `sf board clean` after "clean" | a worker is refused; the leads and you are asked |
| board edits, workbenches, receipts | `board init/add-task/claim/…` leads only, `wb create/clean` planner-lead only; a role records only its own `board receipt` |
| `sf remote exec --allow-protected` | always asks |
| gate receipts, reviewer verdict | a SubagentStop hook sends a worker back once when its task has no fresh gate receipt (the test-reviewer: no verdict receipt) and it does not say it is blocked; reports are saved under `$PACK/tmp/claude-reports/` |
| zero git worktrees; the operator owns commits | `isolation: worktree` asks; workers run read-only git; leads never commit, push, stash, reset, rebase |
| read-only `sf` commands, gates with `SWARM_WB`/`PACK_PROJECT` prefixes, `cd "$PACK" && …` | run without a permission prompt when every path stays inside the workspace |

## Models

Every role defaults to **Haiku 5.5, effort medium**. Change one role and rebuild:

```
python3 scripts/sfd sync-agents --model planner-lead=sonnet:high --model consultant=opus:high
```

`--default MODEL[:EFFORT]` changes every other role. Then `/reload-plugins`.

## setup

A plugin may not set permissions, environment variables, the status line or the subagent cache TTL.
`/swarmforge-design:setup` writes them to the folder's `.claude/settings.local.json` (kept out of git, listed
in `.git/info/exclude`): rules for the pack's read-only `sf` commands, Edit rules for the roots the roles
write, `Read(**/.env)` deny, `PACK`, the status line, and `subagentPromptCacheTtl: 1h`. Run in a project's own
folder it also sets `PACK_PROJECT` and `PROJECT`, so a task never needs the project's name (`--select <p>` for
another folder, `--select none` for none). `--undo` removes exactly that; your own values always win.

## Tests

```
python3 -m pytest -q tests      # on a fake two-project 0.4 pack
ruff check . && ruff format --check .
```
