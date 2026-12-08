"""The SubagentStop check: exit statuses (or blocked), the test-reviewer's verdict, and the saved report."""

import json

from sfd.report import Report, problems, save


def test_a_report_names_its_commands_with_exit_statuses():
    assert problems(Report("coder", "Changed src/a.py. `python3 -m pytest -q` exit 0.")) == []
    assert problems(Report("coder", "Ran the tests; all green"))
    assert problems(Report("coder", "I changed things.")) and problems(Report("coder", "   "))


def test_a_blocked_report_needs_no_exit_status():
    report = Report("coder", "Blocked: the guard refused docs/specs/a.md; the designer owns it.")
    assert problems(report) == [] and report.outcome == "blocked"


def test_the_test_reviewer_gives_a_verdict():
    assert problems(Report("test-reviewer", "pytest exit 0. Nothing more."))
    accepted = Report("test-reviewer", "pytest exit 0. Accepted.")
    assert problems(accepted) == [] and accepted.outcome == "accept"
    assert Report("test-reviewer", "exit 0; rejected with 2 findings").outcome == "reject"


def test_save_keeps_the_report_the_progress_and_the_history(tmp_path):
    reports = tmp_path / "reports"
    save(Report("coder", "exit 0"), [], reports, "t1", "a1")
    save(Report("architect", "exit 1"), ["x"], reports, "t2")
    assert (reports / "coder.md").read_text() == "exit 0\n"
    progress = json.loads((reports / "progress.json").read_text())
    assert progress["role"] == "architect" and progress["ok"] is False
    assert len((reports / "history.jsonl").read_text().splitlines()) == 2


def test_a_report_that_says_nothing_blocked_it_is_done():
    report = Report("coder", "`pytest` exit 0. Nothing blocked me, and I need no decision.")
    assert report.outcome == "done"
    assert Report("coder", "exit 0. I was not blocked.").outcome == "done"


def test_a_note_that_needs_a_decision_is_not_a_blocked_report():
    report = Report("coder", "`pytest` exit 0. Things that did not match the documentation, or need a decision: x.")
    assert report.outcome == "done"


def test_a_bound_worker_needs_fresh_receipts(workspace):
    import time

    from conftest import add_task
    from sfd import board
    from sfd.pack import Pack
    from sfd.report import gather

    add_task(workspace, "g1", "T01", write=["src/app"])
    pack = Pack.load(workspace, {})
    task = board.load_task(pack, "g1", "T01")
    started = time.time() - 1
    coder = Report("coder", "Changed labels.py.")
    assert "sf gate" in problems(coder, gather(task, pack, started, "coder"))[0]
    task.receipts(pack).mkdir(parents=True)
    (task.receipts(pack) / "unit.json").write_text('{"exit_code": 0}')
    assert problems(coder, gather(task, pack, started, "coder")) == []
    assert problems(coder, gather(task, pack, time.time() + 60, "coder"))  # older than the start: not fresh
    reviewer = Report("test-reviewer", "Accepted.")
    assert "board receipt g1 T01" in problems(reviewer, gather(task, pack, started, "test-reviewer"))[0]
    task.reviewer_receipt(pack).write_text('{"verdict": "reject"}')
    evidence = gather(task, pack, started, "test-reviewer")
    assert evidence.verdict == "reject" and problems(reviewer, evidence) == []
    assert problems(Report("coder", "Blocked: scope too small."), gather(task, pack, time.time() + 60, "coder")) == []
