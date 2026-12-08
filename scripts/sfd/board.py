"""Read the Swarm Board the way `tools/board.py` writes it; this module never writes a board.

`<PACK>/local/boards/<goal-id>/board.json` and `tasks/<task-id>.json`. A task names its `project`, a
`write_scope` and a `test_scope` (paths relative to that project's root, `.` meaning all of it), its `status`
(`queued`, `in_progress`, `done`, `blocked`) and its workbench id `wb` (default `<goal-id>-<task-id>`).
Reviewer receipts are `receipts/<task-id>-<role>.json`; gate receipts live in the workbench,
`<PACK>/tmp/wb/<wb>/artifacts/receipts/<gate>.json`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .pack import Pack, is_under

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


@dataclass(frozen=True)
class Task:
    goal: str
    task: str
    title: str
    project: str
    status: str
    write_scope: tuple
    test_scope: tuple
    wb: str

    def paths(self, pack: Pack) -> tuple:
        """The task's scopes as absolute paths in its project; empty when the project is unknown."""
        project = next((p for p in pack.projects if p.name == self.project), None)
        if project is None:
            return ()
        return tuple(
            project.project if entry in (".", "") else project.project / entry
            for entry in (*self.write_scope, *self.test_scope)
        )

    def workbench(self, pack: Pack) -> Path:
        return pack.workbenches / self.wb

    def receipts(self, pack: Pack) -> Path:
        return self.workbench(pack) / "artifacts" / "receipts"

    def reviewer_receipt(self, pack: Pack, role: str = "test-reviewer") -> Path:
        return pack.boards / self.goal / "receipts" / f"{self.task}-{role}.json"


def load_task(pack: Pack, goal: str, task: str) -> Task | None:
    if not (SAFE_ID.match(goal or "") and SAFE_ID.match(task or "")):
        return None
    try:
        data = json.loads((pack.boards / goal / "tasks" / f"{task}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return Task(
        goal=goal,
        task=str(data.get("id") or task),
        title=str(data.get("title") or ""),
        project=str(data.get("project") or ""),
        status=str(data.get("status") or ""),
        write_scope=tuple(str(item) for item in data.get("write_scope") or ()),
        test_scope=tuple(str(item) for item in data.get("test_scope") or ()),
        wb=str(data.get("wb") or f"{goal}-{task}"),
    )


def tasks(pack: Pack) -> list:
    """Every task on every board, in goal then task order."""
    found = []
    try:
        goals = sorted(child.name for child in pack.boards.iterdir() if child.is_dir())
    except OSError:
        return []
    for goal in goals:
        for path in sorted((pack.boards / goal / "tasks").glob("*.json")):
            task = load_task(pack, goal, path.stem)
            if task is not None:
                found.append(task)
    return found


def in_progress(pack: Pack) -> list:
    return [task for task in tasks(pack) if task.status == "in_progress"]


def by_workbench(pack: Pack, wb: str) -> Task | None:
    return next((task for task in tasks(pack) if task.wb == wb), None)


def summary(pack: Pack) -> list:
    """One line per board: `<goal>: <done>/<total> done, in progress: T01, T02`."""
    lines = []
    goals: dict = {}
    for task in tasks(pack):
        goals.setdefault(task.goal, []).append(task)
    for goal, items in goals.items():
        done = sum(1 for task in items if task.status == "done")
        active = ", ".join(task.task for task in items if task.status == "in_progress") or "none"
        lines.append(f"{goal}: {done}/{len(items)} done, in progress: {active}")
    return lines


def within(path: Path, scope: tuple) -> bool:
    return any(is_under(path, root) for root in scope)
