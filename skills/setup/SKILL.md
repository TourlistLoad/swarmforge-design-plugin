---
name: setup
description: Write this workspace's local Claude Code settings for the design pack — allow rules for the pack's read-only sf commands and the roots the roles write, PACK for every shell command, PACK_PROJECT and PROJECT when run in a project's folder (or with --select) so tasks need no project name, the status line, the 1-hour subagent cache. Only when the operator asks. Pass --undo to remove them.
argument-hint: "[--select PROJECT|none] [--dry-run] [--undo] [--no-permissions] [--no-env] [--no-statusline] [--no-cache-ttl] [--default-agent]"
disable-model-invocation: true
allowed-tools:
  - Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sfd" setup *)
  - Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sfd" setup)
---

Run exactly: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sfd" setup $ARGUMENTS`

Report what it changed, in one short list. The settings take effect in the next session (restart Claude Code,
or `/reload-plugins` for the agents). Nothing tracked by git changes: the file is `.claude/settings.local.json`.

Run in a project's own folder, setup pins every session there to that project (`PACK_PROJECT`, `PROJECT`), so the
operator never has to name it; the report says so. `--select <project>` pins another folder; `--select none`
pins nothing. Several projects without a pin: the operator names the project in each task, or starts Claude Code
with `PACK_PROJECT=<project> claude …`.
