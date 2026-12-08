"""What each role may write: the pack's own table (protocol/README.md › Roles), made enforceable.

| Role          | Writes                                                                                    |
|---------------|-------------------------------------------------------------------------------------------|
| planner-lead  | the Swarm Board (`local/boards/`), `<docs_root>/specs/`, `<design_root>/{runtime,policy}`  |
|               | (the overlay through `sf arch classes add|remove|annotate`), `*.feature`, and the project  |
|               | entries (`projects`) of `config/pack.local.json`                                          |
| consultant    | the Swarm Board only; specs, design data and features only when the operator says so      |
|               | (each such edit asks the operator)                                                        |
| coder         | its task's `write_scope` + `test_scope`                                                   |
| test-reviewer | findings in its workbench only (`$SWARM_WB` artifacts), the verdict through `sf board`    |
| refactorer    | its task's `write_scope` + `test_scope`                                                   |
| architect     | its task's `write_scope` + `test_scope`                                                   |

A worker's task is the one its brief named (dispatch.py binds it). A worker with no bound task writes the
union of every `in_progress` task's scopes; with no board in progress at all (a local fix outside a board)
it falls back to the configured source and test roots. Every role but the planner-lead's planning may write
scratch under `<PACK>/tmp/` (workbenches, artifacts). Generated files are never hand-edited: rendered views
(`*.html` under a docs root), analysis reports (`.metrics/`), generated acceptance tests, the overlay.
Nobody writes the pack's harness (every pack file outside `tmp/`, and `local/boards/` but for the leads),
the tracked `config/pack.json`, `PROJECT.md`, or Claude Code's configuration.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import board
from .pack import Pack, is_under

PLUGIN_NAME = "swarmforge-design"
ROLES = ("planner-lead", "consultant", "coder", "test-reviewer", "refactorer", "architect")
LEADS = ("planner-lead", "consultant")
WORKERS = ("coder", "test-reviewer", "refactorer", "architect")
CODE_ROLES = ("coder", "refactorer", "architect")
AUTHORED_DESIGN = ("runtime.json", "policy.json")
LEAD_CONFIG_KEY = "projects"


@dataclass(frozen=True)
class Policy:
    """One role: the roots it writes, the roots it writes only on the operator's say-so, and its git."""

    name: str
    roots: tuple  # ((label, Path), ...)
    read_only_git: bool = True
    asks: tuple = ()  # ((label, Path), ...): allowed after the operator confirms (the consultant)

    def refusal(self, path: Path, pack: Pack) -> str | None:
        """Why `path` is not this role's to write, or None."""
        for label, matches in _forbidden(pack, self.name):
            if matches(path):
                return f"it is {label}"
        if any(is_under(path, root) for _, root in (*self.roots, *self.asks)):
            return None
        kinds = ", ".join(dict.fromkeys(label for label, _ in self.roots)) or "nothing"
        return f"the {self.name} writes {kinds}"

    def needs_operator(self, path: Path) -> str | None:
        """The label of an `asks` root that holds `path`, when no plain root does."""
        if any(is_under(path, root) for _, root in self.roots):
            return None
        return next((label for label, root in self.asks if is_under(path, root)), None)

    def describe(self) -> str:
        return "; ".join(f"{label} {path}" for label, path in self.roots) or "nothing"


def role_of(agent_type: str | None) -> str | None:
    """The role behind `swarmforge-design:<role>`; another plugin's agent with a role's name is not one."""
    if not agent_type:
        return None
    plugin, _, name = agent_type.rpartition(":")
    if plugin not in ("", PLUGIN_NAME):
        return None
    return name if name in ROLES else None


def policy_for(role: str | None, pack: Pack, task: board.Task | None = None) -> Policy | None:
    """The role's policy; None for the operator's own session and for other agents."""
    if role is None:
        return None
    scratch = _labelled("scratch", (pack.scratch,))
    if role == "planner-lead":  # PROJECT.md is the operator's record: the lead edits it only on their yes
        record = _labelled("the operator's PROJECT.md", (pack.root / "PROJECT.md",))
        return Policy(role, _planning(pack) + scratch, read_only_git=False, asks=record)
    if role == "consultant":
        return Policy(role, _labelled("the board", (pack.boards,)), asks=_planning(pack)[1:])
    if role == "test-reviewer":
        return Policy(role, scratch)
    return Policy(role, _code_roots(pack, task) + scratch)


def _planning(pack: Pack) -> tuple:
    design = tuple(
        ("design data", project.design / name)
        for project in pack.projects
        if project.design
        for name in AUTHORED_DESIGN
    )
    return (
        _labelled("the board", (pack.boards,))
        + _labelled("specs", tuple(docs / "specs" for docs in pack.every("docs")))
        + design
        + _labelled("features", pack.every("features"))
    )


def _code_roots(pack: Pack, task: board.Task | None) -> tuple:
    if task is not None:
        return _labelled(f"task {task.goal}/{task.task}'s write_scope and test_scope", task.paths(pack))
    active = board.in_progress(pack)
    if active:
        scopes = tuple(path for item in active for path in item.paths(pack))
        return _labelled("the write_scope and test_scope of the tasks in progress", scopes)
    return _labelled("source", pack.every("sources")) + _labelled("tests", pack.every("tests"))


def _labelled(label: str, paths: tuple) -> tuple:
    return tuple((label, path) for path in paths)


def _forbidden(pack: Pack, role: str) -> list:
    """(label, predicate) pairs refused to `role` wherever its roots reach."""
    rules = [
        ("Claude Code's configuration or this plugin", lambda path: any(is_under(path, m) for m in pack.meta())),
        (
            "the pack config (the planner-lead changes its `projects` entries with Edit)",
            lambda path: pack.config is not None and path == pack.config,
        ),
        ("a generated view (render it with sf arch / sf uml)", lambda path: _generated_view(path, pack)),
        ("an analysis report (written by its gate)", lambda path: "/.metrics/" in f"{path}/" and _scratch(path, pack)),
        (
            "a generated acceptance test (run the generator)",
            lambda path: any(is_under(path, root / "acceptance") for root in pack.every("artifacts")),
        ),
        ("the class overlay (write it with sf arch classes add|remove|annotate)", lambda path: _overlay(path, pack)),
    ]
    if role != "planner-lead":
        rules.append(
            (
                "the planner-lead's features",
                lambda path: _inside_any(path, pack.every("features")) and role != "consultant",
            )
        )
        rules.append(
            (
                "the planner-lead's specs and docs",
                lambda path: _inside_any(path, pack.every("docs")) and role != "consultant",
            )
        )
        rules.append(
            (
                "the planner-lead's design data",
                lambda path: _inside_any(path, pack.every("design")) and role != "consultant",
            )
        )
    rules.append(("the pack's harness (changes go upstream)", lambda path: _harness(path, pack, role)))
    return rules


def _inside_any(path: Path, roots: tuple) -> bool:
    return any(is_under(path, root) for root in roots)


def _scratch(path: Path, pack: Pack) -> bool:
    return is_under(path, pack.scratch) or _inside_any(path, pack.every("artifacts"))


def _generated_view(path: Path, pack: Pack) -> bool:
    return path.suffix == ".html" and _inside_any(path, pack.every("docs"))


def _overlay(path: Path, pack: Pack) -> bool:
    return path.name == "overlay.json" and _inside_any(path, pack.every("design"))


def _harness(path: Path, pack: Pack, role: str) -> bool:
    """Inside the pack, but not its scratch, not an artifacts root or project inside it, and not the board
    for the leads."""
    if not is_under(path, pack.root) or is_under(path, pack.scratch):
        return False
    if role in LEADS and is_under(path, pack.boards):
        return False
    if role == "planner-lead" and (
        path == pack.root / "PROJECT.md" or (pack.config is not None and path == pack.config)
    ):
        return False
    keep = (
        *pack.every("artifacts"),
        *pack.every("design"),
        *(project.project for project in pack.projects if project.project != pack.root),
    )
    return not any(is_under(path, root) and root != pack.root for root in keep)


def config_change(before: str, after: str) -> str | None:
    """Why `after` is not a planner-lead's change of `before`, or None: only the `projects` map may change."""
    try:
        old, new = json.loads(before), json.loads(after)
    except ValueError as error:
        return f"the result is not valid JSON ({error})"
    if not (isinstance(old, dict) and isinstance(new, dict)):
        return "the config must stay a JSON object"
    if {k: v for k, v in old.items() if k != LEAD_CONFIG_KEY} != {k: v for k, v in new.items() if k != LEAD_CONFIG_KEY}:
        return (
            "only the `projects` entries may change; selector, thresholds, toolchains, concurrency and remotes "
            "are the operator's"
        )
    if not isinstance(new.get(LEAD_CONFIG_KEY), dict):
        return "`projects` must stay a map of project entries"
    return None
