"""Binding each worker to the board task its brief named."""

from conftest import add_task
from sfd import board, dispatch
from sfd.pack import Pack


def test_a_brief_names_its_task_three_ways(workspace):
    add_task(workspace, "g1", "T01")
    pack = Pack.load(workspace, {})
    assert dispatch.assignment_in("# Brief: coder (project=app, wb=g1-T01, board=g1, task=T01)", pack) == ("g1", "T01")
    assert dispatch.assignment_in("python3 tools/sf.py brief coder --board g1 --task T01", pack) == ("g1", "T01")
    assert dispatch.assignment_in("SWARM_WB=g1-T01 PACK_PROJECT=app python3 tools/sf.py gate unit", pack) == (
        "g1",
        "T01",
    )
    assert dispatch.assignment_in("board=g9, task=T99", pack) is None
    assert dispatch.assignment_in("just fix it", pack) is None


def test_parallel_dispatches_bind_in_order_per_role(workspace):
    for task in ("T01", "T02"):
        add_task(workspace, "g1", task)
    pack = Pack.load(workspace, {})
    dispatch.queue(pack, "coder", ("g1", "T01"), now=100)
    dispatch.queue(pack, "test-reviewer", ("g1", "T02"), now=101)
    dispatch.queue(pack, "coder", ("g1", "T02"), now=102)
    assert dispatch.bind(pack, "a", "coder", now=200) == ("g1", "T01")
    assert dispatch.bind(pack, "b", "coder", now=201) == ("g1", "T02")
    assert dispatch.bind(pack, "c", "test-reviewer", now=202) == ("g1", "T02")
    assert dispatch.bind(pack, "d", "coder", now=203) is None
    assert dispatch.task_of(pack, "b") == board.load_task(pack, "g1", "T02")
    assert dispatch.assignment_of(pack, "a")["started"] == 200
    assert dispatch.task_of(pack, "") is None and dispatch.task_of(pack, "zzz") is None


def test_a_dispatch_without_a_task_binds_nothing_and_stale_entries_expire(workspace):
    pack = Pack.load(workspace, {})
    dispatch.queue(pack, "coder", None, now=100)
    assert dispatch.bind(pack, "a", "coder", now=101) is None
    dispatch.queue(pack, "architect", ("g1", "T01"), now=0)
    assert dispatch.bind(pack, "b", "architect", now=dispatch.STALE_SECONDS + 1) is None
    (pack.dispatches / "pending.jsonl").write_text("not json\n[]\n")
    assert dispatch.bind(pack, "c", "coder") is None
