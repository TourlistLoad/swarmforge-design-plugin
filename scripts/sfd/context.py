"""SessionStart and SubagentStart: the resolved paths, the board and the task every brief and command needs.

tools/README.md writes its commands as `PACK_PROJECT=<project> SWARM_WB=<wb-id> python3 tools/sf.py …`, run
from the pack, and warns that a relative `--source-root` "matches nothing and exits 0". So every session
and every role starts with the config file that resolved, each project's absolute roots, which project this
session works on, and the boards in progress. A worker also gets its own task (bound at its start:
dispatch.py) with its absolute write scope, and `PROJECT.md`, so it spends no read on either. Claude Code
caps a hook's text at 10,000 characters; every text here stays under it.
"""

from __future__ import annotations

from pathlib import Path

from . import board
from .pack import Pack, Project
from .roles import policy_for

CAP = 9_500
PROJECT_MD_CAP = 3_500
ENTRY_POINTS = (
    "`claude --agent swarmforge-design:planner-lead`",
    "`claude --agent swarmforge-design:consultant` (optional, in a second terminal)",
    "/swarmforge-design:swarm <task>",
    "/swarmforge-design:install",
    "/swarmforge-design:update",
    "/swarmforge-design:project-notes",
    "/swarmforge-design:verify-pack",
    "/swarmforge-design:setup",
    "/swarmforge-design:sync-agents",
)

MAPPING = """\
The pack is written for any agent host. In Claude Code:
- A role is the plugin agent `swarmforge-design:<role>`. Its system prompt holds, verbatim: the constitution, \
its three articles, `protocol/<role>.md`, `tools/README.md` and `tools/design/README.md` (the leads also \
`protocol/research.md`); its start context holds `PROJECT.md`, the resolved config and, for a worker, its \
board task. Every "first I read …" step for those files is done.
- The planner-lead dispatches with the `Agent` tool (`subagent_type: swarmforge-design:coder|test-reviewer|\
refactorer|architect`), in the foreground. The prompt is the output of `sf brief <role> --board <goal-id> \
--task <task-id>`, pasted whole (its header line `board=<goal>, task=<task>` binds the worker to that task's \
write_scope). A parallel wave is several Agent calls in ONE message, one per claimed task with disjoint \
write_scope; roles inside one task stay sequential. A worker that stopped early is continued with \
`SendMessage` (`Continue`) to its agent id; that runs in the background, so end the turn and act on its notice.
- The operator is asked with `AskUserQuestion`. The Frontier Consultant is a separate session the operator \
opens (`claude --agent swarmforge-design:consultant`, ideally in a second terminal); print the warm-up line, \
then wait for "The plan is ready, execute."
- Run `sf` from the pack, exactly as the brief prints it: `cd "$PACK" && PACK_PROJECT=<p> SWARM_WB=<wb> \
python3 tools/sf.py …` (or `python3 "$PACK/tools/sf.py" …`). `$PACK` is exported by \
`/swarmforge-design:setup`; else use the absolute path below.
- Research (protocol/research.md) uses WebSearch and WebFetch. With no `codegraph`, locate code with Glob, or \
Grep on a named path.
- Change a file with Write or Edit, not through the shell (`cat > f <<EOF`): a shell write asks the \
operator and stops the run. A guard hook refuses what a role may not write or run."""


def paths_text(pack: Pack) -> str:
    lines = [
        "Resolved by the pack's config rule (absolute):",
        f"PACK       {pack.root}",
        f"CONFIG     {pack.config or 'none'}",
        f"BOARDS     {pack.boards}",
        f"WORKBENCH  {pack.workbenches}/<wb-id>",
    ]
    if pack.projects:
        default = pack.default or "none"
        lines.append(f"Projects ({pack.selector}, else this folder, else default_project = {default}):")
        lines += [_project_text(project, pack) for project in pack.projects]
    if pack.problem:
        lines.append(
            f'Config problem: {pack.problem}. Run `python3 "$PACK/tools/sf.py" doctor`; the install is the '
            "operator's (/swarmforge-design:install)."
        )
    return "\n".join(lines)


def session_project(pack: Pack) -> Project | None:
    """The project `PACK_PROJECT` or the session's folder decides (not the mere default)."""
    if pack.chosen:
        return pack.pinned
    return pack.project_at(pack.where)


def pin_text(pack: Pack) -> str:
    """Which project this session works on; a warning when `PACK_PROJECT` names no project; else ""."""
    chosen = session_project(pack)
    if chosen is not None:
        how = f"{pack.selector}={chosen.name}" if pack.chosen else f"this folder is in {chosen.name}"
        return (
            f"This session works on project `{chosen.name}` ({how}). A task that names no project is for "
            f"`{chosen.name}`: that is unmistakable, so do not ask which project. Only a task that names "
            "another configured project goes to that one."
        )
    if pack.chosen:
        return (
            f"{pack.selector}={pack.chosen} is set but names no configured project: every pack tool will "
            "fail. Tell the operator before any dispatch."
        )
    return ""


def _project_text(project: Project, pack: Pack) -> str:
    mark = " (default)" if project.name == pack.default else ""
    current = session_project(pack)
    mark += " (this session)" if current is not None and project.name == current.name else ""
    rows = [f"    {label:<9} {path}" for label, path in project.rows()]
    if project.acceptance:
        rows.append(f"    ACCEPT    {project.acceptance}  (run from PROJECT)")
    return "\n".join([f"  {project.name}{mark}", *rows])


def boards_text(pack: Pack) -> str:
    lines = board.summary(pack)
    if not lines:
        return "Swarm Boards: none (a goal starts with `sf board init <goal-id>`)."
    return "Swarm Boards (hot state; check `sf board status`):\n" + "\n".join(f"  {line}" for line in lines)


def last_report(pack: Pack) -> str:
    progress = pack.reports / "progress.json"
    try:
        text = progress.read_text()
    except OSError:
        return "No role report is recorded yet."
    return f"Last role report: {progress.parent}/ (progress.json: {text.strip()[:400]})"


def project_record(pack: Pack) -> str:
    """`PROJECT.md`, the environment record every role reads, or a note that it is missing."""
    record = pack.root / "PROJECT.md"
    try:
        text = record.read_text(encoding="utf-8").strip()
    except OSError:
        return f"{record} does not exist yet (the operator writes it; doctor warns). Say so if the task needs it."
    if len(text) > PROJECT_MD_CAP:
        text = text[:PROJECT_MD_CAP] + f"\n[… cut: read {record} for the rest.]"
    return f'<project_md path="{record}">\n{text}\n</project_md>'


def session_context(pack: Pack, agent: bool, session_id: str = "") -> str:
    head = ["swarmforge-design plugin: the SwarmForge Lite design pack under Claude Code. The repository is unchanged."]
    if not agent:  # a lead run as the main conversation has the mapping in its system prompt
        head += [MAPPING, "Entry points: " + " · ".join(ENTRY_POINTS) + "."]
    pin = [pin_text(pack)] if pin_text(pack) else []
    tail = [f"Claude Code session id: {session_id}"] if session_id else []
    record = [project_record(pack)] if agent else []  # a lead's warm-up reads PROJECT.md: it is here
    return fit("\n".join([*head, *pin, paths_text(pack), boards_text(pack), last_report(pack), *record, *tail]))


def task_text(task: board.Task | None, pack: Pack) -> str:
    if task is None:
        return (
            "No board task is bound to this subagent (its brief named none). The guard lets it write the "
            "scopes of every task in progress, or, with no board in progress, the source and test roots."
        )
    scope = "\n".join(f"    {path}" for path in task.paths(pack)) or "    (none)"
    return (
        f'Your board task: {task.goal}/{task.task} "{task.title}" (project {task.project}, '
        f"SWARM_WB={task.wb}). The guard holds your writes to its write_scope + test_scope:\n{scope}\n"
        f"and scratch under {pack.scratch}/. Gate receipts land in {task.receipts(pack)}/."
    )


def subagent_context(role: str, pack: Pack, task: board.Task | None = None) -> str:
    policy = policy_for(role, pack, task)
    kinds = ", ".join(dict.fromkeys(label for label, _ in policy.roots)) or "nothing"
    lines = [f"This subagent is the `{role}` role (plugin agent `swarmforge-design:{role}`)."]
    lines += [task_text(task, pack)] if role in ("coder", "refactorer", "architect", "test-reviewer") else []
    lines += [
        (
            f"Write scope enforced by the guard hook: {kinds}. Generated files (rendered views, .metrics, generated "
            "acceptance tests, the class overlay) are written by their tools only."
        ),
        (
            "A SubagentStop hook checks your report against the receipts the gates and `sf board receipt` wrote (or "
            f"your blocked statement) and saves it under {pack.reports}/."
        ),
        paths_text(pack),
        project_record(pack),
    ]
    return fit("\n".join(lines))


def fit(text: str) -> str:
    if len(text) <= CAP:
        return text
    tail = "\n[… cut: read the config for the rest.]"
    return text[: CAP - len(tail)] + tail


def hook_output(event: str, text: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def project_dir(payload: dict, environ: dict) -> Path:
    workspace = payload.get("workspace") or {}
    return Path(environ.get("CLAUDE_PROJECT_DIR") or workspace.get("project_dir") or payload.get("cwd") or ".")
