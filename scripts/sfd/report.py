"""SubagentStop: check that a worker's report is backed by evidence, and keep it.

The pack asks every role to report "changed files, exact commands with exit status, and next step", and the
planner-lead accepts a gate "only when the report names the exact command and exit 0". On a board task the
evidence is on disk: `sf gate` writes a JSON receipt per gate into the task's workbench, and the
test-reviewer records its verdict with `sf board receipt`. So a worker bound to a task must leave at least
one fresh gate receipt (the test-reviewer: its verdict receipt) unless it says it is blocked; a worker with
no task must name its commands with their exit status. A report that misses it is sent back once. Every
report is saved under `<PACK>/tmp/claude-reports/` for the planner-lead's resume and the status line.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

EXIT = re.compile(
    r"\bexit(?:ed)?(?:\s+(?:status|code))?\s*(?:[:=]|with|of)?\s*\d+|=>\s*exit\b|\bexit\s+0\b", re.IGNORECASE
)
BLOCKED = re.compile(r"\bblocked\b|\bcannot proceed\b", re.IGNORECASE)
NOT_BLOCKED = re.compile(
    r"\b(?:nothing|not|never|no longer|un)\s*(?:is\s+|was\s+|has\s+been\s+)?blocked\b|\bno\s+blocker", re.IGNORECASE
)
VERDICT = re.compile(r"\b(accept(?:ed)?|reject(?:ed)?)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Report:
    role: str
    text: str

    @property
    def blocked(self) -> bool:
        return bool(BLOCKED.search(NOT_BLOCKED.sub("", self.text)))

    @property
    def verdict(self) -> str:
        found = VERDICT.findall(self.text)
        return found[-1].lower().replace("ed", "") if found else ""

    @property
    def outcome(self) -> str:
        if self.role == "test-reviewer" and self.verdict:
            return self.verdict
        return "blocked" if self.blocked else "done"


@dataclass(frozen=True)
class Evidence:
    """What a bound worker left on disk since it started."""

    goal: str
    task: str
    wb: str
    gate_receipts: int = 0
    verdict: str = ""  # the test-reviewer's recorded verdict, "" when none is fresh


def gather(task, pack, started: float, role: str) -> Evidence:
    """Fresh receipts (written after `started`) for a bound task."""
    receipts = task.receipts(pack)
    fresh = [path for path in receipts.glob("*.json") if _mtime(path) >= started] if receipts.is_dir() else []
    verdict = ""
    reviewer = task.reviewer_receipt(pack, role)
    if role == "test-reviewer" and reviewer.is_file() and _mtime(reviewer) >= started:
        try:
            verdict = str(json.loads(reviewer.read_text(encoding="utf-8")).get("verdict") or "")
        except (OSError, ValueError):
            verdict = ""
    return Evidence(task.goal, task.task, task.wb, len(fresh), verdict)


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def problems(report: Report, evidence: Evidence | None = None) -> list:
    """What the report misses, as fix instructions; empty when it is a report."""
    found = []
    if not report.text.strip():
        return ["the report is empty"]
    if evidence is not None:
        return [] if report.blocked else _evidence_problems(report.role, evidence)
    if not report.blocked and not EXIT.search(report.text):
        found.append(
            "name each command you ran with its exit status (`… exit 0`), or say in one sentence "
            "that you are blocked and on what"
        )
    if report.role == "test-reviewer" and not report.verdict:
        found.append("give the verdict in one sentence: accepted, or rejected with the count of findings")
    return found


def _evidence_problems(role: str, evidence: Evidence) -> list:
    where = f'cd "$PACK" && PACK_PROJECT=<project> SWARM_WB={evidence.wb} python3 tools/sf.py'
    if role == "test-reviewer":
        if evidence.verdict:
            return []
        return [
            (
                f"record your verdict on the board: `{where} board receipt {evidence.goal} {evidence.task} "
                'test-reviewer --verdict accept|reject --notes "<findings>"`, or say you are blocked and on what'
            )
        ]
    if evidence.gate_receipts:
        return []
    return [
        (
            f"run your brief's gates through `sf gate` so they leave receipts (`{where} gate <names>`); no gate "
            f"receipt was written in tmp/wb/{evidence.wb}/artifacts/receipts/ since you started"
        )
    ]


def block_reason(report: Report, found: list) -> str:
    return (
        f"Report check for the {report.role}: {'; '.join(found)}. End with your Report section "
        "(communication.md › Reporting): what you changed by file, each command with its exit status, and "
        "what you could not do. Plain prose, no template."
    )


def save(report: Report, found: list, reports: Path, at: str, agent_id: str = "", task: str = "") -> Path:
    reports.mkdir(parents=True, exist_ok=True)
    message = reports / f"{report.role}.md"
    message.write_text(report.text.rstrip() + "\n")
    entry = {
        "role": report.role,
        "outcome": report.outcome,
        "ok": not found,
        "problems": found,
        "at": at,
        "agent_id": agent_id,
        "task": task,
        "message": str(message),
    }
    (reports / "progress.json").write_text(json.dumps(entry, indent=2) + "\n")
    with (reports / "history.jsonl").open("a", encoding="utf-8") as history:
        history.write(json.dumps(entry) + "\n")
    return message
