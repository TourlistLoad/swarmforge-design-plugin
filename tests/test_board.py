"""Reading the Swarm Board."""

from conftest import add_task
from sfd import board
from sfd.pack import Pack


def test_tasks_progress_and_workbenches(workspace):
    add_task(workspace, "g1", "T01", write=["src/app"], status="done")
    add_task(workspace, "g1", "T02", project="svc", write=["server"], test=["checks"])
    pack = Pack.load(workspace, {})
    assert [task.task for task in board.in_progress(pack)] == ["T02"]
    assert board.summary(pack) == ["g1: 1/2 done, in progress: T02"]
    task = board.by_workbench(pack, "g1-T02")
    assert task.paths(pack) == (workspace / "svc/server", workspace / "svc/checks")
    assert task.receipts(pack) == workspace / "swarm-forge-lite/tmp/wb/g1-T02/artifacts/receipts"
    assert task.reviewer_receipt(pack) == workspace / "swarm-forge-lite/local/boards/g1/receipts/T02-test-reviewer.json"


def test_unsafe_ids_broken_files_and_unknown_projects(workspace):
    pack = Pack.load(workspace, {})
    assert board.load_task(pack, "../x", "T01") is None
    assert board.tasks(pack) == [] and board.summary(pack) == []
    add_task(workspace, "g1", "T01", project="nope", write=["a"])
    assert board.load_task(pack, "g1", "T01").paths(pack) == ()
    (workspace / "swarm-forge-lite/local/boards/g1/tasks/T02.json").write_text("[")
    assert [task.task for task in board.tasks(pack)] == ["T01"]
