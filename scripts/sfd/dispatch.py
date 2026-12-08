"""Which subagent works which board task.

Claude Code tells a hook the subagent's `agent_id` and role, never the brief it was given. So the
dispatch (PreToolUse on `Agent`, where the brief is visible) queues the task the brief names, and the
subagent's start (SubagentStart, which fires right after its own dispatch, before the next one) takes the
oldest queued entry for its role and binds its `agent_id` to it. From then on every tool call of that
subagent is judged against that task's `write_scope` and `test_scope`.

A brief names its task the way `sf brief` prints it (`board=<goal>, task=<task>`), as a command
(`--board <goal> --task <task>`) or by its workbench (`SWARM_WB=<goal>-<task>`).
"""

from __future__ import annotations

import fcntl
import json
import re
import time
from contextlib import contextmanager
from pathlib import Path

from . import board
from .pack import Pack

BRIEF_HEADER = re.compile(r"\bboard=([A-Za-z0-9][\w.-]*),\s*task=([A-Za-z0-9][\w.-]*)")
BOARD_FLAGS = re.compile(r"--board[ =]([A-Za-z0-9][\w.-]*)\s+--task[ =]([A-Za-z0-9][\w.-]*)")
WORKBENCH = re.compile(r"\bSWARM_WB=([A-Za-z0-9][\w.-]*)")
STALE_SECONDS = 3600


def assignment_in(prompt: str, pack: Pack) -> tuple | None:
    """(goal, task) named by a brief, when that task exists on a board."""
    for pattern in (BRIEF_HEADER, BOARD_FLAGS):
        match = pattern.search(prompt or "")
        if match and board.load_task(pack, match.group(1), match.group(2)) is not None:
            return match.group(1), match.group(2)
    match = WORKBENCH.search(prompt or "")
    found = board.by_workbench(pack, match.group(1)) if match else None
    return (found.goal, found.task) if found else None


@contextmanager
def _locked(pack: Pack):
    pack.dispatches.mkdir(parents=True, exist_ok=True)
    with (pack.dispatches / ".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def queue(pack: Pack, role: str, assignment: tuple | None, now: float | None = None) -> None:
    """Remember a dispatch of `role` (None: a dispatch without a board task, which binds to nothing)."""
    entry = {
        "role": role,
        "goal": assignment[0] if assignment else "",
        "task": assignment[1] if assignment else "",
        "at": now if now is not None else time.time(),
    }
    with _locked(pack), (pack.dispatches / "pending.jsonl").open("a", encoding="utf-8") as pending:
        pending.write(json.dumps(entry) + "\n")


def bind(pack: Pack, agent_id: str, role: str, now: float | None = None) -> tuple | None:
    """Give a starting subagent the oldest queued dispatch for its role; returns its (goal, task)."""
    now = now if now is not None else time.time()
    path = pack.dispatches / "pending.jsonl"
    with _locked(pack):
        entries = _read_lines(path)
        fresh = [entry for entry in entries if now - float(entry.get("at") or 0) < STALE_SECONDS]
        index = next((i for i, entry in enumerate(fresh) if entry.get("role") == role), None)
        taken = fresh.pop(index) if index is not None else None
        path.write_text("".join(json.dumps(entry) + "\n" for entry in fresh), encoding="utf-8")
        if taken is None or not taken.get("task"):
            return None
        record = {"role": role, "goal": taken["goal"], "task": taken["task"], "started": now}
        (_agents(pack) / f"{_safe(agent_id)}.json").write_text(json.dumps(record), encoding="utf-8")
        return taken["goal"], taken["task"]


def assignment_of(pack: Pack, agent_id: str) -> dict | None:
    """{role, goal, task, started} for a bound subagent, else None."""
    if not agent_id:
        return None
    try:
        record = json.loads((_agents(pack) / f"{_safe(agent_id)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def task_of(pack: Pack, agent_id: str) -> board.Task | None:
    record = assignment_of(pack, agent_id)
    return board.load_task(pack, record["goal"], record["task"]) if record else None


def _agents(pack: Pack) -> Path:
    folder = pack.dispatches / "agents"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _read_lines(path: Path) -> list:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    entries = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def _safe(agent_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", agent_id)[:80] or "unknown"
