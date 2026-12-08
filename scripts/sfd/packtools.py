"""The pack's own commands that change something, by what they change (tools/README.md).

`python3 tools/sf.py <group> <verb> …` and the per-tool scripts it dispatches to (`board.py`,
`workbench.py`, `update.py`, `install.py`, `migrate.py`, `design/arch.py`, `umlview`). Every other `sf`
command reads, or writes only gate artifacts and receipts in scratch: `doctor`, `gate`, `spec check`,
`arch env|ls|show|deps|validate|render|metrics|audit|diff`, `uml scan|validate|render|ls|show|metrics`,
`board status|next|validate|verify`, `brief`, `wb env|status`, `update check|diff|trial|upstream`,
`install inspect`, `native check|audit|parse|abi`, `remote list|probe`, `selftest`.

Kinds:
- `lifecycle`: `update pick|apply|rollback`, `install apply`, `migrate` (without `--dry-run`): the harness
  and its wiring, the operator's call ("only with explicit operator approval").
- `cleanup`: `clean`, `board clean` (without `--dry-run`): deletes hot state; after the operator's "clean".
- `board`: `board init|add-task|update-task|claim|complete|block|approve`: the leads' planning.
- `receipt`: `board receipt <goal> <task> <role> …`: a role records its own verdict.
- `workbench`: `wb create|clean`: the planner-lead sets up and sweeps a task's sandbox.
- `overlay`: `arch classes add|remove|annotate`: the planner-lead's class overlay.
- `policy`: `uml init`, `uml policy <edit>`: the planner-lead's dependency policy.
- `remote`: `remote exec … --allow-protected`: runs on a remote marked protected.
"""

from __future__ import annotations

SCRIPTS = {
    "board.py": "board",
    "workbench.py": "wb",
    "update.py": "update",
    "install.py": "install",
    "migrate.py": "migrate",
    "arch.py": "arch",
    "umlview": "uml",
    "remote.py": "remote",
}
BOARD_EDITS = frozenset({"init", "add-task", "update-task", "claim", "complete", "block", "approve"})
OVERLAY_VERBS = frozenset({"add", "remove", "annotate"})
POLICY_READS = frozenset({"show"})
LEADS = ("planner-lead", "consultant")
WORKERS_AND_LEAD = ("planner-lead", "coder", "test-reviewer", "refactorer", "architect")
# Who may run each kind without being asked. Lifecycle, cleanup and protected remotes always ask (or are
# refused to a worker).
OWNERS = {
    "board": LEADS,
    "workbench": ("planner-lead",),
    "overlay": ("planner-lead",),
    "policy": ("planner-lead",),
    "receipt": WORKERS_AND_LEAD,
}
OPERATOR_KINDS = frozenset({"lifecycle", "cleanup", "remote"})


def classify(program: str, args: tuple) -> str | None:
    """The kind of change a pack command makes, or None when it only reads or writes scratch."""
    words = [arg for arg in args if not arg.startswith("-")]
    if program == "sf.py":
        group, rest = (words[0], words[1:]) if words else ("", [])
    elif program in SCRIPTS:
        group, rest = SCRIPTS[program], words
    else:
        return None
    return _kind(group, rest, set(args))


def _kind(group: str, rest: list, flags: set) -> str | None:
    verb = rest[0] if rest else ""
    dry = "--dry-run" in flags
    kinds = {
        "update": "lifecycle" if verb in ("pick", "apply", "rollback") else None,
        "install": "lifecycle" if verb == "apply" and not dry else None,
        "migrate": None if dry else "lifecycle",
        "clean": None if dry else "cleanup",
        "board": _board(verb, dry),
        "wb": "workbench" if verb in ("create", "clean") else None,
        "arch": "overlay" if verb == "classes" and len(rest) > 1 and rest[1] in OVERLAY_VERBS else None,
        "uml": _uml(rest),
        "remote": "remote" if verb == "exec" and "--allow-protected" in flags else None,
    }
    return kinds.get(group)


def _board(verb: str, dry: bool) -> str | None:
    if verb in BOARD_EDITS:
        return "board"
    if verb == "receipt":
        return "receipt"
    return "cleanup" if verb == "clean" and not dry else None


def _uml(rest: list) -> str | None:
    if rest[:1] == ["init"]:
        return "policy"
    if rest[:1] == ["policy"] and not (len(rest) > 1 and rest[1] in POLICY_READS):
        return "policy"
    return None


def receipt_role(program: str, args: tuple) -> str:
    """The role a `board receipt <goal> <task> <role>` records, or ""."""
    words = [arg for arg in args if not arg.startswith("-")]
    if program == "sf.py":
        words = words[1:]
    return words[3] if len(words) > 3 and words[0] == "receipt" else ""
